"""目标五：交易摩擦细化（仓位级回测）。

股票 Q5（xs2/xs3 的 Ridge α=30 信号，14 个命名因子，月度调仓，预测 Top 20% 等权）：
  - 信号在月末收盘生成，下一交易日开盘成交（T+1，避免用当日收盘价成交的乐观假设）；
  - 100 股整手；现金无息，不足一手或资金不够则该股不买；
  - 佣金万 2.5（每笔最低 5 元，双边）；印花税卖出（2023-08-28 前 0.1%、之后 0.05%）；
    过户费（2022-04-29 前 0.002%、之后 0.001%，双边）；滑点单边 5bp；
    平方根冲击：0.1 × σ_daily × √(委托额 / 20 日日均成交额)；
  - 涨跌停：开盘价触及涨停不能买、触及跌停不能卖（主板 10%；创业板 2020-08-24 起 20%；
    科创板 20%；ST 未单独处理）；停牌（开盘缺失或成交量为 0）不能交易，持仓按最近收盘价估值；
  - 分资金规模 10 万 / 100 万 / 1000 万 / 1 亿；与「零摩擦理想等权」「xs2 的 10bp/边×换手」对照。

ETF 轮动（目标三原型）：佣金万 1（最低 5 元）、2bp 滑点、折溢价单边冲击 0/5/10/20bp 敏感性，免印花/过户。
"""
import os

import numpy as np
import pandas as pd

FEE = {
    "commission_rate": 0.000025,
    "commission_min": 5.0,
    "slippage": 0.0005,
    "impact_coef": 0.1,
}
STAMP = [(pd.Timestamp("2023-08-28"), 0.0005), (pd.Timestamp("1900-01-01"), 0.001)]      # 卖出
TRANSFER = [(pd.Timestamp("2022-04-29"), 0.00001), (pd.Timestamp("1900-01-01"), 0.00002)]  # 双边

ETFS = {
    "sh510300": "沪深300ETF",
    "sh510500": "中证500ETF",
    "sz159915": "创业板ETF",
    "sh518880": "黄金ETF",
    "sh511010": "国债ETF",
}


def _rate_on(schedule, date):
    for start, rate in schedule:
        if date >= start:
            return rate
    return schedule[-1][1]


def limit_ratio(code, date):
    """涨跌停幅度近似：科创板 20%；创业板 2020-08-24 起 20%，之前 10%；其余 10%。"""
    if code.startswith("688"):
        return 0.20
    if code.startswith(("300", "301")):
        return 0.20 if date >= pd.Timestamp("2020-08-24") else 0.10
    if code.startswith(("8", "4", "92")):
        return 0.30
    return 0.10


def load_stock_panel(data_dir):
    df = pd.read_csv(os.path.join(data_dir, "full_prices.csv"), dtype={"code": str})
    df["code"] = df["code"].str.zfill(6)
    df["date"] = pd.to_datetime(df["date"])
    panel = {}
    for col in ("open", "high", "low", "close", "volume"):
        panel[col] = df.pivot(index="date", columns="code", values=col).sort_index()
    return panel


def load_etf_panel(data_dir):
    ser = {}
    for sym, name in ETFS.items():
        f = os.path.join(data_dir, f"etf_{sym}.csv")
        ser[name] = pd.read_csv(f, parse_dates=["date"]).set_index("date")["close"]
    return pd.DataFrame(ser).sort_index().ffill()


def xs2_signals(feats, tgt, months, factors, alpha=30.0, min_train=12, top_frac=0.2):
    """复算 Ridge(α=30) 月度 Q5 信号（只用 14 个命名因子）：返回 {月末日期: [代码]}。"""
    import sys

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from run_xs2 import fit_ridge, _z

    signals = {}
    for k in range(min_train, len(months)):
        Xtr, ytr = [], []
        for j in range(k):
            f = feats[j][factors]
            t = tgt[j]
            ok = f.notna().all(axis=1) & t.notna()
            if ok.sum() < 30:
                continue
            Xtr.append(f[ok].to_numpy(float))
            ytr.append(_z(t[ok].to_numpy(float)))
        if not Xtr:
            continue
        w = fit_ridge(np.vstack(Xtr), np.concatenate(ytr), alpha=alpha)
        cur = feats[k][factors]
        ok = cur.notna().all(axis=1)
        if ok.sum() < 30:
            continue
        pred = pd.Series(cur[ok].to_numpy(float) @ w, index=cur.index[ok]).reindex(tgt[k].dropna().index).dropna()
        n = max(1, int(len(pred) * top_frac))
        signals[months[k]] = list(pred.sort_values(ascending=False).index[:n])
    return signals


def _next_day(dates, t):
    i = dates.searchsorted(t, side="right")
    return dates[i] if i < len(dates) else None


