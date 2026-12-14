"""构建「A 股全市场数据动画」—— 自包含单文件 HTML（无外部依赖）。

读：
  data/xs2_cache.pkl      xs2 中性化月度因子面板（800 只 × 107 月）
  data/xs3_preds.pkl      xs3 各模型逐月预测
  data/full_universe.csv  代码 / 名称 / 市值（2026-12 时点）
写：
  output/data_story.html  交互式动画（星图 + 净值竞速 + 月度 IC + 因子风向 + 自动批注）
  output/story_metrics.json  动画里用到的关键数字（便于复核/写汇报）

运行：python src/build_story.py   （约 5-10 秒）
"""
import json
import math
import os
import pickle
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(HERE)
sys.path.insert(0, HERE)

OUT = os.path.join(HERE, "output")
COST = 0.0010

FACTORS = ["mom12_1", "mom6_1", "rev1m", "rev1w", "vol20", "vol60", "volratio",
           "rsi14", "ma_gap", "beta252", "skew60", "max20", "illiq", "ind_mom"]
FACTOR_LABELS = ["12-1月动量", "6-1月动量", "1月反转", "1周反转", "20日波动", "60日波动", "量比20/120",
                 "RSI14", "均线偏离", "Beta(252)", "60日偏度", "20日最大涨幅", "非流动性", "行业动量"]


def spearman(a, b):
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    if len(a) < 10:
        return float("nan")
    ra = pd.Series(a).rank().to_numpy()
    rb = pd.Series(b).rank().to_numpy()
    return float(np.corrcoef(ra, rb)[0, 1])


def rnd(v, n=3):
    if v is None:
        return None
    v = float(v)
    if not math.isfinite(v):
        return None
    return round(v, n)


