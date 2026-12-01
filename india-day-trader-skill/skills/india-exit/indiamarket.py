"""Shared India-market helpers for the India Day Trader skills.

Standard-library Python 3.8+. Every skill folder carries an identical copy of
this file. Edit common/indiamarket.py, then run tools/sync_common.py.

What lives here: the IST clock, the NSE calendar (sessions, holidays),
Yahoo Finance chart/spark fetching and parsing for NSE (.NS) symbols, the
NSE website session (cookies), rupee formatting, intraday cost maths,
config and state files, and small shared rules (opening range, RSI).

Parts of the Yahoo fetch/parse code are adapted from the MIT-licensed
Day Trader skill by Jake Schincariol (github.com/Jakeschincariol/day-trader-skill).
"""

import datetime
import gzip
import hashlib
import http.cookiejar
import io
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = "1.0.0"

# ---------------------------------------------------------------- clock

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30), "IST")
OPEN = datetime.time(9, 15)
CLOSE = datetime.time(15, 30)
BAR_MIN = 5

# NSE equity segment trading holidays (weekday closures). Source: NSE's
# holiday list for 2026 (circular, Dec 2025) plus the special closure on
# 15 Jan 2026 (Maharashtra municipal elections). NSE publishes next year's
# list in late December: add it to trader-india/config.json "holidays".
NSE_HOLIDAYS = {
    datetime.date(2026, 1, 15): "Municipal Corporation Election (Maharashtra)",
    datetime.date(2026, 1, 26): "Republic Day",
    datetime.date(2026, 3, 3): "Holi",
    datetime.date(2026, 3, 26): "Shri Ram Navami",
    datetime.date(2026, 3, 31): "Shri Mahavir Jayanti",
    datetime.date(2026, 4, 3): "Good Friday",
    datetime.date(2026, 4, 14): "Dr. Baba Saheb Ambedkar Jayanti",
    datetime.date(2026, 5, 1): "Maharashtra Day",
    datetime.date(2026, 5, 28): "Bakri Id",
    datetime.date(2026, 6, 26): "Muharram",
    datetime.date(2026, 9, 14): "Ganesh Chaturthi",
    datetime.date(2026, 10, 2): "Mahatma Gandhi Jayanti",
    datetime.date(2026, 10, 20): "Dussehra",
    datetime.date(2026, 11, 10): "Diwali Balipratipada",
    datetime.date(2026, 11, 24): "Prakash Gurpurb Sri Guru Nanak Dev",
    datetime.date(2026, 12, 25): "Christmas",
}
HOLIDAY_YEARS = (2026,)

# Special sessions on days that are normally closed (open, close, why).
# Muhurat trading (Diwali, about one hour in the evening) is left out on
# purpose: it is too short and too thin for these intraday tools.
SPECIAL_SESSIONS = {
    datetime.date(2026, 2, 1): (datetime.time(9, 15), datetime.time(15, 0), "Union Budget (Sunday session)"),
}


def now_ist():
    return datetime.datetime.now(IST)


def from_ts(ts):
    return datetime.datetime.fromtimestamp(int(ts), IST)


def at(day, t):
    return datetime.datetime.combine(day, t).replace(tzinfo=IST)


def parse_now(text):
    """'2026-12-01 10:15' (IST) -> aware IST datetime. Also takes seconds or a 'T'."""
    s = (text or "").strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(s, fmt).replace(tzinfo=IST)
        except ValueError:
            continue
    raise MarketError("could not read the time %r: use YYYY-MM-DD HH:MM (India time)" % text)


def parse_hhmm(text, flag="time"):
    s = (text or "").strip().upper().replace(".", ":")
    for fmt in ("%H:%M", "%I:%M %p", "%I:%M%p", "%I %p", "%I%p"):
        try:
            return datetime.datetime.strptime(s, fmt).time()
        except ValueError:
            continue
    raise MarketError("could not read %s %r: use HH:MM, 24-hour India time (like 15:10)" % (flag, text))


def clock(t):
    """datetime/time -> '9:35 AM'."""
    h, m = t.hour, t.minute
    return "%d:%02d %s" % (h % 12 or 12, m, "AM" if h < 12 else "PM")


