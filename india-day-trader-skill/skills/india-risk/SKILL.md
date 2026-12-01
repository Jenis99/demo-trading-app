---
name: india-risk
description: >-
  India Risk Manager. Checks every order against your rules and stops anything
  over them before it can reach your broker: a stop is required, the loss at
  the stop INCLUDING charges must fit your max loss per trade (from the higher
  of the plan's entry and a fresh price), reward:risk and profit after charges,
  your daily loss limit, trades and orders per day, the entry window and
  flat-by time, NSE open or closed (holidays), EQ series only (no
  trade-for-trade), the upper circuit, order size, position cap, cash buffer,
  no leverage, no short selling, blocked symbols, duplicates. Getting out is
  never blocked by a day limit. Prints PASS or BLOCK with the reason. Use when
  the user says "check my order", "is this safe", "risk check", "does this
  break my rules", "can I take this trade", "how much have I risked today", or
  before /india-orders, always.
argument-hint: "[--price X] [--today]"
---

# india-risk

The gate between a sized order and the user's broker. PASS is a rules check,
not a recommendation.

`${CLAUDE_SKILL_DIR}` is this skill's folder (Windows: `python` for `python3`).

```bash
python3 "${CLAUDE_SKILL_DIR}/check.py"                 # every order in trader-india/orders.json
python3 "${CLAUDE_SKILL_DIR}/check.py" --price 1015.20 # with a fresh price for the entry
python3 "${CLAUDE_SKILL_DIR}/check.py" --today         # trades, orders and risk used today
```

Exit code 0 when every order passes, 1 when any is blocked.

## What it reads and writes

| file | what |
| --- | --- |
| `trader-india/orders.json` | the orders (india-budget writes entries; india-orders `flatten` writes exits) |
| `trader-india/config.json` | the rules (india-budget) |
| `trader-india/universe.txt` | EQ-series list and price bands (india-scanner) |
| `trader-india/state/orders_log.json`, `portfolio.json` | today's fills, open positions and cash (india-orders) |
| `trader-india/state/risk.json` | today's verdicts by order fingerprint: india-orders only shows an order that passed |

## The checks

Entries (BUY): market open (NSE holidays and weekends), inside the entry window
and before flat-by; sized for today; stop present and below the price; loss at
the stop with charges within the max loss per trade; reward:risk at least the
minimum; a profit after charges at the target; today's trades, orders and risk
(open risk + realised losses + this order) within the daily limits; EQ series
(not BE/BZ trade-for-trade, not SME); target not above the upper circuit;
order value within max order, position cap, and cash after the buffer (no
leverage); product MIS or CNC; not blocked; not a duplicate of an order already
filled today.

Exits (SELL of shares held): only that the market is open and the quantity is
not more than held. **Getting out is never blocked** by day limits or the window.
A SELL of shares not held is a short sale: blocked unless the rules allow it.

## Steps

1. Run `check.py` (with `--price` if you have a fresh quote from `/india-alerts`).
2. For each order say PASS or BLOCK and every reason, in plain words.
3. On BLOCK, say the fix (closer stop, smaller size, wait for the window, re-plan
   tomorrow). Never edit the rules or the order to make it pass.
4. On PASS, hand off to `/india-orders` to show the ticket.

## Safety

Education and tooling, not financial advice. Nothing in this pack places an
order: the user places every live order themselves in their broker app.
