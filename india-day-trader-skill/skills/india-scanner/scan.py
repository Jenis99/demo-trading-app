#!/usr/bin/env python3
"""India Chart Scanner: the NSE stock list, a pre-market scan of daily closes,
and an intraday opening-range breakout scan on 5-minute bars.

    python3 scan.py universe                  # -> trader-india/universe.txt
    python3 scan.py daily                     # before 9:15 AM IST -> trader-india/watchlist.json
    python3 scan.py orb                       # after 9:35 AM IST  -> trader-india/watchlist.json
    python3 scan.py orb --at 10:00            # cut the clock at 10:00 AM IST
"""

import argparse
import csv
import datetime
import io
import json
import os
import sys

import indiamarket as im

EQUITY_URLS = ("https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
               "https://archives.nseindia.com/content/equities/EQUITY_L.csv")
BAND_URLS = ("https://nsearchives.nseindia.com/content/equities/sec_list.csv",)
SPARK_MAX = 20
MAX_CONFIRM = 200
NOTE = "A scan is a list of charts that match a rule, not a list of stocks to buy."
SETUPS = [
    ("breakout_20d", "20-day closing-high breakout"),
    ("bull_flag", "bull flag"),
    ("reclaim_ma20", "reclaimed the 20-day average"),
    ("oversold", "oversold (RSI 14 under 30)"),
    ("oversold_bounce", "oversold bounce"),
]
LABEL = dict(SETUPS)


# ---------------------------------------------------------------- universe

def _key(s):
    return "".join(ch for ch in (s or "").upper() if ch.isalnum())


def parse_equity_list(text):
    """NSE's EQUITY_L.csv -> [(symbol, name, series)]. Keeps series EQ only:
    BE/BZ are trade-for-trade (no intraday), SM/ST are SME boards."""
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        raise im.MarketError("the NSE stock list was empty")
    head = [_key(h) for h in rows[0]]
    try:
        i_sym, i_name, i_ser = head.index("SYMBOL"), head.index("NAMEOFCOMPANY"), head.index("SERIES")
    except ValueError:
        raise im.MarketError("the NSE stock list does not have SYMBOL, NAME OF COMPANY and SERIES columns")
    out, dropped = [], {}
    for r in rows[1:]:
        if len(r) <= max(i_sym, i_name, i_ser):
            continue
        sym, name, ser = r[i_sym].strip().upper(), r[i_name].strip(), r[i_ser].strip().upper()
        if not sym:
            continue
        if ser != "EQ":
            dropped[ser] = dropped.get(ser, 0) + 1
            continue
        out.append((sym, name, ser))
    return out, dropped


def parse_bands(text):
    """NSE's sec_list.csv -> {symbol: band}; band is '2'/'5'/'10'/'20' or 'No Band'."""
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return {}
    head = [_key(h) for h in rows[0]]
    if "SYMBOL" not in head or "BAND" not in head:
        return {}
    i_s, i_b = head.index("SYMBOL"), head.index("BAND")
    i_ser = head.index("SERIES") if "SERIES" in head else None
    out = {}
    for r in rows[1:]:
        if len(r) <= max(i_s, i_b):
            continue
        if i_ser is not None and r[i_ser].strip().upper() not in ("EQ", ""):
            continue
        out[r[i_s].strip().upper()] = r[i_b].strip()
    return out


def read_universe(path):
    """trader-india/universe.txt -> [(sym, name, band)]."""
    out = []
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                p = line.rstrip("\n").split("|")
                if p and p[0].strip():
                    out.append((p[0].strip().upper(), p[1] if len(p) > 1 else "", p[2] if len(p) > 2 else ""))
    except FileNotFoundError:
        raise im.MarketError("no stock list at %s: run `scan.py universe` first" % path)
    return out


def band_pct(band):
    try:
        return float(band)
    except (TypeError, ValueError):
        return None