def hhmm(t):
    return "%02d:%02d" % (t.hour, t.minute)


def day_label(d):
    return d.strftime("%a %Y-%m-%d")


def holidays(cfg=None):
    out = dict(NSE_HOLIDAYS)
    for item in (cfg or {}).get("holidays") or []:
        try:
            if isinstance(item, dict):
                out[datetime.date.fromisoformat(item["date"])] = item.get("name") or "holiday (your config)"
            else:
                out[datetime.date.fromisoformat(str(item))] = "holiday (your config)"
        except (ValueError, KeyError, TypeError):
            raise MarketError("config 'holidays' has an entry I can't read: %r (use YYYY-MM-DD)" % (item,))
    return out


def calendar_known(year, cfg=None):
    if year in HOLIDAY_YEARS:
        return True
    return any(d.year == year for d in holidays(cfg) if d not in NSE_HOLIDAYS)


def calendar_note(d, cfg=None):
    """A warning line when the holiday list for d's year is missing, else ''."""
    if calendar_known(d.year, cfg):
        return ""
    return ("Note: NSE's %d holiday list is not in this tool yet, so every weekday counts as open. "
            "Add the dates to trader-india/config.json \"holidays\" when NSE publishes them." % d.year)


def session(d, cfg=None):
    """(open_dt, close_dt, note) for day d, or None when NSE is closed."""
    if d in SPECIAL_SESSIONS:
        o, c, why = SPECIAL_SESSIONS[d]
        return at(d, o), at(d, c), why
    if d.weekday() >= 5 or d in holidays(cfg):
        return None
    return at(d, OPEN), at(d, CLOSE), ""


def closed_reason(d, cfg=None):
    if d in SPECIAL_SESSIONS:
        return ""
    if d.weekday() >= 5:
        return "a weekend"
    name = holidays(cfg).get(d)
    return ("an NSE holiday (%s)" % name) if name else ""


def is_trading_day(d, cfg=None):
    return session(d, cfg) is not None


def prev_trading_day(d, cfg=None):
    x = d - datetime.timedelta(days=1)
    for _ in range(15):
        if is_trading_day(x, cfg):
            return x
        x -= datetime.timedelta(days=1)
    return x


def next_trading_day(d, cfg=None):
    x = d + datetime.timedelta(days=1)
    for _ in range(15):
        if is_trading_day(x, cfg):
            return x
        x += datetime.timedelta(days=1)
    return x


def market_status(now, cfg=None):
    """('open'|'pre'|'after'|'closed', plain sentence)."""
    s = session(now.date(), cfg)
    if s is None:
        nxt = next_trading_day(now.date(), cfg)
        return "closed", "NSE is closed today, %s. Next session: %s, 9:15 AM IST." % (
            closed_reason(now.date(), cfg) or "no session", day_label(nxt))
    o, c, why = s
    extra = (" (%s)" % why) if why else ""
    if now < o:
        return "pre", "NSE opens at %s IST today%s." % (clock(o), extra)
    if now >= c:
        return "after", "NSE closed at %s IST today%s." % (clock(c), extra)
    return "open", "NSE is open until %s IST%s." % (clock(c), extra)


# ---------------------------------------------------------------- money

def _group_indian(n):
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def money(x, dp=2):
    """1234567.8 -> '₹12,34,567.80' (Indian digit grouping)."""
    if x is None:
        return "n/a"
    s = "%.*f" % (dp, abs(float(x)))
    whole, _, frac = s.partition(".")
    neg = float(x) < 0 and float(s) != 0
    return ("-" if neg else "") + "₹" + _group_indian(int(whole)) + ("." + frac if dp else "")


def price(x):
    return "n/a" if x is None else "%.2f" % x


def pct(x, dp=2):
    return "n/a" if x is None else ("%+.*f%%" % (dp, x))


