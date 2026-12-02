#!/usr/bin/env python3
"""India Budget Manager: your rules, and the share count for each trade.

    python3 size.py set --budget 100000 --max-loss 1000 --daily-loss 3000 --max-trades 3
    python3 size.py rules                      # show the rules in force
    python3 size.py                            # size trader-india/plan.json -> trader-india/orders.json
    python3 size.py --price 1015.20            # with a fresh price
"""

import argparse
import datetime
import json
import sys

import indiamarket as im

SETTABLE = {
    "budget": ("budget", float), "cash_buffer_pct": ("cash_buffer_pct", float),
    "max_position_pct": ("max_position_pct", float), "max_order": ("max_order_inr", float),
    "min_order": ("min_order_inr", float), "max_loss": ("max_loss_per_trade_inr", float),
    "daily_loss": ("max_daily_loss_inr", float), "max_trades": ("max_trades_per_day", int),
    "max_orders": ("max_orders_per_day", int), "min_rr": ("min_reward_risk", float),
    "no_entries_before": ("no_entries_before", str), "no_entries_after": ("no_entries_after", str),
    "flat_by": ("flat_by", str), "or_minutes": ("or_minutes", int), "broker": ("broker", str),
    "product": ("product", str),
}


def cmd_set(a):
    path = a.config or im.state_path("config.json")
    cur = im.read_json(path, {}) or {}
    changed = []
    for flag, (key, typ) in SETTABLE.items():
        v = getattr(a, flag, None)
        if v is None:
            continue
        if key in ("no_entries_before", "no_entries_after", "flat_by"):
            v = im.hhmm(im.parse_hhmm(v, "--" + flag.replace("_", "-")))
        cur[key] = typ(v)
        changed.append(key)
    if a.live:
        cur["paper"] = False
        changed.append("paper")
    if a.paper:
        cur["paper"] = True
        changed.append("paper")
    if a.block:
        cur["blocked"] = sorted(set((cur.get("blocked") or []) + [im.norm_symbol(s) for s in a.block.split(",")]))
        changed.append("blocked")
    if a.add_holiday:
        hol = cur.get("holidays") or []
        for d in a.add_holiday.split(","):
            datetime.date.fromisoformat(d.strip())
            if d.strip() not in hol:
                hol.append(d.strip())
        cur["holidays"] = sorted(hol)
        changed.append("holidays")
    if not changed:
        im.die("Nothing to set. Example: size.py set --budget 100000 --max-loss 1000 --daily-loss 3000")
    cfg = dict(im.DEFAULT_CONFIG)
    cfg.update(cur)
    if float(cfg["max_loss_per_trade_inr"]) > float(cfg["max_daily_loss_inr"]):
        im.die("Not saved: the max loss per trade (%s) is bigger than the daily loss limit (%s)." % (
            im.money(cfg["max_loss_per_trade_inr"]), im.money(cfg["max_daily_loss_inr"])))
    if im.parse_hhmm(cfg["flat_by"]) > datetime.time(15, 20):
        print("Warning: a flat-by time after 3:20 PM is close to brokers' auto square-off (as early as 3:12 PM "
              "for stocks in the closing auction at Zerodha).")
    im.write_json(path, cur)
    print("Saved %s: %s" % (path, ", ".join(sorted(set(changed)))))
    return cmd_rules(a)


def cmd_rules(a):
    cfg = im.read_config(a.config)
    m = im.money
    print("Your rules%s:" % ("" if cfg["_found"] else " (defaults: no trader-india/config.json yet)"))
    print("  Budget %s, keep %g%% as cash, one position at most %g%% of the budget, one order at most %s" % (
        m(cfg["budget"], 0), cfg["cash_buffer_pct"], cfg["max_position_pct"], m(cfg["max_order_inr"], 0)))
    print("  Max loss %s a trade (charges included), %s a day; %d trades and %d orders a day" % (
        m(cfg["max_loss_per_trade_inr"], 0), m(cfg["max_daily_loss_inr"], 0), cfg["max_trades_per_day"],
        cfg["max_orders_per_day"]))
    print("  Reward:risk at least %g; stop required: %s" % (cfg["min_reward_risk"], "yes" if cfg["require_stop"] else "no"))
    print("  New entries %s to %s IST; flat by %s IST; product %s" % (
        cfg["no_entries_before"], cfg["no_entries_after"], cfg["flat_by"], cfg["product"]))
    print("  Leverage %s, short selling %s; %s; broker: %s" % (
        "allowed" if cfg["allow_leverage"] else "off (cash only)", "allowed" if cfg["allow_short"] else "off",
        "PAPER (practice) mode" if cfg["paper"] else "LIVE mode (you place real orders in your broker app)",
        cfg["broker"]))
    if cfg.get("blocked"):
        print("  Blocked: %s" % ", ".join(cfg["blocked"]))
    return 0


