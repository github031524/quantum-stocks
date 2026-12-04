#!/usr/bin/env python3
"""Build data/screen.json for the Quantum Stocks page.

Pulls FMP (primary) and Yahoo Finance (fallback for price / 52-week high),
applies data/overrides.json, and writes one row per ticker in US dollars.

Env:
  FMP_API_KEY   required unless FMP_FIXTURES is set
  FMP_FIXTURES  optional folder of saved FMP answers, for offline tests
"""
import datetime as dt
import json
import math
import os
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TICKERS = ["QUBT", "LAES", "INFQ", "QNT", "QBTS", "XNDU", "RGTI", "HQ",
           "IQMX", "IONQ", "GIW", "BTQ", "ARQQ", "PSQL", "QNC"]
FX = ["CADUSD", "SGDUSD", "EURUSD"]
FMP = "https://financialmodelingprep.com/stable/"
DAY = 86400.0
DERIVATIVE = re.compile(r"option|warrant|right|unit|note|debenture|preferred", re.I)
NAME_SUFFIX = re.compile(r"\s+(Class [A-Z]\b.*|Ordinary Shares?.*|Common Stock.*)$", re.I)
NAME_WORDS = re.compile(r"\b(Inc|Incorporated|Corp|Corporation|Co|Ltd|Limited|Holdings?|S ?A|Oyj|plc|AG|NV|Group|Technologies|Technology)\b", re.I)

errors = []


