---
name: india-exit
description: >-
  India Exit Planner. Sets the stop and the target BEFORE the entry, so you know
  when to get out. Reads the entry from india-entry (or a price you give), puts
  the stop at the opening-range midpoint by default (or the range low, your
  price, a percent, or a multiple of the ATR), rounds to 5 paise, sets the
  target at 2R (or 1R, 1.5R or your price), shows reward:risk before and after
  NSE charges, checks the stock's price band (refuses a target above the upper
  circuit), and sets flat-by 3:10 PM IST, before brokers' auto square-off.
  Writes trader-india/plan.json. Long only. Use when the user says "where's my
  stop", "set my stop and target", "plan the exit", "stop loss", "what's my R",
  "risk reward", or right after /india-entry triggers.
argument-hint: "[--stop or-mid|or-low|price:X|pct:X|atr:K] [--target 2R|1R|price:X]"
---

# india-exit

The Exit Planner decides how a trade ends before it starts. The stop is where
the setup has failed; the target is where you take what you came for. Both are
written down before the entry. A stop is a plan, not a guarantee: a gap or a
circuit lock can fill past it, or stop all selling.

`${CLAUDE_SKILL_DIR}` is this skill's folder (Windows: `python` for `python3`).

```bash
python3 "${CLAUDE_SKILL_DIR}/exit.py" plan                          # entry.json: midpoint stop, 2R target
python3 "${CLAUDE_SKILL_DIR}/exit.py" plan --stop or-low --target 1.5R --write
python3 "${CLAUDE_SKILL_DIR}/exit.py" plan --stop atr:1.5           # needs the session's bars
python3 "${CLAUDE_SKILL_DIR}/exit.py" plan --symbol RELIANCE --entry 2950 --or-high 2945 --or-low 2920 --entry-time 09:40
python3 "${CLAUDE_SKILL_DIR}/exit.py" show
```

Other flags: `--flat-by 15:10`, `--band 5 --prev-close 2900` (when the stock
list or chart is not available), `--offline`, `--now`, `--json`.

## Stops and targets

| stop | where it goes |
| --- | --- |
| `or-mid` | the opening-range midpoint (default for an opening-range breakout) |
| `or-low` | the range low: wider, so fewer shares for the same max loss |
| `price:X` / `pct:X` | your price / X % under the entry |
| `atr:K` | K times the ATR of the session's bars up to the entry |

- The stop rounds DOWN to 5 paise; the target is entry + R x risk, to 5 paise.
- **Refused, with the reason:** a stop at or above the entry; a target at or
  below it; a risk under 0.05 % of the price (too tight for the spread); a
  target above today's upper circuit (it cannot fill); an entry at or after
  flat-by; an entry that has not triggered (unless `--entry` plans ahead).
- **Charges:** it estimates Zerodha-style intraday charges (brokerage, STT,
  exchange, SEBI, stamp duty, GST) per share and shows reward:risk after them.
  When charges eat half the reward, it says so.
- **Flat by 3:10 PM IST** by default (`flat_by` in config): before Zerodha's
  auto square-off (3:12 PM for stocks in the closing auction, 3:25 PM for others,
  as of Dec 2026) and its ₹50 + GST charge per squared-off order.

## Steps

1. Run it right after `/india-entry` triggers (or `--entry PRICE` to plan ahead).
2. Use the default stop for an opening-range breakout unless the user names
   another. A level setup needs a named stop: ask.
3. `exit.py plan --write`. Read back entry, stop and rule, target and rule,
   risk a share, reward:risk before and after charges, the price band, flat-by.
4. If it refuses, say the reason and the fix. Never loosen anything yourself.
5. Say once that the stop is a plan, not a guarantee.
6. Hand off to `/india-timemachine`, then `/india-budget`. Offer `/india-alerts`.

## Safety

Education and tooling, not financial advice. Long only. Nothing in this pack
places an order: the user places every live order themselves in their broker
app after `/india-risk` passes it and they say yes.
