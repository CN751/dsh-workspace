"""End-to-end experiment: data -> models -> walk-forward backtest -> charts -> report.

Run:  python run_all.py [--refresh]

Design
------
* GARCH(1,1) is fitted on data up to 2019-12-31 and then frozen; the 2020-01-01
  onward window is fully out-of-sample.
* The ridge model is refit every 20 trading days on an expanding window; a
  training row whose 5-day target is not yet known is excluded.
* Costs are 5 bp per unit of turnover, no market impact, no borrow/financing.
"""
import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from src import backtest, charts, fetch_data, models, report  # noqa: E402

OUT = os.path.join(HERE, "output")
DATA = os.path.join(HERE, "data")
TRAIN_END = pd.Timestamp("2019-12-31")
OOS_START = pd.Timestamp("2020-01-01")
COST_BPS = 5.0
Z90 = 1.645


def pct(x, digits=1):
    return f"{x * 100:.{digits}f}%"


def xlabels_for(dates, count=7):
    n = len(dates)
    if n == 0:
        return []
    if n <= count:
        return [(i, pd.Timestamp(d).strftime("%Y-%m")) for i, d in enumerate(dates)]
    idx = np.linspace(0, n - 1, count).round().astype(int)
    out, seen = [], set()
    for i in idx:
        label = pd.Timestamp(dates[i]).strftime("%Y-%m")
        if label in seen:
            continue
        seen.add(label)
        out.append((int(i), label))
    return out


def year_ticks(dates):
    years = pd.DatetimeIndex(dates).year
    out, prev = [], None
    for i, y in enumerate(years):
        if y != prev:
            out.append((i, str(int(y))))
            prev = y
    return out


def corr_with(key, base_dates):
    other = models.load_series(key)
    merged = hs300_ref[["date", "ret"]].merge(
        other[["date", "ret"]], on="date", suffixes=("_a", "_b")
    )
    merged["corr"] = merged["ret_a"].rolling(60).corr(merged["ret_b"])
    series = merged.set_index("date")["corr"].reindex(pd.DatetimeIndex(base_dates))
    return series.to_numpy(dtype=float)


