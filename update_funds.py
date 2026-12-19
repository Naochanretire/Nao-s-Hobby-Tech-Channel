#!/usr/bin/env python3
"""Fetch Yahoo Finance chart data for the built-in fund list and write data.json."""
import json, re, time, datetime, urllib.request, urllib.error
from zoneinfo import ZoneInfo
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "dividend-sim.html"
OUT = ROOT / "data.json"
UA = "Mozilla/5.0 (compatible; NaoDividendDataBot/1.0; +https://github.com/)"


def load_funds():
    text = HTML.read_text(encoding="utf-8")
    m = re.search(r"/\*__FUNDS_START__\*/(.*?)/\*__FUNDS_END__\*/", text, re.S)
    if not m:
        raise RuntimeError("DEFAULT_FUNDS marker not found in dividend-sim.html")
    return json.loads(m.group(1).strip())


def get_chart(ticker):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/" +
           urllib.parse.quote(ticker, safe="") + "?range=11y&interval=1mo&events=div")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=18) as r:
                data = json.loads(r.read().decode("utf-8"))
            result = data.get("chart", {}).get("result")
            if not result:
                raise ValueError(data.get("chart", {}).get("error") or "empty chart result")
            return result[0]
        except Exception as e:
            last = e
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
    raise last


def metrics(result):
    meta = result.get("meta") or {}
    price = meta.get("regularMarketPrice")
    if not price or float(price) <= 0:
        raise ValueError("regularMarketPrice unavailable")
    events = (result.get("events") or {}).get("dividends") or {}
    divs = []
    for item in events.values():
        amount = float(item.get("amount") or 0)
        ts = int(item.get("date") or 0)
        if amount > 0 and ts:
            divs.append((ts, amount))
    divs.sort()
    now = datetime.datetime.now(datetime.timezone.utc).timestamp()
    ttm = [d for d in divs if d[0] >= now - 366 * 86400]
    ttm_sum = sum(x[1] for x in ttm)
    yield_pct = round(ttm_sum / float(price) * 100, 2)
    current_year = datetime.datetime.now(datetime.timezone.utc).year
    yearly = {}
    for ts, amount in divs:
        year = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).year
        if year < current_year:
            yearly[year] = yearly.get(year, 0) + amount
    years = sorted(yearly)
    cagr = None
    if len(years) >= 2:
        start_idx = 1 if len(years) >= 4 and yearly[years[0]] < yearly[years[1]] * 0.5 else 0
        first_year = years[start_idx]
        first = yearly[first_year]
        end = ttm_sum if ttm_sum > 0 else yearly[years[-1]]
        span = max(1, current_year - first_year)
        if first > 0 and end > 0:
            cagr = round((pow(end / first, 1 / span) - 1) * 100, 2)
            cagr = max(-30, min(30, cagr))
    count = len(ttm)
    freq = None
    monthly = None
    if count >= 10:
        freq, monthly = f"毎月(年{count}回)", True
    elif count >= 1:
        freq, monthly = f"年{count}回", False
    return {"price": round(float(price), 2), "yieldPct": yield_pct,
            "cagrPct": cagr, "freq": freq, "isMonthly": monthly}


def main():
    funds = load_funds()
    out = []
    ok = 0
    for fund in funds:
        item = {"id": fund.get("id"), "ticker": fund.get("ticker"), "ok": False}
        ticker = fund.get("ticker")
        if not ticker or ticker == "CUSTOM":
            item.update({k: None for k in ("price", "yieldPct", "cagrPct", "freq", "isMonthly")})
            out.append(item)
            continue
        try:
            item.update(metrics(get_chart(ticker)))
            item["ok"] = True
            ok += 1
            print(f"OK {ticker}")
        except Exception as e:
            item.update({k: None for k in ("price", "yieldPct", "cagrPct", "freq", "isMonthly")})
            item["error"] = str(e)[:180]
            print(f"FAIL {ticker}: {e}")
        out.append(item)
        time.sleep(0.35)
    payload = {
        "schemaVersion": 1,
        "asOf": datetime.datetime.now(ZoneInfo("Asia/Tokyo")).date().isoformat(),
        "updatedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "source": "Yahoo Finance Chart API",
        "successCount": ok,
        "totalCount": len(funds),
        "funds": out,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT}: {ok}/{len(funds)} successful")
    if ok == 0:
        raise SystemExit("No ticker data could be updated; keeping workflow from committing an empty snapshot.")


if __name__ == "__main__":
    import urllib.parse
    main()
