#!/usr/bin/env python3
"""India Deals Tracker: who is buying and selling big. NSE's bulk deals, block
deals and SEBI insider-trading (PIT) disclosures by promoters, directors and
employees. Alerts once per new row, and flags stocks you hold or watch.

    python3 deals.py                       # bulk + block + insider, last 7 days, new rows only
    python3 deals.py bulk --days 3
    python3 deals.py insider --symbol RELIANCE --days 90
    python3 deals.py all --watch           # only rows on your watchlist, plan or positions
    python3 deals.py bulk --offline bulk.csv   # a file you downloaded from nseindia.com
"""

import argparse
import csv
import datetime
import hashlib
import io
import json
import re
import sys
import urllib.parse

import indiamarket as im

PATHS = {
    "bulk": "/api/historical/bulk-deals?from=%s&to=%s",
    "block": "/api/historical/block-deals?from=%s&to=%s",
    "insider": "/api/corporates-pit?index=equities&from_date=%s&to_date=%s",
}
REFERERS = {
    "bulk": "https://www.nseindia.com/report-detail/display-bulk-and-block-deals",
    "block": "https://www.nseindia.com/report-detail/display-bulk-and-block-deals",
    "insider": "https://www.nseindia.com/companies-listing/corporate-filings-insider-trading",
}
FIELDS = {
    "date": ["bddtdate", "date", "dealdate", "intimdt", "acqfromdt", "dateofallotmentacquisition"],
    "symbol": ["bdsymbol", "symbol"],
    "company": ["bdscripname", "company", "securityname", "nameofthecompany"],
    "client": ["bdclientname", "clientname", "acqname", "nameoftheacquirerdisposer", "nameofacquirerdisposer"],
    "side": ["bdbuysell", "buysell", "tdptransactiontype", "transactiontype", "acquisitiondisposal"],
    "qty": ["bdqtytrd", "quantitytraded", "quantity", "secacq", "noofsecuritiesacquireddisposed", "noofsecurities"],
    "price": ["bdtpwatp", "tradepricewghtavgprice", "tradeprice", "price", "wap"],
    "value": ["secval", "valueofsecurity", "value"],
    "category": ["personcategory", "categoryofperson"],
    "mode": ["acqmode", "modeofacquisition"],
    "remarks": ["bdremarks", "remarks"],
}
NOTES = {
    "bulk": "A bulk deal is one client trading more than 0.5% of a company's shares in a day; the exchange "
            "publishes it the same evening.",
    "block": "A block deal is a large trade done in NSE's separate block-deal window.",
    "insider": "Insider trades (SEBI PIT rules) are disclosed AFTER the trade, often several days later. "
               "A promoter's buy or sell is a public fact, not a tip.",
}


def nkey(k):
    return re.sub(r"[^a-z0-9]", "", str(k).lower())


def normalize(row):
    flat = {nkey(k): v for k, v in row.items()}
    out = {}
    for f, cands in FIELDS.items():
        for c in cands:
            if c in flat and flat[c] not in (None, "", "-"):
                out[f] = flat[c]
                break
    return out


def num(x):
    if x is None:
        return None
    try:
        return float(str(x).replace(",", "").strip())
    except ValueError:
        return None


def side_of(x):
    s = str(x or "").strip().upper()
    if s.startswith(("BUY", "ACQ", "B")) or "PURCHASE" in s or "ACQUISITION" in s:
        return "BUY"
    if s.startswith(("SELL", "DISP", "S")) or "SALE" in s or "DISPOSAL" in s:
        return "SELL"
    return s or "?"


