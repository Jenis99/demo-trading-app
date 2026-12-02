#!/usr/bin/env python3
"""India Order Tickets: turns a checked order into a plain ticket you place
YOURSELF in your broker's app (Kite, Groww, Upstox, Angel One, Dhan...), or
records it as a paper (practice) trade. It never talks to a broker.

    python3 ticket.py show                               # every ticket, READY or not
    python3 ticket.py approve --index 1 --reply "yes"    # the user's reply, word for word
    python3 ticket.py filled --index 1 --price 1014.10   # the entry filled (paper or live)
    python3 ticket.py denied --index 1
    python3 ticket.py exit --symbol DEMOALPHA --price 1029.05 --reason target
    python3 ticket.py flatten --symbol DEMOALPHA         # a SELL ticket to get out by your flat-by time
    python3 ticket.py log                                # today's trades and P&L after charges
"""

import argparse
import datetime
import re
import sys

import indiamarket as im

LOG = ("state", "orders_log.json")
VOCAB = {"yes", "y", "haan", "ha", "han", "ji", "place", "it", "the", "order", "buy", "sell", "shares", "share",
         "go", "ahead", "please", "pls", "ok", "okay", "confirm", "confirmed", "do", "for", "of", "number", "no.",
         "paper", "live", "nse", "mis", "market", "at", "this", "one", "send", "and", "with", "qty", "quantity"}
REFUSE = {"all", "not", "dont", "don't", "wait", "maybe", "later", "both", "every", "everything", "cancel", "hold"}


def now_of(a):
    return im.parse_now(a.now) if a.now else im.now_ist()


def load_log():
    return im.read_json(im.state_path(*LOG), None) or {"events": []}


def save_log(doc):
    im.write_json(im.state_path(*LOG), doc)


def load_port(cfg):
    port = im.read_json(im.state_path("portfolio.json"), None)
    if not port:
        port = {"cash": float(cfg["budget"]), "positions": {}, "paper": bool(cfg.get("paper", True))}
    port.setdefault("positions", {})
    return port


def risk_pass(fp, day):
    st = im.read_json(im.state_path("state", "risk.json"), None) or {}
    if st.get("date") != day.isoformat():
        return None
    for v in st.get("verdicts", []):
        if v["fingerprint"] == fp:
            return v
    return None


def orders(a=None):
    doc = im.read_json(im.state_path("orders.json"), None)
    if not doc or not doc.get("orders"):
        im.die("No orders: run size.py (india-budget) or ticket.py flatten first.")
    return doc["orders"]


def pick(a):
    os_ = orders()
    if not 1 <= a.index <= len(os_):
        im.die("There is no order %d (there are %d)." % (a.index, len(os_)))
    return os_[a.index - 1]


def is_yes(reply, o, index):
    r = (reply or "").strip().lower()
    if "?" in r:
        return False, "a question is not a yes"
    words = re.findall(r"[a-z0-9&.\-]+", r)
    if not words or words[0] not in ("yes", "y", "haan", "ha", "han", "ji"):
        return False, "the reply does not start with yes"
    for w in words:
        w2 = w.strip(".")
        if w2 in REFUSE or w2 == "no":
            return False, "the reply has '%s' in it" % w2
        if w2 in VOCAB or not w2:
            continue
        if re.fullmatch(r"\d+", w2):
            if int(w2) not in (o.get("qty"), index):
                return False, "the reply names %s, which is not this order's %d shares or its number %d" % (
                    w2, o.get("qty"), index)
            continue
        if re.fullmatch(r"\d+(\.\d+)?", w2):
            continue
        if w2.upper() != im.norm_symbol(o.get("symbol")):
            return False, "the reply names '%s', not %s" % (w2, o.get("symbol"))
    return True, ""


