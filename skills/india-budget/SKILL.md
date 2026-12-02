---
name: india-budget
description: >-
  India Budget Manager. Sets your trading rules (budget in rupees, max loss per
  trade and per day, trades per day, entry window, flat-by time, paper or live)
  and sizes every NSE position to them: whole shares that fit inside four
  limits (max loss per trade INCLUDING charges, position cap, max order, cash
  after your buffer, no leverage), says which limit decided it, and writes one
  order to trader-india/orders.json. A stop too far for your max loss is a plain
  refusal. Nothing is placed. Use when the user says "set my rules", "I have 1
  lakh", "I only want to risk 1000 a trade", "how many shares", "size this
  trade", "position size", "add NSE holidays", or after /india-exit writes a plan.
argument-hint: "[set --budget N --max-loss N ... | rules]"
---

# india-budget

Two jobs: keep the user's rules, and turn a plan into a share count.

`${CLAUDE_SKILL_DIR}` is this skill's folder (Windows: `python` for `python3`).

```bash
python3 "${CLAUDE_SKILL_DIR}/size.py" set --budget 100000 --max-loss 1000 --daily-loss 3000 --max-trades 3
python3 "${CLAUDE_SKILL_DIR}/size.py" set --flat-by 15:10 --no-entries-after 14:45 --broker zerodha
python3 "${CLAUDE_SKILL_DIR}/size.py" set --add-holiday 2027-01-26,2027-03-22   # next year's NSE holidays
python3 "${CLAUDE_SKILL_DIR}/size.py" rules
python3 "${CLAUDE_SKILL_DIR}/size.py"                    # size trader-india/plan.json -> trader-india/orders.json
python3 "${CLAUDE_SKILL_DIR}/size.py" --price 1015.20    # with a fresh price (the higher of plan and price is used)
```

`set` flags: `--budget --max-loss --daily-loss --max-trades --max-orders
--max-order --min-order --max-position-pct --cash-buffer-pct --min-rr
--no-entries-before --no-entries-after --flat-by --or-minutes --broker
--product --block SYMS --add-holiday DATES --paper --live`.

## The rules file: trader-india/config.json

Defaults (when there is no file): budget ₹1,00,000, keep 10 % as cash, one
position at most 75 % of the budget, one order at most ₹80,000, max loss
₹1,000 a trade and ₹3,000 a day, 3 trades and 10 orders a day, reward:risk at
least 1, stop required, entries 9:30 AM to 2:45 PM, flat by 3:10 PM, product
MIS, leverage off, short selling off, **paper mode on**. Charges default to
Zerodha's published equity-intraday rates (brokerage 0.03 % or ₹20 an order,
STT 0.025 % on the sell side, NSE 0.00307 %, SEBI ₹10 a crore, stamp duty
0.003 % on the buy side, GST 18 %); change `costs` in the file for another broker.

## Sizing

Shares = the smallest of:
1. **max loss per trade:** shares x (entry - stop) + round-trip charges must fit
2. **position cap:** budget x max_position_pct
3. **max order**
4. **cash after your buffer** (portfolio cash, or the budget): leverage is off

It says which limit decided it. Zero shares is a refusal with the reason (for
example: the stop is too far away for your max loss). The order is a BUY,
MARKET, product MIS, with the stop-loss, target, flat-by, the max loss at the
stop including charges, and the gain at the target after charges.

## Steps

1. First time: ask the user for their budget and max loss per trade and per
   day, then `size.py set ...`. Read back `size.py rules`.
2. After `/india-exit` (and `/india-timemachine`): `size.py`. Read back the
   shares, the deciding limit, the loss at the stop and the gain at the target.
3. Hand off to `/india-risk`. Nothing has been placed.

## Safety

Education and tooling, not financial advice. Switching `--live` is the user's
own decision: only run it when they ask in their own words, and say that live
means they place real orders in their broker app. Leverage stays off unless the
user sets it in the file themselves. Never ask for broker credentials.
