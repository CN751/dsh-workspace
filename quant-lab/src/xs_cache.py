"""缓存 xs2 的月度因子面板（中性化后）到 data/xs2_cache.pkl，供 xs3 / 摩擦实验复用。

运行：python src/xs_cache.py   （约 5-6 分钟；已存在且未加 --force 时直接跳过）
"""
import os
import pickle
import sys
import time

import pandas as pd

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "src"))

from src.cross_section2 import build_features, load_panel, neutralise  # noqa: E402

CACHE = os.path.join(HERE, "data", "xs2_cache.pkl")


def build_cache(force=False):
    if os.path.exists(CACHE) and not force:
        print("cache exists:", CACHE)
        return CACHE
    t0 = time.time()
    close, volume, mktcap, industries = load_panel()
    rows, targets, _ = build_features(close, volume, mktcap, industries)
    print(f"features built {len(rows)} months in {time.time() - t0:.0f}s", flush=True)
    months, feats, tgt = [], [], []
    for (end, f), (_, t) in zip(rows, targets):
        if end < pd.Timestamp("2018-01-01"):
            continue
        if f is None or t is None or t.notna().sum() < 30:
            continue
        months.append(end)
        feats.append(neutralise(f, mktcap, industries).astype("float32"))
        tgt.append(t.astype("float32"))
    with open(CACHE, "wb") as fh:
        pickle.dump({"months": months, "feats": feats, "tgt": tgt}, fh, protocol=4)
    print(f"cached {len(months)} usable months -> {CACHE} in {time.time() - t0:.0f}s", flush=True)
    return CACHE


if __name__ == "__main__":
    build_cache(force="--force" in sys.argv)
