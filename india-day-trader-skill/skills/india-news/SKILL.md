---
name: india-news
description: >-
  India News Monitor. Tracks what is new on the NSE stocks you watch: Google
  News (India edition) headlines per company, NSE corporate announcements
  (results, board meetings, appointments, orders, ratings; best effort) and how
  far each stock is from yesterday's close. Shows only what is new since the
  last check, newest first, in IST, tags each item (results, dividend, analyst,
  deal, capital, people, risk, regulatory, halt, macro) and never repeats one.
  Use when the user says "any news on Reliance", "why is TCS moving", "news on
  my watchlist", "morning briefing", "pre-market news India", "check NSE
  announcements", "did anything break", or after /india-scanner finds setups.
argument-hint: "[SYMBOLS]"
---

# india-news

A chart can look perfect and still be about to gap on results, a block deal or
a regulatory order. Before a setup becomes a trade, read what is new.

`${CLAUDE_SKILL_DIR}` is this skill's folder (Windows: `python` for `python3`).

```bash
python3 "${CLAUDE_SKILL_DIR}/news.py"                               # watchlist + plan + open positions
python3 "${CLAUDE_SKILL_DIR}/news.py" --tickers RELIANCE TCS --hours 12
python3 "${CLAUDE_SKILL_DIR}/news.py" --no-nse --json
```

Flags: `--move-pct 3` (MOVING threshold), `--all` (also items already seen),
`--dry-run` (do not remember), `--now`, `--offline-rss DIR`, `--offline-nse DIR`,
`--offline` (charts). Exit code 1 means nothing new.

## What it reads and writes

| source / file | what |
| --- | --- |
| `--tickers`, else `trader-india/watchlist.json`, `plan.json`, `portfolio.json` | which stocks |
| `trader-india/universe.txt` | company names, for the news search |
| Google News RSS (`hl=en-IN&gl=IN`) | headlines, with the publisher's name and link |
| nseindia.com `/api/corporate-announcements` | the company's own filings. NSE often blocks scripts: then it says so and carries on |
| Yahoo chart | the price against yesterday's close (free, can lag) |
| `trader-india/state/news.json` | what has been shown (kept 30 days) |

## Rules

- **Headlines are leads, not facts.** Before saying something happened, open
  the story or the NSE filing and read it. Quote the source and link it. Never
  summarise a story you could not read: say so.
- **Filings beat headlines.** If an NSE announcement and a headline disagree,
  the filing is what the company told the exchange.
- **`!` marks** an important NSE filing: results, outcome of a board meeting,
  resignations and appointments, defaults, acquisitions, ratings, dividends.
- **MOVING** marks a stock 3 % or more from yesterday's close. A move with no
  headline is worth saying out loud.
- **No predictions.** Report what was published and how far the price is.

## Steps

1. Run `news.py`. Read every `!` item, anything tagged results, halt, risk or
   regulatory, and every MOVING stock first.
2. Write a short brief per stock: what happened, the source and link, the
   move, and one line on why it matters to the setup (for example "results are
   on Thursday: the stock can gap; an intraday trade is out by 3:10 PM").
3. If a story changes the picture, say so before `/india-entry` and
   `/india-exit`. Never act on a headline alone.
4. If NSE refused, say the announcements were not checked and suggest the
   user look at the company's page on nseindia.com.

## Safety

Education and tooling, not financial advice. This skill only reads and reports.
Nothing in this pack places an order; the user places every live order
themselves in their broker app after `/india-risk` passes it and they say yes.
