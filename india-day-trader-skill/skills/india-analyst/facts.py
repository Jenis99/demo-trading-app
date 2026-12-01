#!/usr/bin/env python3
"""India Earnings Analyst: a company's reported quarters (revenue, operating and
net margins, net profit, EPS), each against the same quarter a year earlier,
in Indian financial-year quarters (Q1 = Apr-Jun) and rupees crore. Plus the next
results board meeting from NSE's event calendar (best effort).

    python3 facts.py RELIANCE
    python3 facts.py TCS --quarters 8 --json
"""

import argparse
import datetime
import json
import sys
import time
import urllib.parse

import indiamarket as im

TYPES = ["quarterlyTotalRevenue", "quarterlyGrossProfit", "quarterlyOperatingIncome", "quarterlyNetIncome",
         "quarterlyNetIncomeCommonStockholders", "quarterlyDilutedEPS", "quarterlyBasicEPS"]
TS_PATH = "/ws/fundamentals-timeseries/v1/finance/timeseries/%s?symbol=%s&type=%s&period1=%d&period2=%d"
CRORE = 1e7


def fy_label(d):
    """2026-09-30 -> 'Q2 FY27 (Jul-Sep 2026)'."""
    q = {6: 1, 9: 2, 12: 3, 3: 4}.get(d.month)
    if q is None:
        return d.isoformat()
    fy = d.year + 1 if d.month >= 4 else d.year
    months = {1: "Apr-Jun", 2: "Jul-Sep", 3: "Oct-Dec", 4: "Jan-Mar"}[q]
    return "Q%d FY%02d (%s %d)" % (q, fy % 100, months, d.year)


def parse_timeseries(doc):
    """Yahoo fundamentals-timeseries -> {date: {field: value}}, field without the 'quarterly' prefix."""
    res = ((doc or {}).get("timeseries") or {}).get("result") or []
    out = {}
    for r in res:
        types = (r.get("meta") or {}).get("type") or []
        for t in types:
            for item in r.get(t) or []:
                if not item:
                    continue
                v = (item.get("reportedValue") or {}).get("raw")
                d = item.get("asOfDate")
                if v is None or not d:
                    continue
                if item.get("currencyCode") and item["currencyCode"] != "INR":
                    out.setdefault("_currency", item["currencyCode"])
                key = t[len("quarterly"):] if t.startswith("quarterly") else t
                out.setdefault(d, {})[key] = float(v)
    cur = out.pop("_currency", None)
    rows = {datetime.date.fromisoformat(k): v for k, v in out.items()}
    return dict(sorted(rows.items())), cur


def pct_change(a, b):
    if a is None or b is None or b == 0:
        return None
    return (a / b - 1) * 100 if b > 0 else None


def build(rows, quarters):
    dates = sorted(rows)
    table = []
    for d in dates[-quarters:]:
        r = rows[d]
        rev = r.get("TotalRevenue")
        ni = r.get("NetIncome", r.get("NetIncomeCommonStockholders"))
        op = r.get("OperatingIncome")
        eps = r.get("DilutedEPS", r.get("BasicEPS"))
        ya = d.replace(year=d.year - 1) if not (d.month == 2 and d.day == 29) else d.replace(year=d.year - 1, day=28)
        prev = rows.get(ya) or {}
        table.append({
            "quarter": fy_label(d), "date": d.isoformat(),
            "revenue_cr": rev / CRORE if rev is not None else None,
            "revenue_yoy": pct_change(rev, prev.get("TotalRevenue")),
            "op_margin": op / rev * 100 if (op is not None and rev) else None,
            "net_margin": ni / rev * 100 if (ni is not None and rev) else None,
            "net_profit_cr": ni / CRORE if ni is not None else None,
            "net_profit_yoy": pct_change(ni, prev.get("NetIncome", prev.get("NetIncomeCommonStockholders"))),
            "eps": eps, "eps_yoy": pct_change(eps, prev.get("DilutedEPS", prev.get("BasicEPS"))),
        })
    ttm = None
    if len(dates) >= 4:
        last4 = [rows[d] for d in dates[-4:]]
        def s(k, alt=None):
            vals = [x.get(k, x.get(alt)) if alt else x.get(k) for x in last4]
            return sum(vals) if all(v is not None for v in vals) else None
        rev, ni, eps = s("TotalRevenue"), s("NetIncome", "NetIncomeCommonStockholders"), s("DilutedEPS", "BasicEPS")
        ttm = {"revenue_cr": rev / CRORE if rev else None, "net_profit_cr": ni / CRORE if ni else None, "eps": eps,
               "through": fy_label(dates[-1])}
    return table, ttm


