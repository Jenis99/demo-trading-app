#!/usr/bin/env python3
"""India News Monitor: what is new on the stocks you watch. Google News (India
edition) headlines per company, NSE corporate announcements (best effort), and
how far each stock is from yesterday's close. Only new items, newest first, IST.

    python3 news.py                               # watchlist + plan + open positions
    python3 news.py --tickers RELIANCE TCS --hours 12
    python3 news.py --no-nse --json
"""

import argparse
import datetime
import email.utils
import hashlib
import json
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET

import indiamarket as im

GNEWS = "https://news.google.com/rss/search?q=%s&hl=en-IN&gl=IN&ceid=IN:en"
TAGS = [
    ("results", r"\bresults?\b|\bq[1-4]\b|quarter|earnings|profit|revenue|ebitda|net loss|margin"),
    ("dividend", r"dividend|bonus|split|buyback|record date"),
    ("analyst", r"target price|price target|upgrade|downgrade|rating|brokerage|buy call|sell call|outperform"),
    ("deal", r"acqui|merger|stake|takeover|joint venture|\bjv\b|order (win|inflow|book)|\bbags?\b.*\border\b|\bwins?\b.*\border\b|contract|bulk deal|block deal"),
    ("capital", r"\bqip\b|rights issue|fund ?rais|\bipo\b|\bofs\b|offer for sale|ncd|preferential|warrants"),
    ("people", r"\bceo\b|\bmd\b|managing director|chairman|resign|appoint|\bcfo\b|director"),
    ("risk", r"fraud|raid|default|insolvency|nclt|\bed\b|probe|penalty|lawsuit|downgrade|pledge|auditor"),
    ("regulatory", r"\bsebi\b|\brbi\b|regulator|licen[cs]e|approval|ban|\bgst\b notice|tax demand|usfda|warning letter"),
    ("halt", r"suspend|halt|circuit|trading restriction|surveillance|\basm\b|\bgsm\b"),
    ("macro", r"sensex|nifty|\brbi policy|repo rate|inflation|\bgdp\b|budget|rupee|crude|\bfii\b|\bdii\b"),
]
IMPORTANT_NSE = r"financial result|outcome of board|board meeting|resign|appoint|fraud|default|insolvency|" \
                r"acquisition|amalgamation|credit rating|buyback|dividend|allotment|press release"


def tag(text):
    t = (text or "").lower()
    return [k for k, rx in TAGS if re.search(rx, t)]


def names_from_universe():
    out = {}
    try:
        with open(im.state_path("universe.txt"), encoding="utf-8") as fh:
            for line in fh:
                p = line.rstrip("\n").split("|")
                if len(p) > 1 and p[0].strip():
                    out[p[0].strip().upper()] = p[1].strip()
    except FileNotFoundError:
        pass
    return out


def short_name(name):
    n = re.sub(r"\b(limited|ltd\.?|the|india|of)\b", " ", name or "", flags=re.I)
    return re.sub(r"\s+", " ", n).strip() or name


def parse_rss(text, sym):
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        raise im.MarketError("the news feed for %s was not valid RSS" % sym)
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = it.findtext("pubDate")
        src = it.findtext("source") or ""
        try:
            when = email.utils.parsedate_to_datetime(pub).astimezone(im.IST) if pub else None
        except (TypeError, ValueError):
            when = None
        if src and title.endswith(" - " + src):
            title = title[: -len(" - " + src)]
        out.append({"kind": "news", "symbol": sym, "title": title, "link": link, "source": src.strip(),
                    "when": when})
    return out


def parse_nse(doc, sym):
    rows = doc if isinstance(doc, list) else (doc or {}).get("data") or []
    out = []
    for r in rows:
        subj = r.get("desc") or r.get("subject") or ""
        detail = r.get("attchmntText") or r.get("smIndustry") or ""
        when = None
        for k in ("an_dt", "sort_date", "dt", "date"):
            v = r.get(k)
            if not v:
                continue
            for fmt in ("%d-%b-%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d-%b-%Y"):
                try:
                    when = datetime.datetime.strptime(v, fmt).replace(tzinfo=im.IST)
                    break
                except ValueError:
                    continue
            if when:
                break
        out.append({"kind": "nse", "symbol": sym, "title": subj.strip(), "detail": detail.strip()[:300],
                    "link": r.get("attchmntFile") or "", "source": "NSE announcement", "when": when,
                    "important": bool(re.search(IMPORTANT_NSE, subj.lower()))})
    return out


def item_id(it):
    return hashlib.sha1(("%s|%s|%s" % (it["symbol"], it["title"], it.get("link"))).encode()).hexdigest()[:16]


def pick_tickers(a):
    if a.tickers:
        return [im.norm_symbol(t) for t in a.tickers]
    out = []
    w = im.read_json(im.state_path("watchlist.json"), None) or {}
    out += [h["symbol"] for h in w.get("hits", [])[:15]]
    plan = im.read_json(im.state_path("plan.json"), None)
    if plan:
        out.append(plan["symbol"])
    port = im.read_json(im.state_path("portfolio.json"), None) or {}
    out += list((port.get("positions") or {}).keys())
    return list(dict.fromkeys(im.norm_symbol(x) for x in out))


