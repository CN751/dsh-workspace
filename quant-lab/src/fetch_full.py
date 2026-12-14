"""全市场前复权日线 + 行业映射抓取。

数据源（2026-12 实测）：
- 雪球 kline（type=before 前复权，1000 根/请求，需先取 cookie）
- 新浪市场中心：市值榜（hs_a）、行业节点与成分

输出：
- data/full_universe.csv   code,name,mktcap,symbol
- data/full_prices.csv     date,code,open,high,low,close,volume
- data/full_industries.csv code,industry
"""
import csv
import datetime as dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
START = "2018-01-01"
TOP = 800
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"


def get(url, ref="https://finance.sina.com.cn/", timeout=20, retries=4, cookie=None):
    last = None
    for attempt in range(retries):
        try:
            headers = {"User-Agent": UA, "Referer": ref}
            if cookie:
                headers["Cookie"] = cookie
            req = urllib.request.Request(url, headers=headers)
            return urllib.request.urlopen(req, timeout=timeout).read()
        except Exception as exc:
            last = exc
            time.sleep(0.5 * (attempt + 1))
    raise last


def symbol_of(code):
    code = str(code).zfill(6)
    if len(code) != 6 or not code.isdigit():
        return None
    if code[0] in "56":
        return "sh" + code
    if code[0] in "03":
        return "sz" + code
    return None


def fetch_universe(top=TOP):
    out, page = [], 1
    while len(out) < top:
        url = ("https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
               f"Market_Center.getHQNodeData?page={page}&num=100&sort=mktcap&asc=0&node=hs_a")
        arr = json.loads(get(url).decode("gbk", "ignore"))
        if not arr:
            break
        for a in arr:
            code = str(a.get("code", "")).zfill(6)
            sym = symbol_of(code)
            if sym:
                out.append({"code": code, "name": a.get("name", ""),
                            "mktcap": float(a.get("mktcap") or 0), "symbol": sym})
        page += 1
        if page > 20:
            break
    return out[:top]


def fetch_industries():
    raw = json.loads(get("https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
                         "Market_Center.getHQNodes").decode("gbk", "ignore"))
    leaves = []

    def collect(x):
        if isinstance(x, list):
            if len(x) == 3 and isinstance(x[0], str) and isinstance(x[1], str) and isinstance(x[2], str):
                leaves.append((x[0], x[2]))
                return
            for y in x:
                collect(y)

    collect(raw)
    nodes = [(n, c) for n, c in leaves if c.startswith("new_")]
    print(f"industry nodes: {len(nodes)}", flush=True)
    mapping = {}
    for name, node in nodes:
        for page in range(1, 7):
            url = ("https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
                   f"Market_Center.getHQNodeData?page={page}&num=100&sort=mktcap&asc=0&node={urllib.parse.quote(node)}")
            try:
                arr = json.loads(get(url).decode("gbk", "ignore"))
            except Exception:
                break
            if not arr:
                break
            for a in arr:
                code = str(a.get("code", "")).zfill(6)
                if code.isdigit():
                    mapping.setdefault(code, name)
            if len(arr) < 100:
                break
    return mapping


def xq_cookie():
    raw = get("https://xueqiu.com/", ref="https://xueqiu.com/")
    req = urllib.request.Request("https://xueqiu.com/", headers={"User-Agent": UA})
    resp = urllib.request.urlopen(req, timeout=20)
    cookies = resp.headers.get_all("Set-Cookie") or []
    return "; ".join(c.split(";")[0] for c in cookies)


