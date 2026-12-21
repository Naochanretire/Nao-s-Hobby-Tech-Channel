"""最新の相場データを取得して latest.json に保存する(GitHub Actions 用)"""
import datetime as dt, io, json, re, sys, urllib.request
import yfinance as yf

START = "2026-09-01"  # HTML内蔵データと重なる期間から取得
SYMBOLS = ["^GSPC", "^NDX", "^DJI", "^SOX", "^NYFANG", "VT", "TOK", "VYM", "SCHD",
           "^N225", "1306.T", "^BSESN", "EEM", "BTC-USD", "^TNX", "JPY=X",
           "GC=F", "CL=F", "1343.T"]
MOF = "https://www.mof.go.jp/jgbs/reference/interest_rate/"
ERA = {"S": 1925, "H": 1988, "R": 2018}

def csv_rows(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        text = r.read().decode("shift_jis", errors="replace")
    return [[c.strip().strip('"') for c in line.split(",")] for line in text.splitlines()]

def to_date(s):
    m = re.match(r"^\s*([SHR]?)(\d{1,4})[./-](\d{1,2})[./-](\d{1,2})", s)
    if not m:
        return None
    era, y, mo, d = m.groups()
    return f"{int(y) + ERA.get(era, 0):04d}-{int(mo):02d}-{int(d):02d}"

def column(rows, head, name):
    out, ci = {}, None
    for c in rows:
        if ci is None:
            if c[0] == head and name in c:
                ci = c.index(name)
            continue
        d = to_date(c[0])
        try:
            if d and d >= START:
                out[d] = float(c[ci])
        except (ValueError, IndexError):
            pass
    return out

def yahoo(sym):
    close = yf.Ticker(sym).history(start=START, auto_adjust=True)["Close"].dropna()
    return {i.strftime("%Y-%m-%d"): round(float(v), 6) for i, v in close.items()}

def jgb():
    data = column(csv_rows(MOF + "historical/jgbcm_all.csv"), "基準日", "10年")
    data.update(column(csv_rows(MOF + "jgbcm.csv"), "基準日", "10年"))
    return data

def ttm():
    return column(csv_rows("https://www.mizuhobank.co.jp/market/csv/quote.csv"), "Date", "USD")

def main():
    try:
        with open("latest.json", encoding="utf-8") as f:
            series = json.load(f)["series"]
    except (OSError, ValueError, KeyError):
        series = {}
    jobs = {s: (lambda s=s: yahoo(s)) for s in SYMBOLS}
    jobs.update({"jgb10": jgb, "ttm": ttm})
    ok = 0
    for key, job in jobs.items():
        try:
            data = job()
            if not data:
                raise ValueError("データなし")
            series[key] = {**series.get(key, {}), **data}
            ok += 1
            print("OK", key, max(data))
        except Exception as e:  # 1件の失敗では止めない
            print("NG", key, e)
    if not ok:
        sys.exit("全件失敗")
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    with open("latest.json", "w", encoding="utf-8") as f:
        json.dump({"updated": now.strftime("%Y-%m-%d %H:%M"), "series": series}, f, separators=(",", ":"))
    print(f"{ok}/{len(jobs)} 件を保存")

if __name__ == "__main__":
    main()
