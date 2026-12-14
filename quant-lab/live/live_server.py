"""实时面板：Sina 实时行情 + 截面模型的 60 秒重算，浏览器轮询展示。

启动：python live/live_server.py [--port 8765]
页面：http://127.0.0.1:8765/

数据路径：data/xs_prices.csv 是日线缓存；盘中把「今日最新价」追加/更新为今日 bar，
再重算因子/Ridge/得分，页面展示行情涨跌、模型得分与权重相对上一次重算的变化。
"""
import argparse
import json
import os
import sys
import threading
import time
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src import cross_section as xs, models  # noqa: E402

DATA = os.path.join(ROOT, "data")
PRICES = os.path.join(DATA, "xs_prices.csv")
UNIVERSE = os.path.join(DATA, "xs_universe.csv")
PAGE = os.path.join(HERE, "index.html")
QUOTE_URL = "https://hq.sinajs.cn/list={codes}"
INDEX_CODE = "s_sh000300"
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"
_HEAD = {"User-Agent": _UA, "Referer": "https://finance.sina.com.cn/"}

LOCK = threading.Lock()
STATE = {
    "ts": None, "quote_ts": None, "model_ts": None, "market": "unknown",
    "index": None, "breadth": None, "q5": None,
    "history": [], "holdings": [], "weights": [], "changes": {},
    "events": [], "meta": {},
}
LAST_MODEL = {"weights": {}, "scores": {}, "holdings": [], "top10": [], "ranks": {}}
QUOTES = {}


def _market_open(now=None):
    now = now or datetime.now()
    if now.weekday() >= 5:
        return False
    hm = now.hour * 100 + now.minute
    return (915 <= hm <= 1135) or (1300 <= hm <= 1505)


def _symbol(code):
    code = str(code)
    if code.startswith(("4", "8", "9")):
        return "bj" + code
    return ("sh" if code.startswith("6") else "sz") + code


def fetch_quotes(symbols):
    """返回 {code: {name, price, prev, pct, volume, amount, open, high, low}}。"""
    out = {}
    for i in range(0, len(symbols), 60):
        batch = symbols[i:i + 60]
        url = QUOTE_URL.format(codes=",".join(batch))
        raw = None
        for attempt in range(2):
            try:
                req = urllib.request.Request(url, headers=_HEAD)
                raw = urllib.request.urlopen(req, timeout=20).read().decode("gbk", "replace")
                break
            except Exception as exc:
                if attempt == 1:
                    print("quote fetch failed:", exc)
                time.sleep(0.5)
        if raw is None:
            continue
        for line in raw.split(";"):
            line = line.strip()
            if not line.startswith("var hq_str_"):
                continue
            body = line.split("=", 1)[1].strip().strip('"') if "=" in line else ""
            if not body:
                continue
            sym = line.split("hq_str_", 1)[1].split("=")[0]
            if sym == INDEX_CODE:
                continue
            fields = body.split(",")
            code = sym[2:].zfill(6)
            try:
                price = float(fields[3])
                prev = float(fields[2])
            except (ValueError, IndexError):
                continue
            if price <= 0 or prev <= 0:
                continue
            out[code] = {
                "name": fields[0], "price": price, "prev": prev,
                "pct": price / prev - 1.0,
                "open": float(fields[1] or 0), "high": float(fields[4] or 0),
                "low": float(fields[5] or 0), "volume": float(fields[8] or 0),
                "amount": float(fields[9] or 0),
            }
    return out


def fetch_index():
    try:
        req = urllib.request.Request(QUOTE_URL.format(codes=INDEX_CODE), headers=_HEAD)
        raw = urllib.request.urlopen(req, timeout=10).read().decode("gbk", "replace")
        body = raw.split('"')[1]
        f = body.split(",")
        return {"name": f[0], "price": float(f[1]), "chg": float(f[2]),
                "pct": float(f[3]) / 100.0}
    except Exception as exc:
        print("index fetch failed:", exc)
        return None


