#!/usr/bin/env python3
"""India Price Alerts: rings once when a price, a stop, a target, a percent move,
a time of day or the NSE opening bell hits. IST clock, NSE holidays built in.

    python3 alerts.py add --from-plan                         # stop, target and flat-by time from trader-india/plan.json
    python3 alerts.py add --symbol RELIANCE --above 3000
    python3 alerts.py add --symbol TCS --pct -3               # 3% under yesterday's close
    python3 alerts.py add --time 15:05 --label "flat by close"
    python3 alerts.py add --open                              # the next 9:15 AM opening bell
    python3 alerts.py check                                   # rings what hit, once
    python3 alerts.py list | remove --id 3 | clear
    python3 alerts.py status                                  # is NSE open?
    python3 alerts.py price RELIANCE                          # one quote (free, can lag)
"""

import argparse
import datetime
import json
import sys

import indiamarket as im

FILE = "alerts.json"


def load():
    return im.read_json(im.state_path(FILE), None) or {"next_id": 1, "alerts": []}


def save(doc):
    im.write_json(im.state_path(FILE), doc)


def add(doc, **kw):
    kw["id"] = doc["next_id"]
    kw["fired"] = None
    doc["next_id"] += 1
    doc["alerts"].append(kw)
    return kw


def describe(al):
    k = al["kind"]
    if k in ("above", "target"):
        s = "%s at or above %s" % (al["symbol"], im.money(al["level"]))
    elif k in ("below", "stop"):
        s = "%s at or below %s" % (al["symbol"], im.money(al["level"]))
    elif k == "pct":
        s = "%s %+.2f%% from yesterday's close" % (al["symbol"], al["pct"])
    elif k == "time":
        s = "%s IST on %s" % (im.clock(im.parse_hhmm(al["time"])), al.get("date") or "every trading day")
    else:
        s = "the NSE opening bell (9:15 AM IST) on %s" % al["date"]
    lab = (" [%s]" % al["label"]) if al.get("label") else ""
    return "#%d %s%s%s" % (al["id"], {"stop": "STOP: ", "target": "TARGET: "}.get(k, ""), s, lab)


def quote(sym, a):
    """(last price, previous close, time) from Yahoo's 1-minute chart."""
    if a.price:
        for item in a.price:
            k, _, v = item.partition("=")
            if im.norm_symbol(k) == sym:
                return float(v), (float(a.prev_close) if a.prev_close else None), None
    s = im.fetch_chart(sym, "1d", "1m", a.offline)
    bars = im.to_bars(s)
    now = im.parse_now(a.now) if a.now else None
    if now:
        bars = [b for b in bars if b["t"] + datetime.timedelta(minutes=1) <= now]
    if not bars:
        raise im.MarketError("no price for %s yet" % sym)
    day = bars[-1]["t"].date()
    return bars[-1]["c"], im.previous_close(s, day), bars[-1]["t"]


def cmd_add(a, cfg):
    doc = load()
    now = im.parse_now(a.now) if a.now else im.now_ist()
    made = []
    if a.from_plan:
        plan = im.read_json(im.state_path("plan.json"), None)
        if not plan:
            im.die("No plan: run exit.py plan --write first.")
        sym = plan["symbol"]
        made.append(add(doc, kind="stop", symbol=sym, level=plan["stop"], label="stop-loss"))
        made.append(add(doc, kind="target", symbol=sym, level=plan["target"],
                        label="target: modify the stop-loss order into a sell"))
        made.append(add(doc, kind="time", time=plan.get("flat_by") or cfg["flat_by"], date=plan["date"],
                        label="flat by close: sell whatever is still open"))
    if a.symbol:
        sym = im.norm_symbol(a.symbol)
        for kind in ("above", "below", "stop", "target"):
            v = getattr(a, kind)
            if v is not None:
                made.append(add(doc, kind=kind, symbol=sym, level=float(v), label=a.label))
        if a.pct is not None:
            made.append(add(doc, kind="pct", symbol=sym, pct=float(a.pct), date=now.date().isoformat(), label=a.label))
    if a.time:
        made.append(add(doc, kind="time", time=im.hhmm(im.parse_hhmm(a.time, "--time")),
                        date=None if a.daily else now.date().isoformat(), label=a.label))
    if a.open:
        d = now.date()
        s = im.session(d, cfg)
        if s is None or now >= s[0]:
            d = im.next_trading_day(d, cfg)
        made.append(add(doc, kind="open", date=d.isoformat(), label=a.label))
    if not made:
        im.die("Nothing to add. Examples: --from-plan, --symbol TCS --above 4200, --time 15:05, --open")
    save(doc)
    for al in made:
        print("Added " + describe(al))
    return 0


def cmd_list(a, cfg):
    doc = load()
    if not doc["alerts"]:
        print("No alerts.")
    for al in doc["alerts"]:
        print(describe(al) + (("  (rang %s)" % al["fired"]["at"]) if al.get("fired") else ""))
    return 0


def cmd_remove(a, cfg):
    doc = load()
    before = len(doc["alerts"])
    doc["alerts"] = [x for x in doc["alerts"] if x["id"] != a.id]
    save(doc)
    print("Removed #%d." % a.id if len(doc["alerts"]) < before else "No alert #%d." % a.id)
    return 0


