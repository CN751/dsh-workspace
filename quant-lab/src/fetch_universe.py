"""抓取截面研究数据：Sina 市值榜（universe）+ Sina 日线（未复权）。

数据源现状（2026-12-14）：东方财富全站限流（RemoteDisconnected）、腾讯行情 501、
baostock 登录成功但数据流挂起（迭代不返回）；Sina 列表与日线可用。因此：
- universe：新浪行情中心按总市值降序，取前 top（默认 260）只。
- 日线：Sina CN_MarketDataService.getKLineData，datalen=1900（约 2019-02 至最新），未复权。
- 报告里必须披露：未复权（除息日会打断动量，影响有限）、样本从 2019-02 起。

缓存：data/xs_universe.csv、data/xs_prices.csv（date,code,close,volume）。
"""
import os
import sys
import time
import json
import urllib.request

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data")
LIST_URL = ("https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
            "Market_Center.getHQNodeData?node=hs_a&sort=mktcap&asc=0&num=100&page={page}")
KLINE_URL = ("https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData"
             "?symbol={symbol}&scale=240&ma=no&datalen=1900")
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"
_HEAD = {"User-Agent": _UA, "Referer": "https://finance.sina.com.cn/"}


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers=_HEAD)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def list_universe(top=260):
    out = []
    page = 1
    while len(out) < top:
        data = json.loads(_get(LIST_URL.format(page=page)))
        if not data:
            break
        for row in data:
            out.append({"code": str(row["code"]), "name": str(row["name"]),
                        "symbol": str(row["symbol"]),
                        "mktcap": float(row.get("mktcap") or 0)})
        page += 1
        time.sleep(0.2)
    return out[:top]


def fetch_bars(symbol, delay=0.2):
    """Sina 日线（未复权），返回 date/close/volume（volume 单位：手）。"""
    url = KLINE_URL.format(symbol=symbol)
    for attempt in range(3):
        try:
            raw = json.loads(_get(url))
            if raw:
                df = pd.DataFrame(raw)
                df["date"] = pd.to_datetime(df["day"])
                df["close"] = pd.to_numeric(df["close"], errors="coerce")
                df["volume"] = pd.to_numeric(df["volume"], errors="coerce")
                return df[["date", "close", "volume"]]
        except Exception as e:
            print("  !", symbol, "ERR", type(e).__name__, str(e)[:80])
        time.sleep(1.0 + attempt)
    return None


def main(argv):
    top = 260
    for i, a in enumerate(argv):
        if a == "--top" and i + 1 < len(argv):
            top = int(argv[i + 1])
    u_path = os.path.join(DATA, "xs_universe.csv")
    p_path = os.path.join(DATA, "xs_prices.csv")
    os.makedirs(DATA, exist_ok=True)

    uni = pd.DataFrame(list_universe(top + 40))
    print("Sina 市值榜：候选", len(uni), "只（取前", top, "）")

    frames, kept = [], []
    for n, row in enumerate(uni.itertuples(), 1):
        if len(kept) >= top:
            break
        df = fetch_bars(row.symbol)
        if df is None or len(df) < 500:
            print("  !", row.code, row.name, "数据不足")
            continue
        frames.append(df.assign(code=row.code))
        kept.append({"code": row.code, "name": row.name, "mktcap": row.mktcap})
        if n % 20 == 0:
            print("  已处理", n, "只，保留", len(kept))
        time.sleep(0.15)

    prices = pd.concat(frames, ignore_index=True)[["date", "code", "close", "volume"]]
    prices = prices.sort_values(["date", "code"]).reset_index(drop=True)
    uni_df = pd.DataFrame(kept)
    uni_df.to_csv(u_path, index=False, encoding="utf-8")
    prices.to_csv(p_path, index=False, encoding="utf-8")
    print("完成：", len(uni_df), "只股票，", prices["date"].nunique(), "个交易日",
          "日期范围", prices["date"].min().date(), "~", prices["date"].max().date())
    print("universe ->", u_path)
    print("prices   ->", p_path)


if __name__ == "__main__":
    main(sys.argv[1:])
