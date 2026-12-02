---
name: india-orders
description: >-
  India Order Tickets. Turns an order that passed india-risk into a plain
  ticket the user places THEMSELVES in their broker app (Zerodha Kite, Groww,
  Upstox, Angel One, Dhan, any broker), or records it as a paper (practice)
  trade. Records the user's yes word for word, records fills, builds the SELL
  ticket that gets out by the flat-by time, and keeps a ledger of positions,
  cash and profit after charges so india-risk can hold the daily limit. Covers
  the safe stop-loss/target routine for Indian brokers (SL-M stop, then modify
  it at the target; never two sell orders) and connecting Zerodha's Kite MCP
  read-only. Use when the user says "place the order", "buy it", "I bought it",
  "my stop got hit", "I sold", "close my position", "flatten", "get me out",
  "show my trades", "my P&L today", "paper trade", or after /india-risk passes.
argument-hint: "[show | approve | filled | exit | flatten | log]"
---

# india-orders

The last step, and the strictest. This tool **never talks to a broker**. In
paper mode nothing leaves the computer; in live mode the user places the order
themselves in their broker app. That is deliberate: Zerodha's hosted Kite MCP
is read-only for orders, and placing orders through an API in India means
SEBI's 2026 algo-trading rules (exchange-tagged orders, a registered static IP
with your broker). Manual placement keeps the user in control.

An order is recorded only after: (1) india-risk passed that exact order today
(matched by fingerprint), and (2) the user typed an explicit yes for that one
order. In live mode the user then places it in their app: a third yes.

`${CLAUDE_SKILL_DIR}` is this skill's folder (Windows: `python` for `python3`).

```bash
python3 "${CLAUDE_SKILL_DIR}/ticket.py" show
python3 "${CLAUDE_SKILL_DIR}/ticket.py" approve --index 1 --reply "<the user's reply, word for word>"
python3 "${CLAUDE_SKILL_DIR}/ticket.py" filled --index 1 --price 1014.10          # entry filled (paper or live)
python3 "${CLAUDE_SKILL_DIR}/ticket.py" denied --index 1
python3 "${CLAUDE_SKILL_DIR}/ticket.py" exit --symbol RELIANCE --price 2930 --reason stop   # stop / target / flat / manual
python3 "${CLAUDE_SKILL_DIR}/ticket.py" flatten --symbol RELIANCE                 # SELL ticket for what is held
python3 "${CLAUDE_SKILL_DIR}/ticket.py" log                                        # today's fills and P&L after charges
```

Files: `trader-india/orders.json` (in), `trader-india/state/risk.json` (in),
`trader-india/state/orders_log.json` and `trader-india/portfolio.json` (written).

## The routine for one trade

1. `ticket.py show`. Only a READY ticket goes to the user; NOT READY or BLOCKED
   goes back to `/india-risk`.
2. Show ONE ticket and ask: "Place this order? Reply yes or no." One order per
   question; never "yes to all".
3. `ticket.py approve --index N --reply "<reply word for word>"`. If it prints
   "Not recorded" (for example "sure", "yes to all", or a yes naming a
   different stock or quantity), ask again. Never turn a reply into a yes.
4. **Paper:** get the current price (`/india-alerts` price) and run
   `ticket.py filled --index N --price P`.
   **Live:** tell the user to place it in their app exactly as the ticket says,
   then ask for the fill price and run `ticket.py filled --index N --price P`.
5. Right after the entry fills (live): the user places the **stop-loss** in
   their app: SELL, SL-M, trigger at the stop, product MIS.
6. `/india-alerts add --from-plan` for the stop, the target and flat-by.
7. **At the target:** the user MODIFIES the stop-loss order into a sell at the
   market (never a second sell order: if both fill they are short). Then
   `ticket.py exit --symbol S --price P --reason target`.
   **At the stop:** the SL-M sells; record `--reason stop` with the fill price.
8. **By flat-by (3:10 PM IST):** `ticket.py flatten --symbol S`, `/india-risk`,
   `ticket.py show`, the user's yes, they cancel or modify the stop-loss and
   sell, then `ticket.py filled --index 1 --price P`.

## Zerodha Kite MCP (optional, read-only)

Zerodha's official MCP server lets Claude read the user's Zerodha account:
holdings, positions, margins, quotes. In Claude, add a custom connector with
the URL `https://mcp.kite.trade/mcp` and log in to Kite there (never in the
chat). Use it to check positions and fills against this ledger. Do not try to
place orders through it.

## What it never does

- Never places, modifies or cancels an order at a broker, and never two orders on one yes.
- Never records a yes the user did not type, and never from a scheduled or background task.
- Never asks for, reads, stores or repeats passwords, PINs, TOTP codes or API keys.
- Never switches paper to live: the user does that (`size.py set --live`).

## Safety

Education and tooling, not financial advice. SEBI found 7 in 10 individual
intraday traders lost money in FY23. A market order and an SL-M fill at what the
market gives; a circuit lock can stop all selling.
