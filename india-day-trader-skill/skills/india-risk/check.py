#!/usr/bin/env python3
"""India Risk Manager: PASS or BLOCK for every order in trader-india/orders.json,
before it can reach your broker. Getting out is never blocked by a day limit.

    python3 check.py                     # check trader-india/orders.json
    python3 check.py --price 1015.20     # with a fresh price
    python3 check.py --today             # how much risk you have used today
"""

import argparse
import json
import sys

import indiamarket as im


def load_log():
    return (im.read_json(im.state_path("state", "orders_log.json"), None) or {}).get("events", [])


def today_usage(events, day, port):
    """(trades, orders, risk used in rupees) for `day`."""
    d = day.isoformat()
    todays = [e for e in events if e.get("date") == d]
    entries = [e for e in todays if e.get("event") == "filled" and e.get("kind") == "entry"]
    orders = [e for e in todays if e.get("event") in ("filled", "exit")]
    realised = sum(e.get("pnl_net", 0.0) for e in todays if e.get("event") == "exit")
    open_risk = 0.0
    positions = (port or {}).get("positions") or {}
    for e in entries:
        if (positions.get(e["symbol"]) or {}).get("qty", 0) > 0:
            open_risk += float(e.get("max_loss_inr") or 0)
    used = open_risk + max(0.0, -realised)
    return len(entries), len(orders), used, realised


def universe(path=None):
    out = {}
    try:
        with open(path or im.state_path("universe.txt"), encoding="utf-8") as fh:
            for line in fh:
                p = line.rstrip("\n").split("|")
                if p[0].strip():
                    out[p[0].strip().upper()] = p[2].strip() if len(p) > 2 else ""
    except FileNotFoundError:
        return None
    return out


def check_order(o, cfg, now, events, port, uni, fresh):
    reasons, notes = [], []
    sym = im.norm_symbol(o.get("symbol"))
    side = (o.get("side") or "").upper()
    qty = o.get("qty")
    held = int(((port or {}).get("positions") or {}).get(sym, {}).get("qty", 0))
    day = now.date()
    st, msg = im.market_status(now, cfg)
    if not isinstance(qty, int) or qty < 1:
        reasons.append("the quantity must be a whole number of shares, 1 or more")
    if side not in ("BUY", "SELL"):
        reasons.append("side must be BUY or SELL")
    if o.get("kind") == "exit" or (side == "SELL" and held > 0):
        if side != "SELL":
            reasons.append("an exit must be a SELL")
        elif isinstance(qty, int) and qty > held:
            reasons.append("selling %d but you hold %d: the extra %d would be a short sale" % (qty, held, qty - held))
        if st != "open":
            reasons.append("the market is not open: %s" % msg)
        return reasons, notes + ["an exit that only closes what you hold is never blocked by the day limits"]
    # ---- entries
    if side == "SELL":
        if not cfg.get("allow_short"):
            reasons.append("short selling is off in your rules (you hold no %s)" % sym)
        return reasons, notes
    if sym in [im.norm_symbol(s) for s in cfg.get("blocked") or []]:
        reasons.append("%s is on your blocked list" % sym)
    if uni is None:
        notes.append("no stock list (run scan.py universe), so the EQ-series and price-band checks were skipped")
    elif sym not in uni:
        reasons.append("%s is not in the NSE EQ-series list: trade-for-trade (BE/BZ), SME or unknown stocks "
                       "cannot be traded intraday here" % sym)
    if st != "open":
        reasons.append("the market is not open: %s" % msg)
    else:
        nb = im.at(day, im.cfg_time(cfg, "no_entries_before"))
        na = im.at(day, im.cfg_time(cfg, "no_entries_after"))
        fb = im.at(day, im.cfg_time(cfg, "flat_by"))
        if now < nb:
            reasons.append("too early: no new entries before %s IST" % im.clock(nb))
        if now >= na:
            reasons.append("too late: no new entries after %s IST" % im.clock(na))
        if now >= fb:
            reasons.append("past your flat-by time %s IST" % im.clock(fb))
    if o.get("date") and o["date"] != day.isoformat():
        reasons.append("this order was sized for %s, not today: re-plan it" % o["date"])
    stop, target = o.get("stop_loss"), o.get("target")
    px = max(float(o.get("entry_ref") or 0), float(fresh or 0))
    if cfg.get("require_stop", True) and not stop:
        reasons.append("no stop-loss: your rules require one")
    if stop and px and stop >= px:
        reasons.append("the price %s is at or under the stop %s: the setup has failed" % (im.money(px), im.money(stop)))
    if isinstance(qty, int) and qty > 0 and stop and px > stop:
        loss = qty * (px - stop) + im.round_trip_cost(px, stop, qty, cfg)
        if loss > float(cfg["max_loss_per_trade_inr"]) + 0.005:
            reasons.append("the loss at the stop is about %s with charges (from %s), over your max %s a trade" % (
                im.money(loss), im.money(px), im.money(cfg["max_loss_per_trade_inr"], 0)))
        if target:
            rr = (float(target) - px) / (px - stop)
            if rr + 1e-9 < float(cfg["min_reward_risk"]):
                reasons.append("reward:risk is %.2f from %s, under your minimum %g" % (rr, im.money(px), cfg["min_reward_risk"]))
            net = qty * (float(target) - px) - im.round_trip_cost(px, float(target), qty, cfg)
            if net <= 0:
                reasons.append("after charges the target makes no money (%s)" % im.money(net))
        trades, orders, used, realised = today_usage(events, day, port)
        if trades >= int(cfg["max_trades_per_day"]):
            reasons.append("you already made %d trades today (your limit is %d)" % (trades, cfg["max_trades_per_day"]))
        if orders >= int(cfg["max_orders_per_day"]):
            reasons.append("%d orders today already (your limit is %d)" % (orders, cfg["max_orders_per_day"]))
        if used + loss > float(cfg["max_daily_loss_inr"]) + 0.005:
            reasons.append("today's risk would be %s (used %s + this %s), over your daily limit %s" % (
                im.money(used + loss), im.money(used), im.money(loss), im.money(cfg["max_daily_loss_inr"], 0)))
        value = qty * px
        if value > float(cfg["max_order_inr"]) + 0.005:
            reasons.append("the order is %s, over your max order %s" % (im.money(value), im.money(cfg["max_order_inr"], 0)))
        cap = float(cfg["budget"]) * float(cfg["max_position_pct"]) / 100
        if value > cap + 0.005:
            reasons.append("the position would be %s, over your cap %s (%g%% of the budget)" % (
                im.money(value), im.money(cap, 0), cfg["max_position_pct"]))
        cash = float((port or {}).get("cash", cfg["budget"]))
        usable = cash * (1 - float(cfg["cash_buffer_pct"]) / 100)
        if not cfg.get("allow_leverage") and value > usable + 0.005:
            reasons.append("the order is %s but you have %s after your cash buffer (leverage is off)" % (
                im.money(value), im.money(usable)))
    up = o.get("upper_circuit")
    if target and up and float(target) > float(up):
        reasons.append("the target %s is above today's upper circuit %s: it cannot fill" % (im.money(target), im.money(up)))
    if (o.get("product") or "MIS").upper() not in ("MIS", "CNC"):
        reasons.append("product %s is not supported here (MIS for intraday)" % o.get("product"))
    fp = im.fingerprint(o)
    if any(e.get("fingerprint") == fp and e.get("date") == day.isoformat() and e.get("event") == "filled" for e in events):
        reasons.append("this exact order was already filled today: a duplicate")
    return reasons, notes


