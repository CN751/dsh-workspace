"""Fetch daily OHLC / fund NAV from public Eastmoney endpoints.

Sources (no API key):
  quotes  https://push2his.eastmoney.com/api/qt/stock/kline/get
  fund    https://fund.eastmoney.com/pingzhongdata/<code>.js

Caches one CSV per series under ../data so the pipeline is reproducible offline
after the first run. Run:  python src/fetch_data.py [--refresh]
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.request

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")

STOCKS = {
    "hs300": ("1.000300", "沪深300"),
    "sse": ("1.000001", "上证指数"),
    "csi500": ("1.000905", "中证500"),
    "cyb": ("0.399006", "创业板指"),
    "etf510300": ("1.510300", "沪深300ETF"),
}
FUNDS = {
    "fund110022": ("110022", "易方达消费行业"),
}

START = "20150101"
KLINE_URL = (
    "https://push2his.eastmoney.com/api/qt/stock/kline/get?secid={secid}"
    "&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57"
    "&klt=101&fqt=1&beg={beg}&end={end}&lmt=100000"
)
HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://quote.eastmoney.com/"}


def _get(url, timeout=20, retries=3):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001 - network is best effort
            last = exc
            time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"GET failed after {retries} tries: {url}") from last


def fetch_stock(secid, beg=START, end="20500101"):
    raw = _get(KLINE_URL.format(secid=secid, beg=beg, end=end))
    payload = json.loads(raw)
    klines = (payload.get("data") or {}).get("klines") or []
    if not klines:
        raise RuntimeError(f"no klines for {secid}")
    rows = [line.split(",") for line in klines]
    df = pd.DataFrame(rows, columns=["date", "open", "close", "high", "low", "volume", "amount"])
    for col in ["open", "close", "high", "low", "volume", "amount"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values("date").drop_duplicates("date").reset_index(drop=True)


def fetch_fund(code):
    raw = _get(f"https://fund.eastmoney.com/pingzhongdata/{code}.js")
    match = re.search(r"Data_netWorthTrend\s*=\s*(\[.*?\])\s*;", raw, re.S)
    if not match:
        raise RuntimeError(f"NAV trend not found for fund {code}")
    points = json.loads(match.group(1))
    rows = []
    for point in points:
        if point.get("y") is None:
            continue
        # x is local midnight (UTC+8); parse as UTC then convert so the
        # calendar date does not shift back one day.
        stamp = (pd.to_datetime(int(point["x"]), unit="ms", utc=True)
                 .tz_convert("Asia/Shanghai").normalize().tz_localize(None))
        rows.append({"date": stamp, "nav": float(point["y"])})
    df = pd.DataFrame(rows).drop_duplicates("date").sort_values("date").reset_index(drop=True)
    df = df[df["date"] >= pd.Timestamp("2015-01-01")].reset_index(drop=True)
    df["close"] = df["nav"]
    return df[["date", "nav", "close"]]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="ignore the CSV cache")
    args = parser.parse_args(argv)
    os.makedirs(DATA, exist_ok=True)

    for key, (secid, name) in STOCKS.items():
        path = os.path.join(DATA, f"{key}.csv")
        if os.path.exists(path) and not args.refresh:
            print(f"skip  {key:11s} {name} (cached)")
            continue
        df = fetch_stock(secid)
        df.to_csv(path, index=False)
        print(f"stock {key:11s} {name:8s} {len(df):5d} rows  "
              f"{df.date.iloc[0].date()} .. {df.date.iloc[-1].date()}")

    for key, (code, name) in FUNDS.items():
        path = os.path.join(DATA, f"{key}.csv")
        if os.path.exists(path) and not args.refresh:
            print(f"skip  {key:11s} {name} (cached)")
            continue
        df = fetch_fund(code)
        df.to_csv(path, index=False)
        print(f"fund  {key:11s} {name:8s} {len(df):5d} rows  "
              f"{df.date.iloc[0].date()} .. {df.date.iloc[-1].date()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