def parse_date(x):
    s = str(x or "").strip()
    for fmt in ("%d-%b-%Y %H:%M", "%d-%b-%Y %H:%M:%S", "%d-%b-%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def parse_any(text_or_doc):
    """NSE JSON ({'data': [...]} or a list) or a CSV downloaded from nseindia.com -> rows."""
    if isinstance(text_or_doc, (dict, list)):
        doc = text_or_doc
    else:
        t = text_or_doc.lstrip("﻿").strip()
        if t.startswith(("{", "[")):
            doc = json.loads(t)
        else:
            return list(csv.DictReader(io.StringIO(t)))
    if isinstance(doc, dict):
        for k in ("data", "Data", "BULK_DEALS_DATA", "BLOCK_DEALS_DATA"):
            if isinstance(doc.get(k), list):
                return doc[k]
        return []
    return doc


def to_rows(raw, kind):
    out = []
    for r in raw:
        n = normalize(r)
        if not n.get("symbol"):
            continue
        qty, px, val = num(n.get("qty")), num(n.get("price")), num(n.get("value"))
        if val is None and qty is not None and px is not None:
            val = qty * px
        row = {"kind": kind, "date": parse_date(n.get("date")), "symbol": im.norm_symbol(n["symbol"]),
               "company": n.get("company", ""), "client": str(n.get("client", "")).strip(),
               "side": side_of(n.get("side")), "qty": qty, "price": px, "value": val,
               "category": n.get("category", ""), "mode": n.get("mode", ""), "remarks": n.get("remarks", "")}
        row["id"] = hashlib.sha1(json.dumps([kind, str(row["date"]), row["symbol"], row["client"], row["side"],
                                             row["qty"], row["price"]], default=str).encode()).hexdigest()[:16]
        out.append(row)
    return out


def mine():
    syms = set()
    w = im.read_json(im.state_path("watchlist.json"), None) or {}
    syms |= {im.norm_symbol(h["symbol"]) for h in w.get("hits", []) if h.get("symbol")}
    plan = im.read_json(im.state_path("plan.json"), None)
    if plan:
        syms.add(plan["symbol"])
    port = im.read_json(im.state_path("portfolio.json"), None) or {}
    held = {im.norm_symbol(s) for s in (port.get("positions") or {})}
    return syms | held, held


def main(argv=None):
    im.setup_output()
    argv = list(sys.argv[1:] if argv is None else argv)
    kinds = ["bulk", "block", "insider"]
    if argv and argv[0] in kinds + ["all"]:
        which, argv = argv[0], argv[1:]
    else:
        which = "all"
    p = argparse.ArgumentParser(description="India Deals Tracker")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--symbol")
    p.add_argument("--watch", action="store_true", help="only rows touching your watchlist, plan or positions")
    p.add_argument("--min-value", type=float, default=0, help="rupees, e.g. 10000000 for 1 crore")
    p.add_argument("--all", action="store_true", help="also show rows already seen")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--offline", help="a saved NSE JSON answer or a CSV from nseindia.com (one kind)")
    p.add_argument("--now")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    now = im.parse_now(a.now) if a.now else im.now_ist()
    todo = kinds if which == "all" else [which]
    if a.offline and len(todo) > 1:
        im.die("--offline reads one file: name the kind (bulk, block or insider).")
    frm = (now.date() - datetime.timedelta(days=a.days)).strftime("%d-%m-%Y")
    to = now.date().strftime("%d-%m-%Y")
    rows, problems = [], []
    nse = None if a.offline else im.NSESession()
    for kind in todo:
        try:
            if a.offline:
                raw = parse_any(im.read_maybe_gz(a.offline))
            else:
                path = PATHS[kind] % (frm, to)
                if a.symbol and kind == "insider":
                    path += "&symbol=" + urllib.parse.quote(im.norm_symbol(a.symbol))
                raw = parse_any(nse.get_json(path, referer=REFERERS[kind]))
                im.SLEEP(im.PAUSE)
            rows += to_rows(raw, kind)
        except (im.MarketError, ValueError) as e:
            problems.append("%s: %s" % (kind, e))
    if a.symbol:
        rows = [r for r in rows if r["symbol"] == im.norm_symbol(a.symbol)]
    watched, held = mine()
    if a.watch:
        rows = [r for r in rows if r["symbol"] in watched]
    if a.min_value:
        rows = [r for r in rows if (r["value"] or 0) >= a.min_value]
    state_path = im.state_path("state", "deals.json")
    state = im.read_json(state_path, None) or {"seen": {}}
    fresh = [r for r in rows if a.all or r["id"] not in state["seen"]]
    fresh.sort(key=lambda r: (r["date"] or datetime.date.min, r["value"] or 0), reverse=True)
    if not a.dry_run:
        for r in fresh:
            state["seen"][r["id"]] = now.date().isoformat()
        keep = (now.date() - datetime.timedelta(days=120)).isoformat()
        state["seen"] = {k: v for k, v in state["seen"].items() if v >= keep}
        im.write_json(state_path, state)
    if a.json:
        print(json.dumps({"rows": fresh, "problems": problems}, indent=2, default=str))
        return 0 if fresh else 1
    print("NSE %s, %s to %s, as of %s IST%s:" % (
        "bulk deals, block deals and insider trades" if which == "all" else
        {"bulk": "bulk deals", "block": "block deals", "insider": "insider trades (SEBI PIT disclosures)"}[which],
        frm, to, im.clock(now), " (new rows only)" if not a.all else ""))
    for kind in todo:
        rs = [r for r in fresh if r["kind"] == kind]
        print("%s: %d new" % ({"bulk": "Bulk deals", "block": "Block deals", "insider": "Insider trades"}[kind], len(rs)))
        for r in rs[:40]:
            flag = "  << YOU HOLD THIS" if r["symbol"] in held else ("  << on your list" if r["symbol"] in watched else "")
            val = (" (%s cr)" % im.money((r["value"] or 0) / 1e7, 2)) if r["value"] else ""
            px = (" @ %s" % im.money(r["price"])) if r["price"] else ""
            extra = ", ".join(x for x in (r["category"], r["mode"]) if x)
            print("  %s  %-11s %-4s %s%s%s  %s%s%s" % (
                r["date"].strftime("%d %b") if r["date"] else "date n/a", r["symbol"], r["side"],
                (im._group_indian(int(r["qty"])) if r["qty"] else "?"), px, val, r["client"][:48],
                (" [%s]" % extra) if extra else "", flag))
        if len(rs) > 40:
            print("  ... %d more (use --json or --symbol)" % (len(rs) - 40))
        print("  " + NOTES[kind])
    for pr in problems:
        print("(could not read %s. NSE often blocks scripts: open nseindia.com, download the CSV and use --offline)" % pr)
    return 0 if fresh else 1


if __name__ == "__main__":
    sys.exit(main())
