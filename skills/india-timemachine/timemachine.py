#!/usr/bin/env python3
"""India Time Machine: replays the rest of the session 10,000 times from the
stock's own last ~60 days of NSE 5-minute bars, re-runs the same rule on every
past session, and gives one honest verdict, before and after charges.

    python3 timemachine.py run                         # trader-india/plan.json, seed 19
    python3 timemachine.py run --write                 # also save trader-india/timemachine.json
    python3 timemachine.py run --until 15:10
    python3 timemachine.py run --symbol RELIANCE --date 2026-12-01 --entry 2950 \
        --stop 2930 --target 2990 --entry-time 09:40
"""

import argparse
import datetime
import json
import random
import sys

import indiamarket as im

MIN_SESSIONS = 20


def full_sessions(bars, before, cfg):
    """{date: [bars]} of complete sessions (every 5-minute bar present) before `before`."""
    by = {}
    for b in bars:
        by.setdefault(b["t"].date(), []).append(b)
    out = {}
    for d, bs in by.items():
        if d >= before or im.session(d, cfg) is None:
            continue
        sb = im.session_bars(bs, d, None, im.BAR_MIN, cfg)
        if len(sb) == im.bars_per_session(d, im.BAR_MIN, cfg) and len(sb) == 75:
            out[d] = sb
    return dict(sorted(out.items()))


def ratios(sessions):
    """Per session: [(o, h, l, c) / previous close] for slots 1..74."""
    out = []
    for d, bs in sessions.items():
        row = [None]
        for k in range(1, len(bs)):
            pc = bs[k - 1]["c"]
            b = bs[k]
            row.append((b["o"] / pc, b["h"] / pc, b["l"] / pc, b["c"] / pc))
        out.append(row)
    return out


