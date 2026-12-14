"""目标二：升级研究型截面模型（全市场、中性化、多模型、多段验证）。

数据：data/full_prices.csv（雪球前复权）、data/full_universe.csv、data/full_industries.csv。
方法：月度截面；因子先 winsor(2.5%) + 截面 z-score，再对「行业哑变量 + log 市值」做 OLS 残差化；
模型在残差化因子上训练：Ridge(α=30)、手写梯度提升树（depth=2, 25 棵）、等权打分。
完全样本外：扩展窗口，每次只用 t 月之前的月份训练。
"""
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data")

FACTORS = [
    "mom12_1", "mom6_1", "rev1m", "rev1w", "vol20", "vol60", "volratio",
    "rsi14", "ma_gap", "beta252", "skew60", "max20", "illiq", "ind_mom",
]


def _winsor(s, limit=0.025):
    return s.clip(s.quantile(limit), s.quantile(1 - limit))


def _z(s):
    sd = s.std()
    if not np.isfinite(sd) or sd == 0:
        return pd.Series(0.0, index=s.index)
    return (s - s.mean()) / sd


def rsi(close, n=14):
    out = pd.Series(index=close.index, dtype=float)
    vals = close.values
    prev = vals[0]
    rows = []
    avg_gain = avg_loss = 0.0
    for i in range(1, len(vals)):
        ch = vals[i] - prev
        prev = vals[i]
        gain, loss = max(ch, 0.0), max(-ch, 0.0)
        if i <= n:
            avg_gain += gain
            avg_loss += loss
            rows.append(np.nan)
        else:
            avg_gain = (avg_gain * (n - 1) + gain) / n
            avg_loss = (avg_loss * (n - 1) + loss) / n
            rows.append(100.0 if avg_loss == 0 else 100 - 100 / (1 + avg_gain / avg_loss))
    out.iloc[1:] = rows
    return out


def _ols_residual(y, X):
    # X 含常数项列（第一列）
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return y - X @ beta


def neutralise(frame, mktcap, industries):
    """frame: 行=股票，列=因子（已 winsor+z），index=code。返回残差化后的 z（对行业+市值）。"""
    codes = frame.index
    logcap = np.log(mktcap.reindex(codes).clip(lower=1e6).fillna(mktcap.median()))
    zcap = (logcap - logcap.mean()) / (logcap.std() or 1)
    ind = industries.reindex(codes).fillna("其他")
    dummies = pd.get_dummies(ind, drop_first=True).astype(float)
    X = np.column_stack([np.ones(len(codes)), zcap.values, dummies.values])
    out = {}
    for col in frame.columns:
        y = frame[col].values.astype(float)
        ok = np.isfinite(y)
        res = np.full(len(y), np.nan)
        if ok.sum() > 30 and X.shape[1] < ok.sum():
            res[ok] = _ols_residual(y[ok], X[ok])
        out[col] = pd.Series(res, index=codes)
    z = pd.DataFrame(out)
    return z.apply(_z)


# ---------------- 手写梯度提升树（numpy，无 sklearn） ----------------

def _best_split(X, y):
    n, p = X.shape
    total = y.mean()
    sst = float(((y - total) ** 2).sum())
    best = (None, None, 0.0)
    for j in range(p):
        col = X[:, j]
        order = np.argsort(col)
        xs, ys = col[order], y[order]
        csum = np.cumsum(ys)
        csum2 = np.cumsum(ys ** 2)
        ln = np.arange(1, n, dtype=float)
        rn = n - ln
        ls = csum[:-1]
        rs = csum[-1] - csum[:-1]
        lq = csum2[:-1]
        rq = csum2[-1] - csum2[:-1]
        sse = (lq - ls ** 2 / ln) + (rq - rs ** 2 / rn)
        k = int(np.argmin(sse))
        if xs[k] >= xs[k + 1]:
            continue
        gain = sst - sse[k]
        if gain > best[2]:
            best = (j, 0.5 * (xs[k] + xs[k + 1]), gain)
    return best


def _tree(X, y, depth, min_leaf):
    if depth == 0 or len(y) < 2 * min_leaf:
        return ("leaf", float(y.mean()))
    j, thr, _ = _best_split(X, y)
    if j is None:
        return ("leaf", float(y.mean()))
    mask = X[:, j] <= thr
    if mask.sum() < min_leaf or (~mask).sum() < min_leaf:
        return ("leaf", float(y.mean()))
    return ("node", j, thr, _tree(X[mask], y[mask], depth - 1, min_leaf),
            _tree(X[~mask], y[~mask], depth - 1, min_leaf))


def _tree_predict(tree, X):
    out = np.empty(len(X))
    for i, x in enumerate(X):
        node = tree
        while node[0] == "node":
            node = node[3] if x[node[1]] <= node[2] else node[4]
        out[i] = node[1]
    return out