def _event(text):
    stamp = datetime.now().strftime("%H:%M:%S")
    with LOCK:
        STATE["events"].insert(0, f"{stamp}  {text}")
        del STATE["events"][40:]


def quotes_loop(stop, interval=5.0):
    global QUOTES
    while not stop.is_set():
        uni = pd.read_csv(UNIVERSE, dtype={"code": str})
        symbols = [_symbol(c) for c in uni["code"]]
        quotes = fetch_quotes(symbols)
        index = fetch_index()
        qdate = datetime.now().strftime("%Y-%m-%d")
        breadth = None
        q5_live = None
        if quotes:
            pcts = np.array([q["pct"] for q in quotes.values()])
            amt = sum(q["amount"] for q in quotes.values())
            breadth = {"n": len(quotes), "up": int((pcts > 0.0001).sum()),
                       "down": int((pcts < -0.0001).sum()),
                       "flat": int((abs(pcts) <= 0.0001).sum()),
                       "median": float(np.median(pcts)), "amount": amt}
        with LOCK:
            QUOTES = quotes
            held = [h["code"] for h in STATE["holdings"]]
            if held and quotes:
                rets = [quotes[c]["pct"] for c in held if c in quotes]
                if rets:
                    q5_live = {"n": len(rets), "mean": float(np.mean(rets)),
                               "up": int((np.array(rets) > 0).sum()),
                               "down": int((np.array(rets) < 0).sum())}
            STATE["quote_ts"] = datetime.now().strftime("%H:%M:%S")
            STATE["index"] = index
            STATE["breadth"] = breadth
            STATE["q5"] = q5_live
            STATE["market"] = "open" if _market_open() else "closed"
            hist = STATE["history"]
            hist.append({"t": datetime.now().strftime("%H:%M:%S"),
                         "median": breadth["median"] if breadth else None,
                         "up": breadth["up"] if breadth else None,
                         "down": breadth["down"] if breadth else None,
                         "q5": q5_live["mean"] if q5_live else None})
            del hist[:-1500]
        time.sleep(interval if _market_open() else 60.0)


def build_model():
    """用日线 + 今日实时价重算截面模型，返回 (as_of, weights, scores, holdings)。"""
    close, volume = xs.load_panel(PRICES)
    bench = models.load_series("hs300").set_index("date")["ret"]
    today = pd.Timestamp(datetime.now().date())
    with LOCK:
        quotes = dict(QUOTES)
    if quotes:
        if today not in close.index:
            new_row_c = pd.Series(np.nan, index=close.columns, dtype=float)
            new_row_v = pd.Series(np.nan, index=close.columns, dtype=float)
            close = pd.concat([close, pd.DataFrame([new_row_c], index=[today])])
            volume = pd.concat([volume, pd.DataFrame([new_row_v], index=[today])])
        for code, q in quotes.items():
            if int(code) in close.columns:
                close.loc[today, int(code)] = q["price"]
                volume.loc[today, int(code)] = q["volume"]
    months = xs.monthly_last_dates(close)
    panels = xs.factor_panels(close, volume, bench)
    sections = xs.build_sections(close, panels, months, keep_last=True)
    xs.add_zscores(sections)
    weights, scores = xs.fit_ridge(sections, min_train=12)
    if not scores:
        return None
    latest_date = sections[-1]["date"]
    sc = scores[latest_date]
    n_top = max(int(round(len(sc) * 0.2)), 1)
    top = sc.sort_values(ascending=False).head(n_top)
    w = weights[latest_date]
    names = {}
    try:
        uni = pd.read_csv(UNIVERSE, dtype={"code": str})
        names = dict(zip(uni["code"], uni["name"]))
    except Exception:
        pass
    return {
        "as_of": str(pd.Timestamp(latest_date).date()),
        "n_scores": int(len(sc)),
        "weights": {f: float(w[f]) for f in xs.FACTORS},
        "scores": {str(c).zfill(6): float(sc[c]) for c in sc.index},
        "top10": [str(c) for c in top.index[:10]],
        "holdings": [{"code": str(c).zfill(6), "name": names.get(str(c).zfill(6), str(c).zfill(6)),
                      "score": float(sc[c])} for c in top.index],
    }