def fetch_json(url, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 quantum-stocks"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(str(last))


def fmp(path, **params):
    fixtures = os.environ.get("FMP_FIXTURES")
    if fixtures:
        key = path.replace("/", "_") + "_" + "_".join(f"{k}-{v}" for k, v in sorted(params.items()) if k != "limit")
        f = pathlib.Path(fixtures) / f"{key}.json"
        return json.loads(f.read_text()) if f.exists() else []
    params["apikey"] = os.environ["FMP_API_KEY"]
    data = fetch_json(FMP + path + "?" + urllib.parse.urlencode(params))
    if isinstance(data, dict) and ("Error Message" in data or "error" in data):
        raise RuntimeError(data.get("Error Message") or data.get("error"))
    return data if isinstance(data, list) else []


def yahoo_quote(sym):
    if os.environ.get("FMP_FIXTURES"):
        return {}
    d = fetch_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=1d&interval=1d")
    m = d["chart"]["result"][0]["meta"]
    return {"symbol": sym, "price": m.get("regularMarketPrice"), "yearHigh": m.get("fiftyTwoWeekHigh"),
            "name": m.get("longName") or m.get("shortName") or sym}


def num(v):
    try:
        if v is None or v == "":
            return None
        f = float(v)
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def rnd(v, d):
    if v is None or v != v or v in (float("inf"), float("-inf")):
        return None
    f = 10 ** d
    return math.floor(v * f + 0.5) / f  # same rounding as the Claude dashboard (Math.round)


def months_between(a, b):
    da, db = dt.date.fromisoformat(a[:10]), dt.date.fromisoformat(b[:10])
    return min(12, max(1, round((da - db).days / 30.44)))


def clean_name(name, sym):
    n = NAME_SUFFIX.sub("", str(name or sym))
    n = re.sub(r"[,.]", " ", n)
    n = NAME_WORDS.sub("", n)
    n = re.sub(r"\s+", " ", n).strip()
    return n or sym


def safe(label, fn, default):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        errors.append(f"{label}: {e}")
        return default


def main():
    if not os.environ.get("FMP_API_KEY") and not os.environ.get("FMP_FIXTURES"):
        sys.exit("FMP_API_KEY is not set. Add it under Settings > Secrets and variables > Actions.")
    prev = {}
    screen_path = DATA / "screen.json"
    if screen_path.exists():
        prev = {r["symbol"]: r for r in json.loads(screen_path.read_text()).get("rows", [])}
    overrides = {r["symbol"]: r for r in json.loads((DATA / "overrides.json").read_text())["rows"]}

    quotes = {q["symbol"]: q for q in safe("quotes", lambda: fmp("batch-quote", symbols=",".join(TICKERS)), [])}
    fx = {q["symbol"]: num(q.get("price")) for q in safe("fx", lambda: fmp("batch-quote-short", symbols=",".join(FX)), [])}

    def rate(cur):
        if not cur or cur == "USD":
            return 1.0
        return fx.get(cur + "USD")

    t = dt.date.today()
    try:
        cut = t.replace(year=t.year - 1).isoformat()
    except ValueError:  # Feb 29
        cut = t.replace(year=t.year - 1, day=28).isoformat()
    rows = []
    for sym in TICKERS:
        q = quotes.get(sym)
        price_src = "FMP"
        if not q or num(q.get("price")) is None:
            q = safe(f"{sym} yahoo", lambda: yahoo_quote(sym), {})
            price_src = "Yahoo"
        bs_rows = safe(f"{sym} balance sheet", lambda: fmp("balance-sheet-statement", symbol=sym, period="quarter", limit=1), None)
        cf_rows = safe(f"{sym} cash flow", lambda: fmp("cash-flow-statement", symbol=sym, period="quarter", limit=5), None)
        ins = safe(f"{sym} insider", lambda: fmp("insider-trading/search", symbol=sym, page=0, limit=1000), None)
        old = prev.get(sym, {})
        ov = overrides.get(sym, {})
        bs = (bs_rows or [{}])[0] if bs_rows else {}

        bs_cur = bs.get("reportedCurrency") or "USD"
        bs_rate = rate(bs_cur)
        ov_rate = rate(ov.get("currency") or bs_cur)

        price, high = num(q.get("price")), num(q.get("yearHigh"))
        debt = num(bs.get("totalDebt")) * bs_rate if num(bs.get("totalDebt")) is not None and bs_rate else None
        cash = None
        if num(ov.get("cashLocal")) is not None and ov_rate:
            cash = num(ov["cashLocal"]) * ov_rate
        elif num(bs.get("cashAndShortTermInvestments")) is not None and bs_rate:
            cash = num(bs["cashAndShortTermInvestments"]) * bs_rate

        burn = None
        if num(ov.get("burnPerMonthLocal")) is not None and ov_rate:
            burn = num(ov["burnPerMonthLocal"]) * ov_rate
        elif cf_rows:
            cf = sorted(cf_rows, key=lambda r: r["date"], reverse=True)
            last = dt.date.fromisoformat(cf[0]["date"][:10])
            months, flow = 0, 0.0
            for k, r in enumerate(cf):
                if (last - dt.date.fromisoformat(r["date"][:10])).days > 330:
                    break
                if k + 1 < len(cf):
                    length = months_between(r["date"], cf[k + 1]["date"])
                elif k > 0:
                    length = months_between(cf[k - 1]["date"], r["date"])
                else:
                    length = 3
                fcf = num(r.get("freeCashFlow"))
                if fcf is None:
                    fcf = (num(r.get("operatingCashFlow")) or 0) + (num(r.get("capitalExpenditure")) or 0)
                flow += fcf
                months += length
            cf_rate = rate(cf[0].get("reportedCurrency") or "USD")
            if months and cf_rate:
                burn = -flow / months * cf_rate

        runway_mo = None
        if ov.get("spac"):
            runway = "SPAC"
        elif cash is None or burn is None:
            runway = "n/a"
        elif burn <= 0:
            runway = "Cash-flow positive"
        else:
            runway_mo = rnd(cash / burn, 1)
            runway = f"{runway_mo:.1f}"

        buys_n = sells_n = 0
        buys_v = sells_v = 0.0
        if ins is not None:
            for t in ins:
                d = str(t.get("transactionDate") or "")[:10]
                if not d or d < cut or DERIVATIVE.search(t.get("securityName") or ""):
                    continue
                code = str(t.get("transactionType") or "")[:1]
                value = (num(t.get("securitiesTransacted")) or 0) * (num(t.get("price")) or 0)
                if code == "P":
                    buys_n += 1
                    buys_v += value
                elif code == "S":
                    sells_n += 1
                    sells_v += value

        row = {
            "symbol": sym,
            "name": clean_name(q.get("name"), sym),
            "price": rnd(price, 2),
            "offHighPct": rnd((1 - price / high) * 100, 1) if price is not None and high else None,
            "debtM": rnd(debt / 1e6, 1) if debt is not None else None,
            "cashM": rnd(cash / 1e6, 1) if cash is not None else None,
            "burnM": rnd(burn / 1e6, 2) if burn is not None else None,
            "runway": runway,
            "runwayMo": runway_mo,
            "buysN": buys_n, "buysM": rnd(buys_v / 1e6, 2),
            "sellsN": sells_n, "sellsM": rnd(sells_v / 1e6, 2),
            "asOf": ov.get("asOf") or bs.get("date"),
            "priceSource": price_src,
        }
        # A feed that failed today keeps yesterday's value instead of going blank.
        if bs_rows is None or cf_rows is None:
            for k in ("debtM", "cashM", "burnM", "runway", "runwayMo", "asOf"):
                if k in old:
                    row[k] = old[k]
        if ins is None:
            for k in ("buysN", "buysM", "sellsN", "sellsM"):
                if k in old:
                    row[k] = old[k]
        if row["price"] is None and old.get("price") is not None:
            row["price"], row["offHighPct"], row["name"] = old["price"], old.get("offHighPct"), old.get("name", sym)
        rows.append(row)

    out = {"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "rows": rows, "errors": errors}
    screen_path.write_text(json.dumps(out, indent=1) + "\n")
    print(f"{len(rows)} rows, {len(errors)} errors")
    for e in errors:
        print("  " + e)
    if not quotes and not prev:
        sys.exit(1)


if __name__ == "__main__":
    main()