def main():
    cache = pickle.load(open("data/xs2_cache.pkl", "rb"))
    months, feats, tgt = cache["months"], cache["feats"], cache["tgt"]
    N = len(months)
    labs = [m.strftime("%Y-%m") for m in months]
    mss = [m.strftime("%Y-%m-%d") for m in months]
    preds = pickle.load(open("data/xs3_preds.pkl", "rb"))["preds"]

    uni = pd.read_csv("data/full_universe.csv", dtype=str)
    codes = uni["code"].str.strip().str.zfill(6).tolist()
    names = uni["name"].str.strip().tolist()
    mcap = pd.to_numeric(uni["mktcap"], errors="coerce").fillna(1e5).to_numpy(float)
    code_i = {c: i for i, c in enumerate(codes)}
    nstk = len(codes)

    lmc = np.log10(np.clip(mcap, 1e5, None))
    lo, hi = np.percentile(lmc, 15), np.percentile(lmc, 99)
    radii = np.round(2.4 + 3.0 * np.clip((lmc - lo) / (hi - lo), 0, 1), 2).tolist()

    fx_all, fy_all, ret_all, pct_all, q5_all = [], [], [], [], []
    med, mean, up, std = [], [], [], []
    icR, icH, qR, qH = [], [], [], []
    fic = []
    ST = None
    ridge_net, hgb_net, ew_net = {}, {}, {}

    for k in range(N):
        f = feats[k].reindex(codes)
        t = tgt[k].reindex(codes).astype(float)
        fx_all.append([None if pd.isna(v) else round(float(v), 2) for v in f["mom6_1"].to_numpy(float)])
        fy_all.append([None if pd.isna(v) else round(float(v), 2) for v in f["vol60"].to_numpy(float)])
        rt = (t.to_numpy(float) * 100.0)
        ret_all.append([None if not np.isfinite(v) else round(float(v), 2) for v in rt])

        ok = f[FACTORS].notna().all(axis=1) & t.notna()
        rv = t[ok].to_numpy(float)
        med.append(rnd(np.median(rv) * 100, 2))
        mean.append(rnd(np.mean(rv) * 100, 2))
        up.append(rnd(float((rv > 0).mean()), 3))
        std.append(rnd(np.std(rv, ddof=1) * 100, 2))

        # 因子 IC
        frow = []
        for fac in FACTORS:
            x = f[fac].astype(float)
            m = x.notna() & t.notna()
            v = spearman(x[m].to_numpy(float), t[m].to_numpy(float)) if int(m.sum()) >= 30 else float("nan")
            frow.append(rnd(v, 3))
        fic.append(frow)

        # 模型预测：分位、Q5、IC、净收益
        pr = preds["ridge_fix"].get(mss[k])
        pct_row = [None] * nstk
        q5_idx = []
        if pr is not None:
            if ST is None:
                ST = k
            pr = pr.astype(float)
            yk = tgt[k].reindex(pr.index).astype(float)
            okp = yk.notna()
            pr, yk = pr[okp], yk[okp]
            n = len(pr)
            pct = (pr.rank(method="average") - 1) / max(1, n - 1) * 100.0
            for c, pv in pct.items():
                j = code_i.get(c)
                if j is not None:
                    pct_row[j] = int(round(float(pv)))
            kk = max(1, int(n * 0.2))
            top = pr.sort_values(ascending=False).index[:kk]
            q5_idx = sorted(code_i[c] for c in top if c in code_i)
            ics = spearman(pr.to_numpy(float), yk.to_numpy(float))
            icR.append(rnd(ics, 4))
            # ridge 净收益（与 run_xs3.evaluate 同口径）
            w = pd.Series(0.0, index=pr.index)
            w.loc[top] = 1.0 / kk
            grossR = float(np.sum(w * yk))
            ridge_net[k] = (grossR, w)
            # HGB CV
            ph = preds["hgb_cv"].get(mss[k])
            if ph is not None:
                ph = ph.astype(float)
                yh = tgt[k].reindex(ph.index).astype(float)
                okh = yh.notna()
                ph, yh = ph[okh], yh[okh]
                icH.append(rnd(spearman(ph.to_numpy(float), yh.to_numpy(float)), 4))
                kh = max(1, int(len(ph) * 0.2))
                toph = ph.sort_values(ascending=False).index[:kh]
                wh = pd.Series(0.0, index=ph.index)
                wh.loc[toph] = 1.0 / kh
                hgb_net[k] = (float(np.sum(wh * yh)), wh)
        else:
            icR.append(None)
            icH.append(None)
        pct_all.append(pct_row)
        q5_all.append(q5_idx)
        ew_net[k] = float(np.mean(rv))

    # 换手与累计净值（样本外）
    def nets_from(store):
        out, prev = {}, None
        for k in sorted(store):
            gross, w = store[k]
            if prev is None:
                prev = pd.Series(0.0, index=pd.Index([], dtype=object))
            u = w.index.union(prev.index)
            turn = float(np.abs(w.reindex(u, fill_value=0) - prev.reindex(u, fill_value=0)).sum())
            out[k] = gross - COST * turn
            prev = w
        return out

    rnet = nets_from(ridge_net)
    hnet = nets_from(hgb_net)
    keys_oos = sorted(rnet)
    eqR, eqH, eqEW = [], [], []
    cr = ch = ce = 1.0
    netsR = []
    for k in keys_oos:
        cr *= (1 + rnet[k])
        ch *= (1 + hnet[k])
        ce *= (1 + ew_net[k])
        eqR.append(round(cr, 4))
        eqH.append(round(ch, 4))
        eqEW.append(round(ce, 4))
        netsR.append(rnet[k])
    # 逐月净收益（%）放回 qR / qH 对齐全部月份
    qR = [None] * N
    qH = [None] * N
    for k in keys_oos:
        qR[k] = round(rnet[k] * 100, 2)
        qH[k] = round(hnet[k] * 100, 2)
    cum = np.cumsum([float(v) for v in icR[ST:]]).tolist()
    cumR = [round(float(v), 4) for v in cum]

    # ---------------- 自动批注 ----------------
    oos_labs = labs[ST:]
    ann = []

    def add(k, title, text):
        ann.append({"k": int(k), "t": labs[int(k)], "title": title, "text": text})

    add(0, "暖场", "从 2018-01 起逐月构建中性化因子面板；前 12 个月只做滚动训练，不产生样本外预测。")
    add(ST, "样本外起点", "模型每月末给全部有效股票打分，取前 20% 等权持有（Q5，约 120–160 只），次月开盘调仓、双边计成本。")

    # Q5 的平均因子暴露（全样本）
    tilts = {"vol60": [], "mom6_1": [], "illiq": [], "rev1m": []}
    for k in keys_oos:
        q = [i for i in q5_all[k]]
        if not q:
            continue
        f = feats[k]
        cq = [codes[i] for i in q]
        for fac in tilts:
            tilts[fac].append(float(f.loc[f.index.intersection(cq), fac].mean()))
    tz = {fac: float(np.nanmean(v)) for fac, v in tilts.items()}
    add(ST + 6, "模型的底色", f"95 个样本外月里，Q5 平均超配 60 日波动 {tz['vol60']:+.2f}σ、6-1 动量 {tz['mom6_1']:+.2f}σ、非流动性 {tz['illiq']:+.2f}σ，低配 1 月反转 {tz['rev1m']:+.2f}σ——它先是一个「高波动 + 高换手」组合。")

    kMaxMed = int(np.argmax(med))
    kMinMed = int(np.argmin(med))
    add(kMaxMed, "普涨月", f"中位 {med[kMaxMed]:+.1f}%、{up[kMaxMed] * 100:.0f}% 个股上涨。这种月份里几乎什么组合都在涨，单月收益区分不了能力与贝塔。")
    qr_min = qR[kMinMed]
    add(kMinMed, "普跌月", f"中位 {med[kMinMed]:+.1f}%、仅 {up[kMinMed] * 100:.0f}% 上涨；同月 Q5 Ridge 净收益 {('%+.1f%%' % qr_min) if qr_min is not None else '—'}。")

    ic_oos = np.array([v if v is not None else np.nan for v in icR[ST:]], float)
    tmax = int(np.nanargmax(ic_oos))
    tmin = int(np.nanargmin(ic_oos))
    nxt = ic_oos[tmax + 1] if tmax + 1 < len(ic_oos) else float("nan")
    add(ST + tmax, "IC 最高月", f"Ridge 单月 IC {ic_oos[tmax]:+.3f}，是 95 个月里最高；下一个月 IC 为 {nxt:+.2f}。月度 IC 的标准差约 {np.nanstd(ic_oos):.2f}，均值只有 {np.nanmean(ic_oos):+.3f}——单月冠军大多是噪声。")
    qmin = qR[ST + tmin]
    add(ST + tmin, "IC 最低月", f"Ridge 单月 IC {ic_oos[tmin]:+.3f}，为样本内最低；Q5 当月净收益 {('%+.1f%%' % qmin) if qmin is not None else '—'}，相对等权当月 {('%+.1f%%' % (qmin - mean[ST + tmin])) if qmin is not None else '—'}。")

    # 最大回撤（Q5 Ridge）
    c = np.array(eqR)
    peak = np.maximum.accumulate(c)
    dd = c / peak - 1.0
    i = int(dd.argmin())
    p = int(peak[:i + 1].argmax())
    rec = None
    for j in range(i, len(c)):
        if c[j] >= c[p]:
            rec = j
            break
    add(ST + i, "回撤的形状", f"Q5 Ridge 从 {oos_labs[p]} 的 {c[p]:.2f}× 跌到 {oos_labs[i]} 的 {c[i]:.2f}×，回撤 {dd[i] * 100:.1f}%" + (f"，{oos_labs[rec]} 才收回前高。" if rec is not None else "，到样本末 2026-11 仍未回到前高。") + "静态报告只显示终点，回放才能看到它是几个月、在什么风格下形成的。")

    # 最近 6 个月因子风向
    F = pd.DataFrame(fic[ST:], columns=FACTORS)
    last6 = F.tail(6).mean().sort_values()
    worst2 = last6.index[:2].tolist()
    best1 = last6.index[-1]
    lab = dict(zip(FACTORS, FACTOR_LABELS))
    add(N - 1, "最近 6 个月的风向", f"IC 最负的是 {lab[worst2[0]]}（{last6[worst2[0]]:+.3f}）与 {lab[worst2[1]]}（{last6[worst2[1]]:+.3f}）；唯一稳定为正的是 {lab[best1]}（{last6[best1]:+.3f}）。低波动、低 Beta 占优，而 Q5 长期超配 vol60（{tz['vol60']:+.2f}σ），正处在逆风一侧。")

    med_cum = float(np.prod(1 + np.array(med[ST:]) / 100.0))
    add(N - 1, "终点", f"95 个样本外月：Q5 Ridge {eqR[-1]:.2f}×、Q5 HGB {eqH[-1]:.2f}×、等权 800 只 {eqEW[-1]:.2f}×；而每月「中位个股」复利只有 {med_cum:.2f}×。Ridge 平均 IC {np.nanmean(ic_oos):+.3f}（t≈{np.nanmean(ic_oos) / np.nanstd(ic_oos) * np.sqrt(len(ic_oos)):.2f}）——净值领先来自高波动/小市值暴露，不是显著的选股能力；风险调整后等权更稳（Sharpe 1.08 > 1.00）。")
    ann.sort(key=lambda a: a["k"])

    DATA = {
        "months": labs, "codes": codes, "names": names, "r": radii,
        "nValid": [int(v) for v in np.array(up) * 0 + [int(feats[k][FACTORS].notna().all(axis=1).sum()) for k in range(N)]],
        "fx": fx_all, "fy": fy_all, "pct": pct_all, "ret": ret_all, "q5": q5_all,
        "stats": {"med": med, "mean": mean, "up": up, "std": std, "icR": icR, "icH": icH, "qR": qR, "qH": qH},
        "eq": {"start": ST, "ridge": eqR, "hgb": eqH, "ew": eqEW},
        "ic": {"ridge": icR[ST:], "hgb": icH[ST:], "cumR": cumR},
        "fic": fic,
        "factors": [{"k": a, "label": b} for a, b in zip(FACTORS, FACTOR_LABELS)],
        "annotations": ann,
    }

    html = TEMPLATE.replace("__DATA__", json.dumps(DATA, ensure_ascii=False, separators=(",", ":")))
    os.makedirs(OUT, exist_ok=True)
    p_html = os.path.join(OUT, "data_story.html")
    with open(p_html, "w", encoding="utf-8") as fh:
        fh.write(html)

    # 复核用关键数字
    key = {
        "months": [labs[0], labs[-1], N], "oos_months": len(keys_oos),
        "eq_final": {"ridge": eqR[-1], "hgb": eqH[-1], "ew": eqEW[-1], "median_stock_compounded": round(med_cum, 3)},
        "ic": {"mean": float(np.nanmean(ic_oos)), "std": float(np.nanstd(ic_oos)), "max": float(np.nanmax(ic_oos)), "min": float(np.nanmin(ic_oos)),
               "t": float(np.nanmean(ic_oos) / np.nanstd(ic_oos) * np.sqrt(len(ic_oos)))},
        "q5_tilt_z": {k: round(v, 2) for k, v in tz.items()},
        "drawdown_ridge": {"peak": oos_labs[p], "trough": oos_labs[i], "depth": round(float(dd[i]), 4), "recovered": (oos_labs[rec] if rec is not None else None)},
        "worst_month_median": [labs[kMinMed], med[kMinMed]], "best_month_median": [labs[kMaxMed], med[kMaxMed]],
        "last6_factor_ic": {k: round(float(v), 4) for k, v in last6.items()},
        "annotation_count": len(ann),
    }
    with open(os.path.join(OUT, "story_metrics.json"), "w", encoding="utf-8") as fh:
        json.dump(key, fh, ensure_ascii=False, indent=2)
    print("html", p_html, f"{os.path.getsize(p_html) / 1e6:.2f} MB")
    print(json.dumps(key, ensure_ascii=False, indent=1)[:1600])