def gbdt_fit(X, y, n_trees=25, lr=0.08, depth=2, min_leaf=200):
    base = float(y.mean())
    pred = np.full(len(y), base)
    trees = []
    for _ in range(n_trees):
        resid = y - pred
        t = _tree(X, resid, depth, min_leaf)
        trees.append(t)
        pred += lr * _tree_predict(t, X)
    return base, trees, lr


def gbdt_predict(model, X):
    base, trees, lr = model
    out = np.full(len(X), base)
    for t in trees:
        out += lr * _tree_predict(t, X)
    return out


# ---------------- 数据与因子 ----------------

def load_panel(prices_path=None):
    prices_path = prices_path or os.path.join(DATA, "full_prices.csv")
    df = pd.read_csv(prices_path, dtype={"code": str})
    df["date"] = pd.to_datetime(df["date"])
    df = df.drop_duplicates(["date", "code"]).sort_values(["code", "date"])
    close = df.pivot(index="date", columns="code", values="close").sort_index()
    volume = df.pivot(index="date", columns="code", values="volume").sort_index()
    if os.path.exists(os.path.join(DATA, "xq_industries.csv")):
        ind = pd.read_csv(os.path.join(DATA, "xq_industries.csv"), dtype={"code": str})
        ind = ind[ind["industry"].notna() & (ind["industry"].astype(str) != "")]
        industries = ind.set_index("code")["industry"]
        vc = industries.value_counts()
        industries = industries.where(industries.map(vc) >= 5, "其他")
    elif os.path.exists(os.path.join(DATA, "full_industries.csv")):
        ind = pd.read_csv(os.path.join(DATA, "full_industries.csv"), dtype={"code": str})
        industries = ind.set_index("code")["industry"]
    else:
        industries = pd.Series(dtype=object)
    uni = pd.read_csv(os.path.join(DATA, "full_universe.csv"), dtype={"code": str})
    mktcap = uni.set_index("code")["mktcap"]
    return close, volume, mktcap, industries


def build_features(close, volume, mktcap, industries):
    ret = close.pct_change(fill_method=None)
    ends = pd.DatetimeIndex(pd.Series(close.index, index=close.index)
                            .groupby(close.index.to_period("M")).max().values)
    codes = close.columns
    rows = []
    ind_mom = None
    for end in ends:
        hist = close.loc[:end]
        if len(hist) < 252:
            continue
        px = hist.iloc[-1]
        r = ret.loc[:end]
        f = pd.DataFrame(index=codes)
        f["mom12_1"] = px / hist.iloc[-252] - 1.0
        f["mom6_1"] = px / hist.iloc[-126] - 1.0
        f["rev1m"] = px / hist.iloc[-21] - 1.0
        f["rev1w"] = px / hist.iloc[-6] - 1.0
        f["vol20"] = r.iloc[-20:].std()
        f["vol60"] = r.iloc[-60:].std()
        v60 = volume.loc[:end].iloc[-60:].mean()
        f["volratio"] = volume.loc[:end].iloc[-20:].mean() / v60.replace(0, np.nan)
        f["rsi14"] = hist.iloc[-300:].apply(rsi).iloc[-1]
        f["ma_gap"] = px / hist.iloc[-60:].mean() - 1.0
        f["beta252"] = r.iloc[-252:].apply(lambda s: s.cov(r.iloc[-252:].mean(axis=1)) / r.iloc[-252:].mean(axis=1).var())
        f["skew60"] = r.iloc[-60:].skew()
        f["max20"] = r.iloc[-20:].max()
        f["illiq"] = (r.iloc[-20:].abs().mean() / volume.loc[:end].iloc[-20:].mean().replace(0, np.nan)) * 1e9
        f["size"] = np.log(mktcap.reindex(codes).clip(lower=1e6))
        # 行业相对动量
        ind = industries.reindex(codes).fillna("其他")
        mom = f["mom12_1"]
        grp = mom.groupby(ind)
        f["ind_mom"] = mom - grp.transform("median")
        f = f.replace([np.inf, -np.inf], np.nan)
        f = f.apply(lambda s: _z(_winsor(s.dropna())).reindex(codes))
        if ind_mom is None:
            ind_mom = ind
        rows.append((end, f))
    # 目标：下一个截面月的收益
    targets = []
    for k, (end, _) in enumerate(rows):
        nxt = rows[k + 1][0] if k + 1 < len(rows) else None
        if nxt is None:
            targets.append((end, pd.Series(np.nan, index=codes)))
            continue
        t = close.loc[nxt] / close.loc[end] - 1.0
        targets.append((end, t))
    return rows, targets, ind_mom