def cmd_universe(a, cfg):
    if a.offline:
        with open(a.offline, encoding="utf-8") as fh:
            text = fh.read()
    else:
        text, last = None, ""
        for url in EQUITY_URLS:
            try:
                text = im.http_get(url)
                break
            except Exception as e:  # noqa: BLE001
                last = str(e)
        if text is None:
            im.die("Could not download NSE's stock list (%s). Try again, or download EQUITY_L.csv "
                   "from nseindia.com and run: scan.py universe --offline EQUITY_L.csv" % last)
    stocks, dropped = parse_equity_list(text)
    bands = {}
    if a.bands_file:
        with open(a.bands_file, encoding="utf-8") as fh:
            bands = parse_bands(fh.read())
    elif not a.offline:
        for url in BAND_URLS:
            try:
                bands = parse_bands(im.http_get(url))
                break
            except Exception:  # noqa: BLE001
                bands = {}
    path = a.out or im.state_path("universe.txt")
    lines = ["%s|%s|%s" % (s, n.replace("|", "/"), bands.get(s, "")) for s, n, _ in stocks]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    drop = ", ".join("%s %d" % (k or "blank", v) for k, v in sorted(dropped.items()))
    print("NSE stock list: kept %d EQ-series stocks -> %s" % (len(stocks), path))
    if drop:
        print("Left out (not EQ series): %s. BE/BZ are trade-for-trade (delivery only, no intraday); "
              "SM/ST are SME boards." % drop)
    print("Price bands: %s" % ("%d stocks have a band from NSE's security list" % len(bands) if bands
                                else "not available (the risk check will skip the circuit-limit test)"))
    return 0


# ---------------------------------------------------------------- data

def progress(a, msg):
    if not a.json:
        print(msg, file=sys.stderr)


def fetch_spark(symbols, rng, interval, a):
    data, failed = {}, []
    batches = [symbols[i:i + SPARK_MAX] for i in range(0, len(symbols), SPARK_MAX)]
    for k, batch in enumerate(batches):
        try:
            got = im.parse_spark(im.yahoo_get(im.spark_path(batch, rng, interval)))
            data.update(got)
            failed += [s for s in batch if s not in got]
        except im.MarketError:
            failed += batch
        if k + 1 < len(batches):
            im.SLEEP(im.PAUSE)
        if len(batches) > 10 and (k + 1) % 25 == 0:
            progress(a, "  ... %d of %d requests" % (k + 1, len(batches)))
    return data, failed


def pick_symbols(a, cfg, offline_syms=None):
    if a.symbols:
        syms = [im.norm_symbol(s) for s in a.symbols.split(",") if s.strip()]
        return syms, {}
    if a.watchlist:
        doc = im.read_json(a.watchlist, None)
        if not doc:
            raise im.MarketError("no watchlist at %s" % a.watchlist)
        syms = [im.norm_symbol(h["symbol"]) for h in doc.get("hits", []) if h.get("symbol")]
        return list(dict.fromkeys(syms)), {}
    if offline_syms is not None and not a.universe_file:
        return sorted(offline_syms), {}
    uni = read_universe(a.universe_file or im.state_path("universe.txt"))
    syms = [s for s, _, _ in uni]
    if a.limit:
        syms = syms[:a.limit]
    return syms, {s: b for s, _, b in uni}


# ---------------------------------------------------------------- daily scan

def daily_closes(series, now):
    """Closes of complete daily bars (today's bar is left out until 3:30 PM)."""
    out = []
    for ts, c in zip(series.get("t") or [], series.get("c") or []):
        if ts is None or c is None:
            continue
        d = im.from_ts(ts).date()
        if d > now.date():
            continue
        if d == now.date():
            s = im.session(d)
            if s is None or now < s[1]:
                continue
        out.append(float(c))
    return out


