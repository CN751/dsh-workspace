"""Cross-sectional multi-factor model on a monthly grid.

Factors (raw, computed at month-end t using data up to t):
  mom12_1  12-1 month momentum      rev1m   1-month reversal
  vol60    60-day return volatility  volratio 20d / 120d volume
  rsi14    14-day RSI                ma_gap  close / 60d MA - 1
  beta252  252-day beta vs 沪深300

Each month: winsorize 2.5%/97.5% and z-score across stocks; a ridge regression
fitted on all past stock-months maps factors to a composite score; the top
quintile is held for the next month. Costs 10 bp per side on turnover.

Everything is walk-forward: a month is only predicted with data available before
its own month-end.
"""
import numpy as np
import pandas as pd

from . import models

FACTORS = ["mom12_1", "rev1m", "vol60", "volratio", "rsi14", "ma_gap", "beta252"]
FACTOR_CN = {
    "mom12_1": "12-1月动量",
    "rev1m": "1月反转",
    "vol60": "60日波动",
    "volratio": "量比20/120",
    "rsi14": "RSI14",
    "ma_gap": "均线偏离",
    "beta252": "Beta(252)",
    "model": "模型得分",
}
COST_BPS = 10.0
MIN_STOCKS = 60


def load_panel(path_prices):
    px = pd.read_csv(path_prices, parse_dates=["date"])
    close = px.pivot(index="date", columns="code", values="close").sort_index()
    volume = px.pivot(index="date", columns="code", values="volume").sort_index()
    volume = volume.reindex(index=close.index, columns=close.columns)
    return close, volume


def monthly_last_dates(close):
    idx = close.index
    return list(idx.to_series().groupby(idx.to_period("M")).max().values)


def _rsi_panel(close, n=14):
    delta = close.diff()
    up = delta.clip(lower=0).ewm(alpha=1.0 / n, adjust=False).mean()
    down = (-delta.clip(upper=0)).ewm(alpha=1.0 / n, adjust=False).mean()
    rs = up / down.replace(0.0, np.nan)
    return 100.0 - 100.0 / (1.0 + rs)


def factor_panels(close, volume, bench_ret):
    ret = close.pct_change(fill_method=None)
    out = {
        "mom12_1": close.shift(21) / close.shift(252) - 1.0,
        "rev1m": close / close.shift(21) - 1.0,
        "vol60": ret.rolling(60).std(),
        "volratio": volume.rolling(20).mean() / volume.rolling(120).mean(),
        "rsi14": _rsi_panel(close),
        "ma_gap": close / close.rolling(60).mean() - 1.0,
    }
    b = bench_ret.reindex(close.index)
    cov = (ret.mul(b, axis=0).rolling(252).mean()
           - ret.rolling(252).mean().mul(b.rolling(252).mean(), axis=0))
    out["beta252"] = cov.div(b.rolling(252).var(), axis=0)
    return out


def build_sections(close, panels, month_dates, keep_last=False):
    pos = {d: i for i, d in enumerate(close.index)}
    sections = []
    for k in range(len(month_dates) - 1):
        d, nd = month_dates[k], month_dates[k + 1]
        i, j = pos[d], pos[nd]
        raw = pd.DataFrame({f: panels[f].iloc[i] for f in FACTORS})
        raw = raw.dropna(how="all")
        fwd = close.iloc[j] / close.iloc[i] - 1.0
        sec = {"date": d, "next": nd, "raw": raw,
               "fwd": fwd.reindex(raw.index)}
        if sec["fwd"].notna().sum() >= MIN_STOCKS:
            sections.append(sec)
    if keep_last:
        d = month_dates[-1]
        i = pos[d]
        raw = pd.DataFrame({f: panels[f].iloc[i] for f in FACTORS}).dropna(how="all")
        if len(raw) >= MIN_STOCKS:
            sections.append({"date": d, "next": None, "raw": raw,
                             "fwd": pd.Series(np.nan, index=raw.index)})
    return sections


def zscore_row(s):
    s = s.dropna().astype(float)
    if len(s) < 30:
        return None
    lo, hi = s.quantile(0.025), s.quantile(0.975)
    s = s.clip(lo, hi)
    sd = s.std(ddof=0)
    if not np.isfinite(sd) or sd < 1e-12:
        return None
    return (s - s.mean()) / sd


def add_zscores(sections):
    for sec in sections:
        zs = {f: zscore_row(sec["raw"][f]) for f in FACTORS}
        Z = pd.DataFrame({k: v for k, v in zs.items() if v is not None})
        Z = Z.reindex(columns=FACTORS)
        sec["Z"] = Z.dropna()
    return sections


def rank_ic(a, b, min_n=30):
    df = pd.DataFrame({"a": a, "b": b}).dropna()
    if len(df) < min_n:
        return np.nan
    return float(df["a"].rank().corr(df["b"].rank()))