def setup_output():
    """Make printing ₹ safe on Windows consoles."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, io.UnsupportedOperation):
            pass


# ---------------------------------------------------------------- config and state

STATE_DIR = os.environ.get("TRADER_INDIA_DIR", "trader-india")

DEFAULT_COSTS = {
    # Zerodha's published equity-intraday charges (zerodha.com/charges, read Dec 2026).
    "brokerage_pct": 0.03,       # per executed order ...
    "brokerage_cap": 20.0,       # ... capped at Rs 20 an order
    "stt_sell_pct": 0.025,       # securities transaction tax, sell side
    "exchange_pct": 0.00307,     # NSE transaction charge, both sides
    "sebi_per_crore": 10.0,      # SEBI fee, Rs 10 per crore, both sides
    "stamp_buy_pct": 0.003,      # stamp duty, buy side
    "gst_pct": 18.0,             # GST on brokerage + exchange + SEBI
}

DEFAULT_CONFIG = {
    "budget": 100000,
    "cash_buffer_pct": 10,
    "max_position_pct": 75,
    "max_order_inr": 80000,
    "min_order_inr": 500,
    "max_loss_per_trade_inr": 1000,
    "max_daily_loss_inr": 3000,
    "max_trades_per_day": 3,
    "max_orders_per_day": 10,
    "min_reward_risk": 1.0,
    "require_stop": True,
    "or_minutes": 15,
    "no_entries_before": "09:30",
    "no_entries_after": "14:45",
    "flat_by": "15:10",
    "product": "MIS",
    "allow_leverage": False,
    "allow_short": False,
    "paper": True,
    "broker": "any",
    "blocked": [],
    "holidays": [],
    "costs": DEFAULT_COSTS,
}


def state_path(*parts):
    return os.path.join(STATE_DIR, *parts)


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default
    except ValueError as e:
        raise MarketError("%s is not valid JSON (%s). Fix or delete it." % (path, e))


def write_json(path, doc):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2, ensure_ascii=False, default=str)
        fh.write("\n")
    os.replace(tmp, path)


def read_config(path=None):
    """Defaults merged with trader-india/config.json. '_found' says whether the file existed."""
    path = path or state_path("config.json")
    user = read_json(path, None)
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    cfg["_found"] = user is not None
    cfg["_path"] = path
    if user:
        if not isinstance(user, dict):
            raise MarketError("%s must be a JSON object" % path)
        for k, v in user.items():
            if k == "costs" and isinstance(v, dict):
                cfg["costs"].update(v)
            else:
                cfg[k] = v
    return cfg


def cfg_time(cfg, key):
    return parse_hhmm(str(cfg.get(key) or DEFAULT_CONFIG[key]), key)


# ---------------------------------------------------------------- costs

def trade_costs(buy_value, sell_value, cfg=None):
    """Intraday charges for one buy and one sell (values in rupees)."""
    c = dict(DEFAULT_COSTS)
    c.update((cfg or {}).get("costs") or {})
    cap = float(c["brokerage_cap"])

    def brk(v):
        return min(v * float(c["brokerage_pct"]) / 100.0, cap) if v > 0 else 0.0
    b_buy, b_sell = brk(buy_value), brk(sell_value)
    turnover = buy_value + sell_value
    stt = sell_value * float(c["stt_sell_pct"]) / 100.0
    exch = turnover * float(c["exchange_pct"]) / 100.0
    sebi = turnover * float(c["sebi_per_crore"]) / 1e7
    stamp = buy_value * float(c["stamp_buy_pct"]) / 100.0
    gst = (b_buy + b_sell + exch + sebi) * float(c["gst_pct"]) / 100.0
    total = b_buy + b_sell + stt + exch + sebi + stamp + gst
    return {"brokerage": round(b_buy + b_sell, 2), "stt": round(stt, 2), "exchange": round(exch, 2),
            "sebi": round(sebi, 2), "stamp": round(stamp, 2), "gst": round(gst, 2), "total": round(total, 2)}


def round_trip_cost(entry, exit_price, qty, cfg=None):
    return trade_costs(entry * qty, exit_price * qty, cfg)["total"]


# ---------------------------------------------------------------- symbols

def norm_symbol(s):
    s = (s or "").strip().upper()
    for suf in (".NS", ".BO"):
        if s.endswith(suf):
            s = s[:-len(suf)]
    return s


def to_yahoo(sym):
    s = (sym or "").strip().upper()
    if s.startswith("^") or s.endswith((".NS", ".BO")):
        return s
    return s + ".NS"


def from_yahoo(ysym):
    return norm_symbol(ysym)


def _q(s):
    return urllib.parse.quote(s, safe="^.-")


def spark_path(symbols, rng, interval):
    return "/v7/finance/spark?symbols=%s&range=%s&interval=%s" % (
        ",".join(_q(to_yahoo(s)) for s in symbols), rng, interval)


def chart_path(sym, rng, interval, prepost=False):
    p = "/v8/finance/chart/%s?range=%s&interval=%s" % (_q(to_yahoo(sym)), rng, interval)
    return p + ("&includePrePost=true" if prepost else "")


# ---------------------------------------------------------------- http

class MarketError(Exception):
    pass


UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
YAHOO_HOSTS = ("https://query2.finance.yahoo.com", "https://query1.finance.yahoo.com")
PAUSE = 0.3      # seconds between requests: be polite to free endpoints
BACKOFF = 5.0    # seconds before the one retry after a 429
SLEEP = time.sleep  # tests swap this out


def _decode(raw, enc):
    if enc == "gzip" or raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", "replace")


def http_get(url, headers=None, timeout=20, opener=None):
    h = {"User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "gzip"}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h)
    op = opener.open if opener else urllib.request.urlopen
    with op(req, timeout=timeout) as r:
        return _decode(r.read(), r.headers.get("Content-Encoding"))


def yahoo_get(path):
    """GET a Yahoo Finance path: query2 first, query1 on a 429 or 5xx, one
    more round after BACKOFF seconds if a 429 was seen."""
    last = "no answer"
    for attempt in (0, 1):
        saw_429 = False
        for host in YAHOO_HOSTS:
            try:
                return http_get(host + path)
            except urllib.error.HTTPError as e:
                last = "HTTP %d" % e.code
                try:
                    body = e.read().decode("utf-8", "replace") if 400 <= e.code < 500 and e.code != 429 else ""
                except Exception:
                    body = ""
                finally:
                    e.close()
                if e.code == 429:
                    saw_429 = True
                    continue
                if e.code >= 500:
                    continue
                if body.strip().startswith("{"):
                    return body
                raise MarketError("Yahoo answered %s for %s" % (last, path.split("?")[0]))
            except (urllib.error.URLError, OSError) as e:
                last = str(getattr(e, "reason", e))
                continue
        if attempt == 0 and saw_429:
            SLEEP(BACKOFF)
            continue
        break
    raise MarketError("Yahoo answered %s for %s" % (last, path.split("?")[0]))


class NSESession:
    """nseindia.com's JSON API wants the cookies its home page sets, and a
    browser-like request. Best effort: NSE can still refuse automated calls."""

    BASE = "https://www.nseindia.com"

    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.primed = False

    def _headers(self, referer=None):
        return {"Accept": "application/json, text/plain, */*", "Accept-Language": "en-IN,en;q=0.9",
                "Referer": referer or self.BASE + "/", "X-Requested-With": "XMLHttpRequest"}

    def prime(self):
        http_get(self.BASE + "/", headers={"Accept": "text/html", "Accept-Language": "en-IN,en;q=0.9"},
                 opener=self.opener)
        self.primed = True

    def get_json(self, path, referer=None):
        last = ""
        for attempt in (0, 1):
            try:
                if not self.primed or attempt:
                    self.prime()
                    SLEEP(PAUSE)
                text = http_get(self.BASE + path, headers=self._headers(referer), opener=self.opener)
                return json.loads(text)
            except urllib.error.HTTPError as e:
                last = "HTTP %d" % e.code
                e.close()
            except (urllib.error.URLError, OSError) as e:
                last = str(getattr(e, "reason", e))
            except ValueError:
                last = "an answer that is not JSON (NSE often blocks scripts)"
        raise MarketError("nseindia.com refused %s: %s" % (path.split("?")[0], last))


# ---------------------------------------------------------------- yahoo parsing

def series_from_result(res):
    """A Yahoo chart result (v8, or one spark response) -> plain lists."""
    q = ((res.get("indicators") or {}).get("quote") or [{}])[0] or {}
    t = res.get("timestamp") or []
    n = len(t)

    def col(k):
        v = q.get(k)
        return list(v) + [None] * (n - len(v)) if isinstance(v, list) else None
    return {"t": list(t), "c": col("close") or [None] * n, "o": col("open"), "h": col("high"),
            "l": col("low"), "v": col("volume"), "meta": res.get("meta") or {}}


def parse_spark(text_or_doc):
    doc = json.loads(text_or_doc) if isinstance(text_or_doc, str) else text_or_doc
    sp = (doc or {}).get("spark") if isinstance(doc, dict) else None
    if not isinstance(sp, dict):
        raise MarketError("Yahoo's spark answer is not the shape this tool knows")
    err = sp.get("error")
    out = {}
    for item in sp.get("result") or []:
        resp = item.get("response") or []
        if not resp:
            continue
        ysym = item.get("symbol") or (resp[0].get("meta") or {}).get("symbol") or ""
        out[from_yahoo(ysym)] = series_from_result(resp[0])
    if err and not out:
        raise MarketError("Yahoo spark: %s" % (err.get("description") or err.get("code") or err))
    return out


def parse_chart(text_or_doc, sym=""):
    try:
        doc = json.loads(text_or_doc) if isinstance(text_or_doc, str) else text_or_doc
        chart = doc["chart"]
    except (ValueError, KeyError, TypeError):
        raise MarketError("Yahoo returned something unexpected for %s" % sym)
    res = chart.get("result")
    if not res:
        err = chart.get("error") or {}
        raise MarketError("no data for %s: %s" % (sym, err.get("description", "unknown symbol")))
    return series_from_result(res[0])


def read_maybe_gz(path):
    if path.endswith(".gz"):
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return fh.read()
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _stem(name):
    for ext in (".json.gz", ".json"):
        if name.endswith(ext):
            return name[:-len(ext)]
    return name


def _absorb(doc, name_hint, data, errors):
    if isinstance(doc, dict) and "spark" in doc:
        data.update(parse_spark(doc))
    elif isinstance(doc, dict) and "chart" in doc:
        sym = name_hint
        if not sym:
            try:
                sym = (doc["chart"].get("result") or [{}])[0]["meta"]["symbol"]
            except (AttributeError, KeyError, TypeError, IndexError):
                raise MarketError("an offline chart without a symbol: name the file <SYMBOL>.json")
        sym = norm_symbol(sym)
        try:
            data[sym] = parse_chart(doc, sym)
        except MarketError as e:
            errors[sym] = str(e)
    elif isinstance(doc, dict):
        for k, v in doc.items():
            _absorb(v, k, data, errors)
    else:
        raise MarketError("offline file %s is not a spark answer, a chart or a bundle" % name_hint)


def load_offline(path):
    """A folder of <SYMBOL>.json(.gz) files, or one file -> ({SYM: series}, {SYM: error})."""
    data, errors = {}, {}
    if os.path.isdir(path):
        names = sorted(f for f in os.listdir(path) if f.endswith((".json", ".json.gz")))
        if not names:
            raise MarketError("no .json files in %s" % path)
        for f in names:
            try:
                doc = json.loads(read_maybe_gz(os.path.join(path, f)))
            except ValueError as e:
                raise MarketError("%s is not valid JSON: %s" % (f, e))
            if isinstance(doc, dict) and ("chart" in doc or "spark" in doc):
                _absorb(doc, "" if "spark" in doc else _stem(f), data, errors)
            else:
                _absorb(doc, "", data, errors)
    elif os.path.isfile(path):
        try:
            doc = json.loads(read_maybe_gz(path))
        except ValueError as e:
            raise MarketError("%s is not valid JSON: %s" % (path, e))
        _absorb(doc, "", data, errors)
    else:
        raise MarketError("no offline file or folder at %s" % path)
    return data, errors


def fetch_chart(sym, rng="1d", interval="5m", offline=None):
    """One symbol's series, from Yahoo or an offline file/folder."""
    sym = norm_symbol(sym)
    if offline:
        data, errors = load_offline(offline)
        if sym in data:
            return data[sym]
        if len(data) == 1 and not errors:
            return next(iter(data.values()))
        raise MarketError(errors.get(sym) or "no %s in %s" % (sym, offline))
    return parse_chart(yahoo_get(chart_path(sym, rng, interval)), sym)