def size(plan, cfg, cash, price=None):
    entry = max(float(plan["entry"]), float(price or 0))
    stop = float(plan["stop"])
    if stop >= entry:
        raise im.MarketError("The price %s is at or under the stop %s: the setup has failed. No order." % (
            im.money(entry), im.money(stop)))
    risk = entry - stop
    max_loss = float(cfg["max_loss_per_trade_inr"])
    limits = {}
    q = int(max_loss // risk)
    while q > 0 and q * risk + im.round_trip_cost(entry, stop, q, cfg) > max_loss:
        q -= 1
    limits["max loss per trade"] = q
    limits["position cap"] = int(float(cfg["budget"]) * float(cfg["max_position_pct"]) / 100 // entry)
    limits["max order"] = int(float(cfg["max_order_inr"]) // entry)
    usable = cash * (1 - float(cfg["cash_buffer_pct"]) / 100)
    if not cfg.get("allow_leverage"):
        limits["cash after your buffer"] = int(usable // entry)
    bind = min(limits, key=lambda k: limits[k])
    qty = limits[bind]
    return entry, risk, qty, bind, limits, usable


def cmd_size(a):
    cfg = im.read_config(a.config)
    plan = im.read_json(a.plan or im.state_path("plan.json"), None)
    if not plan:
        im.die("No plan: run exit.py plan --write first (india-exit).")
    port = im.read_json(im.state_path("portfolio.json"), None) or {}
    cash = float(port.get("cash", cfg["budget"]))
    entry, risk, qty, bind, limits, usable = size(plan, cfg, cash, a.price)
    sym = plan["symbol"]
    if qty < 1:
        im.die("No order: the %s limit allows 0 shares. %s" % (bind, (
            "The stop is %s a share away; with charges that is more than your max loss of %s. Use a closer stop "
            "or a bigger max loss." % (im.money(risk), im.money(cfg["max_loss_per_trade_inr"])))
            if bind == "max loss per trade" else "Free up cash or raise the limit."))
    value = qty * entry
    if value < float(cfg["min_order_inr"]):
        im.die("No order: %d shares is %s, under your minimum order %s." % (qty, im.money(value), im.money(cfg["min_order_inr"])))
    loss_stop = qty * risk + im.round_trip_cost(entry, plan["stop"], qty, cfg)
    cost_t = im.round_trip_cost(entry, plan["target"], qty, cfg)
    gain_t = qty * (plan["target"] - entry) - cost_t
    order = {"kind": "entry", "symbol": sym, "exchange": "NSE", "side": "BUY", "qty": qty,
             "order_type": "MARKET", "product": cfg.get("product", "MIS"), "validity": "DAY",
             "entry_ref": round(entry, 2), "stop_loss": plan["stop"], "target": plan["target"],
             "flat_by": plan.get("flat_by") or cfg["flat_by"], "date": plan["date"],
             "max_loss_inr": round(loss_stop, 2), "est_costs_at_target_inr": round(cost_t, 2),
             "est_gain_at_target_inr": round(gain_t, 2), "binding_limit": bind,
             "upper_circuit": plan.get("upper_circuit"), "paper": bool(cfg.get("paper", True)),
             "why": "%s: %d shares, bound by your %s (%s)" % (
                 "opening-range breakout" if plan.get("setup") == "orb" else "level breakout", qty, bind,
                 ", ".join("%s %d" % (k, v) for k, v in limits.items()))}
    doc = {"as_of": (im.parse_now(a.now) if a.now else im.now_ist()).isoformat(), "orders": [order]}
    if not a.no_write:
        im.write_json(im.state_path("orders.json"), doc)
    if a.json:
        print(json.dumps(doc, indent=2))
        return 0
    m = im.money
    print("Size: BUY %d %s at about %s = %s (%s)" % (qty, sym, m(entry), m(value),
                                                     "PAPER" if order["paper"] else "LIVE"))
    print("  Limits: " + ", ".join("%s %d" % (k, v) for k, v in limits.items()) + " -> %s decides" % bind)
    print("  At the stop %s: loss about %s including charges (your max %s)" % (
        m(plan["stop"]), m(loss_stop), m(cfg["max_loss_per_trade_inr"], 0)))
    print("  At the target %s: gain about %s after %s of charges" % (m(plan["target"]), m(gain_t), m(cost_t)))
    print("  Cash available after your %g%% buffer: %s" % (cfg["cash_buffer_pct"], m(usable)))
    if not a.no_write:
        print("Saved trader-india/orders.json. Nothing was placed. Next: check.py (india-risk).")
    return 0


def main(argv=None):
    im.setup_output()
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ("set", "rules"):
        cmd, argv = argv[0], argv[1:]
    else:
        cmd = "size"
    p = argparse.ArgumentParser(description="India Budget Manager")
    p.add_argument("--config")
    p.add_argument("--json", action="store_true")
    if cmd == "set":
        for flag in SETTABLE:
            p.add_argument("--" + flag.replace("_", "-"), dest=flag)
        p.add_argument("--live", action="store_true", help="switch off paper mode (your decision)")
        p.add_argument("--paper", action="store_true")
        p.add_argument("--block", help="comma list of symbols never to trade")
        p.add_argument("--add-holiday", help="comma list of YYYY-MM-DD NSE holidays (e.g. next year's)")
    elif cmd == "size":
        p.add_argument("--plan")
        p.add_argument("--price", type=float)
        p.add_argument("--now")
        p.add_argument("--no-write", action="store_true")
    a = p.parse_args(argv)
    try:
        return {"set": cmd_set, "rules": cmd_rules, "size": cmd_size}[cmd](a)
    except (im.MarketError, ValueError) as e:
        im.die(str(e))


if __name__ == "__main__":
    sys.exit(main())
