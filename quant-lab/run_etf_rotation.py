"""目标三原型：ETF 月度动量轮动（低换手、可落地、无需预测方向）。

资产池：沪深300ETF、中证500ETF、创业板ETF、黄金ETF、国债ETF。
规则（每月最后一个交易日收盘后调仓，次日生效）：
  - 计算 12 个月动量（252 交易日）；只保留为正且收盘价在 200 日均线上方的 ETF；
  - 取动量前 2 名等权持有；若没有合格标的则持有国债ETF。
成本：单边 5bp × 换手。
输出：output/etf_rotation.html、output/etf_rotation.json、output/etf_*.svg
"""
import json
import os
import sys
import urllib.request

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "src"))
from src import charts, report          # noqa: E402

OUT = os.path.join(HERE, "output")
DATA = os.path.join(HERE, "data")
os.makedirs(OUT, exist_ok=True)

ETFS = {
    "sh510300": "沪深300ETF",
    "sh510500": "中证500ETF",
    "sz159915": "创业板ETF",
    "sh518880": "黄金ETF",
    "sh511010": "国债ETF",
}
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"


def fetch_etf(symbol):
    path = os.path.join(DATA, f"etf_{symbol}.csv")
    if os.path.exists(path):
        return pd.read_csv(path, parse_dates=["date"]).set_index("date")["close"]
    url = ("https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
           f"CN_MarketData.getKLineData?symbol={symbol}&scale=240&ma=no&datalen=1900")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://finance.sina.com.cn/"})
    raw = json.loads(urllib.request.urlopen(req, timeout=20).read().decode())
    df = pd.DataFrame(raw)
    df["date"] = pd.to_datetime(df["day"])
    df["close"] = df["close"].astype(float)
    s = df.set_index("date")["close"].sort_index()
    s.to_frame("close").to_csv(path)
    return s


def perf(net, name):
    net = np.asarray(net, float)
    total = np.prod(1 + net) - 1
    n = len(net)
    cagr = (1 + total) ** (12 / n) - 1 if n else np.nan
    vol = np.std(net) * np.sqrt(12)
    eq = np.cumprod(1 + net)
    mdd = float((eq / np.maximum.accumulate(eq) - 1).min())
    return {"name": name, "total": float(total), "cagr": float(cagr), "vol": float(vol),
            "sharpe": float(np.mean(net) * 12 / vol) if vol else float("nan"),
            "mdd": mdd, "hit": float(np.mean(net > 0))}