def next_results(doc, today):
    rows = doc if isinstance(doc, list) else (doc or {}).get("data") or []
    out = []
    for r in rows:
        purpose = (r.get("purpose") or "") + " " + (r.get("bm_desc") or "")
        try:
            d = datetime.datetime.strptime(r.get("date") or r.get("bm_date") or "", "%d-%b-%Y").date()
        except ValueError:
            continue
        if d >= today and "result" in purpose.lower():
            out.append((d, purpose.strip()))
    return sorted(out)


def fmt(x, kind):
    if x is None:
        return "n/a"
    if kind == "cr":
        return im.money(x, 0) + " cr"
    if kind == "pct":
        return "%.1f%%" % x
    if kind == "chg":
        return "%+.1f%%" % x
    return im.money(x)


def main(argv=None):
    im.setup_output()
    p = argparse.ArgumentParser(description="India Earnings Analyst")
    p.add_argument("symbol")
    p.add_argument("--quarters", type=int, default=6)
    p.add_argument("--no-nse", action="store_true")
    p.add_argument("--offline", help="a saved Yahoo fundamentals-timeseries JSON")
    p.add_argument("--offline-nse", help="a saved NSE event-calendar JSON")
    p.add_argument("--now")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    sym = im.norm_symbol(a.symbol)
    now = im.parse_now(a.now) if a.now else im.now_ist()
    try:
        if a.offline:
            doc = json.loads(im.read_maybe_gz(a.offline))
        else:
            y = im.to_yahoo(sym)
            end = int(time.time())
            doc = json.loads(im.yahoo_get(TS_PATH % (urllib.parse.quote(y), urllib.parse.quote(y), ",".join(TYPES),
                                                     end - 6 * 366 * 86400, end)))
        rows, cur = parse_timeseries(doc)
    except (im.MarketError, ValueError) as e:
        im.die("Could not read %s's quarters from Yahoo (%s). Read the results on nseindia.com or the company's "
               "site instead." % (sym, e))
    if not rows:
        im.die("Yahoo has no quarterly numbers for %s. Read the results filed on nseindia.com instead." % sym)
    table, ttm = build(rows, a.quarters)
    upcoming = []
    if not a.no_nse:
        try:
            if a.offline_nse:
                ev = im.read_json(a.offline_nse, [])
            else:
                ev = im.NSESession().get_json("/api/event-calendar?index=equities&symbol=%s" % urllib.parse.quote(sym))
            upcoming = next_results(ev, now.date())
        except im.MarketError as e:
            upcoming = None
            nse_err = str(e)
    if a.json:
        print(json.dumps({"symbol": sym, "currency": cur or "INR", "quarters": table, "ttm": ttm,
                          "next_results": [(d.isoformat(), w) for d, w in (upcoming or [])]}, indent=2))
        return 0
    print("%s quarterly results (Yahoo Finance fundamentals, free and unofficial; %s)" % (
        sym, "amounts in %s, not rupees" % cur if cur else "rupees crore"))
    print("  %-24s %14s %8s %9s %10s %14s %8s %10s %8s" % ("Quarter", "Revenue", "YoY", "Op mrg", "Net mrg",
                                                         "Net profit", "YoY", "EPS", "YoY"))
    for r in table:
        print("  %-24s %14s %8s %9s %10s %14s %8s %10s %8s" % (
            r["quarter"], fmt(r["revenue_cr"], "cr"), fmt(r["revenue_yoy"], "chg"), fmt(r["op_margin"], "pct"),
            fmt(r["net_margin"], "pct"), fmt(r["net_profit_cr"], "cr"), fmt(r["net_profit_yoy"], "chg"),
            fmt(r["eps"], "eps"), fmt(r["eps_yoy"], "chg")))
    if ttm:
        print("  Trailing 4 quarters through %s: revenue %s, net profit %s, EPS %s" % (
            ttm["through"], fmt(ttm["revenue_cr"], "cr"), fmt(ttm["net_profit_cr"], "cr"), fmt(ttm["eps"], "eps")))
    if upcoming:
        d, w = upcoming[0]
        print("Next results board meeting (NSE event calendar): %s, %s." % (im.day_label(d), w[:80]))
        if (d - now.date()).days <= 3:
            print("  That is within 3 days: the stock can gap on the news. An intraday trade is out by the close, "
                  "but expect bigger moves.")
    elif upcoming is None:
        print("Next results date: NSE's event calendar did not answer (%s). Check nseindia.com." % nse_err)
    else:
        print("No results board meeting on NSE's event calendar yet.")
    print("Yahoo may not say whether these are consolidated or standalone numbers, and can miss a quarter: check "
          "anything that matters against the results the company filed on NSE.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
