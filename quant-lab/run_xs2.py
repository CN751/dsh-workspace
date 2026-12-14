"""目标二：升级版截面模型（全市场 800 只、中性化、Ridge + 梯度提升 + 多段验证）。

运行：python run_xs2.py
输出：output/xs2_report.html、output/xs2_metrics.json、output/xs2_*.svg
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "src"))

from src import charts, report, xs_charts           # noqa: E402
from src.cross_section2 import (                    # noqa: E402
    FACTORS, gbdt_fit, gbdt_predict, load_panel, build_features, neutralise,
)

OUT = os.path.join(HERE, "output")
os.makedirs(OUT, exist_ok=True)

MIN_TRAIN = 12
HORIZON = 1
COST = 0.0010
ALPHA = 30.0


def _z(v):
    sd = np.std(v)
    return (v - np.mean(v)) / sd if sd else v * 0


def perf(net, name):
    net = np.asarray(net, dtype=float)
    total = np.prod(1 + net) - 1
    n = len(net)
    cagr = (1 + total) ** (12 / n) - 1 if n else np.nan
    vol = np.std(net) * np.sqrt(12)
    sharpe = np.mean(net) * 12 / vol if vol else np.nan
    eq = np.cumprod(1 + net)
    peak = np.maximum.accumulate(eq)
    mdd = float((eq / peak - 1).min())
    return {"name": name, "total": float(total), "cagr": float(cagr), "vol": float(vol),
            "sharpe": float(sharpe), "mdd": mdd, "hit": float(np.mean(net > 0))}


def fit_ridge(X, y, alpha=ALPHA):
    A = X.T @ X + alpha * np.eye(X.shape[1])
    return np.linalg.solve(A, X.T @ y)


def spearman(a, b):
    ra = pd.Series(a).rank().values
    rb = pd.Series(b).rank().values
    if len(ra) < 5:
        return np.nan
    return float(np.corrcoef(ra, rb)[0, 1])


def main():
    close, volume, mktcap, industries = load_panel()
    rows, targets, _ = build_features(close, volume, mktcap, industries)
    months = [e for e, _ in rows]
    print(f"months {len(months)} {months[0].date()} .. {months[-1].date()}", flush=True)

    feats, tgt, keep = [], [], []
    for (end, f), (_, t) in zip(rows, targets):
        if end < pd.Timestamp("2018-01-01"):
            continue
        if f is None or t is None or t.notna().sum() < 30:
            continue
        f = neutralise(f, mktcap, industries)
        feats.append(f)
        tgt.append(t)
        keep.append(end)
    months = keep
    print(f"usable months {len(months)}", flush=True)

    pred_r = {}  # end -> Series
    pred_g = {}
    pred_s = {}
    weights_last = None
    for k in range(len(months)):
        if k < MIN_TRAIN:
            continue
        end = months[k]
        Xtr, ytr = [], []
        for j in range(k):
            fj = feats[j]
            tj = tgt[j]
            ok = fj.notna().all(axis=1) & tj.notna()
            if ok.sum() < 30:
                continue
            Xtr.append(fj[ok].values)
            ytr.append(_z(tj[ok].values))
        if not Xtr:
            continue
        Xtr = np.vstack(Xtr)
        ytr = np.concatenate(ytr)
        w = fit_ridge(Xtr, ytr)
        model = gbdt_fit(Xtr, ytr)
        cur = feats[k]
        ok = cur.notna().all(axis=1)
        if ok.sum() < 30:
            continue
        Xc = cur[ok].values
        idx = cur.index[ok]
        pred_r[end] = pd.Series(Xc @ w, index=idx)
        pred_g[end] = pd.Series(gbdt_predict(model, Xc), index=idx)
        pred_s[end] = pd.Series(Xc.mean(axis=1), index=idx)
        weights_last = (end, dict(zip(FACTORS, w)))

    # ---------------- 评估 ----------------
    ic_r, ic_g, ic_s = [], [], []
    yz, pz_r, pz_g, pz_s = [], [], [], []
    decile_r = {i: [] for i in range(1, 11)}
    months_out, ret_map = [], {}
    for end in sorted(pred_r):
        r = pred_r[end].index
        y = tgt[months.index(end)]
        y = y.reindex(r)
        ok = y.notna()
        r = r[ok]
        if len(r) < 30:
            continue
        yy = y[ok].values
        rr = pred_r[end].reindex(r).values
        gg = pred_g[end].reindex(r).values
        ss = pred_s[end].reindex(r).values
        ic_r.append(spearman(rr, yy))
        ic_g.append(spearman(gg, yy))
        ic_s.append(spearman(ss, yy))
        yz.append(_z(yy))
        pz_r.append(_z(rr))
        pz_g.append(_z(gg))
        pz_s.append(_z(ss))
        order = np.argsort(rr)
        buckets = np.array_split(order, 10)
        for i, b in enumerate(buckets):
            decile_r[i + 1].append(float(np.mean(yy[b])))
        ret_map[end] = (r, rr, gg, ss, yy)
        months_out.append(end)

    def r2(pz):
        # 池化截面 R²：标准化后预测与真实收益相关系数的平方（0–1）
        y = np.concatenate(yz)
        p = np.concatenate(pz)
        c = float(np.corrcoef(y, p)[0, 1])
        return c * c

    def long_short_net(model_key, q=0.2):
        nets, prev = [], {}
        for end in months_out:
            r, rr, gg, ss, yy = ret_map[end]
            sc = {"ridge": rr, "gbdt": gg, "score": ss}[model_key]
            order = np.argsort(sc)
            n = max(1, int(len(order) * q))
            hold = list(order[-n:])
            w = {str(r[j]): 1.0 / n for j in hold}
            ret = float(np.mean([yy[j] for j in hold]))
            turn = sum(abs(w.get(c, 0.0) - prev.get(c, 0.0)) for c in set(w) | set(prev))
            nets.append(ret - COST * turn)
            prev = w
        return np.array(nets), prev

    net_r, w_r = long_short_net("ridge")
    net_g, w_g = long_short_net("gbdt")
    net_s, w_s = long_short_net("score")
    ew_net = np.array([float(np.mean(ret_map[e][4])) for e in months_out])

    perf_r, perf_g, perf_s, perf_ew = perf(net_r, "Q5 Ridge"), perf(net_g, "Q5 GBDT"), perf(net_s, "Q5 等权打分"), perf(ew_net, "等权基准")
    deciles = {k: float(np.mean(v)) for k, v in decile_r.items()}
    ic_stats = {
        "ridge": {"mean": float(np.nanmean(ic_r)), "hit": float(np.mean(np.array(ic_r) > 0))},
        "gbdt": {"mean": float(np.nanmean(ic_g)), "hit": float(np.mean(np.array(ic_g) > 0))},
        "score": {"mean": float(np.nanmean(ic_s)), "hit": float(np.mean(np.array(ic_s) > 0))},
    }
    print(f"OOS months {len(months_out)} ridge IC {ic_stats['ridge']['mean']:.4f} r2 {r2(pz_r):+.2%} "
          f"gbdt IC {ic_stats['gbdt']['mean']:.4f} r2 {r2(pz_g):+.2%}", flush=True)
    print(f"Q5 ridge cagr {perf_r['cagr']:.2%} gbdt {perf_g['cagr']:.2%} ew {perf_ew['cagr']:.2%}", flush=True)

    # ---------------- 多段 walk-forward 稳健性 ----------------
    segments = {}
    for train_end in ["2022-12-31", "2023-12-31", "2024-12-31", "2025-12-31"]:
        te = pd.Timestamp(train_end) + pd.offsets.MonthEnd(0)
        cands = [m for m in months if m <= te]
        if not cands:
            continue
        k0 = months.index(cands[-1])
        Xtr, ytr = [], []
        for j in range(min(k0 + 1, len(months))):
            fj, tj = feats[j], tgt[j]
            ok = fj.notna().all(axis=1) & tj.notna()
            if ok.sum() < 30:
                continue
            Xtr.append(fj[ok].values)
            ytr.append(_z(tj[ok].values))
        if not Xtr:
            continue
        Xtr, ytr = np.vstack(Xtr), np.concatenate(ytr)
        w = fit_ridge(Xtr, ytr)
        model = gbdt_fit(Xtr, ytr)
        ics_r, ics_g = [], []
        for k in range(k0 + 1, min(k0 + 13, len(months))):
            end = months[k]
            cur = feats[k]
            ok = cur.notna().all(axis=1)
            if ok.sum() < 30:
                continue
            y = tgt[k].reindex(cur.index[ok])
            if y.notna().sum() < 30:
                continue
            idx = cur.index[ok][y.notna()]
            x = cur.loc[idx].values
            ics_r.append(spearman(x @ w, y.reindex(idx).values))
            ics_g.append(spearman(gbdt_predict(model, x), y.reindex(idx).values))
        if ics_r:
            segments[str(te.date())] = {"ridge_ic": float(np.nanmean(ics_r)), "gbdt_ic": float(np.nanmean(ics_g)),
                                        "months": len(ics_r)}
    print("segments", json.dumps({k: round(v["ridge_ic"], 4) for k, v in segments.items()}), flush=True)

    # ---------------- 图表 ----------------
    yrs = sorted({e.year for e in months_out})
    heat = []
    for key, iclist in (("Ridge", ic_r), ("GBDT", ic_g), ("等权打分", ic_s)):
        row = []
        for y in yrs:
            vals = [ic for m, ic in zip(months_out, iclist) if m.year == y]
            row.append(float(np.nanmean(vals)) if vals else np.nan)
        heat.append(row)
    xs_charts.heatmap(os.path.join(OUT, "xs2_01_ic_heatmap.svg"), "模型 IC 热力图（样本外，按年）",
                   "每格=该年各月截面 Spearman IC 均值；红=正，绿=负",
                   heat, ["Ridge", "GBDT", "等权打分"], [str(y) for y in yrs], fmt="{:+.3f}",
                   note="完全样本外：每期只用之前的月份训练；800 只市值前个股、雪球前复权。")

    dec_labels = [f"D{i}" for i in range(1, 11)]
    xs_charts.bar_chart(os.path.join(OUT, "xs2_02_deciles.svg"), "Ridge 打分分位 vs 下月收益",
                     f"样本外 {len(months_out)} 个月，10 组平均下月收益",
                     dec_labels, [deciles[i] for i in range(1, 11)], fmt="{:+.2%}",
                     note="单调性越好，排序能力越强；本样本下见报告结论。")

    eq_r = np.cumprod(1 + net_r)
    eq_g = np.cumprod(1 + net_g)
    eq_s = np.cumprod(1 + net_s)
    eq_ew = np.cumprod(1 + ew_net)
    xlabels = [(i, months_out[i].strftime("%Y-%m")) for i in
               np.linspace(0, len(months_out) - 1, min(8, len(months_out))).round().astype(int)]
    charts.line_chart(os.path.join(OUT, "xs2_03_equity.svg"), "Q5 多头 vs 等权（样本外）",
                      f"{months_out[0].strftime('%Y-%m')} 至 {months_out[-1].strftime('%Y-%m')}，月度，10bp/边",
                      [{"name": "Q5 Ridge", "values": eq_r, "color": "#1f4e8c"},
                       {"name": "Q5 GBDT", "values": eq_g, "color": "#c0392b"},
                       {"name": "Q5 等权打分", "values": eq_s, "color": "#1f8a4c"},
                       {"name": "等权基准", "values": eq_ew, "color": "#8e44ad"}],
                      xlabels=xlabels, ylabel="净值", height=380,
                      note="月度调仓，成本按换手 10bp/边；未考虑涨跌停、冲击与税费。")

    factor_ic = {}
    for j, name in enumerate(FACTORS):
        vals = []
        for k in range(len(months)):
            if k == 0:
                continue
            f = feats[k][name]
            t = tgt[k].reindex(f.index)
            ok = f.notna() & t.notna()
            if ok.sum() > 30:
                vals.append(spearman(f[ok].values, t[ok].values))
        factor_ic[name] = float(np.nanmean(vals)) if vals else 0.0
    xs_charts.bar_chart(os.path.join(OUT, "xs2_04_factor_ic.svg"), "单因子 IC（全样本，月度截面）",
                     "中性化后因子与下月收益的 Spearman 相关均值",
                     FACTORS, [factor_ic[f] for f in FACTORS], fmt="{:+.3f}",
                     note="IC 绝对值多小于 0.03，单因子信号弱；合成后见热力图。")

    if weights_last:
        end_w, ws = weights_last
        xs_charts.model_diagram(os.path.join(OUT, "xs2_05_model.svg"), "升级版模型结构（最新权重）",
                             f"中性化因子 → Ridge 训练 → 打分分组（{end_w.strftime('%Y-%m')}）",
                             [(f, ws[f]) for f in FACTORS], note="权重为 z-score 单位；样本外预测只用于排序。", height=760)

    # ---------------- 指标与报告 ----------------
    metrics = {
        "universe": int(close.shape[1]),
        "months": [str(months_out[0].date()), str(months_out[-1].date())],
        "months_n": len(months_out),
        "ic": ic_stats,
        "r2_ridge": r2(pz_r), "r2_gbdt": r2(pz_g), "r2_score": r2(pz_s),
        "perf": {k: v for k, v in (("ridge", perf_r), ("gbdt", perf_g), ("score", perf_s), ("ew", perf_ew))},
        "deciles": deciles,
        "factor_ic": factor_ic,
        "segments": segments,
        "weights": ws if weights_last else {},
    }
    with open(os.path.join(OUT, "xs2_metrics.json"), "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, ensure_ascii=False, indent=2)

    pct = lambda v: f"{v:+.2%}"
    cards = [
        ("股票数", str(close.shape[1]), "市值前 800，雪球前复权"),
        ("样本外月份", str(len(months_out)), f"{months_out[0].strftime('%Y-%m')} 至 {months_out[-1].strftime('%Y-%m')}"),
        ("Ridge IC", f"{ic_stats['ridge']['mean']:+.3f}", f"胜率 {ic_stats['ridge']['hit']:.0%}"),
        ("GBDT IC", f"{ic_stats['gbdt']['mean']:+.3f}", f"胜率 {ic_stats['gbdt']['hit']:.0%}"),
        ("Ridge Q5 年化", pct(perf_r["cagr"]), f"超额 {pct(perf_r['cagr'] - perf_ew['cagr'])}/年"),
        ("Ridge Q5 Sharpe", f"{perf_r['sharpe']:.2f}", f"最大回撤 {perf_r['mdd']:.1%}"),
    ]
    perf_rows = []
    for p in (perf_r, perf_g, perf_s, perf_ew):
        perf_rows.append([p["name"], pct(p["cagr"]), pct(p["vol"]), f"{p['sharpe']:.2f}",
                          f"{p['mdd']:.1%}", f"{p['hit']:.0%}"])
    seg_rows = []
    for k, v in segments.items():
        seg_rows.append([k, f"{v['ridge_ic']:+.3f}", ("—" if v["gbdt_ic"] != v["gbdt_ic"] else f"{v['gbdt_ic']:+.3f}"), str(v["months"])])
    seg_rows.append(["全段", f"{ic_stats['ridge']['mean']:+.3f}", f"{ic_stats['gbdt']['mean']:+.3f}", str(len(months_out))])

    sections_def = [
        ("模型 IC 对比", "xs2_01_ic_heatmap.svg",
         f"Ridge 平均 IC {ic_stats['ridge']['mean']:+.3f}（胜率 {ic_stats['ridge']['hit']:.0%}），GBDT {ic_stats['gbdt']['mean']:+.3f}（胜率 {ic_stats['gbdt']['hit']:.0%}）；|IC|<0.03 属弱信号，符号年际翻转说明不稳定。"),
        ("分位收益", "xs2_02_deciles.svg",
         f"Ridge 十分位：D1 {deciles[1]:+.2%}，D10 {deciles[10]:+.2%}，D10−D1 {deciles[10] - deciles[1]:+.2%}/月；单调性看柱高。"),
        ("组合净值", "xs2_03_equity.svg",
         f"Q5 Ridge 年化 {pct(perf_r['cagr'])} vs 等权 {pct(perf_ew['cagr'])}；Sharpe {perf_r['sharpe']:.2f} vs {perf_ew['sharpe']:.2f}；最大回撤 {perf_r['mdd']:.1%}。"),
        ("单因子 IC", "xs2_04_factor_ic.svg",
         f"中性化后单因子 IC 最大绝对值 {max(abs(v) for v in factor_ic.values()):.3f}（{max(factor_ic, key=lambda k: abs(factor_ic[k]))}）；方向在不同年份翻转。"),
        ("模型结构", "xs2_05_model.svg",
         "权重为 z-score 单位；Ridge 收缩使权重整体偏小，组合接近等权。"),
    ]
    sections = [(t, open(os.path.join(OUT, name), encoding="utf-8").read(), cap) for t, name, cap in sections_def]
    tables = [
        {"title": "组合绩效（样本外）", "headers": ["组合", "年化收益", "年化波动", "Sharpe", "最大回撤", "月胜率"],
         "rows": perf_rows, "note": "月度复利；成本=换手×2×10bp；未计税费与冲击。"},
        {"title": "多段 walk-forward（训练到该月末，测试随后 12 个月）", "headers": ["训练截止", "Ridge IC", "GBDT IC", "测试月数"],
         "rows": seg_rows, "note": "分段测试用来检查单一路径的偶然性。"},
    ]
    notes = [
        "数据：雪球前复权日线（2018-01 起，市值前 800 只，2026-12 时点名单），行业为雪球 F10 行业（少于 5 只的并入其他）；存在幸存者/时点偏差，不是投资建议。",
        "与旧版相比：扩展到 800 只、因子中性化（行业+市值）、加入手写梯度提升树、多段 walk-forward 验证；未做交易摩擦细化。",
        "Ridge/GBDT 的 IC 都不显著，说明在这个样本上「更好的模型」未必带来更高换手收益；这正是需要如实报告的结论。",
    ]
    report.build(os.path.join(OUT, "xs2_report.html"), "全市场截面模型（升级版）",
                 f"800 只 A 股 · {len(FACTORS)} 因子中性化 · Ridge vs 梯度提升 · 多段验证",
                 [("股票数", str(close.shape[1])), ("因子数", str(len(FACTORS))),
                  ("模型", "Ridge α=30 / GBDT depth2×25"), ("成本", "10bp/边×换手")],
                 cards, sections, tables, notes)
    print("report ->", os.path.join(OUT, "xs2_report.html"), flush=True)


def charts_read(title):
    # 图表标题 -> 文件（与 sections 顺序一致，简化映射）
    m = {"模型 IC 对比": "xs2_01_ic_heatmap.svg", "分位收益": "xs2_02_deciles.svg",
         "组合净值": "xs2_03_equity.svg", "单因子 IC": "xs2_04_factor_ic.svg", "模型结构": "xs2_05_model.svg"}
    name = m[title]
    with open(os.path.join(OUT, name), encoding="utf-8") as fh:
        return fh.read()


if __name__ == "__main__":
    main()