def main(argv=None):
    im.setup_output()
    p = argparse.ArgumentParser(description="India Risk Manager")
    p.add_argument("--orders")
    p.add_argument("--price", type=float, help="a fresh price for the entry order(s)")
    p.add_argument("--now")
    p.add_argument("--config")
    p.add_argument("--today", action="store_true")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    try:
        cfg = im.read_config(a.config)
        now = im.parse_now(a.now) if a.now else im.now_ist()
        events = load_log()
        port = im.read_json(im.state_path("portfolio.json"), None) or {}
        if a.today:
            trades, orders, used, realised = today_usage(events, now.date(), port)
            print("Today (%s): %d trades of %d, %d orders of %d, risk used %s of %s, realised %s after charges." % (
                im.day_label(now.date()), trades, cfg["max_trades_per_day"], orders, cfg["max_orders_per_day"],
                im.money(used), im.money(cfg["max_daily_loss_inr"], 0), im.money(realised)))
            return 0
        doc = im.read_json(a.orders or im.state_path("orders.json"), None)
        if not doc or not doc.get("orders"):
            im.die("No orders to check: run size.py (india-budget) first.")
        uni = universe()
        results = []
        for i, o in enumerate(doc["orders"], 1):
            fresh = a.price if o.get("side", "").upper() == "BUY" else None
            reasons, notes = check_order(o, cfg, now, events, port, uni, fresh)
            results.append({"index": i, "symbol": o.get("symbol"), "side": o.get("side"), "qty": o.get("qty"),
                            "fingerprint": im.fingerprint(o), "verdict": "BLOCK" if reasons else "PASS",
                            "reasons": reasons, "notes": notes, "checked_at": now.isoformat()})
        state = im.read_json(im.state_path("state", "risk.json"), None) or {}
        if state.get("date") != now.date().isoformat():
            state = {"date": now.date().isoformat(), "verdicts": []}
        fps = {r["fingerprint"] for r in results}
        state["verdicts"] = [v for v in state["verdicts"] if v["fingerprint"] not in fps] + results
        im.write_json(im.state_path("state", "risk.json"), state)
        if a.json:
            print(json.dumps(results, indent=2))
        else:
            for r in results:
                print("Order %d: %s %s %s -> %s" % (r["index"], r["side"], r["qty"], r["symbol"], r["verdict"]))
                for x in r["reasons"]:
                    print("  BLOCK: " + x)
                for x in r["notes"]:
                    print("  note: " + x)
            if all(r["verdict"] == "PASS" for r in results):
                print("PASS is a rules check, not a recommendation. Next: ticket.py show (india-orders).")
        return 0 if all(r["verdict"] == "PASS" for r in results) else 1
    except im.MarketError as e:
        im.die(str(e))


if __name__ == "__main__":
    sys.exit(main())
