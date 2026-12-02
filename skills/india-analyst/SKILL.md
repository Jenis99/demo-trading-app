---
name: india-analyst
description: >-
  India Earnings Analyst. Sums up what changed in an NSE company's reported
  quarters: revenue, operating and net margins, net profit and EPS, each against
  the same quarter a year earlier, in Indian financial-year quarters (Q1 =
  Apr-Jun) and rupees crore, with the trailing four quarters, plus the next
  results board meeting from NSE's event calendar. Reads a results press
  release or an earnings call transcript when the user pastes one. Use when the
  user says "how were Infosys results", "analyze the results", "what changed
  this quarter", "is revenue growing", "compare margins", "when are results",
  "does it report this week", or before trading a stock around its results.
argument-hint: "[SYMBOL]"
---

# india-analyst

`${CLAUDE_SKILL_DIR}` is this skill's folder (Windows: `python` for `python3`).

```bash
python3 "${CLAUDE_SKILL_DIR}/facts.py" RELIANCE
python3 "${CLAUDE_SKILL_DIR}/facts.py" TCS --quarters 8 --json
python3 "${CLAUDE_SKILL_DIR}/facts.py" INFY --no-nse
```

## Sources

| source | what |
| --- | --- |
| Yahoo Finance fundamentals (free, unofficial) | quarterly revenue, gross and operating profit, net profit, EPS |
| nseindia.com event calendar (best effort) | the next board meeting to consider results |

Indian companies publish quarterly results within 45 days of the quarter end
(60 days for the March quarter), on NSE first. Yahoo can miss a quarter and may
not say whether a number is consolidated or standalone.

## Steps

1. Run `facts.py SYMBOL`. Read the table: the latest quarter against the same
   quarter last year (not the quarter before: Indian businesses are seasonal),
   margins moving up or down, and the trailing four quarters.
2. Sum it up in a few lines: what grew, what shrank, whether margins widened.
   Use the numbers as printed; do not invent any.
3. If results are within 3 days, say the stock can gap on them.
4. If the user pastes a results press release or call transcript, read it and
   add what the table cannot show (guidance, one-offs, segment numbers),
   quoting it briefly and saying where each point came from.
5. For anything that matters, point to the results the company filed on NSE.

## Safety

Education and tooling, not financial advice. Never say whether to buy or sell
because of results, and never predict the next quarter.
