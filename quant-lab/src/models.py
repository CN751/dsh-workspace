"""Pure numpy/pandas models, no scipy dependency.

  * EWMA volatility (lambda = 0.94)
  * GARCH(1,1) with variance targeting, fitted by grid + local refine
  * AR(p) return model with OLS standard errors
  * Feature builder + rolling ridge regression (walk-forward)
"""
import os

import numpy as np
import pandas as pd

TRADING_DAYS = 252
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")


# --------------------------------------------------------------------------- data
def load_series(key):
    path = os.path.join(DATA, f"{key}.csv")
    df = pd.read_csv(path, parse_dates=["date"])
    df = df.sort_values("date").drop_duplicates("date").reset_index(drop=True)
    df["ret"] = df["close"].pct_change(fill_method=None)
    return df.dropna(subset=["ret"]).reset_index(drop=True)


# ------------------------------------------------------------------ volatility
def ewma_var(r, lam=0.94, seed=None):
    """One-step-ahead variance forecast for day t using r[:t-1] (s2[t] ~ var_t)."""
    r = np.asarray(r, dtype=float)
    s2 = np.empty_like(r)
    s2[0] = float(seed if seed is not None else np.mean(r * r))
    for t in range(1, len(r)):
        s2[t] = lam * s2[t - 1] + (1.0 - lam) * r[t - 1] ** 2
    return s2


def _garch_var(r, omega, alpha, beta, s0=None):
    r2 = r * r
    s2 = np.empty(len(r), dtype=float)
    s2[0] = float(s0 if s0 is not None else np.mean(r2))
    for t in range(1, len(r)):
        s2[t] = omega + alpha * r2[t - 1] + beta * s2[t - 1]
    return np.maximum(s2, 1e-12)


def _garch_nll(r, omega, alpha, beta):
    s2 = _garch_var(r, omega, alpha, beta)
    return 0.5 * float(np.sum(np.log(s2) + (r * r) / s2))


def garch_fit(r, coarse=0.02, fine=0.005):
    r = np.asarray(r, dtype=float)
    m2 = float(np.mean(r * r))

    def score(a, b):
        return _garch_nll(r, m2 * (1.0 - a - b), a, b)

    best = (np.inf, 0.08, 0.90)
    for a in np.arange(0.01, 0.151, coarse):
        for b in np.arange(0.70, 0.99, coarse):
            if a + b >= 0.999:
                continue
            v = score(a, b)
            if v < best[0]:
                best = (v, a, b)
    _, a0, b0 = best
    for a in np.arange(max(0.005, a0 - coarse), a0 + coarse + 1e-9, fine):
        for b in np.arange(max(0.60, b0 - coarse), min(0.999, b0 + coarse) + 1e-9, fine):
            if a + b >= 0.999:
                continue
            v = score(a, b)
            if v < best[0]:
                best = (v, a, b)
    _, alpha, beta = best
    omega = m2 * (1.0 - alpha - beta)
    return {
        "omega": float(omega), "alpha": float(alpha), "beta": float(beta),
        "persistence": float(alpha + beta), "uncond_var": m2,
        "uncond_vol_ann": float(np.sqrt(TRADING_DAYS * m2)),
        "loglik": float(-best[0]),
    }


def garch_path(r, params, s0=None):
    return _garch_var(r, params["omega"], params["alpha"], params["beta"], s0=s0)


def garch_forecast_var(r, params, horizon=20):
    """Variance for h = 1..horizon from the last observation."""
    r = np.asarray(r, dtype=float)
    s2 = _garch_var(r, params["omega"], params["alpha"], params["beta"])
    last = params["omega"] + params["alpha"] * r[-1] ** 2 + params["beta"] * s2[-1]
    out = []
    for _ in range(horizon):
        out.append(last)
        last = params["omega"] + (params["alpha"] + params["beta"]) * last
    return np.asarray(out, dtype=float)


def ann_vol(var, days=TRADING_DAYS):
    return np.sqrt(days * np.maximum(var, 1e-12))


