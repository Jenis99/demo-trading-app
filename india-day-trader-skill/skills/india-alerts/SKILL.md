---
name: india-alerts
description: >-
  India Price Alerts. Rings once when an NSE price, a stop, a target, a percent
  move from yesterday's close, a time of day or the 9:15 AM opening bell hits.
  Turns the trade plan into three alerts in one go (stop, target, and "flat by
  close" at your flat-by time). Knows NSE hours and holidays in IST, fetches
  free delayed quotes from Yahoo one stock at a time, and writes
  trader-india/prices.json. Use when the user says "alert me when", "tell me if
  RELIANCE hits 3000", "watch my stop", "watch my trade", "remind me to close by
  3:10", "is the market open", "is NSE open today", "get me a price", or right
  after /india-exit writes a plan.
argument-hint: "[add | check | list | status | price SYMBOL]"
---

# india-alerts

`${CLAUDE_SKILL_DIR}` is this skill's folder (Windows: `python` for `python3`).

```bash
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --from-plan                  # stop, target, flat-by from trader-india/plan.json
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --symbol RELIANCE --above 3000
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --symbol TCS --pct -3        # 3% under yesterday's close
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --time 15:05 --label "flat by close"
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --open                       # the next opening bell
python3 "${CLAUDE_SKILL_DIR}/alerts.py" check                            # rings what hit, once
python3 "${CLAUDE_SKILL_DIR}/alerts.py" list
python3 "${CLAUDE_SKILL_DIR}/alerts.py" remove --id 3
python3 "${CLAUDE_SKILL_DIR}/alerts.py" status                           # is NSE open now?
python3 "${CLAUDE_SKILL_DIR}/alerts.py" price RELIANCE                   # one quote
```

Files: `trader-india/alerts.json` (the alerts), `trader-india/prices.json`
(last quotes). `check` exits 0 when something rang.

## How it works

- Price alerts are checked only while NSE is open (9:15 AM to 3:30 PM IST,
  weekdays, not NSE holidays). Each alert rings once and is marked.
- A stop alert reminds the user to confirm the SL-M sold in their broker app
  and to record it (`ticket.py exit ... --reason stop`).
- A target alert reminds them to MODIFY the stop-loss order into a sell (never
  a second sell order), then record it.
- The flat-by alert tells them to sell whatever is still open
  (`ticket.py flatten`).
- Quotes are Yahoo's free 1-minute data: unofficial and can lag. Check the
  broker app before acting on a price that matters.

## Steps

1. After `/india-exit`: `alerts.py add --from-plan`.
2. While the trade is open: run `alerts.py check` on a loop every minute or two
   (or a scheduled task), and tell the user only when something rings.
3. `alerts.py status` answers "is the market open?" with the next session.

## Safety

Education and tooling, not financial advice. Alerts never place, modify or
cancel an order. If the tool says NSE's holiday list for the year is missing,
tell the user and offer `size.py set --add-holiday`.