def find_setups(closes):
    hits = []
    if len(closes) < 21:
        return hits
    last, prev20 = closes[-1], closes[-21:-1]
    if last > max(prev20):
        hits.append("breakout_20d")
    if len(closes) >= 15:
        base, run_end = closes[-16], closes[-6]
        flag = closes[-5:]
        if base > 0 and run_end / base - 1 > 0.10 and (max(flag) - min(flag)) / max(flag) <= 0.05:
            hits.append("bull_flag")
    if len(closes) >= 22:
        ma_now = sum(closes[-20:]) / 20
        ma_prev = sum(closes[-21:-1]) / 20
        if closes[-2] < ma_prev and last > ma_now:
            hits.append("reclaim_ma20")
    r_now, r_prev = im.rsi(closes), im.rsi(closes[:-1])
    if r_now is not None and r_now < 30:
        hits.append("oversold")
    if r_prev is not None and r_prev < 30 and last > closes[-2]:
        hits.append("oversold_bounce")
    return hits


def cmd_daily(a, cfg):
    now = im.parse_now(a.now) if a.now else im.now_ist()
    note = im.calendar_note(now.date(), cfg)
    if a.offline:
        data, errors = im.load_offline(a.offline)
        syms, bands = pick_symbols(a, cfg, offline_syms=data.keys())
        failed = [s for s in syms if s not in data]
    else:
        syms, bands = pick_symbols(a, cfg)
        progress(a, "Fetching daily closes for %d NSE stocks (20 a request)..." % len(syms))
        data, failed = fetch_spark(syms, "3mo", "1d", a)
    hits, scanned, liquid = [], 0, 0
    for s in syms:
        ser = data.get(s)
        if not ser:
            continue
        closes = daily_closes(ser, now)
        if len(closes) < 21:
            continue
        scanned += 1
        meta = ser.get("meta") or {}
        last = closes[-1]
        vol = meta.get("regularMarketVolume") or 0
        value = last * vol
        if last < a.min_price or (a.min_value and value < a.min_value):
            continue
        liquid += 1
        for k in find_setups(closes):
            hits.append({"symbol": s, "setup": k, "label": LABEL[k], "close": round(last, 2),
                         "rsi14": round(im.rsi(closes) or 0, 1), "value_inr": round(value),
                         "band": bands.get(s, "")})
    hits.sort(key=lambda h: (-h["value_inr"], h["symbol"]))
    doc = {"mode": "daily", "as_of": now.isoformat(), "scanned": scanned, "liquid": liquid,
           "requested": len(syms), "failed": len(failed), "hits": hits}
    if not a.no_write:
        im.write_json(a.out or im.state_path("watchlist.json"), doc)
    if a.json:
        print(json.dumps(doc, indent=2))
        return 0 if hits else 1
    print("Daily scan, closes through the last complete NSE session (Yahoo Finance, free, can lag).")
    print("Fetched %d of %d charts (%d failed or had no data); %d with 21+ closes; %d liquid "
          "(price >= %s, traded value >= %s)." % (len(syms) - len(failed), len(syms), len(failed), scanned,
                                                  liquid, im.money(a.min_price, 0), im.money(a.min_value, 0)))
    if note:
        print(note)
    if not hits:
        print("No stock matched a setup.")
        return 1
    by = {}
    for h in hits:
        by.setdefault(h["setup"], []).append(h)
    for k, lab in SETUPS:
        if k in by:
            names = ", ".join("%s %s" % (h["symbol"], im.price(h["close"])) for h in by[k][:a.show])
            more = len(by[k]) - min(len(by[k]), a.show)
            print("  %-32s %d: %s%s" % (lab, len(by[k]), names, (" (+%d more)" % more) if more else ""))
    print(NOTE)
    return 0


# ---------------------------------------------------------------- opening-range breakout scan

