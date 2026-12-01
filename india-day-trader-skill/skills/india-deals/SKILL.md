---
name: india-deals
description: >-
  India Deals Tracker: who is buying and selling big on NSE. Reads NSE's bulk
  deals, block deals and SEBI insider-trading (PIT) disclosures by promoters,
  directors and employees, shows only rows that are new since the last check,
  and flags stocks the user holds or watches. Takes a CSV downloaded from
  nseindia.com when NSE blocks the script. The Indian counterpart of the US
  pack's Pelosi tracker (Indian MPs do not report each trade, so there is no
  direct equivalent). Use when the user says "bulk deals today", "block deals",
  "is the promoter buying", "insider trading in RELIANCE", "who bought DEMO",
  "big deals on my watchlist", "FII deals", or "run the deals tracker".
argument-hint: "[bulk | block | insider | all] [--days N] [--symbol X]"
---

# india-deals

`${CLAUDE_SKILL_DIR}` is this skill's folder (Windows: `python` for `python3`).

```bash
python3 "${CLAUDE_SKILL_DIR}/deals.py"                          # bulk + block + insider, last 7 days, new rows
python3 "${CLAUDE_SKILL_DIR}/deals.py" bulk --days 3
python3 "${CLAUDE_SKILL_DIR}/deals.py" insider --symbol RELIANCE --days 90
python3 "${CLAUDE_SKILL_DIR}/deals.py" all --watch              # only your watchlist, plan and positions
python3 "${CLAUDE_SKILL_DIR}/deals.py" block --min-value 100000000   # 10 crore and up
python3 "${CLAUDE_SKILL_DIR}/deals.py" bulk --offline bulk.csv  # a CSV downloaded from nseindia.com
```

Flags: `--all` (also rows already seen), `--dry-run`, `--now`, `--json`.
State: `trader-india/state/deals.json` (seen rows, 120 days).

## What the rows mean

- **Bulk deal:** one client trading more than 0.5 % of a company's shares in a
  day; published by the exchange the same evening.
- **Block deal:** a large trade in NSE's separate block-deal window.
- **Insider trade (SEBI PIT):** a promoter, director or designated employee
  buying or selling; disclosed AFTER the trade, often several days later.

All three are public facts, not tips. A big buyer can be wrong, can be
hedged elsewhere, or can be selling the next day.

## Data

It calls nseindia.com's JSON pages with the cookies NSE's home page sets. NSE
often blocks scripts. When it does, the tool says so: ask the user to open
nseindia.com (Reports > Bulk and Block Deals, or Corporate Filings > Insider
Trading), download the CSV, and run with `--offline FILE` and the kind.

## Steps

1. Run `deals.py` (or the kind the user asked for).
2. Lead with rows flagged YOU HOLD THIS or on your list, then the largest by
   value. Say who, buy or sell, how many shares, the price and value in crore,
   and the date.
3. Never call a deal a reason to buy or sell. Say what it is and when it was disclosed.

## Safety

Education and tooling, not financial advice. Nothing here places an order.
