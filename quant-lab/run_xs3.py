"""目标四（原第 4 条）：模型生产化。

在缓存好的 xs2 月度因子面板上：
  - 用 sklearn 的 HistGradientBoostingRegressor 替换手写 GBDT；
  - 用「净化」时间序列 CV（验证月前空 1 个月，防目标重叠）在训练窗口内调参：
      Ridge 每月在 alpha 网格中选择；HGB 每 12 个月在参数网格中选择；
  - 与固定 Ridge(alpha=30)、等权打分、以及两者的排序集成做同口径样本外对比。

运行（先装好本地依赖，见 README）：
  set PYTHONPATH=.libs && python run_xs3.py
输出：output/xs3_report.html、xs3_metrics.json、xs3_*.svg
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
sys.path.insert(0, os.path.join(HERE, ".libs"))

from src import charts, report, xs_charts              # noqa: E402
from src.cross_section2 import FACTORS                 # noqa: E402
from run_xs2 import perf, spearman, fit_ridge, _z        # noqa: E402

# 注意：缓存里的中性化矩阵有 15 列（14 个命名因子 + 标准化市值残差 size）。
# xs2 旧版把整张 15 列矩阵都喂给了模型，权重表又把 size 的系数错标成 ind_mom。
# xs3 只用 14 个命名因子 FACTORS（剔除 size），作为修正后的口径。

try:
    from sklearn.ensemble import HistGradientBoostingRegressor
except Exception as exc:  # pragma: no cover
    print("scikit-learn 不可用：请先按 README 安装 .libs 依赖", exc)
    raise

OUT = os.path.join(HERE, "output")
CACHE = os.path.join(HERE, "data", "xs2_cache.pkl")
os.makedirs(OUT, exist_ok=True)

MIN_TRAIN = 12          # 前 12 个月只用做训练
COST = 0.0010           # 与 xs2 同口径：10bp/边 × 换手
CV_BLOCK = 12           # 每个 CV 验证块 12 个月
RIDGE_ALPHAS = [3.0, 10.0, 30.0, 100.0, 300.0, 1000.0]
HGB_GRID = [
    dict(max_iter=150, learning_rate=0.06, max_leaf_nodes=15, min_samples_leaf=100, l2_regularization=1.0),
    dict(max_iter=150, learning_rate=0.06, max_leaf_nodes=7, min_samples_leaf=200, l2_regularization=1.0),
    dict(max_iter=300, learning_rate=0.03, max_leaf_nodes=31, min_samples_leaf=50, l2_regularization=1.0),
    dict(max_iter=150, learning_rate=0.03, max_leaf_nodes=15, min_samples_leaf=100, l2_regularization=5.0),
    dict(max_iter=100, learning_rate=0.10, max_leaf_nodes=15, min_samples_leaf=100, l2_regularization=1.0),
    dict(max_iter=300, learning_rate=0.06, max_leaf_nodes=15, min_samples_leaf=200, l2_regularization=0.0),
]
HGB_TUNE_EVERY = 12     # 每 12 个月重新调一次 HGB 超参


def load_cache():
    with open(CACHE, "rb") as fh:
        c = pickle.load(fh)
    months = c["months"]
    data = []
    for end, f, t in zip(months, c["feats"], c["tgt"]):
        f = f[FACTORS]                      # 只保留 14 个命名因子
        ok = f.notna().all(axis=1) & t.notna()
        data.append((end, f.index[ok].to_numpy(), f[ok].to_numpy(dtype=float), t[ok].to_numpy(dtype=float)))
    return months, data


def stack_months(data, idx):
    Xs, ys = [], []
    for j in idx:
        _, _, X, y = data[j]
        if len(y) < 30:
            continue
        Xs.append(X)
        ys.append(_z(y))
    if not Xs:
        return None, None
    return np.vstack(Xs), np.concatenate(ys)


def purged_folds(k, block=CV_BLOCK, n_folds=3):
    """在预测月 k 之前构造 n_folds 个净化验证块；训练集截止到验证块开始前 1 个月（空 1 月）。"""
    folds = []
    for f in range(n_folds):
        v_end = k - f * block
        v_start = max(MIN_TRAIN, v_end - block)
        if v_end - v_start < 6 or v_start - 1 < 4:
            continue
        # 训练样本 j 的目标是 j→j+1 月收益；为不与验证块首月重叠，训练只到 v_start-2
        tr_idx = list(range(0, v_start - 1))
        va_idx = list(range(v_start, v_end))
        folds.append((tr_idx, va_idx))
    return folds


def eval_pred(pred_series, y, r):
    """pred/y 按 r 对齐；返回 IC 与命中。"""
    ic = spearman(pred_series, y)
    return ic


def fit_hgb(X, y, cfg, seed=0):
    m = HistGradientBoostingRegressor(random_state=seed, early_stopping=False, **cfg)
    m.fit(X, y)
    return m


def main():
    t0 = time.time()
    months, data = load_cache()
    print(f"cache months {len(months)} {months[0].date()}..{months[-1].date()} loaded {time.time() - t0:.1f}s", flush=True)

    preds = {"ridge_fix": {}, "ridge_cv": {}, "hgb_fix": {}, "hgb_cv": {}, "ens": {}}
    tune_log = []          # (month, alpha, hgb_cfg_idx text, cv_ic)
    alpha_hist, hgb_tune_hist = {}, {}

    PRED_CACHE = os.path.join(HERE, "data", "xs3_preds.pkl")
    REUSE = "--reuse" in sys.argv and os.path.exists(PRED_CACHE)
    if REUSE:
        with open(PRED_CACHE, "rb") as fh:
            d = pickle.load(fh)
        preds = {n: {pd.Timestamp(k): v for k, v in m.items()} for n, m in d["preds"].items()}
        alpha_hist = {pd.Timestamp(k): tuple(v) for k, v in d["alpha_hist"].items()}
        hgb_tune_hist = {pd.Timestamp(k): tuple(v) for k, v in d["hgb_tune_hist"].items()}
        print(f"reuse predictions from {PRED_CACHE}", flush=True)

    for k in (range(MIN_TRAIN, len(months)) if not REUSE else []):
        end = months[k]
        tr_idx = list(range(0, k))
        Xtr, ytr = stack_months(data, tr_idx)
        _, codes_k, Xk, yk = data[k]
        if Xtr is None or len(yk) < 30:
            continue

        # ---------- Ridge：固定 alpha=30 ----------
        w_fix = fit_ridge(Xtr, ytr, alpha=30.0)
        preds["ridge_fix"][end] = pd.Series(Xk @ w_fix, index=codes_k)

        # ---------- Ridge：净化 CV 选 alpha ----------
        folds = purged_folds(k)
        best_a, best_score = 30.0, -9.9
        alpha_scores = {}
        for a in RIDGE_ALPHAS:
            vals = []
            for tr, va in folds:
                Xa, ya = stack_months(data, tr)
                if Xa is None:
                    continue
                wa = fit_ridge(Xa, ya, alpha=a)
                for j in va:
                    _, cj, Xj, yj = data[j]
                    if len(yj) >= 30:
                        vals.append(spearman(Xj @ wa, yj))
            sc = float(np.nanmean(vals)) if vals else -9.9
            alpha_scores[a] = sc
            if sc > best_score:
                best_score, best_a = sc, a
        w_cv = fit_ridge(Xtr, ytr, alpha=best_a)
        preds["ridge_cv"][end] = pd.Series(Xk @ w_cv, index=codes_k)
        alpha_hist[end] = (best_a, best_score)
        # 供报告展示的每期 CV 记录

        # ---------- HGB：固定参数（网格第 0 个） ----------
        cfg_fix = HGB_GRID[0]
        m_fix = fit_hgb(Xtr, ytr, cfg_fix)
        preds["hgb_fix"][end] = pd.Series(m_fix.predict(Xk), index=codes_k)

        # ---------- HGB：每 12 个月做一次净化 CV 调参 ----------
        if k == MIN_TRAIN or (k - MIN_TRAIN) % HGB_TUNE_EVERY == 0 or (k - MIN_TRAIN) % HGB_TUNE_EVERY == 0:
            best_cfg, best_sc, best_i = 0, -9.9, -1
            for ci, cfg in enumerate(HGB_GRID):
                vals = []
                for tr, va in folds:
                    Xa, ya = stack_months(data, tr)
                    if Xa is None:
                        continue
                    ma = fit_hgb(Xa, ya, cfg)
                    for j in va:
                        _, _, Xj, yj = data[j]
                        if len(yj) >= 30:
                            vals.append(spearman(ma.predict(Xj), yj))
                sc = float(np.nanmean(vals)) if vals else -9.9
                if sc > best_sc:
                    best_sc, best_cfg, best_i = sc, ci, ci
            hgb_tune_hist[end] = (best_cfg, best_sc)
        cfg_sel = HGB_GRID[best_cfg]
        m_cv = fit_hgb(Xtr, ytr, cfg_sel)
        preds["hgb_cv"][end] = pd.Series(m_cv.predict(Xk), index=codes_k)

        # ---------- 集成：两模型预测分别截面 z 后等权相加 ----------
        pr = preds["ridge_cv"][end]
        ph = preds["hgb_cv"][end]
        common = pr.index.intersection(ph.index)
        if len(common) >= 30:
            ens = _z(pr.reindex(common).to_numpy()) + _z(ph.reindex(common).to_numpy())
            preds["ens"][end] = pd.Series(ens, index=common)

        if k == MIN_TRAIN or k % 10 == 0:
            print(f"k={k:3d} {end.date()} alpha={best_a:g} hgb_cfg={HGB_GRID.index(cfg_sel)} "
                  f"elapsed {time.time() - t0:.0f}s", flush=True)

    # 留存预测（下次评估/出图可复用，避免重训）
    if not REUSE:
        with open(PRED_CACHE, "wb") as fh:
            pickle.dump({"preds": {n: {str(e.date()): s for e, s in st.items()} for n, st in preds.items()},
                         "alpha_hist": {str(e.date()): list(v) for e, v in alpha_hist.items()},
                         "hgb_tune_hist": {str(e.date()): list(v) for e, v in hgb_tune_hist.items()}}, fh)

    # ---------------- 评估 ----------------
    def evaluate(store):
        ics, hits, yz, pz, months_out, ret_map = [], [], [], [], [], {}
        for end in sorted(store):
            k = months.index(end)
            t = data[k][3]
            codes = data[k][1]
            y = pd.Series(t, index=codes)
            p = store[end]
            common = p.index.intersection(y.index)
            y = y.reindex(common).to_numpy(float)
            pr = p.reindex(common).to_numpy(float)
            ics.append(spearman(pr, y))
            hits.append(float(np.mean((pr - np.median(pr)) * (y - np.median(y)) > 0)))
            yz.append(_z(y))
            pz.append(_z(pr))
            ret_map[end] = (common, pr, y)
            months_out.append(end)
        ics = np.array(ics)
        ic_stats = {"mean": float(np.nanmean(ics)), "std": float(np.nanstd(ics)),
                    "ir": float(np.nanmean(ics) / np.nanstd(ics)) if np.nanstd(ics) > 0 else float("nan"),
                    "hit": float(np.nanmean(hits)), "n": int(len(ics))}
        ic_stats["t"] = ic_stats["ir"] * np.sqrt(len(ics))
        # Q5 多头：每月等权持有预测最高 20%
        nets, prev, eq = [], None, []
        for end in months_out:
            codes, pr, y = ret_map[end]
            n = len(codes)
            kk = max(1, int(n * 0.2))
            order = np.argsort(pr)[::-1][:kk]
            w = pd.Series(0.0, index=codes)
            w.iloc[np.argsort(pr)[::-1][:kk]] = 1.0 / kk
            if prev is None:
                prev = pd.Series(0.0, index=pd.Index([], dtype=object))
            idx = w.index.union(prev.index)
            turnover = float(np.abs(w.reindex(idx, fill_value=0) - prev.reindex(idx, fill_value=0)).sum())
            gross = float(np.sum(w * y))
            nets.append(gross - COST * turnover)
            prev = w
        p = perf(np.array(nets), "Q5")
        r2 = float(np.corrcoef(np.concatenate(yz), np.concatenate(pz))[0, 1] ** 2)
        return p, ic_stats, r2, months_out, ret_map

    results, retmaps = {}, {}
    for name, store in preds.items():
        if not store:
            continue
        results[name] = evaluate(store)
        print(f"{name}: IC={results[name][1]['mean']:+.4f} hit={results[name][1]['hit']:.2f} "
              f"cagr={results[name][0]['cagr']:.2%} sharpe={results[name][0]['sharpe']:.2f} "
              f"mdd={results[name][0]['mdd']:.1%} r2={results[name][2]:.4f}", flush=True)

    # 等权基准（同 xs2：800 只等权，含成本换手 0）
    ew = []
    for end in sorted(preds["ridge_cv"]):
        k = months.index(end)
        _, codes, X, y = data[k]
        ew.append(float(np.mean(y)))
    p_ew = perf(np.array(ew), "等权基准 800 只")

    # xs2 旧结果（手写 GBDT 等）做对照
    xs2 = {}
    xs2_path = os.path.join(OUT, "xs2_metrics.json")
    if os.path.exists(xs2_path):
        with open(xs2_path, encoding="utf-8") as fh:
            m2 = json.load(fh)
        xs2 = {"ridge": m2["ic"]["ridge"], "gbdt": m2["ic"]["gbdt"], "score": m2["ic"]["score"],
               "perf": m2["perf"]}

    # ---------------- 图表 ----------------
    months_out = results["ridge_cv"][3]
    yrs = sorted({e.year for e in months_out})

    def ic_by_year(ic_list):
        return [float(np.nanmean([ic for m, ic in zip(months_out, ic_list) if m.year == y])) if any(m.year == y for m in months_out) else np.nan for y in yrs]

    ic_lists = {}
    for name, store in preds.items():
        if not store:
            continue
        arr = []
        for end in months_out:
            k = months.index(end)
            _, codes, X, y = data[k]
            p = store[end].reindex(codes)
            ok = np.isfinite(p.to_numpy(float))
            arr.append(spearman(p.to_numpy(float)[ok], y[ok]))
        ic_lists[name] = arr
    labels = {"ridge_fix": "Ridge α=30", "ridge_cv": "Ridge CV", "hgb_fix": "HGB 固定参数",
              "hgb_cv": "HGB CV 调参", "ens": "集成(排序平均)"}
    order = ["ridge_fix", "ridge_cv", "hgb_fix", "hgb_cv", "ens"]
    heat = [ic_by_year(ic_lists[n]) for n in order if n in ic_lists]
    xs_charts.heatmap(os.path.join(OUT, "xs3_01_ic_heatmap.svg"), "模型 IC 热力图（样本外，按年）",
                      "每格 = 该年各月截面 Spearman IC 均值；红=正，绿=负",
                      heat, [labels[n] for n in order if n in ic_lists], [str(y) for y in yrs],
                      fmt="{:+.3f}", note="净化时间序列 CV：验证块前留 1 个月空档，避免目标重叠；800 只、14 因子中性化。")

    # 净值曲线
    xl = [(i, months_out[i].strftime("%Y-%m")) for i in np.linspace(0, len(months_out) - 1, 8).round().astype(int)]
    series = []
    colors = {"ridge_cv": "#1f4e8c", "hgb_cv": "#c0392b", "hgb_fix": "#e67e22", "ens": "#1f8a4c", "ridge_fix": "#8e44ad"}
    for n in order:
        if n not in results:
            continue
        p = results[n][0]
        # 由 perf 不可直接得月度净值，重算
        pass

    def equity_of(store):
        kk = {}
        for end in months_out:
            codes, pr, y = retmaps_for(store)[end]
            n = len(codes)
            kq = max(1, int(n * 0.2))
            w = np.argsort(pr)[::-1][:kq]
            kk[end] = float(np.mean(y[w]))
        return np.cumprod(1 + np.array([kk[e] for e in months_out]))

    def retmaps_for(store):
        rm = {}
        for end in months_out:
            k = months.index(end)
            _, codes, X, y = data[k]
            p = store[end].reindex(codes)
            ok = np.isfinite(p.to_numpy(float))
            rm[end] = (codes[ok], p.to_numpy(float)[ok], y[ok])
        return rm

    eq_curves = {}
    for n in order:
        if n in preds and preds[n]:
            rm = retmaps_for(preds[n])
            nets = []
            prev = None
            for end in months_out:
                codes, pr, y = rm[end]
                kq = max(1, int(len(codes) * 0.2))
                w = pd.Series(0.0, index=codes)
                w.iloc[np.argsort(pr)[::-1][:kq]] = 1.0 / kq
                if prev is None:
                    prev = pd.Series(0.0, index=pd.Index([], dtype=object))
                idx = w.index.union(prev.index)
                turnover = float(np.abs(w.reindex(idx, fill_value=0) - prev.reindex(idx, fill_value=0)).sum())
                nets.append(float(np.sum(w * y)) - COST * turnover)
                prev = w
            eq_curves[n] = np.cumprod(1 + np.array(nets))
    eq_ew = np.cumprod(1 + np.array(ew))
    charts.line_chart(os.path.join(OUT, "xs3_02_equity.svg"), "Q5 多头净值对比（样本外）",
                      f"{months_out[0].strftime('%Y-%m')} 至 {months_out[-1].strftime('%Y-%m')}，月度，10bp/边",
                      [{"name": labels[n], "values": eq_curves[n], "color": colors.get(n, "#555")} for n in order if n in eq_curves]
                      + [{"name": "等权基准", "values": eq_ew, "color": "#111", "dash": "5 5"}],
                      xlabels=xl, ylabel="净值", height=400,
                      note="同口径：Q5 多头 = 预测最高 20% 等权，月度调仓，成本 10bp/边×换手（未含税费、冲击、涨跌停）。")

    # 单模型 IC 柱状
    mean_ics = [results[n][1]["mean"] for n in order if n in results]
    xs_charts.bar_chart(os.path.join(OUT, "xs3_03_ic_bar.svg"), "模型平均 IC（样本外）",
                        "月度截面 Spearman IC 均值；t 值见表",
                        [labels[n] for n in order if n in results], mean_ics, fmt="{:+.4f}",
                        note="IC 绝对值 <0.03 属常见弱信号；显著性看 t 值。")

    # ---------------- 报告 ----------------
    pct = lambda v: f"{v:+.2%}"
    cards = [
        ("股票数", "800", "市值前 800；14 因子中性化"),
        ("样本外月份", str(len(months_out)), f"{months_out[0].strftime('%Y-%m')} 至 {months_out[-1].strftime('%Y-%m')}"),
        ("Ridge CV IC", f"{results['ridge_cv'][1]['mean']:+.4f}", f"t={results['ridge_cv'][1]['t']:.2f}，胜率 {results['ridge_cv'][1]['hit']:.0%}"),
        ("HGB CV IC", f"{results['hgb_cv'][1]['mean']:+.4f}" if 'hgb_cv' in results else "—", f"t={results['hgb_cv'][1]['t']:.2f}" if 'hgb_cv' in results else ""),
        ("集成 IC", f"{results['ens'][1]['mean']:+.4f}" if 'ens' in results else "—", "Ridge(HGB) 截面 z 后等权"),
        ("集成 Q5 年化", pct(results['ens'][0]['cagr']) if 'ens' in results else "—", f"Sharpe {results['ens'][0]['sharpe']:.2f}" if 'ens' in results else ""),
    ]
    perf_rows = []
    for n in order:
        if n in results:
            p = results[n][0]
            perf_rows.append([labels[n], pct(p["cagr"]), pct(p["vol"]), f"{p['sharpe']:.2f}", f"{p['mdd']:.1%}", f"{p['hit']:.0%}"])
    perf_rows.append(["等权基准 800 只", pct(p_ew["cagr"]), pct(p_ew["vol"]), f"{p_ew['sharpe']:.2f}", f"{p_ew['mdd']:.1%}", f"{p_ew['hit']:.0%}"])
    if xs2:
        perf_rows.append(["xs2 旧：Q5 Ridge α=30", pct(xs2["perf"]["ridge"]["cagr"]), pct(xs2["perf"]["ridge"]["vol"]),
                          f"{xs2['perf']['ridge']['sharpe']:.2f}", f"{xs2['perf']['ridge']['mdd']:.1%}", f"{xs2['perf']['ridge']['hit']:.0%}"])
        perf_rows.append(["xs2 旧：Q5 手写 GBDT", pct(xs2["perf"]["gbdt"]["cagr"]), pct(xs2["perf"]["gbdt"]["vol"]),
                          f"{xs2['perf']['gbdt']['sharpe']:.2f}", f"{xs2['perf']['gbdt']['mdd']:.1%}", f"{xs2['perf']['gbdt']['hit']:.0%}"])

    ic_rows = []
    for n in order:
        if n in results:
            s = results[n][1]
            ic_rows.append([labels[n], f"{s['mean']:+.4f}", f"{s['ir']:+.2f}", f"{s['t']:+.2f}", f"{s['hit']:.0%}"])
    if xs2:
        for n, key in (("xs2 旧：Ridge α=30", "ridge"), ("xs2 旧：手写 GBDT", "gbdt"), ("等权打分", "score")):
            ic_rows.append([n, f"{xs2[key]['mean']:+.4f}", "—", "—", f"{xs2[key]['hit']:.0%}"])

    def _cv_score(v):
        return f"{v:+.3f}" if v > -1 else "—"

    alpha_rows = [[e.strftime("%Y-%m"), f"{v[0]:g}", _cv_score(v[1])] for e, v in sorted(alpha_hist.items())]
    hgb_rows = []
    for e, v in sorted(hgb_tune_hist.items()):
        if v[1] > -1:
            cfg = HGB_GRID[int(v[0])]
            desc = f"{cfg['max_iter']} 棵 · lr {cfg['learning_rate']} · 叶 {cfg['max_leaf_nodes']}"
            hgb_rows.append([e.strftime("%Y-%m"), desc, f"{v[1]:+.3f}"])
        else:
            hgb_rows.append([e.strftime("%Y-%m"), "默认（训练样本不足，未做 CV）", "—"])

    sections = [
        ("IC 热力图", "xs3_01_ic_heatmap.svg", "每个模型逐年 IC 的符号与幅度；对比固定参数与 CV 调参、线性与树模型。"),
        ("Q5 净值", "xs3_02_equity.svg", "同一成本口径下各模型 Q5 多头 vs 等权基准的净值。"),
        ("平均 IC", "xs3_03_ic_bar.svg", "样本外平均 IC；是否显著看报告下表的 t 值。"),
    ]
    sections = [(t, open(os.path.join(OUT, name), encoding="utf-8").read(), cap) for t, name, cap in sections]

    tables = [
        {"title": "组合绩效（样本外，10bp/边×换手）", "headers": ["组合", "年化收益", "年化波动", "Sharpe", "最大回撤", "月胜率"],
         "rows": perf_rows, "note": "Q5 多头为预测最高 20% 等权、月度调仓；成本=10bp/边×单边换手合计；未含税费、冲击与涨跌停。"},
        {"title": "IC 统计（样本外）", "headers": ["模型", "平均 IC", "ICIR", "t 值", "方向胜率"],
         "rows": ic_rows, "note": "t = ICIR×√月数；|t|>2 才谈得上统计显著。"},
        {"title": "Ridge 的 CV 选参记录（每次预测前用净化 CV 在训练窗口内选择）", "headers": ["预测月", "alpha", "CV 平均 IC"],
         "rows": alpha_rows[::4] + ([alpha_rows[-1]] if alpha_rows[-1] not in alpha_rows[::4] else []), "note": "仅展示每 4 个月一条 + 最后一条；前 24 个月训练样本不足以做 3 折净化 CV，先退回默认 α=30（表中以「—」标记），2019-09 起才有有效 CV 分数；完整记录见 xs3_metrics.json。"},
        {"title": "HGB 的 CV 调参记录（每 12 个月一次）", "headers": ["调参月", "选中参数（max_iter, learning_rate, max_leaf_nodes）", "CV 平均 IC"],
         "rows": hgb_rows, "note": "每 12 个月调一次参；首个调参月训练样本不足，退回网格第 0 组默认参数；其余配置见 run_xs3.py 顶部 HGB_GRID。"},
    ]
    notes = [
        "目标四（原第 4 条）：把手写 GBDT 换成 scikit-learn HistGradientBoostingRegressor，并用净化时间序列交叉验证调参；同一因子面板（缓存自 xs2，800 只、14 因子、行业+市值中性化）。",
        "CV 设计：每期只用预测月之前的训练月份；验证块前空 1 个月（训练样本 j 的目标 j→j+1 不会越过验证块首月），避免标签重叠造成的信息泄漏。",
        "结论：换用生产级 GBDT 与 CV 调参不会自动创造超额；请对照「平均 IC / t 值」与「Q5 等权基准」。若 t 值仍不显著，应把此模型定位为研究框架而非交易信号。",
        "已知口径问题：xs2 旧版实际把 15 列矩阵（14 因子 + 标准化市值残差 size）都喂给了模型，权重表又把 size 的系数错标为 ind_mom；xs3 已剔除 size，只用 14 个命名因子，因此本页数字与 xs2 旧表不是完全同口径。",
        "数据局限同 xs2：universe 为 2026-12 时点市值前 800，存在幸存者/时点偏差；GBDT 预测未做特征选择与特征重要度解释。不是投资建议。",
    ]
    report.build(os.path.join(OUT, "xs3_report.html"), "模型生产化实验（原第 4 条）",
                 "sklearn HistGradientBoosting · 净化时间序列 CV 调参 · 与 xs2 同口径对照",
                 [("股票数", "800"), ("因子数", "14"), ("样本外月数", str(len(months_out))),
                  ("依赖", "scikit-learn " + __import__("sklearn").__version__ + " / scipy " + __import__("scipy").__version__)],
                 cards, sections, tables, notes)
    metrics = {
        "universe": 800, "months": [str(months_out[0].date()), str(months_out[-1].date())], "months_n": len(months_out),
        "models": {n: {"perf": results[n][0], "ic": results[n][1], "r2": results[n][2]} for n in results},
        "ew": p_ew,
        "alpha_cv": {str(e.date()): {"alpha": float(v[0]), "cv_ic": (float(v[1]) if v[1] > -1 else None)} for e, v in alpha_hist.items()},
        "hgb_tuning": {str(e.date()): {"grid_index": int(v[0]), "cv_ic": (float(v[1]) if v[1] > -1 else None), "cfg": HGB_GRID[v[0]]} for e, v in hgb_tune_hist.items()},
        "sklearn": __import__("sklearn").__version__,
    }
    with open(os.path.join(OUT, "xs3_metrics.json"), "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, ensure_ascii=False, indent=2)
    print("report ->", os.path.join(OUT, "xs3_report.html"), f"total {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