def main(argv=None):
    im.setup_output()
    p = argparse.ArgumentParser(description="India News Monitor")
    p.add_argument("--tickers", nargs="*")
    p.add_argument("--hours", type=float, default=24)
    p.add_argument("--no-nse", action="store_true", help="skip NSE announcements")
    p.add_argument("--move-pct", type=float, default=3.0)
    p.add_argument("--all", action="store_true", help="also show items already seen")
    p.add_argument("--dry-run", action="store_true", help="do not remember what was shown")
    p.add_argument("--now")
    p.add_argument("--offline-rss", help="folder of <SYMBOL>.xml feeds")
    p.add_argument("--offline-nse", help="folder of <SYMBOL>.json NSE answers")
    p.add_argument("--offline", help="chart file/folder for the price move")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    now = im.parse_now(a.now) if a.now else im.now_ist()
    syms = pick_tickers(a)
    if not syms:
        im.die("No tickers: give --tickers, or run the scanner, the exit planner or record a position first.")
    names = names_from_universe()
    state_path = im.state_path("state", "news.json")
    state = im.read_json(state_path, None) or {"seen": {}}
    cutoff = now - datetime.timedelta(hours=a.hours)
    items, moves, problems = [], {}, []
    nse = None if (a.no_nse or a.offline_nse) else im.NSESession()
    for k, sym in enumerate(syms):
        q = '"%s"' % short_name(names[sym]) if sym in names else "%s NSE share" % sym
        try:
            if a.offline_rss:
                with open("%s/%s.xml" % (a.offline_rss, sym), encoding="utf-8") as fh:
                    text = fh.read()
            else:
                text = im.http_get(GNEWS % urllib.parse.quote(q + " when:%dd" % max(1, int(a.hours // 24 + 1))))
            items += parse_rss(text, sym)
        except (im.MarketError, OSError) as e:
            problems.append("%s headlines: %s" % (sym, getattr(e, "reason", e)))
        if not a.no_nse:
            try:
                if a.offline_nse:
                    doc = im.read_json("%s/%s.json" % (a.offline_nse, sym), [])
                else:
                    doc = nse.get_json("/api/corporate-announcements?index=equities&symbol=%s" %
                                       urllib.parse.quote(sym), referer="https://www.nseindia.com/companies-listing/"
                                       "corporate-filings-announcements")
                items += parse_nse(doc, sym)
            except im.MarketError as e:
                problems.append("NSE announcements for %s: %s" % (sym, e))
        try:
            s = im.fetch_chart(sym, "1d", "5m", a.offline)
            bars = im.to_bars(s)
            bars = [b for b in bars if b["t"] + datetime.timedelta(minutes=5) <= now and b["t"].date() == now.date()] or bars
            if bars:
                last = bars[-1]
                prev = im.previous_close(s, last["t"].date())
                if prev:
                    moves[sym] = {"price": last["c"], "prev": prev, "pct": (last["c"] / prev - 1) * 100,
                                  "at": im.hhmm(last["t"])}
        except im.MarketError:
            pass
        if not a.offline_rss and k + 1 < len(syms):
            im.SLEEP(im.PAUSE)
    fresh = []
    for it in items:
        if it["when"] and it["when"] < cutoff:
            continue
        iid = item_id(it)
        if iid in state["seen"] and not a.all:
            continue
        it["id"] = iid
        it["tags"] = tag(it["title"] + " " + it.get("detail", ""))
        fresh.append(it)
    fresh.sort(key=lambda x: x["when"] or now, reverse=True)
    if not a.dry_run:
        for it in fresh:
            state["seen"][it["id"]] = now.isoformat()
        keep = (now - datetime.timedelta(days=30)).isoformat()
        state["seen"] = {k: v for k, v in state["seen"].items() if v >= keep}
        im.write_json(state_path, state)
    if a.json:
        print(json.dumps({"items": fresh, "moves": moves, "problems": problems}, indent=2, default=str))
        return 0 if fresh else 1
    print("News for %s, last %g hours, as of %s IST (%s):" % (", ".join(syms), a.hours, im.clock(now),
                                                              im.day_label(now.date())))
    for sym in syms:
        mv = moves.get(sym)
        if mv:
            flag = "  MOVING" if abs(mv["pct"]) >= a.move_pct else ""
            print("  %s %s %+.2f%% vs yesterday's close %s at %s IST%s" % (
                sym, im.money(mv["price"]), mv["pct"], im.money(mv["prev"]), im.clock(im.parse_hhmm(mv["at"])), flag))
    if not fresh:
        print("Nothing new.")
    for it in fresh:
        when = it["when"].strftime("%d %b %H:%M") if it["when"] else "time n/a"
        mark = "!" if it.get("important") else " "
        tags = (" [%s]" % ", ".join(it["tags"])) if it["tags"] else ""
        print("%s %s  %-11s %s (%s)%s" % (mark, when, it["symbol"], it["title"], it["source"], tags))
        if it.get("link"):
            print("               %s" % it["link"])
    for sym in syms:
        if sym in moves and abs(moves[sym]["pct"]) >= a.move_pct and not any(i["symbol"] == sym for i in fresh):
            print("  %s is MOVING with no new headline: say so, and check NSE announcements yourself." % sym)
    for pr in problems:
        print("  (could not read %s)" % pr)
    print("Headlines are leads, not facts: open the story or the filing before saying something happened.")
    return 0 if fresh else 1


if __name__ == "__main__":
    sys.exit(main())