def cmd_clear(a, cfg):
    doc = load()
    doc["alerts"] = [x for x in doc["alerts"] if not x.get("fired")] if a.fired_only else []
    save(doc)
    print("Cleared.")
    return 0


def cmd_check(a, cfg):
    now = im.parse_now(a.now) if a.now else im.now_ist()
    doc = load()
    st, msg = im.market_status(now, cfg)
    rang, quotes, prices = [], {}, im.read_json(im.state_path("prices.json"), None) or {}
    for al in doc["alerts"]:
        if al.get("fired"):
            continue
        k = al["kind"]
        hit, what = False, ""
        if k == "time":
            if al.get("date") and al["date"] != now.date().isoformat():
                continue
            if st in ("open", "after") and now.time() >= im.parse_hhmm(al["time"]):
                hit, what = True, "it is %s IST" % im.clock(now)
        elif k == "open":
            if now.date().isoformat() >= al["date"] and st in ("open", "after"):
                hit, what = True, "NSE is open (9:15 AM IST)"
        else:
            if st != "open" and not a.offline and not a.price:
                continue
            sym = al["symbol"]
            if sym not in quotes:
                try:
                    quotes[sym] = quote(sym, a)
                    prices[sym] = {"price": quotes[sym][0], "at": now.isoformat()}
                except im.MarketError as e:
                    print("%s: %s" % (sym, e))
                    quotes[sym] = None
                if not a.offline and not a.price:
                    im.SLEEP(im.PAUSE)
            q = quotes.get(sym)
            if not q:
                continue
            px, prev, _ = q
            if k in ("above", "target") and px >= al["level"]:
                hit = True
            elif k in ("below", "stop") and px <= al["level"]:
                hit = True
            elif k == "pct" and prev:
                ch = (px / prev - 1) * 100
                hit = ch >= al["pct"] if al["pct"] >= 0 else ch <= al["pct"]
            what = "%s is %s" % (sym, im.money(px))
            if k == "pct" and prev:
                what += " (%+.2f%% from %s)" % ((px / prev - 1) * 100, im.money(prev))
        if hit:
            al["fired"] = {"at": now.isoformat(), "what": what}
            rang.append((al, what))
    save(doc)
    if prices:
        im.write_json(im.state_path("prices.json"), prices)
    if a.json:
        print(json.dumps([{"id": al["id"], "kind": al["kind"], "what": w} for al, w in rang], indent=2))
        return 0 if rang else 1
    if not rang:
        print("Nothing rang. %s" % msg)
        return 1
    for al, what in rang:
        print("RING  %s: %s" % (describe(al), what))
        if al["kind"] == "stop":
            print("      Your stop level is hit. If your SL-M order is in, it should have sold; check your broker app, "
                  "then: ticket.py exit --symbol %s --price <fill> --reason stop" % al["symbol"])
        if al["kind"] == "target":
            print("      Modify the stop-loss order into a sell now (never a second sell order), then: "
                  "ticket.py exit --symbol %s --price <fill> --reason target" % al["symbol"])
        if al["kind"] == "time" and "flat" in (al.get("label") or ""):
            print("      Sell anything still open: ticket.py flatten --symbol <SYMBOL>")
    return 0


def cmd_status(a, cfg):
    now = im.parse_now(a.now) if a.now else im.now_ist()
    st, msg = im.market_status(now, cfg)
    print("%s IST, %s. %s" % (im.clock(now), im.day_label(now.date()), msg))
    note = im.calendar_note(now.date(), cfg)
    if note:
        print(note)
    return 0 if st == "open" else 1


def cmd_price(a, cfg):
    sym = im.norm_symbol(a.symbol)
    px, prev, t = quote(sym, a)
    ch = ("  %+.2f%% vs yesterday's close %s" % ((px / prev - 1) * 100, im.money(prev))) if prev else ""
    when = (" at %s IST" % im.clock(t)) if t else ""
    print("%s %s%s%s (Yahoo, free, can lag)" % (sym, im.money(px), when, ch))
    return 0


def main(argv=None):
    im.setup_output()
    p = argparse.ArgumentParser(description="India Price Alerts")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("add", "list", "remove", "clear", "check", "status", "price"):
        q = sub.add_parser(name)
        q.add_argument("--now")
        q.add_argument("--config")
        q.add_argument("--offline")
        q.add_argument("--json", action="store_true")
        q.add_argument("--price", action="append", help="SYMBOL=PRICE, skips the fetch (tests, manual)")
        q.add_argument("--prev-close")
        if name == "add":
            q.add_argument("--from-plan", action="store_true")
            q.add_argument("--symbol")
            for k in ("above", "below", "stop", "target", "pct"):
                q.add_argument("--" + k, type=float)
            q.add_argument("--time")
            q.add_argument("--daily", action="store_true")
            q.add_argument("--open", action="store_true")
            q.add_argument("--label")
        if name == "remove":
            q.add_argument("--id", type=int, required=True)
        if name == "clear":
            q.add_argument("--fired-only", action="store_true")
        if name == "price":
            q.add_argument("symbol")
    a = p.parse_args(argv)
    try:
        cfg = im.read_config(a.config)
        return {"add": cmd_add, "list": cmd_list, "remove": cmd_remove, "clear": cmd_clear, "check": cmd_check,
                "status": cmd_status, "price": cmd_price}[a.cmd](a, cfg)
    except im.MarketError as e:
        im.die(str(e))


if __name__ == "__main__":
    sys.exit(main())