# ---------------------------------------------------------------- bars

def to_bars(series):
    """Series -> [{'t': IST datetime, 'o','h','l','c','v'}], null closes dropped."""
    out = []
    t, c = series.get("t") or [], series.get("c") or []
    o, h, l, v = (series.get(k) for k in ("o", "h", "l", "v"))
    for i, ts in enumerate(t):
        if ts is None or i >= len(c) or c[i] is None:
            continue
        cl = float(c[i])
        out.append({"t": from_ts(ts),
                    "o": float(o[i]) if o and o[i] is not None else cl,
                    "h": float(h[i]) if h and h[i] is not None else cl,
                    "l": float(l[i]) if l and l[i] is not None else cl,
                    "c": cl,
                    "v": int(v[i]) if v and v[i] is not None else 0})
    out.sort(key=lambda b: b["t"])
    return out


def session_bars(bars, day, cutoff=None, interval=BAR_MIN, cfg=None):
    """Completed, on-grid bars of one session. A bar counts once start+interval <= cutoff."""
    s = session(day, cfg)
    if s is None:
        return []
    o, c, _ = s
    step = datetime.timedelta(minutes=interval)
    out, seen = [], set()
    for b in bars:
        t = b["t"]
        if t.date() != day or t < o or t >= c:
            continue
        if t.second or ((t - o).total_seconds() / 60.0) % interval:
            continue  # the live tick (10:52:07) or an off-grid bar
        if cutoff is not None and t + step > cutoff:
            continue
        if t in seen:
            continue
        seen.add(t)
        out.append(b)
    return out


