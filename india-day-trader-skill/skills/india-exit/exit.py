#!/usr/bin/env python3
"""India Exit Planner: sets the stop and the target BEFORE the entry, with
NSE charges and the stock's price band (circuit limits) in the maths.

    python3 exit.py plan                                  # trader-india/entry.json: midpoint stop, 2R target
    python3 exit.py plan --stop or-low --target 1.5R --write
    python3 exit.py plan --stop atr:1.5                   # needs the session's bars
    python3 exit.py plan --symbol RELIANCE --entry 2950 --or-high 2945 --or-low 2920
    python3 exit.py show
"""

import argparse
import datetime
import json
import sys

import indiamarket as im


def universe_band(sym, path=None):
    try:
        with open(path or im.state_path("universe.txt"), encoding="utf-8") as fh:
            for line in fh:
                p = line.rstrip("\n").split("|")
                if p[0].strip().upper() == sym:
                    return p[2].strip() if len(p) > 2 else ""
    except FileNotFoundError:
        return ""
    return ""


def atr(bars, n=14):
    if len(bars) < 2:
        return None, 0
    trs = []
    for i, b in enumerate(bars):
        if i == 0:
            trs.append(b["h"] - b["l"])
        else:
            pc = bars[i - 1]["c"]
            trs.append(max(b["h"] - b["l"], abs(b["h"] - pc), abs(b["l"] - pc)))
    use = trs[-n:]
    return sum(use) / len(use), len(use)


