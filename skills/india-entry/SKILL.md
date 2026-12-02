---
name: india-entry
description: >-
  India Entry Timer. Watches an NSE setup bar by bar and says the moment to get
  in. Reads free Yahoo 5-minute (or 1-minute) bars, builds the opening range
  (9:15 to 9:30 AM IST by default) and calls the entry on the first completed
  bar that CLOSES above the range high, or above a level you give it, with an
  optional volume check. Says not open yet, forming, waiting and how far,
  triggered with the time and price, or expired, and writes
  trader-india/entry.json for india-exit. Long only. Never places an order.
  Use when the user says "tell me when to get in", "watch RELIANCE", "has it
  broken out", "did it break the opening range", "entry signal", "time my
  entry", "check my watchlist", or after /india-scanner and /india-news.
argument-hint: "[SYMBOL] [--setup orb|level] [--interval 5m|1m]"
---

# india-entry

The Entry Timer turns a setup into one moment: the bar that confirms it. A
price that pokes above the high in the middle of a bar is not an entry. A bar
that CLOSES above it is. Then it says the time and price, saves them for the
Exit Planner, and stops. It never buys anything.

`${CLAUDE_SKILL_DIR}` is this skill's folder (Windows: `python` for `python3`).

```bash
python3 "${CLAUDE_SKILL_DIR}/entry.py" check RELIANCE                 # 15-minute range, 5-minute bars
python3 "${CLAUDE_SKILL_DIR}/entry.py" check RELIANCE --write         # also save trader-india/entry.json
python3 "${CLAUDE_SKILL_DIR}/entry.py" check TCS --setup level --level 4200
python3 "${CLAUDE_SKILL_DIR}/entry.py" check INFY --interval 1m --min-volume-x 1.5
python3 "${CLAUDE_SKILL_DIR}/entry.py" watch RELIANCE --until 14:45   # one line per closed bar, stops on the trigger
python3 "${CLAUDE_SKILL_DIR}/entry.py" watchlist                      # every hit in trader-india/watchlist.json
```

Other flags: `--or-minutes N`, `--json`, `--offline FILE|DIR`, `--now
"2026-12-01 09:40"` (India time). `watch` with `--now` or `--offline` replays
the day bar by bar on a simulated clock.

## The rule

- **Opening range:** the high and low of the 9:15, 9:20 and 9:25 bars.
- **Level:** a price you give, like a 20-day high from the scanner.
- **The trigger** is the first completed bar after the range that CLOSES above
  the level, inside the entry window (`no_entries_before` 09:30 to
  `no_entries_after` 14:45). A close exactly at the level is not above it.
- **The time** is that bar's close time (the 9:35 bar closes at 9:40 AM).
- **Only closed bars count.** A bar still forming is shown but never used.
- **Volume, if wanted:** `--min-volume-x 1.5` also needs the trigger bar's
  volume at 1.5 times the range bars' average (the 9:15 bar holds the opening
  auction, so 1.0 is already strict).

## Steps

1. Get the symbol from the user, or run `entry.py watchlist` after the scanner.
   Check `/india-news` for it first.
2. Run `entry.py check SYMBOL`. Tell the user the status in one line.
3. To wait for it, run `entry.py watch SYMBOL` in the background, or `check
   SYMBOL --write` on a loop every 5 minutes. Keep the computer awake.
4. When it triggers, say the time and the price, and that nothing was placed.
   If the trigger is more than a bar old, say a late entry is a different trade.
5. Hand off to `/india-exit` to set the stop and target BEFORE anything is bought.

## What it never does

It never places an order, never sizes a position, never moves the level after
the fact, never counts a bar that has not closed, and never runs
`/india-orders` from a background watch: nobody is there to say yes.

## Safety

Education and tooling, not financial advice. Long only. Paper mode is the
default. Nothing in this pack places an order: the user places every live order
themselves in their broker app after `/india-risk` passes it and they say yes.
Never ask for broker passwords, PINs, TOTP codes or API keys.
