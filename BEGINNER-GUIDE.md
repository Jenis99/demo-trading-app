# Beginner's Guide: India Day Trader skill

This guide is for someone who has never used these tools, and maybe never
day-traded before. Read it once from top to bottom. It takes about 15 minutes.

---

## 1. What this is, and what it is not

**What it is:** 11 helpers for Claude that follow one simple, written-down plan
for buying a stock in the morning and selling it the same day on NSE. They find
setups, wait for the right moment, work out your stop-loss and target, count
your charges, tell you how many shares fit your rules, and keep a record.

**What it is not:** it is not a tip service and it does not know the future.
It never tells you "this stock will go up". It never places an order on its own.

**Please know this before you start:** a SEBI study found that **7 out of 10**
people who trade intraday in shares lost money (FY 2022-23). Start in
**practice mode** (it is on by default) and stay there for weeks.

---

## 2. Words you will see

| word | what it means |
| --- | --- |
| **NSE** | National Stock Exchange of India. Open 9:15 AM to 3:30 PM, Monday to Friday, except holidays. |
| **Intraday / MIS** | Buy and sell on the same day. MIS is the "intraday" product in your broker app. |
| **Opening range** | The highest and lowest price in the first 15 minutes (9:15 to 9:30 AM). |
| **Breakout** | A 5-minute candle *closes* above the opening-range high. That is the signal to get in. |
| **Stop-loss** | The price where you sell if the trade goes wrong, so a small loss does not become a big one. |
| **SL-M order** | "Stop-loss market" order: it sells automatically when the price falls to your stop. |
| **Target** | The price where you take your profit. |
| **R** | Your risk per share (entry price minus stop-loss). A "2R target" means you aim to win 2 times what you risk. |
| **Price band / circuit** | The most a stock may move in a day (2, 5, 10 or 20 %). At the limit, trading can freeze. |
| **Square-off** | Closing your intraday trade. If you don't, your broker does it at about 3:12 to 3:25 PM and charges a fee. |
| **Charges** | Brokerage, STT, exchange fee, SEBI fee, stamp duty and GST. The tools include them in every number. |
| **Paper trading** | Practice trading with pretend money. Nothing goes to a broker. |
| **Lakh / crore** | 1 lakh = ₹1,00,000. 1 crore = ₹1,00,00,000. |

---

## 3. What you need

1. **A computer** (Windows or Mac) with internet.
2. **Claude Code**, in the Claude desktop app or a terminal. The tools must run
   on your own computer, because they download prices from the internet.
3. **Python 3** (free). Check if you have it:
   - Windows: open *Command Prompt* and type `python --version`
   - Mac: open *Terminal* and type `python3 --version`

   If you see "Python 3.8" or higher, you are ready. If not, download it from
   **python.org**. On Windows, **tick "Add Python to PATH"** on the first
   install screen.
4. **A broker account** (Zerodha, Groww, Upstox, Angel One, Dhan...): only if
   you ever go live. You do NOT need one for practice.

---

## 4. One-time setup (about 10 minutes)

**Step 1: Install the skills.** In Claude, paste your repository link and the
words "install skill":

```
https://github.com/YOUR-GITHUB-NAME/india-day-trader-skill

install skill
```

**Step 2: Make a trading folder.** Create a folder called `Trading` (for
example in Documents) and open it in Claude Code. Everything the tools save
goes into a `trader-india` folder inside it.

**Step 3: Check that it works.** Say these to Claude, one at a time:

- *"Download the NSE stock list."*
- *"What's the price of RELIANCE?"*
- *"Is NSE open today?"*

If all three answer, you are set. If the stock list fails, see section 8.

**Step 4: Set your rules.** Tell Claude your money and your limits, for example:

> *"Set my rules: budget 1 lakh, max loss ₹1,000 per trade, ₹3,000 per day,
> maximum 2 trades a day."*

The defaults are: budget ₹1,00,000, max loss ₹1,000 a trade and ₹3,000 a day,
3 trades a day, no new trades after 2:45 PM, everything closed by 3:10 PM,
no borrowed money (no leverage), and **practice mode ON**.

**Step 5: Check your rules.** Say *"Show my rules."* Read them once.

---

## 5. Your first practice day, step by step

Keep the Claude chat open on your computer during market hours.