def ref_qty(entry, cfg):
    cap = min(float(cfg.get("max_order_inr") or 1e12),
              float(cfg.get("budget") or 0) * float(cfg.get("max_position_pct") or 100) / 100.0)
    return max(1, int(cap // entry)) if entry > 0 else 1


def build_plan(a, cfg):
    entry_doc = None
    if a.entry is None or a.symbol is None:
        entry_doc = im.read_json(a.from_file or im.state_path("entry.json"), None)
        if not entry_doc:
            raise im.MarketError("No entry to plan from: run entry.py check SYMBOL --write first, "
                                 "or give --symbol and --entry.")
    sym = im.norm_symbol(a.symbol or entry_doc["symbol"])
    if entry_doc and entry_doc.get("status") != "triggered" and a.entry is None:
        raise im.MarketError("The entry for %s has not triggered (%s). Plan ahead with --entry PRICE."
                             % (sym, entry_doc.get("status")))
    entry = float(a.entry if a.entry is not None else entry_doc["price"])
    day = (datetime.date.fromisoformat(entry_doc["date"]) if entry_doc and entry_doc.get("date")
           else (im.parse_now(a.now).date() if a.now else im.now_ist().date()))
    etime = a.entry_time or (entry_doc or {}).get("time")
    or_hi = a.or_high if a.or_high is not None else (entry_doc or {}).get("or_high")
    or_lo = a.or_low if a.or_low is not None else (entry_doc or {}).get("or_low")
    setup = (entry_doc or {}).get("setup") or ("orb" if or_hi is not None else "level")
    stop_spec = a.stop or ("or-mid" if or_hi is not None else None)
    if not stop_spec:
        raise im.MarketError("A level setup has no opening range to lean on: name a stop "
                             "(--stop price:X, pct:X or atr:K).")
    series = None
    if stop_spec.startswith("atr:") or a.offline:
        try:
            series = im.fetch_chart(sym, "1d", "5m", a.offline)
        except im.MarketError:
            series = None
    # ---- stop
    if stop_spec in ("or-mid", "or-low"):
        if or_hi is None or or_lo is None:
            raise im.MarketError("%s needs the opening range (--or-high and --or-low)" % stop_spec)
        raw = (float(or_hi) + float(or_lo)) / 2 if stop_spec == "or-mid" else float(or_lo)
        why = ("opening-range midpoint: (%s + %s) / 2 = %.3f" % (im.price(or_hi), im.price(or_lo), raw)
               if stop_spec == "or-mid" else "opening-range low %s" % im.price(or_lo))
    elif stop_spec.startswith("price:"):
        raw = float(stop_spec[6:])
        why = "your price"
    elif stop_spec.startswith("pct:"):
        p = float(stop_spec[4:])
        raw = entry * (1 - p / 100)
        why = "%.2f%% under the entry" % p
    elif stop_spec.startswith("atr:"):
        k = float(stop_spec[4:])
        if series is None:
            raise im.MarketError("an ATR stop needs today's bars and Yahoo did not answer")
        bars = im.session_bars(im.to_bars(series), day)
        if etime:
            cut = im.at(day, im.parse_hhmm(etime))
            bars = [b for b in bars if b["t"] + datetime.timedelta(minutes=5) <= cut]
        val, n = atr(bars)
        if val is None:
            raise im.MarketError("too few bars for an ATR stop")
        raw = entry - k * val
        why = "%.2f x ATR(%d bars%s) %.2f" % (k, n, "" if n >= 14 else ", fewer than 14 so far", val)
    else:
        raise im.MarketError("unknown --stop %r (or-mid, or-low, price:X, pct:X, atr:K)" % stop_spec)
    stop = im.tick_down(raw)
    if stop >= entry:
        raise im.MarketError("Refused: the stop %s is at or above the entry %s. A long needs the stop below."
                             % (im.money(stop), im.money(entry)))
    risk = round(entry - stop, 2)
    if risk < entry * 0.0005:
        raise im.MarketError("Refused: the stop is %s under the entry (%.3f%%), too tight to survive the "
                             "spread and normal wiggle. Use a wider stop." % (im.money(risk), risk / entry * 100))
    # ---- target
    tspec = (a.target or "2R").upper()
    if tspec.startswith("PRICE:"):
        target = im.tick_nearest(float(tspec[6:]))
        twhy = "your price"
    elif tspec.endswith("R"):
        r = float(tspec[:-1])
        target = im.tick_nearest(entry + r * risk)
        twhy = "%gR (%g times the risk)" % (r, r)
    else:
        raise im.MarketError("unknown --target %r (2R, 1R, 1.5R or price:X)" % a.target)
    if target <= entry:
        raise im.MarketError("Refused: the target %s is at or below the entry %s." % (im.money(target), im.money(entry)))
    reward = round(target - entry, 2)
    # ---- flat by
    flat = im.parse_hhmm(a.flat_by, "--flat-by") if a.flat_by else im.cfg_time(cfg, "flat_by")
    s = im.session(day, cfg)
    if s and s[1].time() < datetime.time(15, 30):
        flat = min(flat, (s[1] - datetime.timedelta(minutes=20)).time())
    if etime and im.parse_hhmm(etime) >= flat:
        raise im.MarketError("Refused: the entry at %s is at or after your flat-by time %s."
                             % (im.clock(im.parse_hhmm(etime)), im.clock(flat)))
    # ---- price band
    band = a.band if a.band is not None else universe_band(sym)
    prev = a.prev_close
    if prev is None and series is not None:
        prev = im.previous_close(series, day)
    notes, upper, lower = [], None, None
    try:
        bp = float(band)
    except (TypeError, ValueError):
        bp = None
    if bp and prev:
        upper, lower = round(prev * (1 + bp / 100), 2), round(prev * (1 - bp / 100), 2)
        if target > upper:
            raise im.MarketError("Refused: the target %s is above the upper circuit %s (%g%% band on yesterday's "
                                 "close %s). It cannot fill there. Use a closer target." % (
                                     im.money(target), im.money(upper), bp, im.money(prev)))
        if stop < lower:
            notes.append("The stop is below the lower circuit %s: if the stock locks at its lower band you may "
                         "not be able to sell at all." % im.money(lower))
        if (upper - entry) / entry < 0.01:
            notes.append("Only %s of room to the upper circuit %s: an upper-circuit lock can stop all selling too."
                         % (im.money(upper - entry), im.money(upper)))
    elif bp and not prev:
        notes.append("This stock has a %g%% price band but yesterday's close is unknown here, so the circuit "
                      "limits were not checked." % bp)
    # ---- charges
    q = ref_qty(entry, cfg)
    cost_target = im.round_trip_cost(entry, target, q, cfg) / q
    cost_stop = im.round_trip_cost(entry, stop, q, cfg) / q
    net_rr = (reward - cost_target) / (risk + cost_stop) if risk + cost_stop > 0 else 0
    if cost_target >= reward * 0.5:
        notes.append("Charges eat %.0f%% of the reward at the target: the move is small for the costs."
                     % (cost_target / reward * 100))
    plan = {"symbol": sym, "date": day.isoformat(), "side": "long", "setup": setup, "entry": round(entry, 2),
            "entry_time": etime, "entry_bar": (entry_doc or {}).get("bar_index"),
            "stop": stop, "stop_rule": stop_spec, "stop_why": why,
            "target": target, "target_rule": tspec, "target_r": round(reward / risk, 2), "target_why": twhy,
            "risk_per_share": risk, "reward_per_share": reward, "reward_risk": round(reward / risk, 2),
            "cost_per_share_est": round(cost_target, 2), "cost_ref_qty": q,
            "net_reward_risk_est": round(net_rr, 2), "flat_by": im.hhmm(flat),
            "or_high": or_hi, "or_low": or_lo, "or_minutes": (entry_doc or {}).get("or_minutes", 15),
            "band": band, "prev_close": round(prev, 2) if prev else None, "upper_circuit": upper,
            "lower_circuit": lower, "product": cfg.get("product", "MIS"), "notes": notes}
    return plan


def show(plan, a):
    if a.json:
        print(json.dumps(plan, indent=2))
        return
    print("Exit plan: %s long, %s, %s" % (plan["symbol"], im.day_label(datetime.date.fromisoformat(plan["date"])),
                                          "opening-range breakout" if plan["setup"] == "orb" else "level breakout"))
    et = (" at %s" % im.clock(im.parse_hhmm(plan["entry_time"]))) if plan.get("entry_time") else ""
    print("  Entry         %s%s" % (im.money(plan["entry"]), et))
    print("  Stop          %s  %s, rounded down to 5 paise" % (im.money(plan["stop"]), plan["stop_why"]))
    print("  Target        %s  %s" % (im.money(plan["target"]), plan["target_why"]))
    print("  Risk a share  %s (%.2f%% of the entry)" % (im.money(plan["risk_per_share"]),
                                                       plan["risk_per_share"] / plan["entry"] * 100))
    print("  Reward:risk   %.2f before charges, about %.2f after (charges ~%s a share at %d shares)" % (
        plan["reward_risk"], plan["net_reward_risk_est"], im.money(plan["cost_per_share_est"]), plan["cost_ref_qty"]))
    if plan.get("upper_circuit"):
        print("  Price band    %s%%: %s to %s today" % (plan["band"], im.money(plan["lower_circuit"]),
                                                       im.money(plan["upper_circuit"])))
    elif plan.get("band"):
        print("  Price band    %s" % plan["band"])
    print("  Flat by       %s IST, win or lose (before your broker's auto square-off)" %
          im.clock(im.parse_hhmm(plan["flat_by"])))
    for n in plan["notes"]:
        print("  Note: " + n)
    print("A stop is a plan, not a guarantee: a fast market or a circuit lock can fill past it, or not at all.")


def main(argv=None):
    im.setup_output()
    p = argparse.ArgumentParser(description="India Exit Planner (long only)")
    sub = p.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("plan")
    q.add_argument("--from", dest="from_file")
    q.add_argument("--symbol")
    q.add_argument("--entry", type=float)
    q.add_argument("--entry-time")
    q.add_argument("--or-high", type=float)
    q.add_argument("--or-low", type=float)
    q.add_argument("--stop")
    q.add_argument("--target")
    q.add_argument("--flat-by")
    q.add_argument("--band", help="price band in %% (2, 5, 10, 20) or 'No Band'")
    q.add_argument("--prev-close", type=float)
    q.add_argument("--offline")
    q.add_argument("--now")
    q.add_argument("--config")
    q.add_argument("--write", action="store_true")
    q.add_argument("--json", action="store_true")
    q2 = sub.add_parser("show")
    q2.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    try:
        if a.cmd == "show":
            plan = im.read_json(im.state_path("plan.json"), None)
            if not plan:
                im.die("No plan yet: run exit.py plan --write.")
            show(plan, a)
            return 0
        cfg = im.read_config(a.config)
        plan = build_plan(a, cfg)
        if a.write:
            im.write_json(im.state_path("plan.json"), plan)
        show(plan, a)
        if a.write and not a.json:
            print("Saved trader-india/plan.json. Next: timemachine.py run, then size.py (india-budget).")
        return 0
    except im.MarketError as e:
        im.die(str(e))


if __name__ == "__main__":
    sys.exit(main())