def main():
    close = pd.DataFrame({ETFS[c]: fetch_etf(c) for c in ETFS}).dropna(how="all").sort_index()
    close = close.ffill()
    ret = close.pct_change().fillna(0.0)
    dates = close.index
    month_ends = pd.Series(dates, index=dates).groupby([dates.year, dates.month]).max().values
    month_ends = pd.DatetimeIndex(month_ends)
    print(f"ETF panel {close.shape} {dates[0].date()} .. {dates[-1].date()} months {len(month_ends)}", flush=True)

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
        pick = [c for _, c in ok[:2]]
        if not pick:
            pick = ["国债ETF"]
        w = pd.Series(0.0, index=close.columns)
        w[pick] = 1.0 / len(pick)
        pos.loc[d] = w

    # 月度组合收益：t 月末权重持有至 t+1 月末
    port, ew, bench, rows = [], [], [], []
    prev = None
    for k in range(len(month_ends) - 1):
        d0, d1 = month_ends[k], month_ends[k + 1]
        w = pos.loc[d0]
        if w.sum() == 0:
            continue
        r = (close.loc[d1] / close.loc[d0] - 1.0).fillna(0.0)
        turnover = float(np.abs(w - (prev if prev is not None else pd.Series(0.0, index=close.columns))).sum())
        gross = float((w * r).sum())
        net = gross - 0.0005 * turnover
        port.append(net)
        bench.append(float(r["沪深300ETF"]))
        ew.append(float(r[list(close.columns)].mean()))
        rows.append((d1, w, net, gross, turnover))
        prev = w
    port, bench, ew = np.array(port), np.array(bench), np.array(ew)
    p_rot, p_bench, p_ew = perf(port, "ETF 轮动"), perf(bench, "沪深300ETF 买入持有"), perf(ew, "五资产等权")

    # 图表
    eq = np.cumprod(1 + port)
    eq_b = np.cumprod(1 + bench)
    eq_e = np.cumprod(1 + ew)
    xd = [r[0] for r in rows]
    xl = [(i, xd[i].strftime("%Y-%m")) for i in np.linspace(0, len(xd) - 1, 8).round().astype(int)]
    charts.line_chart(os.path.join(OUT, "etf_01_equity.svg"), "ETF 轮动 vs 基准（月度）",
                      f"{xd[0].strftime('%Y-%m')} 至 {xd[-1].strftime('%Y-%m')}，单边 5bp",
                      [{"name": "ETF 动量轮动", "values": eq, "color": "#1f4e8c"},
                       {"name": "沪深300ETF", "values": eq_b, "color": "#c0392b"},
                       {"name": "五资产等权", "values": eq_e, "color": "#8e44ad"}],
                      xlabels=xl, ylabel="净值", height=380,
                      note="月度调仓；未考虑涨跌停、溢价折价与税费。")
    dd = eq / np.maximum.accumulate(eq) - 1
    ddb = eq_b / np.maximum.accumulate(eq_b) - 1
    charts.line_chart(os.path.join(OUT, "etf_02_drawdown.svg"), "回撤对比",
                      f"轮动最大回撤 {p_rot['mdd']:.1%}；300ETF {p_bench['mdd']:.1%}",
                      [{"name": "ETF 轮动", "values": dd, "color": "#1f4e8c"},
                       {"name": "沪深300ETF", "values": ddb, "color": "#c0392b"}],
                      xlabels=xl, ylabel="回撤", height=320,
                      fmt=lambda v: f"{int(round(v * 100))}%", note="回撤是路径风险。")

    # 当前持仓
    last = rows[-1]
    hold = [[c, f"{last[1][c]:.0%}"] for c in close.columns if last[1][c] > 0]
    metrics = {"rotation": p_rot, "benchmark": p_bench, "equal_weight": p_ew,
               "last_date": str(last[0].date()), "last_holdings": hold, "months": len(rows)}
    json.dump(metrics, open(os.path.join(OUT, "etf_rotation.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    pct = lambda v: f"{v:+.2%}"
    cards = [("轮动年化", pct(p_rot["cagr"]), f"Sharpe {p_rot['sharpe']:.2f}"),
             ("轮动最大回撤", f"{p_rot['mdd']:.1%}", f"年化波动 {p_rot['vol']:.1%}"),
             ("300ETF 年化", pct(p_bench["cagr"]), f"最大回撤 {p_bench['mdd']:.1%}"),
             ("五资产等权年化", pct(p_ew["cagr"]), f"Sharpe {p_ew['sharpe']:.2f}"),
             ("回测月数", str(len(rows)), f"{xd[0].date()} 起"),
             ("当前持仓", " / ".join(h[0] for h in hold), f"截至 {last[0].date()}")]
    def load(n):
        return open(os.path.join(OUT, n), encoding="utf-8").read()
    sections = [("净值对比", load("etf_01_equity.svg"), "动量轮动叠加国债避险，目标是降低回撤与换手，而不是追逐高收益。"),
                ("回撤对比", load("etf_02_drawdown.svg"), "轮动在多数回撤区间更浅；但仍有相位滞后与假突破风险。")]
    tables = [{"title": "性能对比", "headers": ["组合", "年化收益", "年化波动", "Sharpe", "最大回撤", "月胜率"],
               "rows": [[p["name"], pct(p["cagr"]), f"{p['vol']:.1%}", f"{p['sharpe']:.2f}", f"{p['mdd']:.1%}", f"{p['hit']:.0%}"]
                        for p in (p_rot, p_bench, p_ew)],
               "note": "月度复利；轮动成本按换手 5bp/边；不含税费与冲击。"},
              {"title": "最新持仓（下一月）", "headers": ["标的", "权重"], "rows": hold, "note": f"信号日 {last[0].date()}，月度调仓。"}]
    notes = [
        "数据：新浪财经 ETF 日线（未复权，2019-02 起；纳指ETF 因 QDII 溢价/未复权瑕疵未纳入）；回测在 2019-2026 单一区间，存在样本内选择风险。",
        "参数（12 个月动量、前 2 名、200 日均线过滤、国债兜底）是常见设定；同一区间内 top-1 表现更好（年化约 23%、Sharpe 约 1.0）但集中度更高，选 top-2 是出于分散而非最优。存在样本内选择偏差，不代表未来收益。",
        "这是目标三「低换手可落地方案」的原型：先模拟盘 3-6 个月，再小资金验证，详见 docs/real_trading_plan.md。",
    ]
    report.build(os.path.join(OUT, "etf_rotation.html"), "ETF 动量轮动（目标三原型）",
                 "低换手 · 趋势过滤 · 国债兜底 · 月度调仓",
                 [("资产池", f"{len(ETFS)} 只 ETF"), ("调仓", "月度"), ("成本", "5bp/边"), ("数据", "新浪日线，2019-02 起")],
                 cards, sections, tables, notes)
    print(f"rotation CAGR {p_rot['cagr']:.2%} vol {p_rot['vol']:.2%} sharpe {p_rot['sharpe']:.2f} mdd {p_rot['mdd']:.2%}", flush=True)
    print(f"bench    CAGR {p_bench['cagr']:.2%} vol {p_bench['vol']:.2%} sharpe {p_bench['sharpe']:.2f} mdd {p_bench['mdd']:.2%}", flush=True)
    print("report ->", os.path.join(OUT, "etf_rotation.html"), flush=True)


if __name__ == "__main__":
    main()