| time (IST) | what you say to Claude | what happens |
| --- | --- | --- |
| 8:45 AM | *"Scan the market."* | Finds stocks with interesting charts from yesterday. |
| 8:50 AM | *"Any news on my watchlist?"* | Shows new headlines and NSE announcements. |
| 9:15 AM | (nothing, wait) | The market opens. The first 15 minutes make the opening range. |
| 9:35 AM | *"What's breaking out?"* | Lists stocks whose candle closed above their opening range. |
| | *"Watch DEMO and tell me when to get in."* (use the stock you picked) | Waits for a 5-minute candle to close above the range. |
| when it says TRIGGERED | *"Set my stop and target."* | Works out your stop-loss, target and charges. |
| | *"What are the odds?"* | Replays the trade 10,000 times on the last 60 days. Read the verdict. |
| | *"How many shares?"* | Sizes the trade so your loss at the stop fits your max loss, charges included. |
| | *"Check my order."* | PASS or BLOCK against your rules, with the reason. |
| | *"Place it."* then type **yes** | In practice mode, the trade is recorded at the current price. |
| right after | *"Watch my stop and target."* | Sets alerts for the stop, the target and 3:10 PM. |
| while open | *"Check my alerts every 2 minutes."* | Tells you when the stop, target or time is hit. |
| by 3:10 PM | *"Close my position."* | Sells whatever is still open, in practice. |
| after 3:30 PM | *"Show my trades today."* | Profit or loss after all charges. |

**Tips for the first days:**
- If the Time Machine says *"close to a coin flip"* or *"leans toward the
  stop"*, it is fine to skip the trade. Skipping is a decision too.
- If the risk check says **BLOCK**, read the reason. Do not change your rules
  just to make a trade pass.
- Write one line in a notebook after each trade: what you saw, what you did,
  what happened.

---

## 6. Practise for weeks before real money

Do many practice trades (dozens, over several weeks). Then ask Claude:
*"Show my trades"* for each day, and look honestly at one number: **did you make
money after charges?** If not, keep practising, or stop. There is no hurry.

---

## 7. Going live (only if you decide to)

This is your decision alone. Say *"Switch to live mode."* From then on, Claude
gives you a ticket and **you place the order yourself** in your broker app.
Claude never logs in to your broker and never places orders.

For each trade, the ticket tells you exactly what to do:

1. **Buy:** in your broker app choose the stock, **BUY**, product **Intraday
   (MIS)**, order type **Market**, the quantity from the ticket. Place it.
2. **Tell Claude the price you got:** *"It filled at 1014.20."*
3. **Stop-loss, right away:** **SELL**, product **MIS**, order type **SL-M**
   (or **SL** if your app has no SL-M), trigger price = the stop on the
   ticket, same quantity. Place it.
4. **If the target alert rings:** open your stop-loss order and **modify** it
   into a market sell. Do NOT place a second, separate sell order: if both
   sell, you end up short.
5. **By 3:10 PM:** if still open, modify the stop-loss order into a market sell.
6. **Tell Claude the selling price** so your record and today's loss limit stay right.

---

## 8. Common problems

| problem | what to do |
| --- | --- |
| "python is not recognized" (Windows) | Reinstall Python from python.org and tick "Add Python to PATH". Or use `py` instead of `python`. |
| "Could not download NSE's stock list" | Open nseindia.com, search for "EQUITY_L.csv" (securities available for trading), download it, and tell Claude where the file is. |
| "NSE often blocks scripts" for news or deals | That is NSE's website, not you. Headlines still work. For deals, download the CSV from nseindia.com and give it to Claude. |
| "Too early" | The opening range ends at 9:30 AM; the first breakout can show at 9:35 AM. Wait. |
| "NSE's 2027 holiday list is not in this tool yet" | When NSE publishes it (late December), say *"Add these NSE holidays: ..."* with the dates. |
| "No order: the max loss per trade limit allows 0 shares" | The stop is too far away for your max loss. Skip the trade, or pick a closer stop. |
| The scan is slow | Scanning about 2,000 stocks takes a few minutes. Ask for your watchlist only: *"Scan just my watchlist."* |
| A price looks wrong | The data is free and can be a few minutes late. Your broker app has the real price. |

---

## 9. Safety rules (always)

- **Never** share your broker password, PIN, OTP/TOTP or API keys with Claude
  or in any chat.
- Keep **practice mode** on until you have weeks of results after charges.
- Never borrow money (leverage) to trade.
- A stop-loss is a plan, not a guarantee: in a fast fall or at a circuit, it can
  sell lower than your stop, or not at all.
- A headline is not a reason to trade. Read the actual news or NSE filing.
- Be out of every intraday trade by **3:10 PM**.
- This is a tool, not advice. If you need advice, speak to a SEBI-registered
  adviser. Intraday profits are taxed as business income: ask a CA.