def ic_series(sections):
    rows, dates = {}, []
    for sec in sections:
        dates.append(sec["date"])
        for f in FACTORS:
            rows.setdefault(f, []).append(rank_ic(sec["raw"][f], sec["fwd"]))
    return pd.DataFrame(rows, index=pd.DatetimeIndex(dates))


def fit_ridge(sections, min_train=18, alpha=30.0):
    """Expanding-window ridge on pooled stock-months; returns w by refit date.

    `min_train` counts months with a usable cross-section (>= 30 stocks and all
    factors present), not raw month positions, so early empty months do not
    count as training data.
    """
    valid = ["Z" in s and len(s["Z"]) >= 30 for s in sections]
    prefix = np.cumsum(valid)
    weights, scores = {}, {}
    for k, sec in enumerate(sections):
        if not valid[k]:
            continue
        if prefix[k] - 1 < min_train:  # need min_train usable months strictly before k
            continue
        Xs, ys = [], []
        for mm in sections[:k]:
            if "Z" not in mm:
                continue
            y = mm["fwd"].reindex(mm["Z"].index)
            ok = y.notna()
            if ok.sum() < 30:
                continue
            Xs.append(mm["Z"][ok].to_numpy())
            ys.append(y[ok].to_numpy())
        X, y = np.vstack(Xs), np.concatenate(ys)
        gram = X.T @ X
        w = np.linalg.solve(gram + alpha * np.eye(gram.shape[0]), X.T @ y)
        weights[sec["date"]] = pd.Series(w, index=FACTORS)
        sec["score"] = pd.Series(sec["Z"].to_numpy() @ w,
                                 index=sec["Z"].index)
        scores[sec["date"]] = sec["score"]
    return weights, scores


def model_ic(sections, scores):
    rows = []
    for sec in sections:
        d = sec["date"]
        if d not in scores:
            continue
        rows.append((d, rank_ic(scores[d], sec["fwd"].reindex(scores[d].index))))
    return pd.Series(dict(rows), name="model")


def backtest(sections, scores, cost_bps=COST_BPS):
    rets, bms, turns, dates = [], [], [], []
    holdings = {}
    prev = None
    for sec in sections:
        d = sec["date"]
        if d not in scores:
            continue
        fwd = sec["fwd"].reindex(scores[d].index).dropna()
        score = scores[d].reindex(fwd.index)
        if len(score) < 50:
            continue
        n_top = max(3, int(round(len(score) * 0.2)))
        top = score.nlargest(n_top).index
        turnover = 1.0 if prev is None else 1.0 - len(set(top) & prev) / len(top)
        cost = turnover * 2.0 * cost_bps / 1e4
        rets.append(float(fwd.reindex(top).mean()) - cost)
        bms.append(float(fwd.mean()))
        turns.append(turnover)
        dates.append(d)
        holdings[str(pd.Timestamp(d).date())] = list(top)
        prev = set(top)
    return pd.DataFrame({"ret": rets, "bm": bms, "turnover": turns},
                        index=pd.DatetimeIndex(dates)), holdings


def perf_monthly(ret, name):
    ret = pd.Series(ret).dropna()
    n = len(ret)
    eq = (1.0 + ret).cumprod()
    return {
        "name": name, "n": int(n),
        "total": float(eq.iloc[-1] - 1.0),
        "cagr": float(eq.iloc[-1] ** (12.0 / n) - 1.0),
        "vol": float(ret.std(ddof=1) * np.sqrt(12.0)),
        "sharpe": float(ret.mean() / ret.std(ddof=1) * np.sqrt(12.0)),
        "maxdd": float((eq / eq.cummax() - 1.0).min()),
        "hit": float((ret > 0).mean()),
    }


def decile_returns(sections, scores):
    rows = []
    for sec in sections:
        d = sec["date"]
        if d not in scores:
            continue
        fwd = sec["fwd"].reindex(scores[d].index).dropna()
        score = scores[d].reindex(fwd.index)
        if len(score) < 60:
            continue
        q = pd.qcut(score, 10, labels=False, duplicates="drop")
        rows.append(fwd.groupby(q).mean().rename(pd.Timestamp(d)))
    mat = pd.concat(rows, axis=1)
    return mat.mean(axis=1)


def summarize_ic(ic_df):
    rows = []
    for f in ic_df.columns:
        s = ic_df[f].dropna()
        if len(s) < 3:
            continue
        std = s.std(ddof=1)
        ir = float(s.mean() / std) if std > 0 else np.nan
        rows.append({
            "factor": f, "mean": float(s.mean()), "ir": ir,
            "t": float(ir * np.sqrt(len(s))) if np.isfinite(ir) else np.nan,
            "hit": float((s > 0).mean()), "n": int(len(s)),
        })
    return rows
