# -*- coding: utf-8 -*-
"""把 xs2/xs3 的 95 个样本外预测月与摩擦回测的 94 个完整持有月对齐。

背景：
  - 月度因子面板的最后一个可用预测月是 2026-11-30；它的「次月收益」在数据里
    只能取到数据末日 2026-12-14（2026-12-01 至 12-14，共 10 个交易日），是一个部分月。
    所以 xs2 / xs3 / 数据动画是 95 个预测月（2019-01 至 2026-11），其中第 95 个月是部分月。
  - 仓位级摩擦回测（run_frictions.py）只统计已经完整平仓的 94 个持有月
    （2019-02 至 2026-11 的月度收益，对应信号月 2019-01 至 2026-10），
    第 95 个信号（2026-11-30）需等到下一个完整月末才能结算，因此不在 94 个月内。

本脚本用与 run_xs3 完全相同的评估逻辑，分别计算：
  - w95：95 个预测月（原报告口径，含部分月）
  - w94：剔除第 95 个部分月后的 94 个完整月（与摩擦回测同区间）
输出 output/window_alignment.json，供网站 build_site.py 与报告口径说明引用。

运行：set PYTHONPATH=.libs && python src/window_alignment.py
"""
import json
import os
import pickle
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "src"))
sys.path.insert(0, os.path.join(HERE, ".libs"))

import run_xs3                                     # noqa: E402
from run_xs2 import perf, spearman, _z             # noqa: E402

OUT = os.path.join(HERE, "output")
MODELS = ["ridge_fix", "ridge_cv", "hgb_fix", "hgb_cv", "ens"]
LABELS = {"ridge_fix": "Ridge 固定 α=30", "ridge_cv": "Ridge 净化 CV 选 α",
          "hgb_fix": "HGB 固定参数", "hgb_cv": "HGB 每 12 月 CV 选参", "ens": "集成（Ridge CV + HGB CV）"}


def eval_window(store, months, data, keep_cutoff=None):
    ends = [e for e in sorted(store) if keep_cutoff is None or e <= keep_cutoff]
    ics, hits, yz, pz, rets, nets, prev = [], [], [], [], [], [], None
    for end in ends:
        k = months.index(end)
        t, codes = data[k][3], data[k][1]
        y = pd.Series(t, index=codes)
        p = store[end]
        common = p.index.intersection(y.index)
        yv = y.reindex(common).to_numpy(float)
        pv = p.reindex(common).to_numpy(float)
        ics.append(spearman(pv, yv))
        hits.append(float(np.mean((pv - np.median(pv)) * (yv - np.median(yv)) > 0)))
        yz.append(_z(yv))
        pz.append(_z(pv))
        n = len(common)
        kk = max(1, int(n * 0.2))
        w = pd.Series(0.0, index=common)
        w.iloc[np.argsort(pv)[::-1][:kk]] = 1.0 / kk
        if prev is None:
            prev = pd.Series(0.0, index=pd.Index([], dtype=object))
        idx = w.index.union(prev.index)
        turnover = float(np.abs(w.reindex(idx, fill_value=0) - prev.reindex(idx, fill_value=0)).sum())
        gross = float(np.sum(w * yv))
        nets.append(gross - run_xs3.COST * turnover)
        prev = w
    ics = np.array(ics)
    mean, sd = float(np.nanmean(ics)), float(np.nanstd(ics))
    ir = mean / sd if sd > 0 else float("nan")
    p = perf(np.array(nets), "Q5")
    r2 = float(np.corrcoef(np.concatenate(yz), np.concatenate(pz))[0, 1] ** 2)
    return {"months": len(ends), "first": str(ends[0].date()), "last": str(ends[-1].date()),
            "ic": {"mean": mean, "std": sd, "ir": ir, "t": ir * np.sqrt(len(ics)), "hit": float(np.nanmean(hits))},
            "perf": p, "r2": r2, "eq_final": float(np.prod(1 + np.array(nets))),
            "last_net": float(nets[-1])}


def ew_window(months, data, keep_cutoff=None):
    ends = [e for e in months if e >= pd.Timestamp("2019-01-01") and (keep_cutoff is None or e <= keep_cutoff)]
    rets = []
    for end in ends:
        k = months.index(end)
        rets.append(float(np.mean(data[k][3])))
    return {"months": len(ends), "first": str(ends[0].date()), "last": str(ends[-1].date()),
            "perf": perf(np.array(rets), "等权 800 只"), "last_ret": float(rets[-1])}


def main():
    months, data = run_xs3.load_cache()
    with open(os.path.join(HERE, "data", "xs3_preds.pkl"), "rb") as fh:
        preds = pickle.load(fh)["preds"]
    cutoff = months[-2]  # 最后一个完整持有月对应的信号月 = 2026-10-30
    out = {"cutoff_signal": str(cutoff.date()), "cutoff_return_end": str(months[-1].date()),
           "note": "w95 含第 95 个预测月（信号 2026-11-30，次月收益仅取到数据末日 2026-12-14，为部分月）；"
                   "w94 剔除该部分月，与 frictions 的 94 个完整持有月同区间。"}
    for tag, cut in (("w95", None), ("w94", cutoff)):
        res = {}
        for name in MODELS:
            store = {pd.Timestamp(k): v for k, v in preds[name].items()}
            r = eval_window(store, months, data, cut)
            res[name] = r
            print(tag, name, "IC %+.4f t %+.2f cagr %.2f%% sharpe %.2f mdd %.1f%% eq %.3fx last %+.2f%%" % (
                r["ic"]["mean"], r["ic"]["t"], r["perf"]["cagr"] * 100, r["perf"]["sharpe"],
                r["perf"]["mdd"] * 100, r["eq_final"], r["last_net"] * 100))
        ew = ew_window(months, data, cut)
        print(tag, "ew", "cagr %.2f%% sharpe %.2f mdd %.1f%% eq %.3fx last %+.2f%%" % (
            ew["perf"]["cagr"] * 100, ew["perf"]["sharpe"], ew["perf"]["mdd"] * 100,
            float(np.prod(1 + np.array([ew["last_ret"]]))) if False else ew["perf"]["total"] + 1, ew["last_ret"] * 100))
        out[tag] = {"models": res, "ew": ew}
    out["labels"] = LABELS
    with open(os.path.join(OUT, "window_alignment.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    print("saved ->", os.path.join(OUT, "window_alignment.json"))


if __name__ == "__main__":
    main()
