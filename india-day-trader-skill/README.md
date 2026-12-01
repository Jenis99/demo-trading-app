# The India Day Trader skill

11 Claude skills for intraday trading on **NSE (India)**: scan NSE charts, track
news and NSE announcements, time every entry and exit, replay every outcome
before you risk a rupee, and size every trade to your rules with **all charges
included**. Indian time (IST), NSE holidays, rupees with Indian digit grouping
(₹1,00,000), price bands (circuit limits), and a 3:10 PM close-out before your
broker's auto square-off.

Free, MIT, no signup, no API key. Plain standard-library Python that reads free
public data: Yahoo Finance charts for NSE (`.NS`) stocks, NSE's own stock list,
Google News (India edition), and nseindia.com's announcements and deals pages.

**No trade goes through on its own. Nothing in this pack places an order.**
Paper (practice) trading is the default. In live mode you place every order
yourself in your broker's app (Zerodha Kite, Groww, Upstox, Angel One, Dhan...).

> **New to this? Start with the [Beginner's Guide](BEGINNER-GUIDE.md):** words
> explained, one-time setup, your first practice day step by step, and fixes
> for common problems.

> Adapted for India from the US [Day Trader skill](https://github.com/Jakeschincariol/day-trader-skill)
> by Jake Schincariol (MIT). Same methods; Indian market, data, rules and costs.

## Install

### From GitHub (any PC)

After you upload this folder to your GitHub account, paste this into Claude:

```
https://github.com/YOUR-GITHUB-NAME/india-day-trader-skill

install skill
```

Or in Claude Code, as a plugin:

```
/plugin marketplace add YOUR-GITHUB-NAME/india-day-trader-skill
/plugin install india-day-trader-skill@india-day-trader-skill
```

Installed as a plugin, the skills show up as `/india-day-trader-skill:india-scanner`
and so on. For plain `/india-scanner`, copy the folders instead:

```bash
git clone https://github.com/YOUR-GITHUB-NAME/india-day-trader-skill.git
cp -r india-day-trader-skill/skills/india-* ~/.claude/skills/
```

(Windows: copy the `skills\india-*` folders into `%USERPROFILE%\.claude\skills\`.)

### Uploading this folder to GitHub

1. Create a new repository on github.com named `india-day-trader-skill` (public or private).
2. Upload **everything** in this folder, including the hidden `.claude-plugin`
   folder. The website's drag-and-drop can miss hidden folders on a Mac, so
   GitHub Desktop or these commands are safer:

```bash
cd india-day-trader-skill
git init && git add -A && git commit -m "India Day Trader skill"
git branch -M main
git remote add origin https://github.com/YOUR-GITHUB-NAME/india-day-trader-skill.git
git push -u origin main
```

### Requirements

Python 3.8 or newer (on Windows, `python` or `py` instead of `python3`).
Nothing to pip install. Run the tools on your own computer (Claude Code, or
Claude Desktop with a folder connected): they need the internet to fetch prices.

**First run check** (in the folder you trade from):

```bash
python3 skills/india-scanner/scan.py universe        # NSE's stock list -> trader-india/universe.txt
python3 skills/india-alerts/alerts.py price RELIANCE  # one live quote
python3 skills/india-alerts/alerts.py status          # is NSE open?
```

If NSE refuses the stock-list download, download `EQUITY_L.csv` from
nseindia.com and run `scan.py universe --offline EQUITY_L.csv`.

## The eleven

| command | job | what it does |
| --- | --- | --- |
| `/india-scanner` | Chart Scanner | Scans NSE EQ-series stocks for setups: opening-range breakouts, flags, oversold bounces. |
| `/india-news` | News Monitor | Google News + NSE announcements on every stock you watch, with today's move. |
| `/india-entry` | Entry Timer | Watches a setup bar by bar and tells you the moment to get in. |
| `/india-exit` | Exit Planner | Stop and target before you enter, with price bands and charges. |
| `/india-timemachine` | Time Machine | 10,000 replays of the rest of the day plus the real history, before and after charges. |
| `/india-risk` | Risk Manager | PASS or BLOCK against your rules. Getting out is never blocked. |
| `/india-budget` | Budget Manager | Your rules, and shares sized to your max loss including charges. |
| `/india-orders` | Order Tickets | A plain ticket you place yourself (or a paper trade), your yes, fills, P&L after charges. |
| `/india-alerts` | Price Alerts | Rings on the stop, the target, a % move, a time, or the 9:15 AM bell. |
| `/india-analyst` | Earnings Analyst | Quarterly results in FY quarters and ₹ crore, year on year, next results date. |
| `/india-deals` | Deals Tracker | NSE bulk deals, block deals and promoter/insider trades, flagged when you hold the stock. |

## How to use it (a trading day, IST)

You can just talk to Claude ("scan NSE", "watch RELIANCE", "set my stop",
"what are the odds", "how many shares", "check my order", "place it").

| time | say | what happens |
| --- | --- | --- |
| once | "Set my rules: budget 1 lakh, max loss ₹1,000 a trade, ₹3,000 a day" | `/india-budget set` |
| before 9:15 AM | "Scan the market" / "Any news on my watchlist?" | daily scan, news |
| after 9:35 AM | "What's breaking out?" | opening-range scan (9:15 to 9:30 range) |
| then | "Watch DEMO and tell me when to get in" | entry timer |
| on the trigger | "Set my stop and target" -> "What are the odds?" -> "How many shares?" | exit plan, time machine, size |
| | "Check my order" -> "Place it" | risk check, ticket, your **yes** |
| live mode | you place the order in your broker app, then the SL-M stop-loss | the tool records it |
| while open | "Watch my stop" | alerts on stop, target and 3:10 PM |
| by 3:10 PM | "Close my position" | a SELL ticket, before auto square-off |

Everything is saved in a `trader-india/` folder where you run it.

**The stop-loss and target routine for Indian brokers.** Zerodha and many other
Indian brokers no longer offer bracket orders for stocks. So: buy (MIS), then right away place a
**SL-M sell** at your stop. When the target alert rings, **modify** that
stop-loss order into a market sell. Never keep two sell orders open at once: if
both fill, you are short.

## The tools

```bash
python3 skills/india-scanner/scan.py universe                     # NSE EQ-series list + price bands
python3 skills/india-scanner/scan.py daily                        # pre-market setups
python3 skills/india-scanner/scan.py orb --at 10:00               # opening-range breakouts so far
python3 skills/india-news/news.py --tickers RELIANCE --hours 12   # headlines, NSE filings, today's move
python3 skills/india-entry/entry.py check RELIANCE --write        # waiting / triggered / expired
python3 skills/india-exit/exit.py plan --write                    # -> trader-india/plan.json
python3 skills/india-timemachine/timemachine.py run --write       # 10,000 replays + history
python3 skills/india-budget/size.py                               # -> trader-india/orders.json
python3 skills/india-risk/check.py                                # PASS / BLOCK
python3 skills/india-orders/ticket.py show                        # the ticket, READY or not
python3 skills/india-alerts/alerts.py add --from-plan             # stop, target, flat by 3:10 PM
python3 skills/india-analyst/facts.py INFY                        # quarters, YoY, next results
python3 skills/india-deals/deals.py all --watch                   # bulk/block/insider on your stocks
```

Tests (offline, on invented DEMO stocks; no network):

```bash
python3 -m unittest discover -s tests -v
```

For developers: `common/indiamarket.py` is the shared India-market module;
every skill carries an identical copy so each works alone. Edit the one in
`common/`, then run `python3 tools/sync_common.py`. Test data:
`python3 tools/make_fixtures.py`.

## Fine print

**Not financial advice.** This is software that reads public data and does
arithmetic. It does not know your situation and cannot see the future. A SEBI
study found that 7 in 10 individual intraday traders in the equity cash segment
lost money in FY23, and loss-makers paid trading costs equal to another 57 % of
their losses. You can lose money. Talk to a SEBI-registered adviser if you need advice.

**You place every live order.** Nothing here talks to a broker. Zerodha's hosted
Kite MCP can be connected read-only to check positions. Placing orders through a
broker API in India falls under SEBI's retail algo-trading framework (in force
from 1 April 2026: exchange-tagged orders, a registered static IP), which is why
this pack keeps orders manual.

**Paper first.** `"paper": true` is the default. Practice trades are recorded in
the tool's own ledger, because most Indian brokers (Zerodha included) do not
offer a paper-trading account.

**Charges** default to Zerodha's published equity-intraday rates (Dec 2026):
brokerage 0.03 % or ₹20 an order, STT 0.025 % on the sell side, NSE transaction
charge 0.00307 %, SEBI ₹10 a crore, stamp duty 0.003 % on the buy side, GST 18 %.
Edit `costs` in `trader-india/config.json` for your broker.

**Close out by 3:10 PM.** Brokers square off open intraday (MIS) positions
themselves and charge for it: at Zerodha, 3:12 PM for stocks in the closing
auction session and 3:25 PM for others (Dec 2026), at ₹50 + GST an order.

**Holidays.** NSE's 2026 holidays are built in. NSE publishes next year's list in
late December: add it with `size.py set --add-holiday 2027-01-26,...`. Until
then, the tools say so and treat every weekday as open.

**The Time Machine is a simulation, not a prediction.** It is built from the
stock's own last ~60 days of 5-minute bars. Results days, news, a circuit or a
halt can do things those days never did.

**A stop is a plan, not a guarantee.** In a fast market, across a gap or at a
circuit lock, a stop can fill far past its price, or not at all.

**The data is free and unofficial.** Yahoo Finance's chart data can lag, change
or rate-limit you; nseindia.com often blocks scripts (the tools then say so and
take a CSV you download yourself). Check anything that matters in your broker app.

**Taxes.** Intraday equity gains are treated as speculative business income in
India. Nothing here is tax advice: ask a CA.

## Files

```
.claude-plugin/          plugin.json, marketplace.json
skills/india-scanner/    SKILL.md, scan.py
skills/india-news/       SKILL.md, news.py
skills/india-entry/      SKILL.md, entry.py
skills/india-exit/       SKILL.md, exit.py
skills/india-timemachine/SKILL.md, timemachine.py
skills/india-risk/       SKILL.md, check.py
skills/india-budget/     SKILL.md, size.py, config.example.json
skills/india-orders/     SKILL.md, ticket.py
skills/india-alerts/     SKILL.md, alerts.py
skills/india-analyst/    SKILL.md, facts.py
skills/india-deals/      SKILL.md, deals.py
  (each skill folder also has indiamarket.py, the shared India-market module)
common/indiamarket.py    the shared module's source
tools/                   sync_common.py, make_fixtures.py
tests/                   offline tests + invented DEMO fixtures
```

MIT.
