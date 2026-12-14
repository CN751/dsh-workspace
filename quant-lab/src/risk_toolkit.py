"""风险度量工具箱（目标一：把波动率/区间/相关性做成可复用的风控参考）。

只做风险测量，不预测方向：
- GARCH(1,1) 条件波动率与历史分位（风险状态）
- 20 日 90% 价格区间（零漂移、对数正态）
- 历史 VaR / ES（1 日、20 日；历史模拟与 GARCH 条件正态两种口径）
- 回撤与当前回撤
- 资产间滚动相关（60 日 / 全样本）
- 波动率目标仓位建议
"""
import numpy as np
import pandas as pd

from . import models

Z95 = 1.6448536269514722
PHI95 = 0.10313564037537144  # standard normal pdf at 1.645


def load_returns(keys=("hs300", "sse", "csi500", "cyb")):
    out = {}
    for key in keys:
        df = models.load_series(key)
        ret = np.log(df["close"]).diff()
        ret.index = pd.to_datetime(df["date"])
        out[key] = ret.dropna()
    return pd.DataFrame(out).dropna()


def garch_state(r):
    """GARCH 参数、全样本方差路径、当前一步预测。"""
    arr = np.asarray(r, dtype=float)
    params = models.garch_fit(arr)
    path = np.asarray(models.garch_path(arr, params))
    forecast = np.asarray(models.garch_forecast_var(arr, params, horizon=20))
    return {"params": params, "var_path": path, "forecast_var": forecast}


def hist_var_es(r, level=0.95):
    q = np.percentile(r, (1 - level) * 100)
    tail = r[r <= q]
    return float(q), float(tail.mean()) if len(tail) else float(q)


def garch_var_es(var_forecast, level=0.95):
    """GARCH 条件正态下的 1 日 VaR/ES（var_forecast 为方差数组）。"""
    sigma = float(np.sqrt(var_forecast[0]))
    z = Z95
    var = -z * sigma
    es = -sigma * PHI95 / (1 - level)
    return var, es


def horizon_var(var_forecast, level=0.95, horizon=20):
    sigma = float(np.sqrt(np.sum(var_forecast[:horizon])))
    return -Z95 * sigma, -sigma * PHI95 / (1 - level)


def drawdown(close):
    peak = np.maximum.accumulate(close)
    dd = close / peak - 1.0
    return dd


def max_drawdown(ret):
    nav = np.exp(np.cumsum(ret))
    dd = drawdown(nav)
    i = int(np.argmin(dd))
    return float(dd.min()), i


def vol_percentile(vol_series, lookback=756):
    tail = vol_series[-lookback:]
    return float((tail <= float(vol_series.iloc[-1])).mean())


def suggested_exposure(current_vol_ann, target_ann=0.15, cap=1.0):
    if current_vol_ann <= 0:
        return 0.0
    return float(min(cap, target_ann / current_vol_ann))


def correlation_table(df, window=60):
    latest = df.tail(window).corr()
    full = df.corr()
    return latest, full


def risk_summary(keys=("hs300", "sse", "csi500", "cyb")):
    rets = load_returns(keys)
    rows = []
    for key in keys:
        r = rets[key]
        state = garch_state(r)
        vol_ann = models.ann_vol(np.asarray(models.garch_forecast_var(r.values, state["params"], horizon=1)))[0]
        hist_vol = pd.Series(models.ann_vol(np.asarray(state["var_path"])), index=r.index)
        mdd, _ = max_drawdown(r.values)
        hv, hes = hist_var_es(r.values)
        gv, ges = garch_var_es(state["forecast_var"])
        h20, e20 = horizon_var(state["forecast_var"])
        rows.append({
            "key": key,
            "vol_ann": vol_ann,
            "vol_pct": vol_percentile(hist_vol, lookback=min(len(hist_vol), 756)),
            "mdd": mdd,
            "var95_hist": hv,
            "es95_hist": hes,
            "var95_garch": gv,
            "es95_garch": ges,
            "var20_90": h20,
            "exposure": suggested_exposure(vol_ann),
            "last_vol": float(hist_vol.iloc[-1]),
        })
    latest_corr, full_corr = correlation_table(rets, 60)
    return {"rets": rets, "rows": rows, "latest_corr": latest_corr, "full_corr": full_corr}