# --------------------------------------------------------------------- returns
def ar_model(r, p=1):
    r = np.asarray(r, dtype=float)
    y = r[p:]
    cols = [np.ones(len(y))] + [r[p - j - 1:len(r) - j - 1] for j in range(p)]
    X = np.column_stack(cols)
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ coef
    n, k = X.shape
    sigma2 = float(resid @ resid / (n - k))
    cov = sigma2 * np.linalg.inv(X.T @ X)
    se = np.sqrt(np.diag(cov))
    r2 = 1.0 - float(resid @ resid) / float(((y - y.mean()) ** 2).sum())
    return {"coef": coef, "se": se, "t": coef / se, "r2": float(r2), "n": int(n)}


# ------------------------------------------------------------------- features
FEATURES = ["r1", "r2", "r3", "r5", "mom20", "mom60", "vol20", "vol60", "ma_gap", "rsi14"]


def rsi(close, n=14):
    delta = close.diff()
    up = delta.clip(lower=0.0)
    down = -delta.clip(upper=0.0)
    roll_up = up.ewm(alpha=1.0 / n, adjust=False).mean()
    roll_down = down.ewm(alpha=1.0 / n, adjust=False).mean()
    rs = roll_up / roll_down.replace(0.0, np.nan)
    return 100.0 - 100.0 / (1.0 + rs)


def build_features(df):
    close = df["close"]
    ret = df["ret"]
    ma20 = close.rolling(20).mean()
    ma60 = close.rolling(60).mean()
    return pd.DataFrame({
        "r1": ret,
        "r2": ret.shift(1),
        "r3": ret.shift(2),
        "r5": ret.shift(4),
        "mom20": close.pct_change(20, fill_method=None),
        "mom60": close.pct_change(60, fill_method=None),
        "vol20": ret.rolling(20).std(),
        "vol60": ret.rolling(60).std(),
        "ma_gap": ma20 / ma60 - 1.0,
        "rsi14": rsi(close, 14),
    })


def ridge_walk_forward(df, horizon=5, min_train=750, refit=20, alpha=10.0):
    """Predict the next `horizon`-day return, refitting every `refit` days.

    A target at row j needs close[j .. j+horizon], so training rows must satisfy
    j + horizon <= i - 1 to keep the model strictly out-of-sample at row i.
    """
    feats = build_features(df)
    target = df["close"].shift(-horizon) / df["close"] - 1.0
    X = feats[FEATURES].to_numpy(dtype=float)
    y = target.to_numpy(dtype=float)
    ok = np.isfinite(X).all(axis=1) & np.isfinite(y)

    preds = np.full(len(df), np.nan)
    model = None
    since = 0
    for i in range(len(df)):
        if i < min_train or not ok[i]:
            continue
        if model is None or since >= refit:
            rows = np.where(ok[:i])[0]
            rows = rows[rows + horizon <= i - 1]
            if len(rows) < 200:
                continue
            Xtr, ytr = X[rows], y[rows]
            mu = Xtr.mean(axis=0)
            sd = Xtr.std(axis=0)
            sd[sd == 0.0] = 1.0
            Z = np.hstack([np.ones((len(rows), 1)), (Xtr - mu) / sd])
            # Keep the intercept in the penalty: leaving it unpenalized while
            # its column is constant makes the normal equations inconsistent.
            gram = Z.T @ Z + alpha * np.eye(Z.shape[1])
            w = np.linalg.solve(gram, Z.T @ ytr)
            model = (w, mu, sd)
            since = 0
        w, mu, sd = model
        z = np.concatenate([[1.0], (X[i] - mu) / sd])
        preds[i] = float(z @ w)
        since += 1

    valid = np.isfinite(preds) & np.isfinite(y)
    if valid.sum() > 10:
        sse = float(((y[valid] - preds[valid]) ** 2).sum())
        base = y[valid] - y[valid].mean()
        r2 = 1.0 - sse / float((base * base).sum())
        hit = float((np.sign(preds[valid]) == np.sign(y[valid])).mean())
    else:
        r2, hit = float("nan"), float("nan")
    return {"pred": preds, "r2": r2, "hit": hit, "n": int(valid.sum())}
