"""Cross-sectional multi-factor experiment: data -> factors -> walk-forward model -> charts.

Run:  python run_cross_section.py [--top 260] [--refresh]

Outputs (output/):
  xs_01_ic_heatmap.svg, xs_02_ic_rolling.svg, xs_03_deciles.svg,
  xs_04_weights.svg, xs_05_equity.svg, xs_06_model.svg
  cross_section_report.html, cross_section_metrics.json
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from src import charts, cross_section as xs, fetch_universe, models, report, xs_charts  # noqa: E402

OUT = os.path.join(HERE, "output")
DATA = os.path.join(HERE, "data")


def month_xlabels(dates, count=8):
    n = len(dates)
    if n == 0:
        return []
    idx = sorted({int(round(i)) for i in np.linspace(0, n - 1, min(count, n))})
    return [(i, pd.Timestamp(dates[i]).strftime("%Y-%m")) for i in idx]


def year_xlabels(dates, count=8):
    idx = [i for i, d in enumerate(dates) if pd.Timestamp(d).month == 1]
    if len(idx) > count:
        step = int(np.ceil(len(idx) / count))
        idx = idx[::step]
    if not idx:
        return month_xlabels(dates, count)
    return [(i, pd.Timestamp(dates[i]).strftime("%Y")) for i in idx]


def pct(x, digits=1):
    return f"{x * 100:.{digits}f}%"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=int, default=260)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args(argv)
    os.makedirs(OUT, exist_ok=True)
    if args.refresh or not os.path.exists(os.path.join(DATA, "xs_prices.csv")):
        fetch_universe.main(["--top", str(args.top), "--refresh"])

    uni = pd.read_csv(os.path.join(DATA, "xs_universe.csv"))
    names = dict(zip(uni["code"].astype(str), uni["name"].astype(str)))
    close, volume = xs.load_panel(os.path.join(DATA, "xs_prices.csv"))
    bench = models.load_series("hs300").set_index("date")["ret"]

    months = xs.monthly_last_dates(close)
    panels = xs.factor_panels(close, volume, bench)
    sections = xs.build_sections(close, panels, months)
    xs.add_zscores(sections)

    ic_df = xs.ic_series(sections)
    weights, scores = xs.fit_ridge(sections, min_train=12)
    model_series = xs.model_ic(sections, scores)
    ic_all = ic_df.copy()
    ic_all["model"] = model_series
    ic_all = ic_all.reindex(ic_df.index)

    bt, holdings = xs.backtest(sections, scores)
    perf_q5 = xs.perf_monthly(bt["ret"], "Q5 多头")
    perf_ew = xs.perf_monthly(bt["bm"], "等权基准")
    excess = perf_q5["cagr"] - perf_ew["cagr"]

    deciles = xs.decile_returns(sections, scores)
    oos_months = len(bt)
    oos_start = bt.index[0].strftime("%Y-%m-%d")
    oos_end = bt.index[-1].strftime("%Y-%m-%d")
    ic_sum = xs.summarize_ic(ic_all)
    model_ic_stats = next(r for r in ic_sum if r["factor"] == "model")

    w_df = pd.DataFrame(weights).T.sort_index()
    latest_w = w_df.iloc[-1]
    latest_date = str(pd.Timestamp(w_df.index[-1]).date())
    latest_hold = holdings[latest_date]
    latest_hold = sorted(latest_hold, key=lambda c: -scores[w_df.index[-1]].get(c, 0))

    # ---------------------------------------------------------------- charts
    years = sorted({int(y) for y in ic_all.index.year})
    rows, row_labels = [], []
    for f in xs.FACTORS + ["model"]:
        rows.append([float(ic_all.loc[ic_all.index.year == y, f].mean())
                     if (ic_all.index.year == y).any() else np.nan for y in years])
        row_labels.append(xs.FACTOR_CN[f])
    xs_charts.heatmap(
        os.path.join(OUT, "xs_01_ic_heatmap.svg"),
        "因子 IC 热力图（月度截面 Spearman 相关）",
        "每格 = 该年各月 IC 均值；红=因子值与下月收益正相关，绿=负相关",
        rows, row_labels, [str(y) for y in years],
        fmt="{:+.2f}", note="IC 是截面秩相关，不是收益预测精度；单个因子 |IC|<0.05 属正常量级。",
    )

    roll = pd.DataFrame({
        "mom12_1": ic_df["mom12_1"].rolling(6).mean(),
        "rev1m": ic_df["rev1m"].rolling(6).mean(),
        "model": model_series.rolling(6).mean(),
    })
    charts.line_chart(
        os.path.join(OUT, "xs_02_ic_rolling.svg"),
        "滚动信息系数（6 个月均值）",
        "模型得分 vs 12-1 动量 / 1 月反转；零轴以上=该信号当期有效",
        [
            {"name": "模型得分", "values": list(roll["model"]), "color": charts.PALETTE[0]},
            {"name": "12-1 动量", "values": list(roll["mom12_1"]), "color": charts.PALETTE[1]},
            {"name": "1 月反转", "values": list(roll["rev1m"]), "color": charts.PALETTE[2]},
        ],
        xlabels=month_xlabels(roll.index, 8), ylabel="IC",
        note="滚动窗口 6 个月；模型 IC 从首次可用截面月之后 12 个月开始（此前为训练期）。",
        hlines=[(0.0, "")], fmt=lambda v: f"{v:+.3f}",
    )

    xs_charts.bar_chart(
        os.path.join(OUT, "xs_03_deciles.svg"),
        "模型得分分位 vs 下月收益（样本外）",
        f"按每月得分分 10 组，取各组下月平均收益；{oos_months} 个样本外月份",
        [f"D{i + 1}" for i in range(len(deciles))],
        [float(v) for v in deciles.values],
        fmt="{:+.2%}",
        note="单调性越好，说明打分对截面排序越有用；D10-D1 的差即多空组合的月均收益。",
    )

    charts.line_chart(
        os.path.join(OUT, "xs_04_weights.svg"),
        "因子权重演化（每期重训的 Ridge 系数）",
        "权重是 z-score 每变动 1 个标准差对应的下月收益系数；正=追该因子，负=反向",
        [
            {"name": xs.FACTOR_CN[f], "values": list(w_df[f]), "color": charts.PALETTE[i % len(charts.PALETTE)]}
            for i, f in enumerate(xs.FACTORS)
        ],
        xlabels=month_xlabels(w_df.index, 8), ylabel="权重", fmt=lambda v: f"{v:+.2f}",
        note="权重随训练样本扩张而变化；剧烈翻转通常对应风格切换。",
    )

    eq = pd.DataFrame({
        "q5": (1 + bt["ret"]).cumprod(),
        "ew": (1 + bt["bm"]).cumprod(),
    })
    charts.line_chart(
        os.path.join(OUT, "xs_05_equity.svg"),
        "Q5 多头 vs 等权基准（样本外，月度，10bp/边）",
        f"{oos_start} 至 {oos_end}，起点 1.00",
        [
            {"name": "Q5 多头（前 20%）", "values": list(eq["q5"]), "color": charts.PALETTE[0]},
            {"name": "等权基准", "values": list(eq["ew"]), "color": charts.PALETTE[3]},
        ],
        xlabels=year_xlabels(bt.index, 8), ylabel="净值", fmt=lambda v: f"{v:.2f}",
        note="月度调仓，成本按换手 10bp/边；未考虑涨跌停、冲击成本与税费。",
    )

    xs_charts.model_diagram(
        os.path.join(OUT, "xs_06_model.svg"),
        "截面模型结构（最新一期权重）",
        f"7 个因子 → 截面 z-score → Ridge 合成 → 打分分组；最新 {latest_date}",
        [(xs.FACTOR_CN[f], float(latest_w[f])) for f in xs.FACTORS],
        note="全部滚动训练：t 月只用 t 之前的数据；分数只用于排序，不代表预期收益。",
    )

    # ---------------------------------------------------------------- report
    def svg(name):
        with open(os.path.join(OUT, name), encoding="utf-8") as fh:
            return fh.read()

    cards = [
        ("样本外月份", f"{oos_months}", f"{oos_start} 至 {oos_end}"),
        ("模型平均 IC", f"{model_ic_stats['mean']:+.3f}", f"ICIR {model_ic_stats['ir']:.2f}"),
        ("Q5 年化收益", pct(perf_q5["cagr"]), f"超额 {pct(excess)} vs 等权"),
        ("年化换手", pct(bt["turnover"].mean() * 12, 0), "成本 10bp/边"),
        ("最新持仓", f"{len(latest_hold)} 只", f"数据日 {latest_date}"),
    ]

    sections_html = [
        ("模型结构：因子 → 标准化 → 合成 → 分组", svg("xs_06_model.svg"),
         "模型的每个环节都可见：因子清单与最新权重、截面标准化、Ridge 合成、Q5 分组。注意最新权重绝对值很小（岭回归收缩），组合接近等权，Q5 与等权的差异主要来自排序的头部区隔。"),
        ("因子 IC 热力图", svg("xs_01_ic_heatmap.svg"),
         "看哪一年、哪个因子真正有截面区分度；红绿交替说明因子有效性不稳定。"),
        ("滚动信息系数", svg("xs_02_ic_rolling.svg"),
         "6 个月滚动 IC；模型线与因子线都在零轴附近震荡，本样本内没有稳定方向。"),
        ("分位组合收益", svg("xs_03_deciles.svg"),
         "若 D1→D10 大致单调，打分有排序能力；若中间组乱序，说明信号噪声大。"),
        ("因子权重演化", svg("xs_04_weights.svg"),
         "权重随样本扩张而漂移，反映历史因子的相对强弱；不代表未来。"),
        ("Q5 组合 vs 等权基准", svg("xs_05_equity.svg"),
         f"样本外超额 {pct(excess)}/年；月度调仓成本已扣除。Q5 波动与回撤显著高于等权（高波动暴露），超额不能按风险调整后解读。"),
    ]

    ic_rows = [[xs.FACTOR_CN[r["factor"]], f"{r['mean']:+.3f}", f"{r['ir']:.2f}",
                f"{r['t']:.1f}", f"{r['hit'] * 100:.0f}%", str(r["n"])]
               for r in ic_sum]
    perf_rows = [
        ["Q5 多头（前 20%）", pct(perf_q5["cagr"]), pct(perf_q5["vol"]),
         f"{perf_q5['sharpe']:.2f}", pct(perf_q5["maxdd"]), pct(excess),
         pct(bt["turnover"].mean() * 12, 0)],
        ["等权基准", pct(perf_ew["cagr"]), pct(perf_ew["vol"]),
         f"{perf_ew['sharpe']:.2f}", pct(perf_ew["maxdd"]), "—", "—"],
    ]
    hold_rows = [[str(code), names.get(str(code), str(code)),
                  f"{scores[w_df.index[-1]].get(code, float('nan')):+.2f}"]
                 for code in latest_hold[:10]]
    tables = [
        {"title": "因子 IC 统计（全样本）", "headers": ["因子", "平均 IC", "ICIR", "t 值", "月度胜率", "月数"],
         "rows": ic_rows,
         "note": "IC=月度截面 Spearman 秩相关；t 值≈ICIR×√月数，用于判断均值是否显著非零。"},
        {"title": "组合绩效（样本外）", "headers": ["组合", "年化收益", "年化波动", "Sharpe", "最大回撤", "相对等权", "年化换手"],
         "rows": perf_rows,
         "note": "月度收益复合；换手=被替换持仓占比，成本=换手×2×10bp。"},
        {"title": f"最新 Q5 持仓（{latest_date}，前 10 只）", "headers": ["代码", "名称", "得分"],
         "rows": hold_rows,
         "note": f"完整持仓 {len(latest_hold)} 只，等权；得分只用于排序，不是预期收益。"},
    ]

    notes = [
        f"样本 = {len(close.columns)} 只 A 股（2026-12 时点总市值前 {args.top} 中历史长度足够者），存在时点选择/幸存者偏差，结果可能优于真实可投资组合。",
        "数据源：新浪财经（市值榜 + 日线，2017-10 起）；东方财富/腾讯/baostock 在本次采集时被限流或挂起。",
        "价格未复权：除息日会有价格跳空，对 12-1 动量有轻微影响；月度网格、月末换仓、持有 1 个月。",
        "成本 10bp/边×换手，未考虑涨跌停、停牌、冲击成本与税费；因子未做行业/市值中性化，Ridge 未做交叉验证或特征筛选。",
        "前 12 个可用截面月为训练期，之后完全样本外；IC 是截面秩相关（Spearman），|IC|<0.05 属常见量级。不是投资建议。",
        f"本样本内模型 IC 均值 {model_ic_stats['mean']:+.3f}（t≈{model_ic_stats['t']:.1f}，不显著），与零不可区分；Q5 超额 {pct(excess)}/年主要来自高波动暴露，风险调整后弱于等权（Sharpe {perf_q5['sharpe']:.2f} vs {perf_ew['sharpe']:.2f}）。",
    ]

    meta_rows = [
        ("截面样本", f"{len(close.columns)} 只 / 市值前 {args.top}"),
        ("数据区间", f"{close.index[0].date()} 至 {close.index[-1].date()}"),
        ("调仓", "月末，月度持有"),
        ("成本", "10bp/边 × 换手"),
        ("模型", "Ridge α=30，扩张窗口"),
    ]
    report_path = report.build(
        os.path.join(OUT, "cross_section_report.html"),
        "A 股截面多因子实验（可视化模型）",
        f"市值前 {args.top} 只 A 股 · 7 因子月度截面 · Ridge 合成排序 · 完全样本外",
        meta_rows, cards, sections_html, tables, notes,
    )

    metrics = {
        "as_of": str(close.index[-1].date()),
        "universe": int(len(close.columns)),
        "sections": len(sections),
        "oos_months": int(oos_months),
        "oos_start": oos_start, "oos_end": oos_end,
        "ic": ic_sum,
        "perf": {"q5": perf_q5, "ew": perf_ew, "excess": float(excess),
                 "turnover_annual": float(bt["turnover"].mean() * 12)},
        "deciles": {f"D{i + 1}": float(v) for i, v in enumerate(deciles.values)},
        "latest_weights": {f: float(latest_w[f]) for f in xs.FACTORS},
        "latest_holdings": [{"code": str(c), "name": names.get(str(c), str(c)),
                             "score": float(scores[w_df.index[-1]].get(c, np.nan))}
                            for c in latest_hold],
    }
    with open(os.path.join(OUT, "cross_section_metrics.json"), "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, ensure_ascii=False, indent=2, default=str)

    print(f"report -> {report_path}")
    print(f"OOS months={oos_months}  Q5 CAGR={perf_q5['cagr']:.2%}  EW CAGR={perf_ew['cagr']:.2%}")
    print(f"model IC mean={model_ic_stats['mean']:+.4f}  IR={model_ic_stats['ir']:.2f}  "
          f"t={model_ic_stats['t']:.2f}  turnover={bt['turnover'].mean() * 12:.1%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