def trade_costs(d, value, side, adv, sigma, cfg=FEE):
    if value <= 0:
        return dict(comm=0.0, stamp=0.0, trans=0.0, slip=0.0, imp=0.0)
    comm = max(value * cfg["commission_rate"], cfg["commission_min"])
    trans = value * _rate_on(TRANSFER, d)
    stamp = value * _rate_on(STAMP, d) if side == "sell" else 0.0
    slip = value * cfg["slippage"]
    imp = 0.0
    if adv is not None and np.isfinite(adv) and adv > 0 and np.isfinite(sigma) and sigma > 0:
        imp = value * cfg["impact_coef"] * float(sigma) * np.sqrt(value / float(adv))
    return dict(comm=float(comm), stamp=float(stamp), trans=float(trans), slip=float(slip), imp=float(imp))


def stock_backtest(panel, signals, capital, cost=True, constraints=True, lot=True, cfg=FEE):
    open_, close, volume = panel["open"], panel["close"], panel["volume"]
    dates = close.index
    prev_close = close.shift(1)
    mark = open_.where(open_.notna(), close.ffill()).ffill()
    adv20 = (volume * close).rolling(20, min_periods=5).mean().shift(1)
    sigma = close.pct_change().rolling(60, min_periods=20).std().shift(1)

    execs, sig = [], []
    for t in sorted(signals):
        d = _next_day(dates, t)
        if d is not None and (not execs or execs[-1] != d):
            execs.append(d)
            sig.append(signals[t])

    zero = dict(comm=0.0, stamp=0.0, trans=0.0, slip=0.0, imp=0.0)
    acc = dict(comm=0.0, stamp=0.0, trans=0.0, slip=0.0, imp=0.0)
    st = dict(buy_orders=0, sell_orders=0, blocked_limitup=0, blocked_limitdown=0,
              blocked_susp=0, lot_skipped=0, lot_too_small_after_cash=0)
    cash = float(capital)
    shares = {}
    rets, ret_dates, cash_w, nhold, posts = [], [], [], [], []
    prev_val = float(capital)

    for idx, d in enumerate(execs):
        targets = sig[idx]

        def can_trade(code, side):
            if code not in open_.columns:
                return None, "susp"
            o = open_.at[d, code]
            v = volume.at[d, code]
            if pd.isna(o) or pd.isna(v) or v <= 0 or not (o > 0):
                return None, "susp"
            if constraints:
                pc = prev_close.at[d, code]
                lim = limit_ratio(code, d)
                if pd.notna(pc) and pc > 0:
                    if side == "buy" and o >= pc * (1 + lim) - 0.005:
                        return None, "limitup"
                    if side == "sell" and o <= pc * (1 - lim) + 0.005:
                        return None, "limitdown"
            return float(o), None

        # ---- 期初估值（按当日开盘/最近可得价） ----
        val = cash
        for c, s in shares.items():
            p = mark.at[d, c]
            if pd.notna(p):
                val += s * p
        if idx > 0:
            rets.append(val / prev_val - 1.0)
            ret_dates.append(d)

        # ---- 先卖：不在目标里的持仓 ----
        tset = set(targets)
        for c in list(shares.keys()):
            if c in tset:
                continue
            px, why = can_trade(c, "sell")
            if px is None:
                if constraints:
                    st["blocked_susp" if why == "susp" else "blocked_limitdown"] += 1
                continue
            q = shares.pop(c)
            value = q * px
            f = trade_costs(d, value, "sell", adv20.at[d, c], sigma.at[d, c], cfg) if cost else zero
            cash += value - sum(f.values())
            for k in acc:
                acc[k] += f[k]
            st["sell_orders"] += 1

        # ---- 目标市值 ----
        equity = cash
        for c, s in shares.items():
            p = mark.at[d, c]
            if pd.notna(p):
                equity += s * p
        n = max(1, len(targets))
        desired = equity / n if targets else 0.0

        for c in targets:
            px, why = can_trade(c, "buy")
            held = shares.get(c, 0)
            if px is None:
                if constraints:
                    st["blocked_susp" if why == "susp" else "blocked_limitup"] += 1
                continue
            if lot:
                tgt_q = int(desired // (px * 100)) * 100
            else:
                tgt_q = desired / px
            if tgt_q == held:
                if lot and tgt_q == 0 and desired > 0:
                    st["lot_skipped"] += 1
                continue
            if tgt_q < held:
                sell_px, swhy = can_trade(c, "sell")
                if sell_px is None:
                    if constraints:
                        st["blocked_limitdown" if swhy == "limitdown" else "blocked_susp"] += 1
                    continue
                q = held - tgt_q
                value = q * sell_px
                f = trade_costs(d, value, "sell", adv20.at[d, c], sigma.at[d, c], cfg) if cost else zero
                cash += value - sum(f.values())
                for k in acc:
                    acc[k] += f[k]
                shares[c] = tgt_q
                st["sell_orders"] += 1
                if shares[c] == 0:
                    shares.pop(c)
            else:
                q = tgt_q - held
                if lot and q < 100:
                    continue
                value = q * px
                f = trade_costs(d, value, "buy", adv20.at[d, c], sigma.at[d, c], cfg) if cost else zero
                need = value + sum(f.values())
                if need > cash:
                    if lot:
                        rate = (sum(f.values()) / value) if value > 0 else 0.0
                        afford = int(cash / (px * 100 * (1 + rate))) * 100 - held
                        if afford <= 0:
                            st["lot_too_small_after_cash"] += 1
                            continue
                        q = afford
                        value = q * px
                        f = trade_costs(d, value, "buy", adv20.at[d, c], sigma.at[d, c], cfg) if cost else zero
                        need = value + sum(f.values())
                        if need > cash:
                            st["lot_too_small_after_cash"] += 1
                            continue
                    else:
                        st["lot_too_small_after_cash"] += 1
                        continue
                if q <= 0:
                    continue
                cash -= need
                shares[c] = held + q
                for k in acc:
                    acc[k] += f[k]
                st["buy_orders"] += 1

        post = cash
        for c, s in shares.items():
            p = mark.at[d, c]
            if pd.notna(p):
                post += s * p
        prev_val = post
        posts.append(post)
        cash_w.append(cash / post if post > 0 else 1.0)
        nhold.append(len(shares))

    return {"rets": np.array(rets), "dates": pd.DatetimeIndex(ret_dates), "acc": acc, "stats": st,
            "cash_w": np.array(cash_w), "nhold": np.array(nhold), "posts": np.array(posts)}


def ideal_gross(panel, signals):
    """理想等权（无成本、无整手、无约束）：月初开盘换仓，持有到下月初开盘。返回 gross 收益、换手、日期。"""
    open_, close = panel["open"], panel["close"]
    dates = close.index
    mark = open_.where(open_.notna(), close.ffill()).ffill()
    execs, sig = [], []
    for t in sorted(signals):
        d = _next_day(dates, t)
        if d is not None and (not execs or execs[-1] != d):
            execs.append(d)
            sig.append(signals[t])
    gross, turn, rdates = [], [], []
    prev_w = None
    for k in range(1, len(execs)):
        d0, d1 = execs[k - 1], execs[k]
        names = sig[k - 1]
        w = pd.Series(1.0 / len(names), index=names)
        r = (mark.loc[d1, names] / mark.loc[d0, names] - 1.0).replace([np.inf, -np.inf], np.nan).fillna(0.0)
        gross.append(float((w * r).sum()))
        w_prev = prev_w if prev_w is not None else pd.Series(0.0, index=names)
        idx = w.index.union(w_prev.index)
        turn.append(float((w.reindex(idx).fillna(0.0) - w_prev.reindex(idx).fillna(0.0)).abs().sum()))
        rdates.append(d1)
        prev_w = w
    return np.array(gross), np.array(turn), pd.DatetimeIndex(rdates)


def etf_rotation_weights(close):
    dates = close.index
    month_ends = pd.DatetimeIndex(pd.Series(dates, index=dates).groupby([dates.year, dates.month]).max().values)
    pos = pd.DataFrame(0.0, index=month_ends, columns=close.columns)
    for k, d in enumerate(month_ends):
        if k < 13:
            continue
        i = dates.get_loc(d)
        if i < 252:
            continue
        px = close.iloc[i]
        mom = px / close.iloc[i - 252] - 1.0
        ma200 = close.iloc[i - 200:i + 1].mean()
        ok = [(mom[c], c) for c in close.columns if c != "国债ETF" and mom[c] > 0 and px[c] > ma200[c]]
        ok.sort(reverse=True)
        pick = [c for _, c in ok[:2]] or ["国债ETF"]
        w = pd.Series(0.0, index=close.columns)
        w[pick] = 1.0 / len(pick)
        pos.loc[d] = w
    return month_ends, pos


def etf_backtest(close, capital=1_000_000, commission=0.0001, min_comm=5.0, slip=0.0002, premium=0.0, flat=None):
    """flat=单边统一成本率（如 0.0005 即原型假设）；否则按 佣金+最低佣金+滑点+折溢价 计算。
    注：ETF 只有日线收盘价，信号日收盘≈成交日，略偏乐观。"""
    month_ends, pos = etf_rotation_weights(close)
    rets, rows = [], []
    prev = None
    for k in range(len(month_ends) - 1):
        d0, d1 = month_ends[k], month_ends[k + 1]
        w = pos.loc[d0]
        if w.sum() == 0:
            continue
        r = (close.loc[d1] / close.loc[d0] - 1.0).fillna(0.0)
        gross = float((w * r).sum())
        w_prev = prev if prev is not None else pd.Series(0.0, index=close.columns)
        delta = (w - w_prev).abs()
        turnover = float(delta.sum())
        if flat is not None:
            cost_rate = flat * turnover
        else:
            cost = 0.0
            for c in close.columns:
                dv = v = float(delta[c]) * capital
                if v <= 1e-9:
                    continue
                cost += v * (commission + slip + premium) + max(0.0, min_comm - v * commission)
            cost_rate = cost / capital
        rets.append(gross - cost_rate)
        rows.append((d1, gross, turnover, cost_rate))
        prev = w
    return np.array(rets), rows
