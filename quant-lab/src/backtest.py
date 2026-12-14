"""Backtest primitives: positions, transaction costs, performance metrics."""
import numpy as np
import pandas as pd

TRADING_DAYS = 252


def ma_trend_positions(close, fast=20, slow=60):
    close = pd.Series(np.asarray(close, dtype=float))
    ma_fast = close.rolling(fast).mean()
    ma_slow = close.rolling(slow).mean()
    pos = (ma_fast > ma_slow).astype(float)
    pos[ma_slow.isna()] = 0.0
    return pos.to_numpy()


def vol_target_positions(base_pos, var_forecast, target_ann=0.15, cap=1.0):
    var = np.maximum(np.asarray(var_forecast, dtype=float), 1e-12)
    vol_ann = np.sqrt(TRADING_DAYS * var)
    scale = np.clip(target_ann / vol_ann, 0.0, cap)
    return np.clip(np.asarray(base_pos, dtype=float), 0.0, 1.0) * scale


def ridge_positions(pred, horizon=5):
    pred = np.asarray(pred, dtype=float)
    pos = np.zeros(len(pred))
    current = 0.0
    for i in range(len(pred)):
        if np.isfinite(pred[i]) and i % horizon == 0:
            current = 1.0 if pred[i] > 0.0 else 0.0
        pos[i] = current
    return pos


def run(ret, pos, cost_bps=5.0):
    """Position decided at close t earns r[t+1]; the trade costs are charged at t."""
    ret = np.asarray(ret, dtype=float)
    pos = np.clip(np.nan_to_num(np.asarray(pos, dtype=float)), 0.0, 1.0)
    turn = np.abs(np.diff(pos, prepend=pos[0]))
    gross = np.zeros_like(ret)
    gross[1:] = pos[:-1] * ret[1:]
    cost = np.zeros_like(ret)
    cost[1:] = turn[:-1] * cost_bps / 1e4
    return {"net": gross - cost, "gross": gross, "pos": pos, "turn": turn, "cost": cost}


def perf(net, name="", rf_ann=0.0, pos=None):
    net = np.asarray(net, dtype=float)
    mask = np.isfinite(net)
    net = net[mask]
    if pos is not None:
        pos = np.asarray(pos, dtype=float)[mask]
    if len(net) < 2:
        return {"name": name}
    eq = np.cumprod(1.0 + net)
    years = len(net) / TRADING_DAYS
    cagr = float(eq[-1] ** (1.0 / years) - 1.0)
    vol = float(np.std(net, ddof=1) * np.sqrt(TRADING_DAYS))
    excess = np.mean(net) - rf_ann / TRADING_DAYS
    sharpe = float(excess / np.std(net, ddof=1) * np.sqrt(TRADING_DAYS)) if np.std(net, ddof=1) > 0 else float("nan")
    peak = np.maximum.accumulate(eq)
    mdd = float((eq / peak - 1.0).min())
    if pos is not None:
        active = pos > 1e-12
        hit = float((net[active] > 0).mean()) if active.any() else float("nan")
        exposure = float(pos.mean())
    else:
        hit = float((net > 0).mean())
        exposure = 1.0
    return {
        "name": name, "total": float(eq[-1] - 1.0), "cagr": cagr, "vol": vol,
        "sharpe": sharpe, "maxdd": mdd, "hit": hit, "exposure": exposure, "n": int(len(net)),
    }


def qlike(r2, var_forecast):
    """QLIKE loss for variance forecasts: lower is better."""
    r2 = np.maximum(np.asarray(r2, dtype=float), 1e-12)
    s2 = np.maximum(np.asarray(var_forecast, dtype=float), 1e-12)
    return float(np.mean(np.log(s2) + r2 / s2))
