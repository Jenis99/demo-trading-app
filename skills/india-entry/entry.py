#!/usr/bin/env python3
"""India Entry Timer: watches an NSE setup bar by bar and calls the entry on the
first completed bar that CLOSES above the opening-range high (or your level).

    python3 entry.py check RELIANCE                  # 15-minute range, 5-minute bars
    python3 entry.py check RELIANCE --write          # also save trader-india/entry.json
    python3 entry.py check RELIANCE --setup level --level 2950
    python3 entry.py watch RELIANCE --until 14:45    # one line per closed bar, stops on the trigger
    python3 entry.py watchlist                       # every hit in trader-india/watchlist.json
"""

import argparse
import datetime
import json
import sys
import time

import indiamarket as im


def evaluate(series, sym, now, cfg, setup="orb", level=None, interval=5, or_minutes=15, min_volume_x=0.0):
    day = now.date()
    s = im.session(day, cfg)
    base = {"symbol": sym, "setup": setup, "interval": "%dm" % interval, "date": day.isoformat(),
            "checked_at": now.isoformat()}
    if s is None:
        return dict(base, status="closed", line="NSE is closed today: %s." % (im.closed_reason(day, cfg) or "no session"))
    o, c, _ = s
    if now < o:
        return dict(base, status="not_open", line="Not open yet: NSE opens at %s IST." % im.clock(o))
    or_end = o + datetime.timedelta(minutes=or_minutes)
    not_before = max(im.at(day, im.cfg_time(cfg, "no_entries_before")), or_end + datetime.timedelta(minutes=interval))
    last_entry = im.at(day, im.cfg_time(cfg, "no_entries_after"))
    bars_all = im.to_bars(series)
    bars = im.session_bars(bars_all, day, now, interval, cfg)
    if setup == "orb":
        if now < or_end:
            return dict(base, status="forming", line="The %d-minute opening range is still forming (ends %s IST)."
                        % (or_minutes, im.clock(or_end)))
        rng = im.opening_range(bars, day, or_minutes, interval, cfg)
        if rng is None:
            return dict(base, status="no_data", line="No complete opening range for %s today (a missing bar: "
                        "halted, thin, or Yahoo has not caught up)." % sym)
        hi, lo, n = rng
        lvl = hi
        base.update(or_high=round(hi, 2), or_low=round(lo, 2), or_bars=n, or_minutes=or_minutes)
    else:
        if level is None:
            raise im.MarketError("a level setup needs --level PRICE")
        lvl = float(level)
    base["level"] = round(lvl, 2)
    vol_ref = None
    if min_volume_x and setup == "orb":
        rbars = [b for b in bars if b["t"] < or_end]
        vol_ref = sum(b["v"] for b in rbars) / max(1, len(rbars))
    step = datetime.timedelta(minutes=interval)
    for i, b in enumerate(bars):
        closes_at = b["t"] + step
        if setup == "orb" and b["t"] < or_end:
            continue
        if closes_at < not_before:
            continue
        if closes_at > last_entry:
            break
        if b["c"] > lvl:
            if vol_ref is not None and b["v"] < min_volume_x * vol_ref:
                continue
            age = (now - closes_at).total_seconds() / 60.0
            r = dict(base, status="triggered", time=im.hhmm(closes_at), bar_start=im.hhmm(b["t"]),
                     bar_index=i + 1, price=round(b["c"], 2), over_pct=round((b["c"] / lvl - 1) * 100, 2),
                     minutes_ago=round(age))
            if vol_ref:
                r["volume_x"] = round(b["v"] / vol_ref, 2)
            r["line"] = ("TRIGGERED %s at %s: the %s bar closed above %s (%+.2f%%)." % (
                im.clock(closes_at), im.money(b["c"]), im.clock(b["t"]),
                ("the range high %s" % im.money(lvl)) if setup == "orb" else ("your level %s" % im.money(lvl)),
                r["over_pct"]))
            return r
    if now >= last_entry:
        return dict(base, status="expired", line="EXPIRED: no close above %s before %s IST, your last time for "
                    "new entries." % (im.money(lvl), im.clock(last_entry)))
    last = bars[-1] if bars else None
    forming = [b for b in bars_all if b["t"].date() == day and b["t"] <= now < b["t"] + step]
    line = "WAITING"
    if last:
        gap = lvl - last["c"]
        line += "  last close %s (%s bar), %s under %s (%+.2f%%)." % (
            im.money(last["c"]), im.clock(last["t"]), im.money(gap), im.money(lvl), (last["c"] / lvl - 1) * 100)
    if forming:
        f = forming[-1]
        line += "\nThe %s bar is still forming (%s so far, closes %s IST); it does not count until it closes." % (
            im.clock(f["t"]), im.money(f["c"]), im.clock(f["t"] + step))
    return dict(base, status="waiting", last_close=round(last["c"], 2) if last else None, line=line)


def load(sym, a):
    return im.fetch_chart(sym, "1d", a.interval, a.offline)