def render(o, i, n, cfg, verdict, approved):
    m = im.money
    paper = cfg.get("paper", True)
    sym, q = o["symbol"], o["qty"]
    head = "ORDER %d of %d, %s" % (i, n, "PAPER (practice: nothing goes to a broker)" if paper else
                                   "LIVE: you place it yourself in your broker app")
    lines = [head]
    if o.get("kind") == "exit":
        lines.append("  SELL %d %s (NSE), MARKET, product %s, day order" % (q, sym, o.get("product", "MIS")))
        lines.append("  First CANCEL your stop-loss order for %s (or MODIFY it into this market sell), so you "
                     "never sell twice." % sym)
        lines.append("  why: %s" % o.get("why", "get out by your flat-by time"))
    else:
        lines.append("  BUY %d %s (NSE), %s, product %s (intraday), day order" % (
            q, sym, o.get("order_type", "MARKET"), o.get("product", "MIS")))
        lines.append("  Right after it fills: SELL %d %s, SL-M (stop-loss market), trigger %s, product %s" % (
            q, sym, m(o["stop_loss"]), o.get("product", "MIS")))
        lines.append("  Target %s: set a price alert (alerts.py add --from-plan). When it hits, MODIFY the "
                     "stop-loss order into a sell at the market. Never keep two sell orders open at once: if both "
                     "fill you are short." % m(o["target"]))
        lines.append("  Out by %s IST, win or lose: modify the stop-loss into a market sell (ticket.py flatten)." %
                     im.clock(im.parse_hhmm(o.get("flat_by") or cfg["flat_by"])))
        lines.append("  Max loss about %s at the stop including charges (a gap or a circuit can make it worse); "
                     "about %s at the target after charges." % (m(o["max_loss_inr"]), m(o["est_gain_at_target_inr"])))
        lines.append("  why: %s" % o.get("why", ""))
    if verdict is None:
        lines.append("  NOT READY: no risk check today for this exact order. Run check.py (india-risk).")
    elif verdict["verdict"] != "PASS":
        lines.append("  BLOCKED by the risk check: " + "; ".join(verdict["reasons"]))
    elif approved:
        lines.append("  YES RECORDED. %s" % ("Record the practice fill: ticket.py filled --index %d --price P" % i
                                            if paper else "Place it in your broker app now, then: ticket.py filled "
                                            "--index %d --price <your fill price>" % i))
    else:
        lines.append("  READY: risk check PASS at %s, waiting for your yes." %
                     im.clock(datetime.datetime.fromisoformat(verdict["checked_at"])))
    return "\n".join(lines)


def approved_today(log, fp, day):
    return any(e.get("fingerprint") == fp and e.get("date") == day.isoformat() and e.get("event") == "approved"
               for e in log["events"])


def cmd_show(a, cfg):
    day = now_of(a).date()
    log = load_log()
    os_ = orders()
    for i, o in enumerate(os_, 1):
        fp = im.fingerprint(o)
        print(render(o, i, len(os_), cfg, risk_pass(fp, day), approved_today(log, fp, day)))
    return 0


def cmd_approve(a, cfg):
    now = now_of(a)
    o = pick(a)
    fp = im.fingerprint(o)
    v = risk_pass(fp, now.date())
    if v is None or v["verdict"] != "PASS":
        im.die("Not recorded: order %d has no risk PASS today. Run check.py first." % a.index)
    ok, why = is_yes(a.reply, o, a.index)
    log = load_log()
    log["events"].append({"date": now.date().isoformat(), "time": im.hhmm(now), "event": "approved" if ok else "not_approved",
                          "fingerprint": fp, "symbol": o["symbol"], "side": o["side"], "qty": o["qty"],
                          "kind": o.get("kind", "entry"), "reply": a.reply})
    save_log(log)
    if not ok:
        print("Not recorded: %s. Ask again: \"Place order %d (%s %d %s)? Reply yes or no.\"" % (
            why, a.index, o["side"], o["qty"], o["symbol"]))
        return 1
    print("Recorded your yes for order %d: %s %d %s." % (a.index, o["side"], o["qty"], o["symbol"]))
    if cfg.get("paper", True):
        print("PAPER mode: nothing goes to a broker. Record the practice fill at the current price: "
              "ticket.py filled --index %d --price P" % a.index)
    else:
        print("LIVE mode: place it yourself in your broker app now (this tool cannot and does not place it), "
              "then record the fill: ticket.py filled --index %d --price <fill>" % a.index)
    return 0


def fetch_price(sym, a):
    if a.price is not None:
        return float(a.price)
    s = im.fetch_chart(sym, "1d", "1m", getattr(a, "offline", None))
    bars = im.to_bars(s)
    if not bars:
        raise im.MarketError("no price for %s: give --price" % sym)
    return bars[-1]["c"]


