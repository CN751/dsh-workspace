"""目标五：交易摩擦细化——仓位级回测（整手、T+1 开盘、涨跌停/停牌、真实费率、规模冲击）+ ETF 轮动摩擦敏感性。

运行：python run_frictions.py
输入：data/full_prices.csv、data/xs2_cache.pkl、data/etf_*.csv
输出：output/frictions_report.html、frictions_metrics.json、frictions_01..04.svg
"""
import json
import os
import pickle
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "src"))
from src import charts, report, xs_charts          # noqa: E402
from src.cross_section2 import FACTORS             # noqa: E402
from src import frictions as fr                    # noqa: E402
from run_xs2 import perf                           # noqa: E402

OUT = os.path.join(HERE, "output")
DATA = os.path.join(HERE, "data")
os.makedirs(OUT, exist_ok=True)

CAPITALS = [100_000, 1_000_000, 10_000_000, 100_000_000]
LABELS = ["10 万", "100 万", "1000 万", "1 亿"]
pct = lambda v: f"{v:+.2%}"


def main():
    t0 = time.time()
    print("loading panel...", flush=True)
    panel = fr.load_stock_panel(DATA)
    print(f"panel {panel['close'].shape} {panel['close'].index[0].date()}..{panel['close'].index[-1].date()} "
          f"({time.time() - t0:.0f}s)", flush=True)

    with open(os.path.join(DATA, "xs2_cache.pkl"), "rb") as fh:
        c = pickle.load(fh)
    months, feats, tgt = c["months"], c["feats"], c["tgt"]
    signals = fr.xs2_signals(feats, tgt, months, FACTORS, alpha=30.0)
    print(f"signals {len(signals)} months, targets/month ~{np.mean([len(v) for v in signals.values()]):.0f} "
          f"({time.time() - t0:.0f}s)", flush=True)

    # ---------- 理想零摩擦 / xs2 的 10bp 假设 ----------
    gross, turn, gdates = fr.ideal_gross(panel, signals)
    p_gross = perf(gross, "理想零摩擦（无整手/约束，开盘换仓）")
    p_xs2 = perf(gross - 0.0010 * turn, "xs2 口径：10bp/边×换手")
    print(f"ideal gross cagr={p_gross['cagr']:.2%} sharpe={p_gross['sharpe']:.2f} mdd={p_gross['mdd']:.1%}; "
          f"xs2-like cagr={p_xs2['cagr']:.2%} sharpe={p_xs2['sharpe']:.2f}", flush=True)

    # ---------- 仓位级精细回测：4 个资金规模 ----------
    res = {}
    for cap, lab in zip(CAPITALS, LABELS):
        r = fr.stock_backtest(panel, signals, cap)
        p = perf(r["rets"], "精细 " + lab)
        mean_nav = float(np.mean(r["posts"]))
        years = len(r["rets"]) / 12.0
        cost_ann = {k: float(v / mean_nav / years) for k, v in r["acc"].items()}
        cost_ann["total"] = float(sum(cost_ann.values()))
        res[cap] = {"perf": p, "cost_ann": cost_ann, "stats": r["stats"], "rets": r["rets"], "dates": r["dates"],
                    "avg_hold": float(np.mean(r["nhold"])), "avg_cash": float(np.mean(r["cash_w"])), "acc": r["acc"]}
        print(f"{lab}: cagr={p['cagr']:.2%} vol={p['vol']:.2%} sharpe={p['sharpe']:.2f} mdd={p['mdd']:.1%} "
              f"cost={cost_ann['total']:.2%}/yr hold={res[cap]['avg_hold']:.1f} cash={res[cap]['avg_cash']:.2%} "
              f"stats={r['stats']} ({time.time() - t0:.0f}s)", flush=True)

    # ---------- ETF 轮动摩擦敏感性 ----------
    close = fr.load_etf_panel(DATA)
    etf_base_rets, etf_base_rows = fr.etf_backtest(close, flat=0.0005)
    p_etf_base = perf(etf_base_rets, "原型：单边 5bp 统一成本")
    etf_prem = {}
    for prem in (0.0, 0.0005, 0.0010, 0.0020):
        rr, rows = fr.etf_backtest(close, capital=1_000_000, premium=prem)
        etf_prem[prem] = (perf(rr, f"精细化：100 万，折溢价 {prem * 1e4:.0f}bp"), rr, rows)
    etf_cap = {}
    for cap, lab in zip(CAPITALS, LABELS):
        rr, rows = fr.etf_backtest(close, capital=cap, premium=0.0010)
        etf_cap[cap] = (perf(rr, "精细化 " + lab), rr, rows)
    print("ETF:", {f"{k * 1e4:.0f}bp": round(v[0]["cagr"], 4) for k, v in etf_prem.items()}, flush=True)

    # ---------- 图表 ----------
    xl = [(i, gdates[i].strftime("%Y-%m")) for i in np.linspace(0, len(gdates) - 1, 8).round().astype(int)]
    eq = lambda r: np.cumprod(1 + np.asarray(r))
    series = [
        {"name": "理想零摩擦", "values": eq(gross), "color": "#111", "dash": "5 5"},
        {"name": "xs2 10bp/边×换手", "values": eq(gross - 0.0010 * turn), "color": "#8e44ad"},
        {"name": "精细 100 万", "values": eq(res[1_000_000]["rets"]), "color": "#1f4e8c"},
        {"name": "精细 1000 万", "values": eq(res[10_000_000]["rets"]), "color": "#1f8a4c"},
        {"name": "精细 1 亿", "values": eq(res[100_000_000]["rets"]), "color": "#c0392b"},
    ]
    charts.line_chart(os.path.join(OUT, "frictions_01_equity.svg"), "Q5 多头净值：不同摩擦口径（T+1 开盘，月度）",
                      f"{gdates[0].strftime('%Y-%m')} 至 {gdates[-1].strftime('%Y-%m')}；Q5=预测前 20% 等权（约 120 只）",
                      series, xlabels=xl, ylabel="净值", height=420,
                      note="精细口径：100 股整手；佣金万 2.5（最低 5 元）；印花税卖出（2023-08-28 前 0.1%、后 0.05%）；过户费；5bp 滑点；平方根冲击；涨跌停/停牌不可交易。")

    xs_charts.bar_chart(os.path.join(OUT, "frictions_02_cost.svg"), "年化摩擦成本 vs 资金规模（占平均资金）",
                        "佣金+印花税+过户费+滑点+平方根冲击；Q5 约 120 只等权、月度调仓",
                        LABELS, [res[c]["cost_ann"]["total"] for c in CAPITALS], fmt="{:+.2%}",
                        note="10 万资金买不起多数股票的 1 手（100 股），实际持仓远少于目标约 120 只，现金拖累大；成本占比因分母小而显高。", height=330)

    edates = [r[0] for r in etf_base_rows]
    exl = [(i, edates[i].strftime("%Y-%m")) for i in np.linspace(0, len(edates) - 1, 8).round().astype(int)]
    charts.line_chart(os.path.join(OUT, "frictions_03_etf.svg"), "ETF 轮动：不同摩擦假设（月度净值）",
                      f"{edates[0].strftime('%Y-%m')} 至 {edates[-1].strftime('%Y-%m')}；5 只 ETF，月度调仓",
                      [{"name": "原型：单边 5bp", "values": eq(etf_base_rets), "color": "#111", "dash": "5 5"},
                       {"name": "精细化 100 万：0bp 折溢价", "values": eq(etf_prem[0.0][1]), "color": "#1f8a4c"},
                       {"name": "精细化 100 万：+10bp", "values": eq(etf_prem[0.0010][1]), "color": "#1f4e8c"},
                       {"name": "精细化 100 万：+20bp", "values": eq(etf_prem[0.0020][1]), "color": "#c0392b"}],
                      xlabels=exl, ylabel="净值", height=340,
                      note="精细化：佣金万 1（最低 5 元）+ 2bp 滑点 + 折溢价单边冲击，免印花税/过户费。信号日收盘≈成交日，略偏乐观。")
    xs_charts.bar_chart(os.path.join(OUT, "frictions_04_etf_prem.svg"), "ETF 轮动年化：折溢价冲击敏感性（100 万）",
                        "佣金万 1（最低 5 元）+ 2bp 滑点，另加折溢价单边 0/5/10/20bp",
                        ["0bp", "5bp", "10bp", "20bp"], [etf_prem[p][0]["cagr"] for p in (0.0, 0.0005, 0.0010, 0.0020)],
                        fmt="{:+.2%}", note="折溢价来自 ETF 二级市场价格相对净值的偏离；对高溢价 QDII/热门行业 ETF 影响更大。", height=330)

    # ---------- 表格 ----------
    perf_rows = [
        ["理想零摩擦（无成本/整手/约束）", pct(p_gross["cagr"]), pct(p_gross["vol"]), f"{p_gross['sharpe']:.2f}", f"{p_gross['mdd']:.1%}", "0.00%"],
        ["xs2 口径：10bp/边×换手", pct(p_xs2["cagr"]), pct(p_xs2["vol"]), f"{p_xs2['sharpe']:.2f}", f"{p_xs2['mdd']:.1%}",
         f"{float(np.mean(0.0010 * turn)) * 12:.2%}"],
    ]
    for cap, lab in zip(CAPITALS, LABELS):
        p = res[cap]["perf"]
        perf_rows.append(["精细 " + lab, pct(p["cagr"]), pct(p["vol"]), f"{p['sharpe']:.2f}", f"{p['mdd']:.1%}",
                          f"{res[cap]['cost_ann']['total']:.2%}"])
    cost_rows = []
    for cap, lab in zip(CAPITALS, LABELS):
        ca = res[cap]["cost_ann"]
        cost_rows.append([lab, f"{ca['comm']:.2%}", f"{ca['stamp']:.2%}", f"{ca['trans']:.2%}", f"{ca['slip']:.2%}",
                          f"{ca['imp']:.2%}", f"{ca['total']:.2%}"])
    cons_rows = []
    for cap, lab in zip(CAPITALS, LABELS):
        s = res[cap]["stats"]
        cons_rows.append([lab, f"{res[cap]['avg_hold']:.1f}", f"{res[cap]['avg_cash']:.1%}",
                          str(s["blocked_limitup"]), str(s["blocked_limitdown"]), str(s["blocked_susp"]),
                          f"{s['lot_skipped']} / {s['lot_too_small_after_cash']}"])
    etf_rows = [["原型：单边 5bp 统一成本", pct(p_etf_base["cagr"]), pct(p_etf_base["vol"]), f"{p_etf_base['sharpe']:.2f}", f"{p_etf_base['mdd']:.1%}"]]
    for prem in (0.0, 0.0005, 0.0010, 0.0020):
        p = etf_prem[prem][0]
        etf_rows.append([f"精细化 100 万：折溢价 {prem * 1e4:.0f}bp", pct(p["cagr"]), pct(p["vol"]), f"{p['sharpe']:.2f}", f"{p['mdd']:.1%}"])
    for cap, lab in zip(CAPITALS, LABELS):
        p = etf_cap[cap][0]
        etf_rows.append([f"精细化 {lab}：折溢价 10bp", pct(p["cagr"]), pct(p["vol"]), f"{p['sharpe']:.2f}", f"{p['mdd']:.1%}"])

    tables = [
        {"title": "股票 Q5 多头：不同摩擦口径（94 个完整持有月 · 信号 2019-01 至 2026-10）",
         "headers": ["口径", "年化收益", "年化波动", "Sharpe", "最大回撤", "年化摩擦成本"], "rows": perf_rows,
         "note": "口径对齐：95 个预测月中第 95 个（信号 2026-11-30）的次月收益仅取到数据末日 2026-12-14（部分月），仓位级模拟只结算已满月的 94 个持有月（2019-02 至 2026-11 的月收益，收益日 2019-03-01 至 2026-12-01），故本表为 94 个月；xs2/xs3 的 95 个月数字含该部分月，同一 94 个月区间对齐后的 IC 与收益见 output/window_alignment.json。理想零摩擦与 xs2 口径为「信号日收盘后→次日开盘等权换仓」的开放式收益；精细口径为逐笔仓位模拟（整手/现金/涨跌停/停牌）。年化摩擦成本=总成本/平均资金/(月数/12)。"},
        {"title": "精细口径成本分解（年化，占平均资金）",
         "headers": ["资金规模", "佣金", "印花税", "过户费", "滑点", "冲击", "合计"], "rows": cost_rows,
         "note": "佣金万 2.5、最低 5 元/笔；印花税仅卖出（2023-08-28 前 0.1%、之后 0.05%）；过户费双边（2022-04-29 前 0.002%、之后 0.001%）；滑点 5bp/边；冲击=0.1×60日σ×√(委托额/20日日均成交额)。"},
        {"title": "成交约束统计（逐笔仓位模拟）",
         "headers": ["资金规模", "月均持仓数", "平均现金权重", "涨停未买入(次)", "跌停未卖出(次)", "停牌未成交(次)", "不足一手 / 资金不够(只·次)"],
         "rows": cons_rows,
         "note": "每期为全部目标股下单，统计周期合计。10 万资金下多数股票一手都买不起，实际持仓数量远低于目标约 120 只；100 万仍会跳过部分高价股。"},
        {"title": "ETF 轮动（目标三原型）：摩擦敏感性",
         "headers": ["口径", "年化收益", "年化波动", "Sharpe", "最大回撤"], "rows": etf_rows,
         "note": "精细化 = 佣金万 1（最低 5 元/笔）+ 2bp 滑点 + 折溢价单边冲击；免印花税/过户费。ETF 数据仅日线收盘价，按月末收盘换仓，存在轻微乐观偏差。"},
    ]

    cards = [
        ("Q5 理想零摩擦年化", pct(p_gross["cagr"]), f"Sharpe {p_gross['sharpe']:.2f}，MDD {p_gross['mdd']:.1%}"),
        ("xs2 假设年化", pct(p_xs2["cagr"]), "10bp/边×换手"),
        ("精细 100 万年化", pct(res[1_000_000]["perf"]["cagr"]), f"Sharpe {res[1_000_000]['perf']['sharpe']:.2f}，MDD {res[1_000_000]['perf']['mdd']:.1%}"),
        ("精细 1 亿年化", pct(res[100_000_000]["perf"]["cagr"]), f"Sharpe {res[100_000_000]['perf']['sharpe']:.2f}"),
        ("年化摩擦成本 100 万", f"{res[1_000_000]['cost_ann']['total']:.2%}", "占平均资金/年"),
        ("年化摩擦成本 1 亿", f"{res[100_000_000]['cost_ann']['total']:.2%}", "冲击成本开始可见"),
        ("ETF 轮动精细年化", pct(etf_prem[0.0010][0]["cagr"]), "100 万，含 10bp 折溢价"),
    ]

    notes = [
        "口径说明（94 vs 95）：本报告的交易摩擦与仓位模拟覆盖 94 个完整持有月（信号 2019-01-31 至 2026-10-30，持有 2019-02 至 2026-11，收益日 2019-03-01 至 2026-12-01）。xs2 / xs3 / 数据动画的 95 个样本外月多出的第 95 个是信号 2026-11-30，其「次月收益」只取到数据末日 2026-12-14（10 个交易日），是部分月；该月 Q5 毛收益为负（ridge_fix −1.45%、hgb_fix −2.87%、等权 −0.38%），使 95 个月的年化与 IC 略低于 94 个月。两套数字不是矛盾，只是截止口径不同；同 94 个月区间的对齐数字见 output/window_alignment.json 与网站「常见误读」。",
        "目标五：把交易摩擦从「单边 10bp×换手」的线性假设细化到逐笔仓位模拟——100 股整手、T+1 开盘成交、佣金（万 2.5、最低 5 元/笔）、印花税（卖出，2023-08-28 前 0.1% / 之后 0.05%）、过户费（2022-04-29 前 0.002% / 之后 0.001%）、5bp 滑点、平方根冲击、涨跌停与停牌不可交易、现金无息。",
        "涨跌停用开盘价对昨收的近似判定（主板 10%、创业板 2020-08-24 起 20%、科创板 20%）；未单独处理 ST（5%）与新股无涨跌幅限制的日期；volume 的原始单位未在源数据中标注，冲击模型用 volume×close 作为成交额代理。",
        "规模结论：10 万资金无法按约 120 只等权建仓（多数股票 1 手≈数千元），现金拖累极大，实际只能买少量股票/ETF；100 万仍跳过部分高价股；1000 万接近理想；1 亿以上冲击成本开始显著。小资金若要复制 Q5，应改用更少持仓或 ETF 轮动。",
        "ETF 轮动精细化后年化仍明显高于原型的买卖成本敏感度有限，但真正的落地风险是折溢价、跟踪误差、规模与流动性（见 docs/real_trading_plan.md）。",
        "以上为回测近似，不构成投资建议；实盘前请用模拟盘/小资金验证。",
    ]

    sections = [
        ("Q5 净值：口径对比", "frictions_01_equity.svg", "理想零摩擦、xs2 线性 10bp 假设与四个资金规模的精细模拟。"),
        ("年化摩擦成本 vs 资金规模", "frictions_02_cost.svg", "成本占平均资金比例随规模的变化：小资金主要输在整手/现金拖累，大资金输在冲击成本。"),
        ("ETF 轮动：折溢价敏感性", "frictions_03_etf.svg", "ETF 轮动在 0/10/20bp 折溢价冲击下的净值。"),
        ("ETF 年化 vs 折溢价", "frictions_04_etf_prem.svg", "100 万资金、零/5/10/20bp 折溢价单边成本下的年化。"),
    ]
    secs = [(t, open(os.path.join(OUT, name), encoding="utf-8").read(), cap) for t, name, cap in sections]

    report.build(os.path.join(OUT, "frictions_report.html"), "交易摩擦细化（目标五）",
                 "仓位级回测：整手 · T+1 开盘 · 税费 · 滑点 · 平方根冲击 · 涨跌停/停牌 · 资金规模；ETF 轮动摩擦敏感性",
                 [("股票池", "800 只 · 14 因子 Ridge α=30"), ("信号月数", f"{len(signals)}（94 个完整持有月）"),
                  ("资金规模", "10 万 / 100 万 / 1000 万 / 1 亿"), ("成本口径", "逐笔模拟，非单边 bp 假设")],
                 cards, secs, tables, notes)

    metrics = {
        "months": [str(gdates[0].date()), str(gdates[-1].date())], "n_months": int(len(gross)),
        "n_signals": int(len(signals)),
        "window": "94 个完整持有月：信号月末 2019-01-31 至 2026-10-30（95 个信号中最后一个 2026-11-30 未满月未计），收益日 2019-03-01 至 2026-12-01",
        "partial_signal": "2026-11-30 的信号对应次月收益只到 2026-12-14（10 个交易日），xs2/xs3 的 95 个月含该部分月",
        "ideal": {"perf": p_gross}, "xs2_like": {"perf": p_xs2, "avg_cost_ann": float(np.mean(0.0010 * turn)) * 12},
        "stocks": {str(cap): {"perf": res[cap]["perf"], "cost_ann": res[cap]["cost_ann"], "stats": res[cap]["stats"],
                              "avg_hold": res[cap]["avg_hold"], "avg_cash": res[cap]["avg_cash"]} for cap in CAPITALS},
        "etf": {"base": p_etf_base, "premium": {str(int(p * 1e4)) + "bp": etf_prem[p][0] for p in etf_prem},
                "capital": {str(cap): etf_cap[cap][0] for cap in CAPITALS}},
    }
    with open(os.path.join(OUT, "frictions_metrics.json"), "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, ensure_ascii=False, indent=2)
    print("report ->", os.path.join(OUT, "frictions_report.html"), f"total {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