def bars_per_session(day, interval=BAR_MIN, cfg=None):
    s = session(day, cfg)
    if s is None:
        return 0
    return int((s[1] - s[0]).total_seconds() // (interval * 60))


def opening_range(bars, day, or_minutes=15, interval=BAR_MIN, cfg=None):
    """(high, low, n_bars) of the first or_minutes, or None when a bar is missing."""
    s = session(day, cfg)
    if s is None:
        return None
    o = s[0]
    need = or_minutes // interval
    rng = [b for b in bars if b["t"].date() == day and o <= b["t"] < o + datetime.timedelta(minutes=or_minutes)]
    if len(rng) < need:
        return None
    return max(b["h"] for b in rng), min(b["l"] for b in rng), len(rng)


def previous_close(series, day):
    """The close of the last daily bar before `day` (from chart meta or bars)."""
    meta = series.get("meta") or {}
    for k in ("chartPreviousClose", "previousClose"):
        if meta.get(k) is not None and meta.get("range") == "1d":
            return float(meta[k])
    last = None
    for b in to_bars(series):
        if b["t"].date() < day:
            last = b["c"]
    if last is not None:
        return last
    for k in ("previousClose", "chartPreviousClose"):
        if meta.get(k) is not None:
            return float(meta[k])
    return None


# ---------------------------------------------------------------- rules

def rsi(closes, n=14):
    """Wilder's RSI of the last close, or None with too few closes."""
    if len(closes) < n + 1:
        return None
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    ag, al = gains / n, losses / n
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
    if al == 0:
        return 100.0
    return 100.0 - 100.0 / (1.0 + ag / al)


def tick_down(x, tick=0.05):
    """Round down to a multiple of 5 paise (valid on every NSE tick grid)."""
    return round(math.floor(x / tick + 1e-9) * tick, 2)


def tick_up(x, tick=0.05):
    return round(math.ceil(x / tick - 1e-9) * tick, 2)


def tick_nearest(x, tick=0.05):
    return round(math.floor(x / tick + 0.5 + 1e-9) * tick, 2)


def fingerprint(order):
    keep = {k: order[k] for k in sorted(order) if not str(k).startswith("_") and k not in ("why", "note")}
    return hashlib.sha256(json.dumps(keep, sort_keys=True, default=str).encode()).hexdigest()[:12]


def die(msg, code=1):
    print(msg)
    sys.exit(code)


SAFETY = ("Education and tooling, not financial advice. Most intraday traders lose money "
          "(SEBI: 7 in 10 in FY23). Nothing here places an order.")