def orb_hit(bars, day, or_minutes, cutoff, not_before):
    """First completed bar after the range that CLOSES above the range high."""
    rng = im.opening_range(bars, day, or_minutes)
    if rng is None:
        return None, None
    hi, lo, _ = rng
    o = im.session(day)[0]
    start = o + datetime.timedelta(minutes=or_minutes)
    for b in bars:
        if b["t"] < start:
            continue
        closes_at = b["t"] + datetime.timedelta(minutes=im.BAR_MIN)
        if closes_at > cutoff:
            break
        if closes_at < not_before:
            continue
        if b["c"] > hi:
            return {"time": closes_at, "bar": b, "or_high": hi, "or_low": lo}, rng
    return None, rng


def usable(bars, day, cutoff):
    o = im.session(day)[0]
    need = int((cutoff - o).total_seconds() // (im.BAR_MIN * 60))
    return len(bars) >= need and need > 0


def cmd_orb(a, cfg):
    now = im.parse_now(a.now) if a.now else im.now_ist()
    day = now.date()
    s = im.session(day, cfg)
    if s is None:
        im.die("No opening-range scan today: NSE is closed, %s." % (im.closed_reason(day, cfg) or "no session"))
    o, c, _ = s
    or_min = int(a.or_minutes or cfg.get("or_minutes") or 15)
    cutoff = now
    if a.at:
        cutoff = im.at(day, im.parse_hhmm(a.at, "--at"))
    cutoff = min(cutoff, c)
    first = o + datetime.timedelta(minutes=or_min + im.BAR_MIN)
    if cutoff < first:
        im.die("Too early: the %d-minute opening range ends at %s and the first bar after it closes at %s IST."
               % (or_min, im.clock(o + datetime.timedelta(minutes=or_min)), im.clock(first)))
    last_entry = im.at(day, im.cfg_time(cfg, "no_entries_after"))
    if cutoff > last_entry and not a.at:
        im.die("Past %s IST, your last time for new entries (no_entries_after): an opening-range "
               "setup has expired for today." % im.clock(last_entry))
    not_before = im.at(day, im.cfg_time(cfg, "no_entries_before"))
    if a.offline:
        data, errors = im.load_offline(a.offline)
        syms, bands = pick_symbols(a, cfg, offline_syms=data.keys())
        stage2 = data
    else:
        syms, bands = pick_symbols(a, cfg)
        progress(a, "Stage 1: today's 5-minute closes for %d stocks..." % len(syms))
        data, _ = fetch_spark(syms, "1d", "5m", a)
        stage2 = None
    usable_n, candidates = 0, []
    for sym in syms:
        ser = data.get(sym)
        if not ser:
            continue
        bars = im.session_bars(im.to_bars(ser), day, cutoff)
        if not usable(bars, day, cutoff):
            continue
        usable_n += 1
        need = or_min // im.BAR_MIN
        rng_closes = [b["c"] for b in bars[:need]]
        after = bars[need:]
        if after and max(b["c"] for b in after) >= max(rng_closes):
            last = bars[-1]["c"]
            traded = sum(b["c"] * b["v"] for b in bars)
            if last >= a.min_price:
                candidates.append((traded, sym))
    candidates.sort(reverse=True)
    limit = len(candidates) if a.max_confirm == 0 else min(a.max_confirm, len(candidates))
    to_check = [s for _, s in candidates[:limit]]
    hits, checked = [], 0
    for k, sym in enumerate(to_check):
        if stage2 is not None:
            ser = stage2[sym]
        else:
            try:
                ser = im.parse_chart(im.yahoo_get(im.chart_path(sym, "1d", "5m")), sym)
            except im.MarketError:
                continue
            if k + 1 < len(to_check):
                im.SLEEP(im.PAUSE)
        checked += 1
        bars = im.session_bars(im.to_bars(ser), day, cutoff)
        hit, rng = orb_hit(bars, day, or_min, cutoff, not_before)
        if hit:
            b = hit["bar"]
            hits.append({"symbol": sym, "setup": "orb", "time": im.hhmm(hit["time"]),
                         "price": round(b["c"], 2), "or_high": round(hit["or_high"], 2),
                         "or_low": round(hit["or_low"], 2),
                         "over_pct": round((b["c"] / hit["or_high"] - 1) * 100, 2),
                         "band": bands.get(sym, "")})
    hits.sort(key=lambda h: (h["time"], h["symbol"]))
    partial = limit < len(candidates)
    doc = {"mode": "orb", "as_of": cutoff.isoformat(), "or_minutes": or_min, "requested": len(syms),
           "usable": usable_n, "candidates": len(candidates), "checked": checked,
           "partial": partial, "hits": hits}
    if not a.no_write:
        im.write_json(a.out or im.state_path("watchlist.json"), doc)
    if a.json:
        print(json.dumps(doc, indent=2))
        return 0 if hits else 1
    print("Opening-range breakout scan, %s at %s IST, %d-minute range, 5-minute bars (Yahoo, free, can lag)."
          % (im.day_label(day), im.clock(cutoff), or_min))
    print("%d stocks requested; %d usable charts; %d candidates; %d checked with real highs and lows%s."
          % (len(syms), usable_n, len(candidates), checked,
             (" (PARTIAL: %d skipped, raise --max-confirm)" % (len(candidates) - limit)) if partial else ""))
    if not hits:
        print("No chart closed above its opening-range high by %s IST." % im.clock(cutoff))
        return 1
    print("%d of %d usable charts closed above their opening-range high:" % (len(hits), usable_n))
    for h in hits[:a.show]:
        band = (" band %s%%" % h["band"]) if band_pct(h["band"]) else (" no band" if h["band"] else "")
        print("  %8s  %-12s %10s  range %s to %s  %+.2f%% over%s" % (
            im.clock(im.parse_hhmm(h["time"])), h["symbol"], im.money(h["price"]), im.price(h["or_low"]),
            im.price(h["or_high"]), h["over_pct"], band))
    if len(hits) > a.show:
        print("  ... %d more in the watchlist file" % (len(hits) - a.show))
    print(NOTE + " A later hit is closer to the price now; re-run before acting.")
    return 0


def main(argv=None):
    im.setup_output()
    p = argparse.ArgumentParser(description="India Chart Scanner (NSE)")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("universe", "daily", "orb"):
        q = sub.add_parser(name)
        q.add_argument("--offline", help="saved file/folder instead of the internet")
        q.add_argument("--out")
        q.add_argument("--config")
        q.add_argument("--json", action="store_true")
        if name == "universe":
            q.add_argument("--bands-file", help="NSE sec_list.csv saved locally")
            continue
        q.add_argument("--symbols", help="comma list, e.g. RELIANCE,TCS,INFY")
        q.add_argument("--watchlist", help="scan only the hits of this watchlist file")
        q.add_argument("--universe-file")
        q.add_argument("--limit", type=int, default=0)
        q.add_argument("--now", help="pin the clock: 'YYYY-MM-DD HH:MM' India time")
        q.add_argument("--min-price", type=float, default=20.0)
        q.add_argument("--no-write", action="store_true")
        q.add_argument("--show", type=int, default=10)
        if name == "daily":
            q.add_argument("--min-value", type=float, default=50000000.0,
                           help="minimum traded value last session, rupees (default 5 crore)")
        else:
            q.add_argument("--at", help="cut the clock at HH:MM IST")
            q.add_argument("--or-minutes", type=int)
            q.add_argument("--max-confirm", type=int, default=MAX_CONFIRM)
    a = p.parse_args(argv)
    try:
        cfg = im.read_config(a.config)
        return {"universe": cmd_universe, "daily": cmd_daily, "orb": cmd_orb}[a.cmd](a, cfg)
    except im.MarketError as e:
        im.die(str(e))


if __name__ == "__main__":
    sys.exit(main())