def print_result(r, a):
    if a.json:
        print(json.dumps({k: v for k, v in r.items() if k != "line"}, indent=2))
        return
    head = "%s  %s IST  %s on %s bars (Yahoo, free, can lag)" % (
        r["symbol"], r["checked_at"][:16].replace("T", " "),
        "opening-range breakout (%s-minute range)" % r.get("or_minutes", 15) if r["setup"] == "orb" else "level breakout",
        r["interval"])
    print(head)
    if "or_high" in r:
        print("Opening range: high %s, low %s (%d bars)." % (im.money(r["or_high"]), im.money(r["or_low"]), r["or_bars"]))
    print(r["line"])
    if r["status"] == "triggered":
        if r.get("minutes_ago", 0) > 5:
            print("That close was %d minutes ago: a late entry is a different trade (the price has moved)." % r["minutes_ago"])
        print("This is the moment to get in, if you take the trade. Nothing was placed.")
        print("Next: set the stop and target BEFORE you buy: exit.py plan (india-exit).")


def cmd_check(a, cfg):
    now = im.parse_now(a.now) if a.now else im.now_ist()
    sym = im.norm_symbol(a.symbol)
    r = evaluate(load(sym, a), sym, now, cfg, a.setup, a.level, int(a.interval[:-1]),
                 int(a.or_minutes or cfg.get("or_minutes") or 15), a.min_volume_x)
    if a.write:
        im.write_json(im.state_path("entry.json"), {k: v for k, v in r.items() if k != "line"})
    print_result(r, a)
    note = im.calendar_note(now.date(), cfg)
    if note and not a.json:
        print(note)
    return 0 if r["status"] == "triggered" else 1


def cmd_watch(a, cfg):
    sym = im.norm_symbol(a.symbol)
    simulated = bool(a.now or a.offline)
    now = im.parse_now(a.now) if a.now else im.now_ist()
    until = im.at(now.date(), im.parse_hhmm(a.until, "--until")) if a.until else \
        im.at(now.date(), im.cfg_time(cfg, "no_entries_after"))
    step = datetime.timedelta(minutes=int(a.interval[:-1]))
    seen = None
    while True:
        r = evaluate(load(sym, a), sym, now, cfg, a.setup, a.level, int(a.interval[:-1]),
                     int(a.or_minutes or cfg.get("or_minutes") or 15), a.min_volume_x)
        key = (r["status"], r.get("last_close"), r.get("time"))
        if key != seen:
            first = r["line"].split("\n")[0]
            print("%s  %s" % (im.clock(now), first))
            seen = key
        if r["status"] == "triggered":
            im.write_json(im.state_path("entry.json"), {k: v for k, v in r.items() if k != "line"})
            print("Saved trader-india/entry.json. Nothing was placed. Next: exit.py plan.")
            return 0
        if r["status"] in ("expired", "closed", "no_data") or now >= until:
            print("Stopped watching at %s IST: %s" % (im.clock(now), r["status"]))
            return 1
        # wake just after the next bar closes (plus 20 s for Yahoo to catch up)
        o = im.session(now.date(), cfg)[0]
        k = int((now - o).total_seconds() // step.total_seconds()) + 1
        nxt = o + k * step + datetime.timedelta(seconds=20)
        if simulated:
            now = nxt
        else:
            time.sleep(max(1.0, (nxt - im.now_ist()).total_seconds()))
            now = im.now_ist()


def cmd_watchlist(a, cfg):
    now = im.parse_now(a.now) if a.now else im.now_ist()
    doc = im.read_json(a.watchlist or im.state_path("watchlist.json"), None)
    if not doc or not doc.get("hits"):
        im.die("No watchlist hits: run scan.py first (india-scanner).")
    syms = list(dict.fromkeys(im.norm_symbol(h["symbol"]) for h in doc["hits"]))
    out = []
    for k, sym in enumerate(syms):
        try:
            r = evaluate(load(sym, a), sym, now, cfg, "orb", None, int(a.interval[:-1]),
                         int(a.or_minutes or cfg.get("or_minutes") or 15), a.min_volume_x)
        except im.MarketError as e:
            r = {"symbol": sym, "status": "no_data", "line": str(e)}
        out.append(r)
        if not a.offline and k + 1 < len(syms):
            im.SLEEP(im.PAUSE)
    if a.json:
        print(json.dumps([{k: v for k, v in r.items() if k != "line"} for r in out], indent=2))
    else:
        for r in out:
            print("%-12s %s" % (r["symbol"], r["line"].split("\n")[0]))
    return 0 if any(r["status"] == "triggered" for r in out) else 1


def main(argv=None):
    im.setup_output()
    p = argparse.ArgumentParser(description="India Entry Timer (NSE, long only)")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("check", "watch", "watchlist"):
        q = sub.add_parser(name)
        if name != "watchlist":
            q.add_argument("symbol")
            q.add_argument("--setup", choices=("orb", "level"), default="orb")
            q.add_argument("--level", type=float)
        else:
            q.add_argument("--watchlist")
        q.add_argument("--interval", choices=("5m", "1m"), default="5m")
        q.add_argument("--or-minutes", type=int)
        q.add_argument("--min-volume-x", type=float, default=0.0)
        q.add_argument("--now", help="pin the clock: 'YYYY-MM-DD HH:MM' India time")
        q.add_argument("--offline")
        q.add_argument("--config")
        q.add_argument("--json", action="store_true")
        if name == "check":
            q.add_argument("--write", action="store_true")
        if name == "watch":
            q.add_argument("--until")
    a = p.parse_args(argv)
    try:
        cfg = im.read_config(a.config)
        return {"check": cmd_check, "watch": cmd_watch, "watchlist": cmd_watchlist}[a.cmd](a, cfg)
    except im.MarketError as e:
        im.die(str(e))


if __name__ == "__main__":
    sys.exit(main())