def fetch_qfq_xueqiu(sym, cookie):
    xq = ("SH" if sym.startswith("sh") else "SZ") + sym[2:]
    rows = {}
    end_ms = int(time.time() * 1000)
    for _ in range(10):
        url = ("https://stock.xueqiu.com/v5/stock/chart/kline.json?"
               f"symbol={xq}&begin={end_ms}&period=day&type=before&count=-1000")
        data = json.loads(get(url, ref="https://xueqiu.com/", cookie=cookie))
        items = (data.get("data") or {}).get("item") or []
        if not items:
            break
        for it in items:
            ts, vol, o, h, l, c = it[0], it[1], it[2], it[3], it[4], it[5]
            date = (dt.datetime.utcfromtimestamp(ts / 1000 + 8 * 3600)).date().isoformat()
            rows[date] = (float(o), float(h), float(l), float(c), float(vol))
        first = min(rows)
        if first <= START:
            break
        end_ms = int(time.mktime(dt.date.fromisoformat(first).timetuple()) * 1000) - 86400000
        time.sleep(0.05)
    return rows


def main(refresh=False, top=TOP, skip_universe=False, skip_industries=False):
    os.makedirs(DATA, exist_ok=True)
    upath = os.path.join(DATA, "full_universe.csv")
    ppath = os.path.join(DATA, "full_prices.csv")
    ipath = os.path.join(DATA, "full_industries.csv")

    if skip_universe and os.path.exists(upath):
        stock = list(csv.DictReader(open(upath, encoding="utf-8")))
        print(f"universe cached: {len(stock)}")
    else:
        stock = fetch_universe(top)
        with open(upath, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["code", "name", "mktcap", "symbol"])
            w.writeheader()
            w.writerows(stock)
        print(f"universe: {len(stock)}", flush=True)

    if refresh and os.path.exists(ppath):
        os.remove(ppath)
    if True:  # 总是增量抓取缺失的代码；--refresh 会先删除旧文件重抓
        cookie = xq_cookie()
        have = set()
        header = ["date", "code", "open", "high", "low", "close", "volume"]
        if not refresh and os.path.exists(ppath):
            valid = []
            with open(ppath, encoding="utf-8") as fh:
                for row in csv.reader(fh):
                    if len(row) == 7 and (row[0] == "date" or row[1].isdigit()):
                        valid.append(row)
            with open(ppath, "w", newline="", encoding="utf-8") as fh:
                csv.writer(fh).writerows(valid)
            for row in valid:
                if row[0] != "date":
                    have.add(row[1])
            print(f"resume: {len(have)} codes already in prices", flush=True)
        todo = [s for s in stock if s["code"] not in have]
        done = errors = ok = 0
        with open(ppath, "a" if have else "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            if not have:
                w.writerow(header)
            with ThreadPoolExecutor(max_workers=4) as ex:
                futs = {ex.submit(fetch_qfq_xueqiu, s["symbol"], cookie): s for s in todo}
                for fut in as_completed(futs):
                    s = futs[fut]
                    rows = None
                    try:
                        rows = fut.result()
                    except Exception as exc:
                        errors += 1
                        if errors <= 5:
                            print("ERR", s["code"], str(exc)[:70], flush=True)
                    if rows:
                        ok += 1
                        for date in sorted(rows):
                            o, h, l, c, v = rows[date]
                            w.writerow([date, s["code"], o, h, l, c, v])
                        fh.flush()
                    done += 1
                    if done % 25 == 0:
                        print(f"kline {done}/{len(todo)} ok={ok} err={errors}", flush=True)
        print(f"kline done: ok={ok} errors={errors}", flush=True)
    else:
        print("prices cached")

    if not skip_industries and (refresh or not os.path.exists(ipath)):
        ind = fetch_industries()
        with open(ipath, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["code", "industry"])
            for code in sorted(ind):
                w.writerow([code, ind[code]])
        print(f"industries: {len(ind)}", flush=True)
    else:
        print("industries cached/skip")


if __name__ == "__main__":
    main(refresh="--refresh" in sys.argv, top=int(sys.argv[sys.argv.index("--top") + 1]) if "--top" in sys.argv else TOP,
         skip_universe="--skip-universe" in sys.argv, skip_industries="--skip-industries" in sys.argv)