def slot_of(t):
    """09:15 -> 0, 09:20 -> 1 ... (bar start time)."""
    return int(((t.hour * 60 + t.minute) - (9 * 60 + 15)) // im.BAR_MIN)


def simulate(pool, entry, stop, target, start_slot, end_slot, n, seed, window):
    rng = random.Random(seed)
    n_slots = 75
    res = {"target": 0, "stop": 0, "neither": 0, "green": 0}
    r_sum, finals, risk = 0.0, [], entry - stop
    target_r = (target - entry) / risk
    for _ in range(n):
        px, outcome = entry, None
        for k in range(start_slot, end_slot):
            day = pool[rng.randrange(len(pool))]
            j = min(n_slots - 1, max(1, k + rng.randint(-window, window)))
            ro, rh, rl, rc = day[j]
            hi, lo, cl = px * rh, px * rl, px * rc
            if outcome is None:
                if lo <= stop:
                    outcome = "stop"
                elif hi >= target:
                    outcome = "target"
            px = cl
        finals.append(px)
        if outcome is None:
            outcome = "neither"
            r = (px - entry) / risk
        else:
            r = target_r if outcome == "target" else -1.0
        res[outcome] += 1
        if outcome == "target" or (outcome == "neither" and px > entry):
            res["green"] += 1
        r_sum += r
    finals.sort()

    def pctile(q):
        return finals[min(len(finals) - 1, int(q * len(finals)))]
    return {"replays": n, "seed": seed, "window": window,
            "p_target": res["target"] / n, "p_stop": res["stop"] / n, "p_neither": res["neither"] / n,
            "p_green": res["green"] / n, "avg_r": r_sum / n,
            "close_p5": round(pctile(0.05), 2), "close_p50": round(pctile(0.50), 2),
            "close_p95": round(pctile(0.95), 2)}


def history(sessions, plan, end_time, cfg):
    """The plan's own rule on every past session: what really happened."""
    if plan.get("setup") != "orb":
        return None
    or_min = int(plan.get("or_minutes") or 15)
    need = or_min // im.BAR_MIN
    nb = im.cfg_time(cfg, "no_entries_before")
    na = im.cfg_time(cfg, "no_entries_after")
    entry, stop, tr = plan["entry"], plan["stop"], plan["target_r"]
    frac = (entry - stop) / entry
    rule = plan.get("stop_rule") or "or-mid"
    out = {"sessions": len(sessions), "fired": 0, "target": 0, "stop": 0, "neither": 0, "r_sum": 0.0}
    step = datetime.timedelta(minutes=im.BAR_MIN)
    for d, bs in sessions.items():
        hi = max(b["h"] for b in bs[:need])
        lo = min(b["l"] for b in bs[:need])
        trig = None
        for i in range(need, len(bs)):
            close_t = (bs[i]["t"] + step).time()
            if close_t < nb:
                continue
            if close_t > na:
                break
            if bs[i]["c"] > hi:
                trig = i
                break
        if trig is None:
            continue
        e = bs[trig]["c"]
        if rule == "or-mid":
            s = im.tick_down((hi + lo) / 2)
        elif rule == "or-low":
            s = im.tick_down(lo)
        else:
            s = im.tick_down(e * (1 - frac))
        if s >= e:
            continue
        t = e + tr * (e - s)
        out["fired"] += 1
        outcome, last = None, e
        for b in bs[trig + 1:]:
            if b["t"].time() >= end_time:
                break
            if b["l"] <= s:
                outcome = "stop"
                break
            if b["h"] >= t:
                outcome = "target"
                break
            last = b["c"]
        if outcome is None:
            outcome = "neither"
            out["r_sum"] += (last - e) / (e - s)
        else:
            out["r_sum"] += tr if outcome == "target" else -1.0
        out[outcome] += 1
    out["avg_r"] = out["r_sum"] / out["fired"] if out["fired"] else None
    return out


def verdict(mc, target_r):
    hit = mc["p_target"] + mc["p_stop"]
    lines = []
    if hit <= 0:
        return "No replay reached the stop or the target by the end time: the price at the end decides it.", lines
    share = mc["p_target"] / hit
    be = 1.0 / (1.0 + target_r)
    diff = (share - be) * 100
    if abs(diff) < 5:
        v = "Close to a coin flip." if abs(target_r - 1) < 0.05 else "Close to break-even."
    elif abs(diff) < 15:
        v = "Leans toward the %s." % ("target" if diff > 0 else "stop")
    else:
        v = "Strongly toward the %s." % ("target" if diff > 0 else "stop")
    v += " Of the replays that hit a side, %.0f%% hit the target first; a %gR target needs %.0f%% to break even." % (
        share * 100, round(target_r, 2), be * 100)
    if mc["p_neither"] > 0.40:
        lines.append("%.0f%% of the replays hit neither side: the price at the end time decides those." % (mc["p_neither"] * 100))
    if (diff > 0 and mc["avg_r"] < 0) or (diff < 0 and mc["avg_r"] > 0):
        lines.append("The average R (%+.2f) points the other way, because of the replays that hit neither." % mc["avg_r"])
    return v, lines


def load_plan(a):
    if a.symbol:
        need = [a.date, a.entry, a.stop, a.target, a.entry_time]
        if any(x is None for x in need):
            raise im.MarketError("with --symbol, also give --date, --entry, --stop, --target and --entry-time")
        e, s, t = float(a.entry), float(a.stop), float(a.target)
        return {"symbol": im.norm_symbol(a.symbol), "date": a.date, "entry": e, "stop": s, "target": t,
                "entry_time": a.entry_time, "target_r": round((t - e) / (e - s), 2), "setup": "level",
                "stop_rule": "price", "cost_per_share_est": None}
    plan = im.read_json(a.plan or im.state_path("plan.json"), None)
    if not plan:
        raise im.MarketError("No plan: run exit.py plan --write first (india-exit), or pass the plan as flags.")
    return plan


def run(a, cfg):
    plan = load_plan(a)
    sym, day = plan["symbol"], datetime.date.fromisoformat(plan["date"])
    entry, stop, target = float(plan["entry"]), float(plan["stop"]), float(plan["target"])
    if not stop < entry < target:
        raise im.MarketError("The plan does not make sense for a long: it needs stop < entry < target.")
    if not plan.get("entry_time"):
        raise im.MarketError("The plan has no entry time: give --entry-time HH:MM (the bar's close time).")
    et = im.parse_hhmm(plan["entry_time"])
    if (et.minute % im.BAR_MIN) or et < datetime.time(9, 20):
        raise im.MarketError("The entry time %s is not on the 5-minute grid of closed bars." % plan["entry_time"])
    end_t = im.parse_hhmm(a.until) if a.until else im.parse_hhmm(plan.get("flat_by") or cfg.get("flat_by"))
    if end_t <= et:
        raise im.MarketError("The end time %s is not after the entry %s." % (im.clock(end_t), im.clock(et)))
    series = im.fetch_chart(sym, "60d", "5m", a.offline)
    bars = im.to_bars(series)
    sessions = full_sessions(bars, day, cfg)
    if len(sessions) < MIN_SESSIONS:
        raise im.MarketError("Only %d full sessions before %s in the data (needs %d): too few for a fair replay."
                             % (len(sessions), day, MIN_SESSIONS))
    pool = ratios(sessions)
    start_slot = slot_of(et)          # the bar that STARTS at the entry time is the first one replayed
    end_slot = slot_of(end_t)         # bars that start before the end time
    mc = simulate(pool, entry, stop, target, start_slot, end_slot, a.replays, a.seed, a.window)
    risk = entry - stop
    cps = plan.get("cost_per_share_est")
    if cps is None:
        q = max(1, int(float(cfg.get("max_loss_per_trade_inr") or 1000) // risk))
        cps = im.round_trip_cost(entry, target, q, cfg) / q
    mc["cost_r"] = round(cps / risk, 3)
    mc["avg_r_net"] = mc["avg_r"] - mc["cost_r"]
    hist = history(sessions, plan, end_t, cfg)
    tr = (target - entry) / risk
    v, extra = verdict(mc, tr)
    doc = {"plan": plan, "end_time": im.hhmm(end_t), "sessions": len(sessions),
           "first_session": min(sessions).isoformat(), "last_session": max(sessions).isoformat(),
           "mc": mc, "history": hist, "verdict": v, "verdict_notes": extra}
    if a.write:
        im.write_json(im.state_path("timemachine.json"), doc)
    if a.json:
        print(json.dumps(doc, indent=2, default=str))
        return 0
    print("Time Machine: %s long, entry %s at %s, stop %s, target %s (%gR), out by %s IST." % (
        sym, im.money(entry), im.clock(et), im.money(stop), im.money(target), round(tr, 2), im.clock(end_t)))
    print("Built from %d full NSE sessions (%s to %s), 5-minute bars, Yahoo (free, can lag)." % (
        len(sessions), doc["first_session"], doc["last_session"]))
    print("%d replays, seed %d (same plan + data + seed = same numbers on any computer):" % (mc["replays"], mc["seed"]))
    print("  target first %.1f%%   stop first %.1f%%   neither by %s %.1f%%   green %.1f%%" % (
        mc["p_target"] * 100, mc["p_stop"] * 100, im.clock(end_t), mc["p_neither"] * 100, mc["p_green"] * 100))
    print("  price at %s: median %s, 5-95%% range %s to %s" % (
        im.clock(end_t), im.money(mc["close_p50"]), im.money(mc["close_p5"]), im.money(mc["close_p95"])))
    print("  average R %+.2f before charges, %+.2f after (charges ~%.2fR a trade)" % (
        mc["avg_r"], mc["avg_r_net"], mc["cost_r"]))
    if hist is None:
        print("History: a level setup has no fixed rule to re-run on past days, so there is no history line.")
    elif hist["fired"] == 0:
        print("History: the rule never fired in %d past sessions." % hist["sessions"])
    else:
        print("History: the same rule fired on %d of %d past sessions: %d hit the target, %d the stop, %d neither "
              "(average %+.2fR before charges)." % (hist["fired"], hist["sessions"], hist["target"], hist["stop"],
                                                    hist["neither"], hist["avg_r"]))
    print("Verdict: " + v)
    for line in extra:
        print("  " + line)
    if mc["avg_r"] > 0 >= mc["avg_r_net"]:
        print("  After charges the average R is not positive: the costs take the whole edge.")
    print("This is a simulation from the last ~60 days, not a prediction: results, news or a circuit can do "
          "things those days never did.")
    return 0


def main(argv=None):
    im.setup_output()
    p = argparse.ArgumentParser(description="India Time Machine")
    sub = p.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("run")
    q.add_argument("--plan")
    q.add_argument("--symbol")
    q.add_argument("--date")
    q.add_argument("--entry", type=float)
    q.add_argument("--stop", type=float)
    q.add_argument("--target", type=float)
    q.add_argument("--entry-time")
    q.add_argument("--until")
    q.add_argument("--replays", type=int, default=10000)
    q.add_argument("--seed", type=int, default=19)
    q.add_argument("--window", type=int, default=2)
    q.add_argument("--offline")
    q.add_argument("--config")
    q.add_argument("--write", action="store_true")
    q.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    try:
        return run(a, im.read_config(a.config))
    except im.MarketError as e:
        im.die(str(e))


if __name__ == "__main__":
    sys.exit(main())
