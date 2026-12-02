---
name: india-scanner
description: >-
  India Chart Scanner for NSE stocks. Builds the list of NSE EQ-series stocks
  from NSE's own EQUITY_L.csv (leaving out trade-for-trade BE/BZ and SME
  stocks, which cannot be traded intraday), notes each stock's price band,
  runs a pre-market scan of daily closes (20-day closing-high breakout, bull
  flag, reclaimed the 20-day average, oversold, oversold bounce) and an
  intraday opening-range breakout scan on 5-minute bars from 9:15 AM IST, then
  writes trader-india/watchlist.json for india-news and india-entry. Free Yahoo
  Finance data (.NS symbols). Use when the user says "scan the Indian market",
  "scan NSE", "find me setups", "what is breaking out on NSE", "opening range
  breakouts", "Nifty stocks breaking out", "oversold stocks India", "pre-market
  scan", "build my watchlist", or at the start of an Indian trading day.
argument-hint: "[universe | daily | orb] [--at HH:MM]"
---

# india-scanner

The first step of an intraday trade on NSE. It reads free charts and lists the
ones that match a rule. A scan is a list of charts that match a rule, not a
list of stocks to buy, and a setup is not a prediction. SEBI found that 7 in 10
individual intraday traders lost money in FY23; a scanner does not change that.

`${CLAUDE_SKILL_DIR}` is this skill's folder. On Windows use `python` (or `py`)
where this says `python3`.

```bash
python3 "${CLAUDE_SKILL_DIR}/scan.py" universe                       # -> trader-india/universe.txt
python3 "${CLAUDE_SKILL_DIR}/scan.py" daily                          # before 9:15 AM IST -> trader-india/watchlist.json
python3 "${CLAUDE_SKILL_DIR}/scan.py" daily --symbols RELIANCE,TCS,INFY,HDFCBANK
python3 "${CLAUDE_SKILL_DIR}/scan.py" orb                            # after 9:35 AM IST
python3 "${CLAUDE_SKILL_DIR}/scan.py" orb --at 10:00                 # cut the clock at 10:00 AM IST
python3 "${CLAUDE_SKILL_DIR}/scan.py" orb --watchlist trader-india/watchlist.json
```

Flags: `--min-price 20` (rupees), `--min-value` (daily scan: traded value last
session, default ₹5 crore), `--limit N`, `--max-confirm 200` (ORB stage 2),
`--or-minutes 15`, `--now "2026-12-01 10:15"` (India time) to pin the clock,
`--offline PATH` for saved Yahoo files, `--no-write`, `--show N`, `--json`.
Exit code 0 when something matched, 1 when nothing matched or it could not run.

## What it reads and writes

| file | what |
| --- | --- |
| `trader-india/universe.txt` | `SYMBOL\|Company name\|band`, from NSE's EQUITY_L.csv and sec_list.csv |
| `trader-india/watchlist.json` | `mode`, `as_of`, counts, `hits[]` (symbol, setup, time, price, range, band) |
| `trader-india/config.json` | `or_minutes`, `no_entries_before` (09:30), `no_entries_after` (14:45), extra `holidays` |

## The universe

`universe` downloads `EQUITY_L.csv` from nsearchives.nseindia.com and keeps
series **EQ** only. BE and BZ are trade-for-trade (delivery only: no intraday),
SM and ST are SME boards. It also tries NSE's `sec_list.csv` for each stock's
price band (2, 5, 10, 20 % or No Band). If NSE refuses the download, ask the
user to download EQUITY_L.csv from nseindia.com and run
`scan.py universe --offline EQUITY_L.csv`. Run it once a week or so.

## The daily scan (before 9:15 AM IST)

Yahoo's spark endpoint returns closes for 20 symbols a request: about 2,000 NSE
stocks take about 100 requests. Today's daily bar is left out until 3:30 PM.

| setup | the rule on daily closes |
| --- | --- |
| `breakout_20d` | the last close is above every close of the 20 sessions before it |
| `bull_flag` | up more than 10 % over the 10 sessions before the last 5, then the last 5 closes inside a 5 % range |
| `reclaim_ma20` | the close before was under its 20-day average, the last close is above it |
| `oversold` | RSI 14 (Wilder) under 30 |
| `oversold_bounce` | RSI 14 was under 30 yesterday and today closed up |

## The opening-range breakout scan (during the session)

The opening range is the first 15 minutes: the 9:15, 9:20 and 9:25 five-minute
bars. A hit is the first completed bar after the range to CLOSE above the
range high, at that bar's close time, inside your entry window (from 9:30 AM).
Stage 1 reads today's 5-minute closes for every stock (spark, 20 a request);
stage 2 reads real highs and lows for the candidates, the most traded first,
up to `--max-confirm` (it says PARTIAL when it skipped some). A chart counts
only when every bar is there (a missing bar means a halt or a thin stock).
Before 9:35 AM, on a weekend or NSE holiday, or after `no_entries_after`, it
prints one plain line and writes nothing.

## Steps

1. Once a week: `scan.py universe`.
2. Before the open: `scan.py daily`. Tell the user the counts and the top few
   per setup.
3. After 9:35 AM IST: `scan.py orb`. Say how many usable charts broke their
   range and when, and that a later hit is closer to the price now.
4. The user picks one. Hand it on: `/india-news SYMBOL`, then `/india-entry
   SYMBOL`. Never pick for them.

## Rules

- Say what was scanned: how many stocks, how many charts came back, how many
  were usable, and the time of the data. Never round a partial scan up.
- Say "matched a rule", never "a buy", "a winner" or "a good trade".
- Data is free Yahoo Finance data: unofficial, 5-minute bars, can lag.
- If the tool prints a note that NSE's holiday list for the year is missing,
  tell the user and offer to add the dates (`size.py set --add-holiday`).

## Safety

- Education and tooling, not financial advice.
- Nothing in this pack places an order. The user places every live order
  themselves in their broker app, after india-risk passes it and the user says yes.
- Paper (practice) mode is the default. Going live is the user's own decision.
- Never ask for, read or repeat broker passwords, PINs, TOTP codes or API keys.