TEMPLATE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>A 股全市场数据动画 · 2018–2026</title>
<style>
:root{--bg:#070b16;--line:#1d2a45;--ink:#e9eef9;--mut:#8fa1c0;--amber:#ffd166;--cyan:#5eead4;--red:#ff5d6e;--green:#2ec4a0}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{background:radial-gradient(1200px 600px at 15% -10%, #16264a 0%, rgba(7,11,22,0) 60%), radial-gradient(900px 500px at 95% 0%, #2a1846 0%, rgba(7,11,22,0) 55%), var(--bg);color:var(--ink);font-family:"Segoe UI","Microsoft YaHei","PingFang SC","Noto Sans SC",sans-serif;-webkit-font-smoothing:antialiased}
.wrap{max-width:1480px;margin:0 auto;padding:20px 22px 40px}
header.top h1{font-size:27px;margin:0 0 6px;letter-spacing:.5px;font-weight:700}
header.top h1 small{font-weight:400;color:var(--mut);font-size:15px;margin-left:10px;letter-spacing:0}
header.top p{margin:0;color:var(--mut);font-size:13px;line-height:1.65}
header.top p b{color:#ffd166;font-weight:600}
.kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin:14px 0 12px}
.kpi{background:linear-gradient(180deg,#121b32,#0d1426);border:1px solid var(--line);border-radius:12px;padding:10px 13px}
.kpi .lb{font-size:11.5px;color:var(--mut);letter-spacing:.5px}
.kpi .v{font-size:23px;font-weight:650;margin-top:3px;font-variant-numeric:tabular-nums;letter-spacing:.3px}
.kpi .h{font-size:11px;color:#6f82a4;margin-top:2px}
.up{color:var(--red)} .down{color:var(--green)} .neutral{color:#c9d5ea}
.stage{display:grid;grid-template-columns:minmax(0,1.58fr) minmax(0,1fr);gap:12px;align-items:start}
.panel{background:linear-gradient(180deg,rgba(17,25,46,.92),rgba(12,18,34,.92));border:1px solid var(--line);border-radius:14px;padding:12px 14px;box-shadow:0 10px 30px rgba(0,0,0,.25)}
.ptitle{display:flex;justify-content:space-between;align-items:baseline;gap:10px;margin-bottom:6px}
.ptitle .t{font-size:14.5px;font-weight:650;letter-spacing:.3px}
.ptitle .d{font-size:11.5px;color:var(--mut);text-align:right}
.col{display:flex;flex-direction:column;gap:12px}
canvas{display:block}
.cwrap{position:relative}
.cw{width:100%}
.mapTop{display:flex;justify-content:space-between;align-items:flex-end;margin:2px 0 4px;min-height:46px}
.mapTop .big{font-size:38px;font-weight:700;letter-spacing:1px;font-variant-numeric:tabular-nums;line-height:1}
.mapTop .big small{font-size:12.5px;color:var(--mut);font-weight:400;letter-spacing:.3px;margin-left:10px}
.mapTop .right{font-size:12px;color:var(--mut);text-align:right;line-height:1.55}
.mapTop .right b{color:var(--amber);font-weight:650}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;align-items:center;color:var(--mut);font-size:11.5px;margin-top:8px}
.legend .sw{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px;vertical-align:-1px}
.legend .ring{display:inline-block;width:10px;height:10px;border-radius:50%;border:1.6px solid var(--amber);margin-right:5px;vertical-align:-1px}
.lgs{display:flex;flex-wrap:wrap;gap:6px 14px;margin:-2px 0 4px;color:var(--mut);font-size:11.5px}
.lgs .lg{margin-left:0}
.lg{display:inline-flex;align-items:center;gap:5px;margin-left:10px;font-size:11.5px;color:var(--mut);font-weight:400}
.lg i{display:inline-block;width:14px;height:3px;border-radius:2px;vertical-align:1px}
.modes{display:inline-flex;border:1px solid var(--line);border-radius:9px;overflow:hidden;margin-left:8px;vertical-align:middle}
.modes button{background:transparent;border:0;color:var(--mut);font-size:11.5px;padding:4px 10px;cursor:pointer;font-family:inherit}
.modes button.on{background:#1b2a4a;color:var(--ink)}
#tip{position:absolute;display:none;pointer-events:none;background:rgba(9,14,28,.96);border:1px solid #2c3d61;border-radius:9px;padding:8px 10px;font-size:12px;line-height:1.65;min-width:190px;box-shadow:0 8px 24px rgba(0,0,0,.45);z-index:5}
#tip b{font-size:13px} #tip .k{color:var(--mut);margin-right:8px} #tip .u{color:#7f92b3;font-size:11px}
.controls{display:flex;align-items:center;gap:10px;margin-top:12px;background:linear-gradient(180deg,#101a30,#0c1325);border:1px solid var(--line);border-radius:12px;padding:10px 14px}
.controls button{background:#17233d;color:var(--ink);border:1px solid #2a3b60;border-radius:8px;font-size:12.5px;padding:6px 12px;cursor:pointer;font-family:inherit}
.controls button:hover{background:#1e2d4f}
.controls #play{min-width:86px;font-weight:600;background:#2a3a66;border-color:#3d5488}
.controls input[type=range]{flex:1;accent-color:#ffd166;height:4px;cursor:pointer}
.controls .ml{font-variant-numeric:tabular-nums;font-size:13px;color:var(--amber);min-width:62px;text-align:right;font-weight:600}
.controls .sp{color:var(--mut);font-size:12px}
.controls .sp button{padding:4px 8px;font-size:11.5px;margin-left:4px}
.controls .sp button.on{background:#3a2f55;border-color:#6b58a8;color:#ffd166}
#caption{margin-top:8px;min-height:22px;font-size:12.5px;color:#c7d3e8}
#caption b{color:var(--amber);margin-right:8px;font-variant-numeric:tabular-nums}
.notes{margin-top:16px;background:rgba(12,18,34,.7);border:1px solid var(--line);border-radius:14px;padding:14px 16px}
.notes h2{margin:0 0 8px;font-size:15px;font-weight:650}
.notes h2 small{font-weight:400;color:var(--mut);font-size:11.5px;margin-left:8px}
.notes ol{margin:0;padding:0;list-style:none;display:grid;grid-template-columns:1fr 1fr;gap:8px 18px}
.notes li{display:flex;gap:10px;font-size:12.5px;line-height:1.6;color:#a9b9d4;padding:6px 8px;border-radius:8px;border:1px solid transparent}
.notes li .m{color:#6f82a4;font-variant-numeric:tabular-nums;min-width:52px;font-size:11.5px;padding-top:1px}
.notes li b{color:#dbe5f5;font-weight:600}
.notes li.done{color:#8fa1c0}
.notes li.active{background:rgba(255,209,102,.07);border-color:rgba(255,209,102,.35);color:#dfe8f7}
.notes li.active .m{color:var(--amber)}
.howto{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-top:14px}
.card{background:rgba(12,18,34,.7);border:1px solid var(--line);border-radius:14px;padding:12px 14px}
.card h3{margin:0 0 6px;font-size:13.5px;font-weight:650}
.card p,.card li{font-size:12px;line-height:1.7;color:#a9b9d4;margin:0}
.card ul{margin:4px 0 0;padding-left:18px}
.card li{margin-bottom:3px}
.card b{color:#dbe5f5}
footer.foot{margin-top:14px;color:#62759a;font-size:11.5px;line-height:1.7}
footer.foot a{color:#8fb2ff;text-decoration:none}
@media (max-width:1100px){.stage{grid-template-columns:1fr}.howto{grid-template-columns:1fr}.kpis{grid-template-columns:repeat(3,1fr)}.notes ol{grid-template-columns:1fr}}
</style>
</head>
<body>
<div class="wrap">
<header class="top">
  <h1>A 股全市场数据动画<small>2018-01 → 2026-11 · 月度回放</small></h1>
  <p>800 只 A 股 · 14 个中性化因子 · Ridge / HGB 两类模型 —— 每一个点是一只股票，每一帧是一个月末。颜色是<b>次月实际收益</b>（事后复盘，不是预测）。
     数据来自 quant-lab 的 xs2 面板与 xs3 预测缓存，净值与 xs3_report.html 同口径（10bp/边×换手）。</p>
</header>
<section class="kpis" id="kpis">
  <div class="kpi"><div class="lb">信号月</div><div class="v" id="kMonth">—</div><div class="h">月末调仓 · 次月开盘成交</div></div>
  <div class="kpi"><div class="lb">次月个股中位收益</div><div class="v" id="kMed">—</div><div class="h">全部有效股票中位数</div></div>
  <div class="kpi"><div class="lb">上涨占比</div><div class="v" id="kUp">—</div><div class="h" id="kUpH">次月为正的股票比例</div></div>
  <div class="kpi"><div class="lb">截面离散度</div><div class="v" id="kStd">—</div><div class="h">次月收益标准差</div></div>
  <div class="kpi"><div class="lb">Ridge 月度 IC</div><div class="v" id="kIC">—</div><div class="h">截面 Spearman 秩相关</div></div>
  <div class="kpi"><div class="lb">Q5 Ridge 次月净收益</div><div class="v" id="kQ">—</div><div class="h">前 20% 等权 · 扣换手成本</div></div>
</section>
<section class="stage">
  <div class="panel">
    <div class="ptitle">
      <div class="t">全市场星图
        <span class="modes"><button id="mFactor" class="on">因子平面：动量 × 波动</button><button id="mScore">模型视角：得分 × 波动</button></span>
      </div>
      <div class="d">悬停任意点查看个股</div>
    </div>
    <div class="mapTop">
      <div><span class="big" id="mBig">2018-01</span><small id="mSub">暖场 · 训练窗口</small></div>
      <div class="right" id="q5info">—</div>
    </div>
    <div class="cwrap"><canvas id="map"></canvas><div id="tip"></div></div>
    <div class="legend">
      <span><i class="sw" style="background:#ff5d6e"></i>次月涨 ≥ +15%</span>
      <span><i class="sw" style="background:#7c89a6"></i>持平</span>
      <span><i class="sw" style="background:#2ec4a0"></i>次月跌 ≤ −15%</span>
      <span><i class="ring"></i>Ridge α=30 选中（Q5 · 前 20%）</span>
      <span>点大小 = 市值（2026-12，静态近似）；灰点 = 次月收益缺失</span>
    </div>
  </div>
  <div class="col">
    <div class="panel">
      <div class="ptitle"><div class="t">净值竞速 · 样本外 2019-01 起</div><div class="d">10bp/边×换手 · 月度换仓</div></div>
      <div class="lgs"><span class="lg"><i style="background:#ffd166"></i>Q5 Ridge α=30</span><span class="lg"><i style="background:#5eead4"></i>Q5 HGB（CV 选参）</span><span class="lg"><i style="background:#8fa3c8"></i>等权 800 只</span></div>
      <div class="cw"><canvas id="eq"></canvas></div>
    </div>
    <div class="panel">
      <div class="ptitle"><div class="t">模型月度 IC · 噪声与漂移</div><div class="d">柱=当月（左轴）· 线=累计 ΣIC（右轴）</div></div>
      <div class="lgs"><span class="lg"><i style="background:#ff6b7a"></i>IC &gt; 0</span><span class="lg"><i style="background:#2ec4a0"></i>IC &lt; 0</span><span class="lg"><i style="background:#dbe5f5"></i>累计 ΣIC · Ridge α=30</span></div>
      <div class="cw"><canvas id="ic"></canvas></div>
    </div>
    <div class="panel">
      <div class="ptitle"><div class="t">因子风向 · 当月截面 IC（14 因子）</div><div class="d">红=正 绿=负 · 横轴 ±0.20</div></div>
      <div class="cw"><canvas id="fic"></canvas></div>
    </div>
  </div>
</section>
<div class="controls">
  <button id="play">⏸ 暂停</button>
  <input id="slider" type="range" min="0" max="106" step="0.01" value="0">
  <span class="ml" id="mlabel">2018-01</span>
  <span class="sp">速度<button data-sp="0.5">0.5×</button><button data-sp="1">1×</button><button data-sp="2" class="on">2×</button><button data-sp="4">4×</button></span>
</div>
<div id="caption"></div>
<section class="notes" id="notes"><h2>数据自己标注的重点<small>根据面板与预测自动生成；播放到对应月份时高亮</small></h2><ol id="notelist"></ol></section>
<section class="howto">
  <div class="card"><h3>怎么读</h3><ul>
    <li><b>星图</b>：横轴 6-1 月动量（中性化 z），纵轴 60 日波动（z）；切到「模型视角」后横轴变成 Ridge 得分分位，可直接看到模型偏爱哪个区域。</li>
    <li><b>颜色</b>是次月实际收益：红涨绿跌，蓝灰为持平或缺失；它是事后复盘标注，不是模型预测。</li>
    <li><b>圆环</b>是 Ridge α=30 当期打分前 20%（Q5）的持仓（等权，约 120–160 只）。</li>
  </ul></div>
  <div class="card"><h3>动画在补什么（人读静态报告的缺失）</h3><ul>
    <li><b>看不全</b>：800 只 × 107 月 ≈ 8.6 万个截面观测，人眼读不完表格；星图把每个月的横截面压成一帧。</li>
    <li><b>记不住路径</b>：静态报告只给终值；回放让回撤的形成、修复与再回撤按时间顺序展开。</li>
    <li><b>分不清噪声与趋势</b>：月度 IC 抖动约 ±0.10，均值只有 +0.005；柱与累计线同屏，才看得出「单月冠军」多是噪声。</li>
    <li><b>看不见偏差</b>：等权均值与中位个股的差距、Q5 的高波动/低流动性暴露，在星图与自动批注里直接可见。</li>
  </ul></div>
  <div class="card"><h3>它补不了什么（边界）</h3><ul>
    <li><b>幸存者偏差</b>：universe 是 2026-12 的市值前 800，早年退市或被剔除的股票不在面板里；动画再流畅也不会把它们变出来。</li>
    <li><b>时点偏差与数据来源</b>：雪球前复权日线、单一时点行业分类、点大小用的是 2026-12 市值。</li>
    <li><b>统计功效</b>：95 个样本外月、IC 的 t 值仅 0.5 左右；动画是感知工具，不制造新证据，也不改变 xs3 的结论。</li>
  </ul></div>
</section>
<footer class="foot">数据：雪球前复权日线（2018-01 起）· xs2 中性化月度面板 · xs3 预测缓存（sklearn HGB 1.10.0）· 成本 10bp/边×换手。完整报告：<a href="xs3_report.html">xs3_report.html</a> · <a href="xs2_report.html">xs2_report.html</a> · <a href="frictions_report.html">frictions_report.html</a>。本页为回测复盘，不构成投资建议。</footer>
</div>
<script>const DATA = __DATA__;</script>
<script>
(function(){
"use strict";
var $ = function(id){ return document.getElementById(id); };
var N = DATA.months.length, ST = DATA.eq.start, NS = DATA.codes.length, NF = DATA.factors.length;
var clamp = function(v,a,b){ return Math.max(a, Math.min(b, v)); };
var lerp = function(a,b,t){ return a + (b - a) * t; };
var smooth = function(t){ t = clamp(t,0,1); return t*t*(3-2*t); };
var DPR = function(){ return window.devicePixelRatio || 1; };
var FONT = '"Segoe UI","Microsoft YaHei",sans-serif';

var pos = 0, playing = true, speed = 2, mode = 'factor', HOLD = 950, lastT = 0, lastK = -1, rt = 0;
var C = {}, W = {};
var px = new Float32Array(0), py = new Float32Array(0);
var mouse = {x:-1, y:-1}, hoverI = -1;
var Q5SET = DATA.q5.map(function(a){ return new Set(a); });
var noteEls = [];

function setupCanvas(cv, w, h){
  var d = DPR();
  cv.width = Math.round(w * d); cv.height = Math.round(h * d);
  cv.style.width = w + 'px'; cv.style.height = h + 'px';
  var ctx = cv.getContext('2d');
  ctx.setTransform(d, 0, 0, d, 0, 0);
  return ctx;
}
function layout(){
  var mw = $('map').parentElement.clientWidth;
  W.map = [mw, 760];
  W.eq = [$('eq').parentElement.clientWidth, 200];
  W.ic = [$('ic').parentElement.clientWidth, 190];
  W.fic = [$('fic').parentElement.clientWidth, 292];
  C.map = setupCanvas($('map'), W.map[0], W.map[1]);
  C.eq = setupCanvas($('eq'), W.eq[0], W.eq[1]);
  C.ic = setupCanvas($('ic'), W.ic[0], W.ic[1]);
  C.fic = setupCanvas($('fic'), W.fic[0], W.fic[1]);
  px = new Float32Array(NS); py = new Float32Array(NS);
}
window.addEventListener('resize', function(){ clearTimeout(rt); rt = setTimeout(layout, 150); });

var C_UP = [255,93,110], C_DN = [46,196,160], C_MID = [124,137,166];
function mix(c1, c2, t){ return [c1[0]+(c2[0]-c1[0])*t, c1[1]+(c2[1]-c1[1])*t, c1[2]+(c2[2]-c1[2])*t]; }
function colFor(r){
  if(r === null || r === undefined) return 'rgba(70,84,112,0.55)';
  var t = clamp(r / 15, -1, 1);
  var c = t >= 0 ? mix(C_MID, C_UP, t) : mix(C_MID, C_DN, -t);
  return 'rgb(' + Math.round(c[0]) + ',' + Math.round(c[1]) + ',' + Math.round(c[2]) + ')';
}
function iv(a0, a1, i, e){
  var a = a0[i], b = a1[i];
  var an = (a === null || a === undefined), bn = (b === null || b === undefined);
  if(an && bn) return null;
  if(an) return b;
  if(bn) return a;
  return a + (b - a) * e;
}
function fmtPct(v){ return (v > 0 ? '+' : '') + v.toFixed(2) + '%'; }
function fmtIC(v){ return (v > 0 ? '+' : '') + v.toFixed(3); }

/* ---------------- 星图 ---------------- */
function drawMap(k0, k1, e){
  var ctx = C.map, w = W.map[0], h = W.map[1];
  ctx.clearRect(0, 0, w, h);
  var L = 58, R = 20, T = 18, B = 48;
  var pw = w - L - R, ph = h - T - B;
  var isScore = (mode === 'score');
  var DM = 3.8;
  function mx(v){ if(v === null || v === undefined) return null; return isScore ? L + clamp(v, 0, 100) / 100 * pw : L + (clamp(v, -DM, DM) + DM) / (2 * DM) * pw; }
  function my(v){ if(v === null || v === undefined) return null; return T + (DM - clamp(v, -DM, DM)) / (2 * DM) * ph; }
  ctx.fillStyle = 'rgba(7,12,24,0.55)'; ctx.fillRect(L, T, pw, ph);
  ctx.font = '10.5px ' + FONT; ctx.fillStyle = '#6f82a4';
  // 网格
  ctx.strokeStyle = 'rgba(70,95,140,0.22)'; ctx.lineWidth = 1;
  if(isScore){
    for(var t = 0; t <= 100; t += 25){ var x = L + t / 100 * pw; ctx.beginPath(); ctx.moveTo(x, T); ctx.lineTo(x, T + ph); ctx.stroke(); ctx.textAlign = 'center'; ctx.fillText(String(t), x, T + ph + 15); }
  } else {
    for(var t2 = -3; t2 <= 3; t2++){ var x2 = L + (t2 + DM) / (2 * DM) * pw; ctx.beginPath(); ctx.moveTo(x2, T); ctx.lineTo(x2, T + ph); ctx.stroke(); ctx.textAlign = 'center'; ctx.fillText(String(t2), x2, T + ph + 15); }
  }
  var yt = [-3, -2, -1, 0, 1, 2, 3];
  for(var j = 0; j < yt.length; j++){ var yy = my(yt[j]); ctx.beginPath(); ctx.moveTo(L, yy); ctx.lineTo(L + pw, yy); ctx.stroke(); ctx.textAlign = 'right'; ctx.fillText(String(yt[j]), L - 8, yy + 3.5); }
  // 零线
  ctx.strokeStyle = 'rgba(150,175,220,0.32)';
  var xz = isScore ? L + 0.5 * pw : L + DM / (2 * DM) * pw;
  ctx.beginPath(); ctx.moveTo(xz, T); ctx.lineTo(xz, T + ph); ctx.stroke();
  var yz = my(0);
  ctx.beginPath(); ctx.moveTo(L, yz); ctx.lineTo(L + pw, yz); ctx.stroke();
  // 象限标注
  ctx.font = '10.5px ' + FONT; ctx.fillStyle = 'rgba(130,152,190,0.55)';
  if(isScore){
    ctx.textAlign = 'left'; ctx.fillText('模型低分位', L + 8, T + 15);
    ctx.textAlign = 'right'; ctx.fillText('模型高分位（Q5 在右侧 20%）', L + pw - 8, T + 15);
  } else {
    ctx.textAlign = 'left'; ctx.fillText('低动量 · 高波动', L + 8, T + 15);
    ctx.textAlign = 'right'; ctx.fillText('高动量 · 高波动', L + pw - 8, T + 15);
    ctx.textAlign = 'left'; ctx.fillText('低动量 · 低波动', L + 8, T + ph - 8);
    ctx.textAlign = 'right'; ctx.fillText('高动量 · 低波动', L + pw - 8, T + ph - 8);
  }
  // 轴标题
  ctx.fillStyle = '#8ea0bf'; ctx.font = '11.5px ' + FONT; ctx.textAlign = 'center';
  ctx.fillText(isScore ? 'Ridge 模型得分分位（0 → 100，越高越靠前）' : '6-1 月动量（中性化 z）', L + pw / 2, h - 9);
  ctx.textAlign = 'left'; ctx.fillStyle = '#7386a8'; ctx.font = '10.5px ' + FONT;
  ctx.fillText('纵轴：60 日波动（z）', 6, 12);

  var fx0 = DATA.fx[k0], fx1 = DATA.fx[k1], fy0 = DATA.fy[k0], fy1 = DATA.fy[k1];
  var r0 = DATA.ret[k0], r1 = DATA.ret[k1], p0 = DATA.pct[k0], p1 = DATA.pct[k1];
  var cx = 0, cy = 0;
  for(var i = 0; i < NS; i++){
    var yv = iv(fy0, fy1, i, e);
    if(yv === null){ px[i] = -999; continue; }
    var xv = isScore ? iv(p0, p1, i, e) : iv(fx0, fx1, i, e);
    if(xv === null){ px[i] = -999; continue; }
    cx = mx(xv); cy = my(yv);
    px[i] = cx; py[i] = cy;
    var rr = DATA.r[i];
    ctx.beginPath(); ctx.arc(cx, cy, rr, 0, 6.2832);
    ctx.fillStyle = colFor(iv(r0, r1, i, e));
    ctx.globalAlpha = 0.9; ctx.fill();
  }
  ctx.globalAlpha = 1;

  function ringSet(list, alpha){
    if(alpha <= 0.01) return;
    ctx.strokeStyle = 'rgba(255,209,102,' + alpha.toFixed(3) + ')';
    ctx.lineWidth = 1.5;
    for(var q = 0; q < list.length; q++){
      var ii = list[q]; if(px[ii] === -999) continue;
      ctx.beginPath(); ctx.arc(px[ii], py[ii], DATA.r[ii] + 3.0, 0, 6.2832); ctx.stroke();
    }
  }
  if(k0 >= ST){
    if(k1 > k0){ ringSet(DATA.q5[k0], 1 - e); ringSet(DATA.q5[k1], e); }
    else ringSet(DATA.q5[k0], 1);
  }
  if(hoverI >= 0 && px[hoverI] !== -999){
    ctx.strokeStyle = 'rgba(255,255,255,0.95)'; ctx.lineWidth = 1.6;
    ctx.beginPath(); ctx.arc(px[hoverI], py[hoverI], DATA.r[hoverI] + 5, 0, 6.2832); ctx.stroke();
  }
  if(isScore && k0 < ST){
    ctx.fillStyle = 'rgba(143,161,192,0.9)'; ctx.font = '13px ' + FONT; ctx.textAlign = 'center';
    ctx.fillText('暖场期没有模型得分：样本外从 2019-01 开始', L + pw / 2, T + ph / 2);
  }
}

/* ---------------- 净值 ---------------- */
function drawEq(k0, k1, e){
  var ctx = C.eq, w = W.eq[0], h = W.eq[1];
  ctx.clearRect(0, 0, w, h);
  var L = 34, R = 50, T = 10, B = 22;
  var pw = w - L - R, ph = h - T - B;
  if(k0 < ST){
    ctx.fillStyle = '#7f92b3'; ctx.font = '12.5px ' + FONT; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText('训练期：前 12 个月滚动训练，不产生预测；样本外从 2019-01 开始', w / 2, h / 2); ctx.textBaseline = 'alphabetic'; return;
  }
  var nTot = DATA.eq.ridge.length, nCur = k0 - ST + 1;
  var xAt = function(t){ return L + t / (nTot - 1) * pw; };
  var yMin = 0.8, yMax = 6.8;
  var yAt = function(v){ return T + ph * (1 - (v - yMin) / (yMax - yMin)); };
  ctx.font = '10.5px ' + FONT; ctx.fillStyle = '#7386a8'; ctx.textAlign = 'right';
  var gl = [1, 2, 4, 6];
  for(var g = 0; g < gl.length; g++){ var yy = yAt(gl[g]); ctx.strokeStyle = 'rgba(70,95,140,0.22)'; ctx.beginPath(); ctx.moveTo(L, yy); ctx.lineTo(L + pw, yy); ctx.stroke(); ctx.fillText(gl[g] + '×', L - 6, yy + 3.5); }
  ctx.textAlign = 'center'; ctx.fillStyle = '#6f82a4';
  for(var t = 0; t < nTot; t++){ var mm = DATA.months[ST + t]; if(mm.slice(5) === '01'){ ctx.fillText(mm.slice(0, 4), xAt(t), h - 6); } }

  function line(vals, color, width, dash, alpha){
    ctx.save(); ctx.globalAlpha = alpha; ctx.strokeStyle = color; ctx.lineWidth = width; ctx.lineJoin = 'round'; ctx.lineCap = 'round';
    if(dash) ctx.setLineDash(dash);
    ctx.beginPath();
    for(var t2 = 0; t2 < nCur; t2++){ var y2 = yAt(vals[t2]); if(t2 === 0) ctx.moveTo(xAt(t2), y2); else ctx.lineTo(xAt(t2), y2); }
    if(k1 > k0 && nCur < nTot){ ctx.lineTo(xAt(nCur - 1) + (xAt(nCur) - xAt(nCur - 1)) * e, yAt(lerp(vals[nCur - 1], vals[nCur], e))); }
    ctx.stroke(); ctx.restore();
  }
  line(DATA.eq.ew, '#8fa3c8', 1.5, [5, 4], 0.95);
  line(DATA.eq.hgb, '#5eead4', 1.6, null, 0.95);
  line(DATA.eq.ridge, '#ffd166', 2.2, null, 1);

  var ends = [
    {name: 'Ridge', v: DATA.eq.ridge[nCur - 1], c: '#ffd166'},
    {name: 'HGB', v: DATA.eq.hgb[nCur - 1], c: '#5eead4'},
    {name: 'EW', v: DATA.eq.ew[nCur - 1], c: '#a9b8d4'}
  ];
  ends.sort(function(a, b){ return b.v - a.v; });
  var lastY = -1e9;
  for(var q = 0; q < ends.length; q++){
    var ey = yAt(ends[q].v); if(ey < lastY + 13) ey = lastY + 13; if(ey > T + ph - 2) ey = T + ph - 2; lastY = ey;
    ctx.fillStyle = ends[q].c; ctx.textAlign = 'left'; ctx.font = '600 11px ' + FONT;
    ctx.fillText(ends[q].v.toFixed(2) + '×', L + pw + 6, ey + 3.5);
  }
  // 当前点的圆点
  var er = DATA.eq.ridge[nCur - 1];
  var ex = xAt(nCur - 1) + ((k1 > k0 && nCur < nTot) ? (xAt(nCur) - xAt(nCur - 1)) * e : 0);
  ctx.fillStyle = '#ffd166'; ctx.beginPath(); ctx.arc(ex, yAt(er), 3, 0, 6.2832); ctx.fill();
}

/* ---------------- 月度 IC ---------------- */
function drawIC(k0, k1, e){
  var ctx = C.ic, w = W.ic[0], h = W.ic[1];
  ctx.clearRect(0, 0, w, h);
  var L = 36, R = 40, T = 12, B = 20;
  var pw = w - L - R, ph = h - T - B;
  if(k0 < ST){
    ctx.fillStyle = '#7f92b3'; ctx.font = '12px ' + FONT; ctx.textAlign = 'center';
    ctx.fillText('样本外从 2019-01 开始', w / 2, h / 2 + 4); return;
  }
  var nTot = DATA.ic.ridge.length, nCur = k0 - ST + 1;
  var ic = DATA.ic.ridge, cum = DATA.ic.cumR;
  var y0 = T + ph / 2, ymax = 0.34;
  var yIC = function(v){ return y0 - clamp(v, -ymax, ymax) / ymax * (ph / 2); };
  var step = pw / nTot;
  ctx.font = '10px ' + FONT; ctx.fillStyle = '#7386a8'; ctx.textAlign = 'right';
  var gs = [0.2, 0, -0.2];
  for(var g = 0; g < gs.length; g++){ var yy = yIC(gs[g]); ctx.strokeStyle = gs[g] === 0 ? 'rgba(150,175,220,0.28)' : 'rgba(70,95,140,0.2)'; ctx.beginPath(); ctx.moveTo(L, yy); ctx.lineTo(L + pw, yy); ctx.stroke(); ctx.fillText(gs[g] > 0 ? '+0.2' : gs[g] < 0 ? '-0.2' : '0', L - 5, yy + 3.5); }

  function bar(t, scale){
    var v = ic[t]; if(v === null || v === undefined) return;
    var x = L + (t + 0.5) * step, bw = Math.max(1.5, step * 0.62);
    var yv = yIC(v * scale === 0 ? 0 : v * scale);
    var top = Math.min(y0, yv), hh = Math.abs(yv - y0);
    ctx.fillStyle = v >= 0 ? 'rgba(255,107,122,0.86)' : 'rgba(46,196,160,0.86)';
    ctx.fillRect(x - bw / 2, top, bw, Math.max(0.6, hh));
  }
  for(var t = 0; t < nCur; t++) bar(t, 1);
  if(k1 > k0 && nCur < nTot) bar(nCur, e);

  // 累计 ΣIC 线（右轴）
  var cMin = Math.min(0, Math.min.apply(null, cum)), cMax = Math.max(0.05, Math.max.apply(null, cum));
  var cTop = T + 8, cBot = T + ph - 8;
  var yCum = function(v){ return cBot - (v - cMin) / (cMax - cMin) * (cBot - cTop); };
  ctx.strokeStyle = 'rgba(219,229,245,0.95)'; ctx.lineWidth = 1.8; ctx.lineJoin = 'round';
  ctx.beginPath();
  for(var c = 0; c < nCur; c++){ var yc = yCum(cum[c]); if(c === 0) ctx.moveTo(xAtC(c), yc); else ctx.lineTo(xAtC(c), yc); }
  function xAtC(t){ return L + (t + 0.5) * step; }
  if(k1 > k0 && nCur < nTot){
    var nx = xAtC(nCur - 1) + (xAtC(nCur) - xAtC(nCur - 1)) * e;
    ctx.lineTo(nx, yCum(lerp(cum[nCur - 1], cum[nCur], e)));
  }
  ctx.stroke();
  ctx.fillStyle = '#dbe5f5'; ctx.beginPath(); ctx.arc(xAtC(nCur - 1), yCum(cum[nCur - 1]), 2.6, 0, 6.2832); ctx.fill();
  ctx.font = '10px ' + FONT; ctx.fillStyle = '#aab8d4'; ctx.textAlign = 'left';
  ctx.fillText((cum[nCur - 1] >= 0 ? '+' : '') + cum[nCur - 1].toFixed(2), L + pw + 4, yCum(cum[nCur - 1]) + 3.5);
  ctx.fillStyle = '#6f82a4'; ctx.fillText('ΣIC', L + pw + 4, T + 2);
}

/* ---------------- 因子风向 ---------------- */
function drawFic(k0, k1, e){
  var ctx = C.fic, w = W.fic[0], h = W.fic[1];
  ctx.clearRect(0, 0, w, h);
  var L = 94, R = 14, T = 4, B = 4;
  var rowH = (h - T - B) / NF;
  var pw = w - L - R, cx = L + pw / 2, xmax = 0.20;
  var a = DATA.fic[k0], b = DATA.fic[k1];
  ctx.strokeStyle = 'rgba(150,175,220,0.3)'; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(cx, T); ctx.lineTo(cx, h - B); ctx.stroke();
  for(var j = 0; j < NF; j++){
    var y = T + j * rowH + rowH / 2;
    var v0 = a[j], v1 = b[j];
    var v;
    if(v0 === null || v0 === undefined) v = (v1 === null || v1 === undefined) ? null : v1;
    else if(v1 === null || v1 === undefined) v = v0;
    else v = v0 + (v1 - v0) * e;
    ctx.font = '11px ' + FONT; ctx.textBaseline = 'middle'; ctx.textAlign = 'right'; ctx.fillStyle = '#a9b9d4';
    ctx.fillText(DATA.factors[j].label, L - 8, y);
    ctx.strokeStyle = 'rgba(70,95,140,0.18)'; ctx.beginPath(); ctx.moveTo(L, y); ctx.lineTo(L + pw, y); ctx.stroke();
    if(v === null){ ctx.fillStyle = '#54658a'; ctx.textAlign = 'center'; ctx.fillText('—', cx, y); continue; }
    var vc = clamp(v, -xmax, xmax);
    var x2 = cx + vc / xmax * (pw / 2 - 22);
    ctx.fillStyle = v >= 0 ? 'rgba(255,107,122,0.92)' : 'rgba(46,196,160,0.92)';
    var xa = Math.min(cx, x2), ww = Math.abs(x2 - cx);
    ctx.fillRect(xa, y - 5, Math.max(1.5, ww), 10);
    ctx.font = '10px ' + FONT; ctx.fillStyle = '#e6edf9';
    if(v >= 0){ ctx.textAlign = 'right'; ctx.fillText(fmtIC(v), L + pw - 5, y); }
    else { ctx.textAlign = 'left'; ctx.fillText(fmtIC(v), L + 5, y); }
  }
  ctx.textBaseline = 'alphabetic';
}

/* ---------------- DOM ---------------- */
function setVal(id, text, dir){
  var el = $(id); el.textContent = text;
  el.className = 'v ' + (dir === null ? 'neutral' : dir > 0 ? 'up' : dir < 0 ? 'down' : 'neutral');
}
function setK(k0){
  var s = DATA.stats;
  $('kMonth').textContent = DATA.months[k0];
  $('mBig').textContent = DATA.months[k0];
  $('mSub').textContent = k0 < ST ? '暖场 · 第 ' + (k0 + 1) + ' 个月（训练窗口滚动，不产生样本外预测）' : '样本外第 ' + (k0 - ST + 1) + ' 个月 · 月末调仓';
  $('mlabel').textContent = DATA.months[k0];
  setVal('kMed', fmtPct(s.med[k0]), s.med[k0]);
  setVal('kUp', Math.round(s.up[k0] * 100) + '%', s.up[k0] - 0.5);
  setVal('kStd', s.std[k0].toFixed(2) + '%', null);
  if(s.icR[k0] === null || s.icR[k0] === undefined){ $('kIC').textContent = '—'; $('kIC').className = 'v neutral'; }
  else setVal('kIC', fmtIC(s.icR[k0]), s.icR[k0]);
  if(s.qR[k0] === null || s.qR[k0] === undefined){ $('kQ').textContent = '—'; $('kQ').className = 'v neutral'; }
  else setVal('kQ', fmtPct(s.qR[k0]), s.qR[k0]);
  if(k0 >= ST){
    $('q5info').innerHTML = '模型选中 <b>' + DATA.q5[k0].length + '</b> 只 / 有效 ' + DATA.nValid[k0] + ' 只<br>得分前 20% 等权 · 圆环为持仓';
  } else {
    $('q5info').innerHTML = '暖场：因子面板滚动中<br>2019-01 起模型开始每月末打分';
  }
  var cap = '', act = -1;
  for(var i = 0; i < DATA.annotations.length; i++){ if(DATA.annotations[i].k <= k0){ cap = '<b>' + DATA.annotations[i].t + '</b>' + DATA.annotations[i].text; act = i; } }
  $('caption').innerHTML = cap;
  for(var j = 0; j < noteEls.length; j++){
    noteEls[j].className = DATA.annotations[j].k <= k0 ? (j === act ? 'active' : 'done') : '';
  }
}
function updatePlayBtn(){
  var b = $('play');
  if(playing) b.textContent = '⏸ 暂停';
  else b.textContent = (pos >= N - 1 - 1e-6) ? '↺ 重播' : '▶ 播放';
}
function togglePlay(){
  if(!playing){ if(pos >= N - 1 - 1e-6) pos = 0; playing = true; }
  else playing = false;
  updatePlayBtn();
}
function setSpeed(sp){
  speed = sp;
  var bs = document.querySelectorAll('.controls .sp button');
  for(var i = 0; i < bs.length; i++) bs[i].className = (parseFloat(bs[i].dataset.sp) === sp) ? 'on' : '';
}
function setMode(m){
  mode = m;
  $('mFactor').className = (m === 'factor') ? 'on' : '';
  $('mScore').className = (m === 'score') ? 'on' : '';
}

/* ---------------- 悬停 ---------------- */
function tipHTML(i, k){
  var fx = DATA.fx[k][i], fy = DATA.fy[k][i], pc = DATA.pct[k][i], rt = DATA.ret[k][i];
  var inQ = (k >= ST) && Q5SET[k].has(i);
  var cls = (rt === null || rt === undefined) ? '' : (rt > 0 ? 'up' : rt < 0 ? 'down' : '');
  return '<div><b>' + DATA.names[i] + '</b> <span class="u">' + DATA.codes[i] + '</span></div>' +
    '<div><span class="k">6-1 动量 z</span>' + (fx === null || fx === undefined ? '—' : fx.toFixed(2)) + '</div>' +
    '<div><span class="k">60 日波动 z</span>' + (fy === null || fy === undefined ? '—' : fy.toFixed(2)) + '</div>' +
    '<div><span class="k">模型得分分位</span>' + (pc === null || pc === undefined ? '—' : pc + ' / 100') + '</div>' +
    '<div><span class="k">次月实际收益</span><span class="' + cls + '">' + (rt === null || rt === undefined ? '—' : fmtPct(rt)) + '</span></div>' +
    '<div><span class="k">Ridge Q5</span>' + (k < ST ? '尚未开始' : (inQ ? '<span style="color:#ffd166">选中</span>' : '未选中')) + '</div>';
}
function onMove(ev){
  var rect = ev.target.getBoundingClientRect();
  mouse.x = ev.clientX - rect.left; mouse.y = ev.clientY - rect.top;
  var best = -1, bd = 81; // 9px
  for(var i = 0; i < NS; i++){
    if(px[i] === -999) continue;
    var dx = px[i] - mouse.x, dy = py[i] - mouse.y, d2 = dx * dx + dy * dy;
    if(d2 < bd){ bd = d2; best = i; }
  }
  hoverI = best;
  var tip = $('tip');
  if(best < 0){ tip.style.display = 'none'; return; }
  tip.innerHTML = tipHTML(best, Math.max(0, lastK));
  tip.style.display = 'block';
  var lx = mouse.x + 16; if(lx > W.map[0] - 200) lx = mouse.x - 205; if(lx < 4) lx = 4;
  var ly = mouse.y + 12; if(ly > W.map[1] - 150) ly = mouse.y - 140; if(ly < 4) ly = 4;
  tip.style.left = lx + 'px'; tip.style.top = ly + 'px';
}

/* ---------------- 主循环 ---------------- */
function frame(ts){
  if(!lastT) lastT = ts;
  var dt = Math.min(120, ts - lastT); lastT = ts;
  if(playing){
    pos += (dt / HOLD) * speed;
    if(pos >= N - 1){ pos = N - 1; playing = false; updatePlayBtn(); }
    $('slider').value = pos.toFixed(2);
  }
  var k0 = Math.floor(pos + 1e-9), k1 = Math.min(N - 1, k0 + 1), f = pos - k0;
  var e = (k1 > k0) ? smooth(clamp((f - 0.4) / 0.6, 0, 1)) : 0;
  drawMap(k0, k1, e);
  drawEq(k0, k1, e);
  drawIC(k0, k1, e);
  drawFic(k0, k1, e);
  if(k0 !== lastK){
    lastK = k0; setK(k0);
    if(hoverI >= 0){ $('tip').innerHTML = tipHTML(hoverI, k0); }
  }
  requestAnimationFrame(frame);
}

function readHash(){
  var h = location.hash || '';
  var m = /m=([0-9.]+)/.exec(h); if(m) pos = clamp(parseFloat(m[1]), 0, N - 1);
  if(/pause=1/.test(h)) playing = false;
  var s = /sp=([0-9.]+)/.exec(h); if(s) setSpeed(parseFloat(s[1]));
  var md = /mode=([a-z]+)/.exec(h); if(md) setMode(md[1] === 'score' ? 'score' : 'factor');
  if(/play=1/.test(h)) playing = true;
}

function init(){
  layout();
  var ol = $('notelist');
  for(var i = 0; i < DATA.annotations.length; i++){
    var a = DATA.annotations[i], li = document.createElement('li');
    li.innerHTML = '<span class="m">' + a.t + '</span><span><b>' + a.title + '</b> — ' + a.text + '</span>';
    ol.appendChild(li); noteEls.push(li);
  }
  $('slider').max = String(N - 1);
  readHash();
  updatePlayBtn();
  $('play').addEventListener('click', togglePlay);
  $('slider').addEventListener('input', function(){ pos = parseFloat(this.value); lastK = -1; if(pos >= N - 1){ playing = false; } updatePlayBtn(); });
  var spb = document.querySelectorAll('.controls .sp button');
  for(var b = 0; b < spb.length; b++){ spb[b].addEventListener('click', function(){ setSpeed(parseFloat(this.dataset.sp)); }); }
  $('mFactor').addEventListener('click', function(){ setMode('factor'); });
  $('mScore').addEventListener('click', function(){ setMode('score'); });
  $('map').addEventListener('mousemove', onMove);
  $('map').addEventListener('mouseleave', function(){ mouse.x = -1; hoverI = -1; $('tip').style.display = 'none'; });
  window.addEventListener('keydown', function(ev){
    if(ev.code === 'Space'){ ev.preventDefault(); togglePlay(); }
    else if(ev.key === 'ArrowRight' || ev.key === 'ArrowLeft'){
      playing = false; var d = ev.key === 'ArrowRight' ? 1 : -1;
      pos = clamp(Math.round(pos) + d, 0, N - 1); $('slider').value = pos.toFixed(2); updatePlayBtn();
    }
  });
  if(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches && !/play=1/.test(location.hash)){ playing = false; updatePlayBtn(); }
  requestAnimationFrame(frame);
}
init();
})();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