def record_exit(sym, qty, px, reason, now, cfg, port, log, fp=None):
    pos = port["positions"].get(sym)
    if not pos or pos.get("qty", 0) <= 0:
        raise im.MarketError("You hold no %s in the %s ledger." % (sym, "paper" if cfg.get("paper", True) else "trade"))
    qty = min(qty or pos["qty"], pos["qty"])
    gross = qty * (px - pos["avg"])
    costs = im.trade_costs(pos["avg"] * qty, px * qty, cfg)["total"]
    net = gross - costs
    pos["qty"] -= qty
    port["cash"] = round(port["cash"] + qty * px - costs, 2)
    if pos["qty"] == 0:
        del port["positions"][sym]
    log["events"].append({"date": now.date().isoformat(), "time": im.hhmm(now), "event": "exit", "symbol": sym,
                          "side": "SELL", "qty": qty, "price": px, "reason": reason, "pnl_gross": round(gross, 2),
                          "costs": round(costs, 2), "pnl_net": round(net, 2), "fingerprint": fp, "kind": "exit"})
    return qty, gross, costs, net


def cmd_filled(a, cfg):
    now = now_of(a)
    o = pick(a)
    fp = im.fingerprint(o)
    log = load_log()
    if not approved_today(log, fp, now.date()):
        im.die("Not recorded: there is no yes for order %d today. Show the ticket and ask first." % a.index)
    if any(e.get("fingerprint") == fp and e.get("event") in ("filled", "exit") and e.get("date") == now.date().isoformat()
           for e in log["events"]):
        im.die("Order %d is already recorded as filled today." % a.index)
    px = fetch_price(o["symbol"], a)
    qty = int(a.qty or o["qty"])
    port = load_port(cfg)
    sym = o["symbol"]
    if o.get("kind") == "exit" or o["side"] == "SELL":
        q, gross, costs, net = record_exit(sym, qty, px, "flatten", now, cfg, port, log, fp)
        log["events"][-1]["event"] = "exit"
        im.write_json(im.state_path("portfolio.json"), port)
        save_log(log)
        print("Recorded: sold %d %s at %s. P&L %s before charges, %s charges, %s after." % (
            q, sym, im.money(px), im.money(gross), im.money(costs), im.money(net)))
        return 0
    pos = port["positions"].get(sym, {"qty": 0, "avg": 0.0})
    new_q = pos["qty"] + qty
    pos.update({"avg": round((pos["qty"] * pos["avg"] + qty * px) / new_q, 4), "qty": new_q,
                "date": now.date().isoformat(), "product": o.get("product", "MIS"), "stop": o["stop_loss"],
                "target": o["target"], "flat_by": o.get("flat_by")})
    port["positions"][sym] = pos
    port["cash"] = round(port["cash"] - qty * px, 2)
    max_loss = qty * (px - o["stop_loss"]) + im.round_trip_cost(px, o["stop_loss"], qty, cfg)
    log["events"].append({"date": now.date().isoformat(), "time": im.hhmm(now), "event": "filled", "kind": "entry",
                          "fingerprint": fp, "symbol": sym, "side": "BUY", "qty": qty, "price": px,
                          "max_loss_inr": round(max_loss, 2), "broker_id": a.broker_id,
                          "paper": bool(cfg.get("paper", True))})
    im.write_json(im.state_path("portfolio.json"), port)
    save_log(log)
    print("Recorded%s: bought %d %s at %s. Max loss at the stop %s is now about %s with charges." % (
        " (PAPER)" if cfg.get("paper", True) else "", qty, sym, im.money(px), im.money(o["stop_loss"]), im.money(max_loss)))
    if not cfg.get("paper", True):
        print("Now place the stop-loss in your broker app: SELL %d %s SL-M trigger %s, product %s." % (
            qty, sym, im.money(o["stop_loss"]), o.get("product", "MIS")))
    print("Then: alerts.py add --from-plan (stop, target and your flat-by time).")
    return 0


def cmd_denied(a, cfg):
    now = now_of(a)
    o = pick(a)
    log = load_log()
    log["events"].append({"date": now.date().isoformat(), "time": im.hhmm(now), "event": "denied",
                          "fingerprint": im.fingerprint(o), "symbol": o["symbol"], "qty": o["qty"], "note": a.note})
    save_log(log)
    print("Recorded: order %d was not placed." % a.index)
    return 0


def cmd_exit(a, cfg):
    now = now_of(a)
    sym = im.norm_symbol(a.symbol)
    port = load_port(cfg)
    log = load_log()
    px = fetch_price(sym, a)
    q, gross, costs, net = record_exit(sym, a.qty, px, a.reason, now, cfg, port, log)
    im.write_json(im.state_path("portfolio.json"), port)
    save_log(log)
    print("Recorded the %s exit: sold %d %s at %s. P&L %s before charges, %s charges, %s after." % (
        a.reason, q, sym, im.money(px), im.money(gross), im.money(costs), im.money(net)))
    if a.reason in ("target", "manual", "flat") and not cfg.get("paper", True):
        print("Check your broker app: no stop-loss order for %s should still be open." % sym)
    return 0


