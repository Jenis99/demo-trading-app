---
name: india-timemachine
description: >-
  India Time Machine. Replays a planned NSE trade before you risk a rupee:
  10,000 simulated sessions built from the stock's own 5-minute bars over the
  last ~60 days, plus every past session the same rule fired. Takes the plan
  from india-exit (entry, stop, target), prints the odds of target first, stop
  first or neither by your flat-by time, where the price ends, the average R
  before AND after charges, the real history, and one honest verdict. Use when
  the user says "run the time machine", "replay this trade", "what are the
  odds", "simulate this trade", "backtest this setup", "is this a coin flip",
  or after /india-exit writes a plan, before /india-budget.
argument-hint: "[--until HH:MM] [--replays N] [--seed N]"
---

# india-timemachine

Before anything is sized, this asks one question: if today plays out like the
stock's own last 60 days, how often does this plan hit the target first, the
stop first, or neither? It is a simulation from recent bars, not a prediction.

`${CLAUDE_SKILL_DIR}` is this skill's folder (Windows: `python` for `python3`).

```bash
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run                    # trader-india/plan.json, 10,000 replays, seed 19
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run --write            # also save trader-india/timemachine.json
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run --until 15:10
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run --symbol RELIANCE --date 2026-12-01 \
    --entry 2950 --stop 2930 --target 2990 --entry-time 09:40
```

Other flags: `--replays N`, `--seed N` (19), `--window N` (2 bars),
`--offline FILE|DIR`, `--json`.

## How it works

1. **The pool:** only FULL NSE sessions before the plan's date, all 75
   five-minute bars from 9:15 AM to 3:30 PM IST. Each bar becomes four ratios
   (open, high, low, close) to the bar before it.
2. **One replay:** start at the entry. For each bar left until the end time
   (default: the plan's flat-by, 3:10 PM), pick a past bar from the same time of
   day (plus or minus 2 bars) at random and scale it to the current price.
   Check the stop first, then the target; a bar touching both counts as the stop.
3. **10,000 replays** give target first, stop first, neither (still open at the
   end time), green, the 5/50/95 % price at the end, and the average R
   (+R at the target, -1 at the stop, otherwise the distance / risk).
4. **Charges:** the round-trip charges in R are subtracted for "after charges".
5. **History:** the plan's own rule (same opening range, same stop rule, same R
   target, same entry window) re-run on every past session: what really happened.
6. **Verdict:** among replays that hit a side, how often the target came first
   against break-even 1 / (1 + R): within 5 points "close to a coin flip /
   break-even", 5 to 15 "leans toward", 15+ "strongly toward".

**Seed 19 by default**: same plan, data and seed give the same numbers on any
computer. Say the seed. It refuses with fewer than 20 full sessions, an entry
time off the 5-minute grid, or a plan that is not stop < entry < target.

## Steps

1. Make sure `trader-india/plan.json` is today's plan from `/india-exit`.
2. `timemachine.py run --write`.
3. Tell the user: the four odds, the price range at the end, the average R
   before and after charges, the history line, then the verdict and any line
   under it exactly as printed. Say the seed.
4. If it is a coin flip, close to break-even, or negative after charges, say so
   plainly. If history and replays disagree, say that too.
5. Say once that it is built from ~60 days and is not a prediction (results
   days, news and circuits can do things those days never did).

## Safety

Education and tooling, not financial advice. Nothing here places an order.