def main(argv=None):
    global hs300_ref
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="re-download all CSVs")
    args = parser.parse_args(argv)
    os.makedirs(OUT, exist_ok=True)

    needed = list(fetch_data.STOCKS) + list(fetch_data.FUNDS)
    missing = [k for k in needed if not os.path.exists(os.path.join(DATA, f"{k}.csv"))]
    if missing or args.refresh:
        fetch_data.main(["--refresh"] if args.refresh else [])

    # ------------------------------------------------------------------ data
    hs300_ref = models.load_series("hs300")
    df = hs300_ref
    r = df["ret"].to_numpy(dtype=float)
    close = df["close"].to_numpy(dtype=float)
    dates = df["date"].to_numpy()
    n = len(df)

    train_mask = (df["date"] <= TRAIN_END).to_numpy()
    r_train = r[train_mask]
    var_seed = float(np.mean(r_train ** 2))

    # ------------------------------------------------------------- volatility
    garch = models.garch_fit(r_train)
    s2_garch = models.garch_path(r, garch, s0=var_seed)
    s2_ewma = models.ewma_var(r, 0.94, seed=var_seed)
    realized20_ann = (pd.Series(r).rolling(20).std().to_numpy() * np.sqrt(252))
    roll20_var = (pd.Series(r).rolling(20).std().shift(1).to_numpy() ** 2)

    oos = (df["date"] >= OOS_START).to_numpy()
    r2_oos = r[oos] ** 2

    def mse(var):
        return float(np.mean((var[oos] - r2_oos) ** 2))

    garch_mse, ewma_mse, bench_mse = mse(s2_garch), mse(s2_ewma), mse(roll20_var)
    vol_eval = {
        "garch_mse": garch_mse,
        "ewma_mse": ewma_mse,
        "roll20_mse": bench_mse,
        "garch_ratio_vs_roll20": garch_mse / bench_mse,
        "ewma_ratio_vs_roll20": ewma_mse / bench_mse,
        "garch_qlike": backtest.qlike(r2_oos, s2_garch[oos]),
        "ewma_qlike": backtest.qlike(r2_oos, s2_ewma[oos]),
        "roll20_qlike": backtest.qlike(r2_oos, roll20_var[oos]),
    }

    # ---------------------------------------------------------------- returns
    ar = models.ar_model(r, p=1)
    ridge = models.ridge_walk_forward(df, horizon=5, min_train=750, refit=20, alpha=10.0)

    # --------------------------------------------------------------- backtest
    pos_bh = np.ones(n)
    pos_ma = backtest.ma_trend_positions(close, fast=20, slow=60)
    pos_vt = backtest.vol_target_positions(pos_ma, s2_garch, target_ann=0.15)
    pos_ridge = backtest.ridge_positions(ridge["pred"], horizon=5)

    runs = {
        "B&H 沪深300": backtest.run(r, pos_bh, COST_BPS),
        "MA20/60 趋势": backtest.run(r, pos_ma, COST_BPS),
        "GARCH 波动率目标 15%": backtest.run(r, pos_vt, COST_BPS),
        "Ridge 5 日方向": backtest.run(r, pos_ridge, COST_BPS),
    }
    years = float(oos.sum()) / 252.0
    perf_rows = []
    perf_json = {}
    for name, res in runs.items():
        p = backtest.perf(res["net"][oos], name=name, pos=res["pos"][oos])
        p["turnover_ann"] = float(res["turn"][oos].sum() / years) if years > 0 else float("nan")
        perf_json[name] = p
        perf_rows.append([name, pct(p["cagr"]), pct(p["vol"]), f'{p["sharpe"]:.2f}',
                          pct(p["maxdd"]), f'{p["hit"] * 100:.0f}%',
                          f'{p["exposure"] * 100:.0f}%', f'{p["turnover_ann"]:.1f}x'])

    # ------------------------------------------------------------- correlations
    oos_dates = dates[oos]
    corr_csi = corr_with("csi500", oos_dates)
    corr_cyb = corr_with("cyb", oos_dates)
    corr_fund = corr_with("fund110022", oos_dates)

    def last_finite(arr):
        arr = np.asarray(arr, dtype=float)
        finite = np.isfinite(arr)
        return float(arr[finite][-1]) if finite.any() else float("nan")

    high_vol = s2_garch[oos] > np.quantile(s2_garch[oos], 0.85)

    def corr_stats(arr):
        v = np.asarray(arr, dtype=float)
        valid = np.isfinite(v)
        if not valid.any():
            return float("nan"), float("nan")
        return float(v[valid].mean()), float(v[valid & high_vol].mean())

    mean_csi, stress_csi = corr_stats(corr_csi)
    mean_cyb, stress_cyb = corr_stats(corr_cyb)
    mean_fund, stress_fund = corr_stats(corr_fund)

    # ---------------------------------------------------------------- forecast
    last_date = pd.Timestamp(dates[-1])
    last_close = float(close[-1])
    horizon = 20
    var_path = models.garch_forecast_var(r, garch, horizon=horizon)
    cum_sigma = np.sqrt(np.cumsum(var_path))
    fan_lo = np.concatenate([[last_close], last_close * np.exp(-Z90 * cum_sigma)])
    fan_hi = np.concatenate([[last_close], last_close * np.exp(Z90 * cum_sigma)])
    fan_mid = np.full(horizon + 1, last_close)
    garch_now = float(models.ann_vol(s2_garch[-1]))
    ewma_now = float(models.ann_vol(s2_ewma[-1]))

    latest = {
        "date": last_date.strftime("%Y-%m-%d"),
        "close": last_close,
        "garch_vol_ann": garch_now,
        "ewma_vol_ann": ewma_now,
        "fan_lo": float(fan_lo[-1]),
        "fan_hi": float(fan_hi[-1]),
        "fan_horizon_days": horizon,
        "ma_trend_long": bool(pos_ma[-1] > 0.5),
        "ridge_pred_5d": last_finite(ridge["pred"]),
        "corr_hs300_csi500_60d": last_finite(corr_csi),
        "corr_hs300_cyb_60d": last_finite(corr_cyb),
        "corr_hs300_fund110022_60d": last_finite(corr_fund),
    }

    # ------------------------------------------------------------------ charts
    oos_close = close[oos]
    eq = {name: np.cumprod(1.0 + res["net"][oos]) for name, res in runs.items()}
    chart_equity = charts.line_chart(
        os.path.join(OUT, "01_equity_oos.svg"),
        "样本外净值曲线（2020-01 起，5 bp 成本）",
        "初始净值 1.00；B&H 为沪深300 价格指数（不含分红）",
        [{"name": k, "values": v} for k, v in eq.items()],
        xlabels=xlabels_for(oos_dates, 7),
        ylabel="净值", fmt=lambda v: f"{v:.2f}",
        note="walk-forward：GARCH 参数 2019 年底冻结；ridge 每 20 日重训；成本 5 bp/单位换手。",
    )

    chart_price = charts.line_chart(
        os.path.join(OUT, "00_price_ma.svg"),
        "沪深300 与均线（2015-01 至最新）",
        "价格指数；MA20 为短期均线，MA60 为中期均线",
        [
            {"name": "沪深300", "values": close, "color": "#0f172a", "width": 1.8},
            {"name": "MA20", "values": pd.Series(close).rolling(20).mean().to_numpy(), "color": "#2563eb"},
            {"name": "MA60", "values": pd.Series(close).rolling(60).mean().to_numpy(), "color": "#dc2626"},
        ],
        xlabels=year_ticks(dates),
        ylabel="点位", fmt=lambda v: f"{v:,.0f}",
        note="MA20 > MA60 计为趋势多头（图中均线交叉处为信号切换点，未计成本）。",
    )

    chart_vol = charts.line_chart(
        os.path.join(OUT, "02_vol_oos.svg"),
        "波动率：GARCH(1,1) 预测 vs 已实现（样本外，年化）",
        "GARCH 与 EWMA 均为事前一步预测；已实现为过去 20 日收益标准差",
        [
            {"name": "GARCH 预测", "values": models.ann_vol(s2_garch)[oos], "color": "#dc2626"},
            {"name": "EWMA(0.94)", "values": models.ann_vol(s2_ewma)[oos], "color": "#2563eb", "dash": "5 4"},
            {"name": "已实现 20 日", "values": realized20_ann[oos], "color": "#64748b", "width": 1.4, "dash": "2 3"},
        ],
        xlabels=xlabels_for(oos_dates, 7),
        ylabel="年化波动率", fmt=lambda v: f"{v * 100:.0f}%",
        note="预测在事件冲击后迅速抬升、随后向长期均值回落；这是波动率聚集现象的模型化描述。",
    )

    chart_corr = charts.line_chart(
        os.path.join(OUT, "03_corr.svg"),
        "60 日滚动相关性（沪深300 与 中证500 / 创业板 / 基金110022）",
        "相关系数越高，分散化效果越弱；危机期相关性通常上升",
        [
            {"name": "vs 中证500", "values": corr_csi, "color": "#2563eb"},
            {"name": "vs 创业板", "values": corr_cyb, "color": "#dc2626"},
            {"name": "vs 基金110022", "values": corr_fund, "color": "#16a34a"},
        ],
        xlabels=xlabels_for(oos_dates, 7),
        ylabel="相关系数", hlines=[(0.0, "0")],
        fmt=lambda v: f"{v:+.2f}", ymin=-1.0, ymax=1.0,
        note="熊市/急跌阶段相关性趋近 1，是组合风险集中而非分散的实证特征。",
    )

    chart_fan = charts.line_chart(
        os.path.join(OUT, "04_forecast_fan.svg"),
        "未来 20 个交易日：GARCH 概率区间（零漂移）",
        "以最新收盘为起点，仅描述不确定性范围，不是价格预测",
        [
            {"name": "90% 上沿", "values": fan_hi, "color": "#2563eb", "dash": "5 4", "width": 1.3},
            {"name": "90% 下沿", "values": fan_lo, "color": "#2563eb", "dash": "5 4", "width": 1.3},
            {"name": "中位数（零漂移）", "values": fan_mid, "color": "#ea580c", "dash": "2 3", "width": 1.6},
        ],
        xlabels=[(0, "今日"), (5, "T+5"), (10, "T+10"), (15, "T+15"), (20, "T+20")],
        ylabel="点位", fmt=lambda v: f"{v:,.0f}",
        bands=[{"lo": fan_lo, "hi": fan_hi, "color": "#2563eb", "opacity": 0.12}],
        note="对数正态近似；区间宽度由 GARCH 方差外推累加得到（√h 缩放并含均值回归项）。",
    )

    # ------------------------------------------------------------------ report
    ts = time.strftime("%Y-%m-%d %H:%M")
    meta_rows = [
        ("数据", f"{pd.Timestamp(dates[0]).strftime('%Y-%m-%d')} ~ {last_date.strftime('%Y-%m-%d')}"),
        ("样本", f"{n} 个交易日"),
        ("样本外", "2020-01-01 起"),
        ("生成时间", ts),
    ]
    cards = [
        ("最新交易日", last_date.strftime("%Y-%m-%d"), f"收盘 {last_close:,.0f}"),
        ("GARCH 年化波动", pct(garch_now), f"EWMA 口径 {pct(ewma_now)}"),
        ("未来 20 日 90% 区间", f"{latest['fan_lo']:,.0f} – {latest['fan_hi']:,.0f}",
         "零漂移对数正态近似"),
        ("当前趋势", "多头" if latest["ma_trend_long"] else "空头/观望", "MA20 vs MA60"),
        ("60 日相关性", f"{latest['corr_hs300_csi500_60d']:.2f}", "沪深300 vs 中证500"),
        ("60 日相关性（基金）", f"{latest['corr_hs300_fund110022_60d']:.2f}", "沪深300 vs 易方达消费"),
        ("Ridge 5 日信号", f"{latest['ridge_pred_5d'] * 100:+.2f}%",
         "样本外 R² 见下表"),
    ]
    sections = [
        ("01 · 价格与趋势", chart_price,
         "均线状态只用于刻画趋势，不构成买卖建议；交叉信号在震荡市中会反复触发。"),
        ("02 · 波动率模型", chart_vol,
         "GARCH 与 EWMA 的差异在突发事件后最明显；两者都只预测风险大小，不预测涨跌。"),
        ("03 · 策略净值（样本外）", chart_equity,
         "同一区间同一成本下比较：趋势/波动率目标的作用通常是降低回撤与波动，而非稳定战胜 B&H。"),
        ("04 · 滚动相关性", chart_corr,
         f"样本外均值：vs 中证500 {mean_csi:.2f}、vs 创业板 {mean_cyb:.2f}、"
         f"vs 基金 {mean_fund:.2f}；高波动阶段升至约 {max(stress_csi, stress_cyb):.2f}。"
         f"当前 {latest['corr_hs300_csi500_60d']:.2f} / {latest['corr_hs300_cyb_60d']:.2f} / "
         f"{latest['corr_hs300_fund110022_60d']:.2f}——指数间高度同步，消费基金近 60 日明显脱钩。"),
        ("05 · 不确定性区间", chart_fan,
         "把「未来会到哪里」换成「以当前波动率，20 日后大概率落在多宽的范围」——这是可检验的问题。"),
    ]
    tables = [
        {
            "title": "样本外绩效（2020-01-01 起，成本 5 bp）",
            "headers": ["策略", "年化收益", "年化波动", "Sharpe", "最大回撤",
                        "持仓日胜率", "平均仓位", "年化换手"],
            "rows": perf_rows,
            "note": "持仓日胜率=有仓位交易日中上涨占比；平均仓位=样本外逐日仓位均值。"
                    "B&H 为价格指数、不可直接交易；ETF 实盘还需考虑跟踪误差、申赎与分红差异。",
        },
        {
            "title": "波动率预测对比（样本外，方差口径）",
            "headers": ["模型", "MSE", "相对滚动20日", "QLIKE"],
            "rows": [
                ["GARCH(1,1)", f"{garch_mse:.3e}", f"{vol_eval['garch_ratio_vs_roll20']:.2f}x", f"{vol_eval['garch_qlike']:.3f}"],
                ["EWMA(0.94)", f"{ewma_mse:.3e}", f"{vol_eval['ewma_ratio_vs_roll20']:.2f}x", f"{vol_eval['ewma_qlike']:.3f}"],
                ["滚动 20 日方差", f"{bench_mse:.3e}", "1.00x", f"{vol_eval['roll20_qlike']:.3f}"],
            ],
            "note": "MSE 对极端值敏感；QLIKE 对低估风险惩罚更重。比率 < 1 表示优于基准。",
        },
        {
            "title": "模型估计与样本外诊断",
            "headers": ["项目", "值", "说明"],
            "rows": [
                ["GARCH α", f"{garch['alpha']:.3f}", "当期冲击对条件方差的影响"],
                ["GARCH β", f"{garch['beta']:.3f}", "方差记忆（持续性）"],
                ["GARCH α+β", f"{garch['persistence']:.3f}", "接近 1 表示冲击衰减慢"],
                ["GARCH 长期年化波动", pct(garch["uncond_vol_ann"]), "训练期无条件波动"],
                ["AR(1) 系数", f"{ar['coef'][1]:+.4f} (t={ar['t'][1]:.2f})", "日收益自相关，|t|>2 才显著"],
                ["AR(1) R²", pct(ar["r2"], 2), "全样本"],
                ["Ridge 样本外 R²", pct(ridge["r2"], 2), "预测 5 日收益，负值表示不如均值"],
                ["Ridge 方向命中率", pct(ridge["hit"]), f"{ridge['n']} 个有效预测"],
            ],
            "note": "参数由 grid + 局部细化得到（方差目标法），不是精确 MLE；AR 系数小且常不显著符合有效市场直觉。",
        },
    ]
    notes = [
        "本报告是统计实验，不构成投资建议，也不预测具体点位；所有模型仅描述收益分布与风险。",
        "价格方向的可预测性极低（AR(1) 系数≈0），因此报告重点放在波动率、相关性、回撤等可建模对象上。",
        "成本假设仅 5 bp/单位换手，未计冲击成本、融券成本、税费与基金申赎费；高频调仓策略的成本会被低估。",
        "GARCH 参数在 2019-12-31 前数据上估计后冻结，2020 起为样本外；ridge 每 20 个交易日重训、目标为未来 5 日收益。",
        "数据来自东方财富公开接口的前复权日线；复权、停牌与基金净值更新时点可能造成微小差异。",
        "均线、波动率目标等规则均为事先固定的简单参数，未做参数搜索，以避免过拟合叙事。",
        "「未来 20 日 90% 区间」来自 GARCH 方差外推与零漂移假设，实际收益分布有厚尾与跳空，区间会偏窄。",
    ]

    report_path = report.build(
        os.path.join(OUT, "report.html"),
        "A 股指数与基金的量化实验",
        "波动率、趋势与相关性：用真实日线数据做可复现的统计观察",
        meta_rows, cards, sections, tables, notes,
    )

    # ------------------------------------------------------------------- files
    metrics = {
        "data": {
            "first": pd.Timestamp(dates[0]).strftime("%Y-%m-%d"),
            "last": last_date.strftime("%Y-%m-%d"),
            "rows": n,
            "source": "Eastmoney public kline/fund API, fqt=1 (forward adjusted)",
        },
        "garch": {k: float(v) for k, v in garch.items()},
        "ewma": {"lambda": 0.94},
        "ar1": {"coef": float(ar["coef"][1]), "t": float(ar["t"][1]), "r2": float(ar["r2"])},
        "ridge": {"oos_r2": float(ridge["r2"]), "hit": float(ridge["hit"]), "n": ridge["n"]},
        "vol_eval": {k: float(v) for k, v in vol_eval.items()},
        "corr": {
            "mean": {"csi500": mean_csi, "cyb": mean_cyb, "fund110022": mean_fund},
            "stress_high_vol": {"csi500": stress_csi, "cyb": stress_cyb, "fund110022": stress_fund},
            "stress_definition": "top 15% GARCH forecast volatility days (OOS)",
        },
        "perf": {k: {kk: float(vv) for kk, vv in p.items() if kk != "name"} for k, p in perf_json.items()},
        "latest": latest,
        "charts": ["00_price_ma.svg", "01_equity_oos.svg", "02_vol_oos.svg",
                   "03_corr.svg", "04_forecast_fan.svg"],
    }
    with open(os.path.join(OUT, "metrics.json"), "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, ensure_ascii=False, indent=2)
    with open(os.path.join(OUT, "latest_forecast.json"), "w", encoding="utf-8") as fh:
        json.dump({
            "as_of": latest["date"],
            "close": last_close,
            "horizon_days": horizon,
            "band": {"low": fan_lo.tolist(), "high": fan_hi.tolist()},
            "garch_vol_ann": garch_now,
            "ewma_vol_ann": ewma_now,
        }, fh, ensure_ascii=False, indent=2)
    preds = pd.DataFrame({"date": df["date"], "pred_next_5d": ridge["pred"]})
    preds.dropna(subset=["pred_next_5d"]).to_csv(
        os.path.join(OUT, "predictions.csv"), index=False)

    # ------------------------------------------------------------------ stdout
    print(f"[data]    {pd.Timestamp(dates[0]).date()} .. {last_date.date()}  rows={n}")
    print(f"[garch]   alpha={garch['alpha']:.3f} beta={garch['beta']:.3f} "
          f"persist={garch['persistence']:.3f}  oos_mse_ratio_vs_roll20={vol_eval['garch_ratio_vs_roll20']:.2f}")
    print(f"[ewma]    oos_mse_ratio_vs_roll20={vol_eval['ewma_ratio_vs_roll20']:.2f}")
    print(f"[ar1]     coef={ar['coef'][1]:+.4f} t={ar['t'][1]:.2f} r2={ar['r2'] * 100:.2f}%")
    print(f"[ridge]   oos_r2={ridge['r2'] * 100:.2f}% hit={ridge['hit'] * 100:.1f}% n={ridge['n']}")
    for name, p in perf_json.items():
        print(f"[perf]    {name:22s} cagr={p['cagr'] * 100:6.2f}% vol={p['vol'] * 100:5.2f}% "
              f"sharpe={p['sharpe']:5.2f} mdd={p['maxdd'] * 100:7.2f}%")
    print(f"[latest]  {latest['date']} close={last_close:,.0f} garch_vol={garch_now * 100:.1f}% "
          f"fan90={fan_lo[-1]:,.0f}..{fan_hi[-1]:,.0f}")
    print(f"[out]     {report_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