def cmd_flatten(a, cfg):
    now = now_of(a)
    sym = im.norm_symbol(a.symbol)
    port = load_port(cfg)
    pos = port["positions"].get(sym)
    if not pos or pos.get("qty", 0) <= 0:
        im.die("You hold no %s in the ledger. If your broker app shows a position, sell it there." % sym)
    q = int(a.qty or pos["qty"])
    o = {"kind": "exit", "symbol": sym, "exchange": "NSE", "side": "SELL", "qty": q, "order_type": "MARKET",
         "product": pos.get("product", "MIS"), "validity": "DAY", "date": now.date().isoformat(),
         "why": "close %d %s by your flat-by time %s, win or lose" % (q, sym, pos.get("flat_by") or cfg["flat_by"])}
    im.write_json(im.state_path("orders.json"), {"as_of": now.isoformat(), "orders": [o]})
    print("Wrote a SELL %d %s MARKET ticket to trader-india/orders.json. Next: check.py, then ticket.py show." % (q, sym))
    return 0


def cmd_log(a, cfg):
    now = now_of(a)
    d = (a.date or now.date().isoformat())
    log = load_log()
    todays = [e for e in log["events"] if e.get("date") == d and e.get("event") in ("filled", "exit", "denied")]
    port = load_port(cfg)
    print("%s, %s mode" % (d, "PAPER" if cfg.get("paper", True) else "LIVE"))
    if not todays:
        print("  No fills recorded.")
    for e in todays:
        if e["event"] == "filled":
            print("  %s  BUY  %d %s at %s (max loss %s)" % (e["time"], e["qty"], e["symbol"], im.money(e["price"]),
                                                          im.money(e.get("max_loss_inr"))))
        elif e["event"] == "exit":
            print("  %s  SELL %d %s at %s (%s): %s after %s charges" % (
                e["time"], e["qty"], e["symbol"], im.money(e["price"]), e.get("reason"), im.money(e["pnl_net"]),
                im.money(e["costs"])))
        else:
            print("  %s  not placed: %d %s" % (e["time"], e["qty"], e["symbol"]))
    net = sum(e.get("pnl_net", 0) for e in todays if e["event"] == "exit")
    print("  Realised today: %s after charges. Cash %s." % (im.money(net), im.money(port["cash"])))
    for s, p in port["positions"].items():
        print("  OPEN: %d %s at %s (stop %s, target %s, out by %s)" % (
            p["qty"], s, im.money(p["avg"]), im.money(p.get("stop")), im.money(p.get("target")), p.get("flat_by")))
    return 0


def main(argv=None):
    im.setup_output()
    p = argparse.ArgumentParser(description="India Order Tickets (manual placement + paper ledger)")
    sub = p.add_subparsers(dest="cmd", required=True)
    specs = {
        "show": [], "approve": ["index", "reply"], "filled": ["index", "price", "qty", "broker_id", "offline"],
        "denied": ["index", "note"], "exit": ["symbol", "price", "qty", "reason", "offline"],
        "flatten": ["symbol", "qty"], "log": ["date"],
    }
    for name, flags in specs.items():
        q = sub.add_parser(name)
        q.add_argument("--now")
        q.add_argument("--config")
        for f in flags:
            kw = {}
            if f in ("index", "qty"):
                kw["type"] = int
            if f == "price":
                kw["type"] = float
            if f == "reason":
                kw["choices"] = ("stop", "target", "flat", "manual")
                kw["default"] = "manual"
            q.add_argument("--" + f.replace("_", "-"), dest=f, required=f in ("index", "reply") or
                           (f == "symbol" and name in ("exit", "flatten")), **kw)
    a = p.parse_args(argv)
    try:
        cfg = im.read_config(a.config)
        return {"show": cmd_show, "approve": cmd_approve, "filled": cmd_filled, "denied": cmd_denied,
                "exit": cmd_exit, "flatten": cmd_flatten, "log": cmd_log}[a.cmd](a, cfg)
    except im.MarketError as e:
        im.die(str(e))


if __name__ == "__main__":
    sys.exit(main())
