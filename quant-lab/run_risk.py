"""目标一：生成风险报告（波动率状态 / 区间 / VaR / 相关性 / 仓位建议）。

用法：python run_risk.py
输出：output/risk_report.html、risk_metrics.json、risk_*.svg
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
OUT = os.path.join(HERE, "output")
sys.path.insert(0, HERE)

from src import charts, models, report  # noqa: E402
from src import risk_toolkit as rt  # noqa: E402

NAMES = {"hs300": "沪深300", "sse": "上证指数", "csi500": "中证500", "cyb": "创业板指"}


def year_ticks(index, step=100):
    out = []
    last = None
    for i, d in enumerate(index):
        if last is None or d.year != last:
            out.append((i, d.strftime("%Y")))
            last = d.year
    return out


def pct(x, digits=1):
    return f"{x * 100:+.{digits}f}%"


def build_improved():
    rets = rt.load_returns()
    keys = list(rets.columns)
    summary = rt.risk_summary(tuple(keys))

    hs = rets["hs300"]
    state = rt.garch_state(hs.values)
    vol = pd.Series(models.ann_vol(np.asarray(state["var_path"])), index=hs.index)
    cl = models.load_series("hs300")
    close = pd.Series(cl["close"].values, index=pd.to_datetime(cl["date"])).reindex(hs.index)
    dd = pd.Series(rt.drawdown(close.values), index=rets.index)
    last_close = float(close.iloc[-1])
    fvar = state["forecast_var"]
    sigma20 = float(np.sqrt(fvar.sum()))
    lo = last_close * np.exp(-rt.Z95 * sigma20)
    hi = last_close * np.exp(rt.Z95 * sigma20)
    rows = {r["key"]: r for r in summary["rows"]}
    h = rows["hs300"]

    # ---- 图 1：GARCH 波动率状态
    charts.line_chart(
        os.path.join(OUT, "risk_01_vol.svg"),
        "沪深300 条件波动率（GARCH，年化）",
        f"当前 {pct(vol.iloc[-1])}，处于近 3 年 {h['vol_pct']:.0%} 分位；虚线为 20% 参考线",
        [{"name": "GARCH 年化波动", "values": vol.values, "color": charts.PALETTE[2]}],
        xlabels=year_ticks(vol.index),
        ylabel="年化波动率",
        fmt=lambda v: f"{v * 100:+.0f}%",
        ymin=0.0,
        note="波动率有记忆：高波动状态会延续，因此可预测；但方向仍不可预测。",
    )

    # ---- 图 2：20 日区间
    fwd = np.arange(len(fvar))
    med = np.full(len(fvar), last_close)
    up = last_close * np.exp(rt.Z95 * np.sqrt(np.cumsum(fvar)))
    dn = last_close * np.exp(-rt.Z95 * np.sqrt(np.cumsum(fvar)))
    labels = [(0, "今日")] + [(k, f"T+{k}") for k in range(5, 21, 5)]
    charts.line_chart(
        os.path.join(OUT, "risk_02_band.svg"),
        "未来 20 个交易日：GARCH 90% 区间（零漂移）",
        f"以最新收盘 {last_close:.2f} 为起点；区间 {lo:.0f}–{hi:.0f}，宽度随 √t 扩张",
        [
            {"name": "90% 上沿", "values": up, "color": charts.PALETTE[2], "dash": "5 4", "width": 1.3},
            {"name": "90% 下沿", "values": dn, "color": charts.PALETTE[2], "dash": "5 4", "width": 1.3},
            {"name": "中位数（零漂移）", "values": med, "color": charts.PALETTE[4], "dash": "1 3", "width": 1.2},
        ],
        xlabels=labels,
        ylabel="点位",
        note="区间只描述波动范围，不是方向预测；对数正态近似，尾部可能更宽。",
        bands=[{"lo": dn, "hi": up, "color": charts.PALETTE[0], "opacity": 0.10}],
        ymin=float(dn.min()) * 0.995,
        ymax=float(up.max()) * 1.005,
    )

    # ---- 图 3：回撤
    charts.line_chart(
        os.path.join(OUT, "risk_03_drawdown.svg"),
        "沪深300 回撤（价格指数口径）",
        f"当前回撤 {pct(float(dd.iloc[-1]), 1)}；历史最大回撤 {pct(h['mdd'], 1)}",
        [{"name": "回撤", "values": dd.values, "color": charts.PALETTE[5]}],
        xlabels=year_ticks(dd.index),
        ylabel="回撤",
        fmt=lambda v: f"{int(round(v * 100))}%",
        note="回撤是路径风险；最大回撤决定「能否拿得住」，比收益更值得先看。",
    )

    # ---- 图 4：相关系数矩阵（60 日）
    corr = summary["latest_corr"]
    n = len(corr)
    labels_cn = [NAMES.get(k, k) for k in corr.columns]
    matrix = corr.values.tolist()
    svg4 = os.path.join(OUT, "risk_04_corr.svg")
    from src import xs_charts
    xs_charts.heatmap(
        svg4,
        "60 日滚动相关（当前）",
        "红=正相关、绿=负相关；相关系数越高，分散化效果越弱",
        matrix,
        labels_cn,
        labels_cn,
        fmt="{:+.2f}",
        note="行情平稳期相关性下降，压力期上升——这是组合分散失效的实证。",
    )

    metrics = {
        "as_of": str(rets.index[-1].date()),
        "rows": summary["rows"],
        "latest_corr": corr.round(4).to_dict(),
        "band": {"lo": lo, "hi": hi, "last": last_close, "sigma20": sigma20},
        "vol_pct": h["vol_pct"],
        "exposure": h["exposure"],
    }
    with open(os.path.join(OUT, "risk_metrics.json"), "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, ensure_ascii=False, indent=2)

    cards = [
        ("GARCH 年化波动", f"{h['vol_ann'] * 100:.1f}%", f"近 3 年 {h['vol_pct']:.0%} 分位"),
        ("建议仓位（15% 目标）", f"{h['exposure']:.0%}", "波动的倒数缩放，上限 100%"),
        ("20 日 90% 区间", f"{lo:.0f} – {hi:.0f}", f"中枢 {last_close:.0f}（零漂移）"),
        ("当前回撤", pct(float(dd.iloc[-1])), "距历史高点"),
        ("1 日 95% VaR（历史）", pct(h["var95_hist"], 2), "历史模拟分位"),
        ("60 日相关（vs 中证500）", f"{corr.loc['hs300', 'csi500']:.2f}", "60 日窗口"),
    ]

    risk_rows = []
    for key in keys:
        r = rows[key]
        risk_rows.append([
            NAMES.get(key, key),
            f"{r['vol_ann']:.1%}",
            f"{r['vol_pct']:.0%}",
            f"{r['var95_hist'] * 100:+.2f}%",
            f"{r['es95_hist'] * 100:+.2f}%",
            f"{r['var95_garch'] * 100:+.2f}%",
            f"{r['var20_90'] * 100:+.1f}%",
            f"{r['exposure']:.0%}",
            f"{r['mdd'] * 100:+.1f}%",
        ])
    tables = [{
        "title": "风险汇总（GARCH 口径）",
        "headers": ["资产", "当前年化波动", "历史分位", "1日 VaR95(历史)", "1日 ES95(历史)",
                    "1日 VaR95(GARCH)", "20日 VaR90", "15% 目标仓位", "最大回撤"],
        "rows": risk_rows,
        "note": "VaR/ES 为负值（下跌口径）；历史分位基于近 3 年 GARCH 波动序列。",
    }]

    def load(p):
        with open(p, encoding="utf-8") as fh:
            return fh.read()

    sections = [
        ("波动率状态", load(os.path.join(OUT, "risk_01_vol.svg")),
         "波动率有聚集性：高波动会延续，因此可用于仓位管理；而不是预测方向。"),
        ("未来 20 日区间", load(os.path.join(OUT, "risk_02_band.svg")),
         "把「未来会到哪里」换成「大概率落在多宽的范围」——这是可检验的问题。"),
        ("回撤", load(os.path.join(OUT, "risk_03_drawdown.svg")),
         "回撤是路径依赖的；同样的年化收益，回撤路径决定持有体验。"),
        ("相关性", load(os.path.join(OUT, "risk_04_corr.svg")),
         "相关性决定分散化是否真的有效；压力期相关性上升是最大的组合风险。"),
    ]

    meta_rows = [
        ("数据区间", f"{rets.index[0].date()} 至 {rets.index[-1].date()}"),
        ("样本", "沪深300 / 上证指数 / 中证500 / 创业板指，日频"),
        ("口径", "对数收益；GARCH(1,1) 方差目标法估计，全样本路径；VaR 为历史模拟与条件正态两种口径"),
    ]
    notes = [
        "本报告只做风险测量，不预测方向；VaR/ES 在尾部会低估（厚尾、跳空、涨跌停）。",
        "20 日区间为零漂移对数正态近似，实际分布可能更宽；不是价格预测。",
        "建议仓位按 15% 年化目标波动缩放，未考虑相关性/税费/冲击；不是投资建议。",
        "相关性为 60 日窗口，压力期样本少，相关矩阵本身有估计误差。",
    ]
    report.build(
        os.path.join(OUT, "risk_report.html"),
        "A 股风险工具包（目标一）",
        "波动率状态 · 20 日区间 · VaR/ES · 相关性 · 仓位建议",
        meta_rows, cards, sections, tables, notes,
    )
    print("risk report ->", os.path.join(OUT, "risk_report.html"))
    print(f"vol {vol.iloc[-1]:.2%} pct {h['vol_pct']:.0%} band {lo:.0f}-{hi:.0f} exposure {h['exposure']:.0%}")


if __name__ == "__main__":
    build_improved()