def model_loop(stop, interval=45.0):
    while not stop.is_set():
        try:
            built = build_model()
        except Exception as exc:
            _event(f"模型重算失败: {exc}")
            time.sleep(interval)
            continue
        if built is None:
            time.sleep(interval)
            continue
        with LOCK:
            quotes = dict(QUOTES)
            prev = dict(LAST_MODEL)
            LAST_MODEL.clear()
            LAST_MODEL.update({"weights": built["weights"],
                               "scores": built["scores"],
                               "holdings": [h["code"] for h in built["holdings"]],
                               "top10": built["top10"],
                               "ranks": {c: i + 1 for i, c in enumerate(
                                   sorted(built["scores"], key=lambda c: -built["scores"][c]))}})
            weights = []
            for f in xs.FACTORS:
                weights.append({"name": xs.FACTOR_CN[f], "w": built["weights"][f],
                                "delta": built["weights"][f] - prev["weights"].get(f, built["weights"][f])})
            ranks = LAST_MODEL["ranks"]
            holdings = []
            for h in built["holdings"]:
                q = quotes.get(h["code"])
                prev_score = prev["scores"].get(h["code"])
                prev_rank = (prev.get("ranks") or {}).get(h["code"])
                holdings.append({
                    "code": h["code"], "name": h["name"], "score": h["score"],
                    "delta": (h["score"] - prev_score) if prev_score is not None else None,
                    "rank": ranks.get(h["code"]),
                    "drank": (prev_rank - ranks[h["code"]]) if prev_rank and h["code"] in ranks else None,
                    "price": q["price"] if q else None,
                    "pct": q["pct"] if q else None,
                    "amount": q["amount"] if q else None,
                })
            entered = [] if not prev["top10"] else [c for c in built["holdings"] if c["code"] in
                       set(built["top10"]) - set(prev["top10"])]
            exited = [] if not prev["top10"] else [c for c in built["top10"] if c in
                      set(prev["top10"]) - set(built["top10"])]
            STATE["model_ts"] = datetime.now().strftime("%H:%M:%S")
            STATE["holdings"] = holdings
            STATE["weights"] = weights
            STATE["changes"] = {"entered": [h["name"] for h in entered],
                                "exited": exited,
                                "first": not prev["top10"],
                                "as_of": built["as_of"],
                                "n_scores": built["n_scores"]}
            STATE["meta"] = {"as_of": built["as_of"], "n_scores": built["n_scores"],
                             "universe": len(holdings)}
        _event(f"模型重算: 截面 {built['as_of']}，{built['n_scores']} 只，持仓 {len(built['holdings'])} 只")
        time.sleep(interval)


def snapshot():
    with LOCK:
        data = json.loads(json.dumps(STATE))
    return data


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        payload = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.path.split("?")[0] in ("/", "/index.html"):
            try:
                with open(PAGE, encoding="utf-8") as fh:
                    self._send(200, fh.read(), "text/html; charset=utf-8")
            except OSError:
                self._send(500, "index.html missing", "text/plain")
        elif self.path.startswith("/api/state"):
            self._send(200, json.dumps(snapshot(), ensure_ascii=False))
        elif self.path.startswith("/api/model/refresh"):
            threading.Thread(target=build_model, daemon=True).start()
            self._send(200, json.dumps({"ok": True}))
        else:
            self._send(404, "not found", "text/plain")


def main():
    ap = argparse.ArgumentParser(description="cross-section live dashboard")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    stop = threading.Event()
    threading.Thread(target=quotes_loop, args=(stop,), daemon=True).start()
    threading.Thread(target=model_loop, args=(stop,), daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"live dashboard: http://127.0.0.1:{args.port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        stop.set()


if __name__ == "__main__":
    main()
