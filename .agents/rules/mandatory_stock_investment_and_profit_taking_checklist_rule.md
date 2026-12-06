---
trigger: model_decision
description: ON-DEMAND ONLY — Stock Investment and Profit-Taking Checklist Rule (7-Section Lifecycle Framework + 5-Stage PASS/WARNING/FAIL Workflow: Market, Company, Technical, Risk, Profit Filters). Run STRICTLY when the user explicitly requests the "Stock investment and profit-taking checklist" (or passes --checklist). NEVER run by default on regular charts, market updates, or routine checks.
---

# 📋 ON-DEMAND RULE: STOCK INVESTMENT AND PROFIT-TAKING CHECKLIST

## 🛑 Executive Directive (STRICTLY ON-DEMAND — NOT A DEFAULT RULE)
* **On-Demand Activation Only:** This rule and its 5-Stage Chart Engine overlay (`include_investment_checklist=True` / `--checklist`) are **NOT default rules**. Execute this checklist **ONLY when the user explicitly asks to run the `"Stock investment and profit-taking checklist"`** (e.g., *"run the Stock investment and profit-taking checklist on [TICKER]"*, *"check [TICKER] with the profit-taking checklist"*).
* **Skip by Default:** **NEVER** run or render this checklist by default on standard `[TICKER] Trading chart` requests, daily market updates, quick price/news checks, or routine portfolio reviews.
* **Purpose When Requested:** To invest in a stock and take profit consistently, follow this master checklist **before buying, while holding, and before selling**. The goal is to **protect capital first and look for profitable opportunities second**.

**Core Mandate (When Invoked):** Never buy a stock based only on a chart pattern. A good company, a favorable market, a confirmed entry, and a predefined exit plan must work together. When requested in the stock charting system, keep the **5 Workflow Stages** separate, with each stage producing an independent **`PASS` / `WARNING` / `FAIL`** result.

---

## 🏛️ The 7-Section Master Lifecycle Checklist

### 1. 🌐 Market and Sector Analysis (Before Buying)
* Is the overall market trending bullish, bearish, or sideways?
* Is `SPY` / `QQQ` above or below its important moving averages (`20-SMA`, `50-SMA`, `200-SMA`)?
* Is the stock's sector performing better than the overall market?
* Are interest rates (`10Y` yield), inflation (`CPI` / `PPI` / `Core PCE`), or economic news (`VIX`) creating risks?
* Is there a major market event coming up (`FOMC`, `NFP`, `CPI`, `OpEx` inside `72h / 14d`)?

### 2. 🏢 Company Fundamental Analysis (Before Buying)
* Year-over-year (`YoY`) revenue growth is positive.
* `EPS` (earnings per share) growth is positive.
* Profit margins are stable or improving.
* Free cash flow (`FCF`) is healthy.
* Company debt is manageable (zero distressed bond yields or active `ATM` dilution traps).
* New products, innovation, or business expansion support future growth.
* Insider transactions and institutional / Wall Street ownership have been reviewed.
* Valuation (`P/E`, `P/B`, `Wall St Market Value = Market Cap / Shares Outstanding`) is reasonable compared with competitors.
* The company's next earnings date is known.

### 3. 📈 Technical Analysis — Finding the Entry (Before Buying)
* Identify the overall trend across Daily, Weekly, and Monthly timeframes: `UPTREND`, `DOWNTREND`, or `SIDEWAYS`.
* Check support (`S1`, `S2`, `S3`) and resistance (`R1`, `R2`) levels.
* Check `20-`, `50-`, and `200-day` moving averages.
* Check `RSI-14` and `MACD (12, 26, 9)` momentum.
* Check trading volume (`RVOL`) for institutional confirmation.
* Look for chart patterns (`Cup and Handle`, `Bull Flag`, `Double Bottom`, `Triangles`, etc. across the `70-Pattern` catalog).
* Check Fibonacci retracement levels (`0.382`, `0.500`, `0.618` Golden Pocket).
* Review liquidity and Level-2 order-book conditions (`Buyers Waiting` vs. `Sellers Waiting` walls) where available.
* **Wait for price confirmation (`Confirmed Breakout` or verified support bounce) rather than buying just because a `Forming` pattern appears.**

### 4. 🛡️ Risk Management — Before Buying
* Decide the exact **Entry Price**.
* Decide the **Invalidation Price** that proves the trade idea wrong.
* Set the **Stop-Loss** or exit condition before entering.
* Decide the **Maximum Dollar Risk** you are willing to lose (e.g., `1%` of portfolio equity).
* Calculate the exact position size using the plain-text formula (`no_latex_math_blocks_rule.md`):
  * `Number of Shares = Maximum Dollar Risk / (Entry Price - Stop Price)`
  * *Illustrative Example:* Confirmed Entry Price with a `-5%` Stop-Loss (`Risk per Share = 5% of Entry Price`) and Maximum Planned Loss of `$50` (`1%` risk budget) ➔ `Number of Shares = $50 / (Entry Price - Stop Price)`.
* Check that potential reward is at least **twice the potential loss (`Reward/Risk >= 2.0x`)**, where practical.
* Avoid putting too much of the portfolio into one stock (`<= 15%` single-stock cap).
* Avoid chasing a stock just because it is rapidly spiking mid-air above moving averages.

### 5. 🎯 Profit-Taking Strategy (Defined Before Entering)
Decide the exit strategy **before** entering the trade:
* Identify the next overhead resistance level (`R1` / L2 Ask Wall).
* Set **Target 1 (First Profit Target):** Consider taking partial profit (`20%–33%`) at `1R` or `2R` (where `R = Entry Price - Stop Price`) or first resistance.
* Set **Target 2 (Second Profit Target):** Next major resistance level (`R2` / `2R–3R+`).
* Use a **Trailing Stop** (or move stop to breakeven after Target 1 hits) to protect remaining gains.
* Exit immediately if the original investment thesis or support floor becomes invalid.
* **Never let a profitable trade turn into a major loss because you waited too long.**

| Illustrative Trade & Profit Plan (`%`-Based Framework) | Relative Level | Action Rule |
| :--- | :---: | :--- |
| **Entry Price** | `Entry Price (0%)` | Confirmed setup entry |
| **Stop-Loss / Invalidation** | `-5% Stop (-1R)` | Below `-5%` (`-1R`), planned trade is invalidated — exit |
| **Target 1 (`+2R` Partial Profit)** | `+10% Target (+2R)` | At `+10%`, consider selling part of the position & moving stop to breakeven |
| **Target 2 (`+3R` Next Resistance)** | `+15% Target (+3R)` | At `+15%`, consider taking more profit & trailing stop on runner |

### 6. 🔍 Monitor the Investment (While Holding)
* Has the company's business outlook changed?
* Are earnings expectations improving or deteriorating?
* Is institutional buying or selling changing?
* Is the stock holding or losing important support (`S1 / S2 / S3`)?
* Has new negative news changed the original thesis?
* Is there a better risk-adjusted opportunity (or `SGOV` safe shield need) for the capital?

### 7. 📝 Post-Trade Review (Before & After Selling)
* Record the exact entry and exit prices.
* Record the reason for entering and the reason for exiting.
* Calculate actual profit or loss after fees.
* Identify whether you followed your original plan (`Entry`, `Stop`, `Target 1`, `Target 2`).
* Record what to improve next time.

---

## ⚙️ Mandatory 5-Stage Chart Engine Workflow (`PASS` / `WARNING` / `FAIL`)
Every Trading Chart (`<agent-embed>`) and stock evaluation must evaluate these **5 Separate Stages** independently:
1. **Stage 1 — Market Filter (`PASS / WARNING / FAIL`):** Is the overall market supportive (`SPY`/`QQQ` trend, `VIX`, rates, sector rotation, calendar gate)?
2. **Stage 2 — Company Filter (`PASS / WARNING / FAIL`):** Is the business financially strong and growing (earnings beats, positive P/E & FCF, manageable debt, analyst/institutional backing, known earnings date)?
3. **Stage 3 — Technical Filter (`PASS / WARNING / FAIL`):** Is there a confirmed entry setup with volume (`RVOL`), `RSI`/`MACD`, Fibonacci/SMA support, L2 liquidity, and confirmed price action (never an unconfirmed pattern alone)?
4. **Stage 4 — Risk Filter (`PASS / WARNING / FAIL`):** Is the position size calculated via `Shares = Max Dollar Risk / (Entry - Stop)`, `Reward/Risk >= 2.0x`, single-stock weight `<= 15%`, and free from mid-air chasing?
5. **Stage 5 — Profit Filter (`PASS / WARNING / FAIL`):** Are predefined `Target 1 (1R/2R / R1)`, `Target 2 (R2)`, `Stop-Loss / Invalidation`, and trailing-stop rules mapped before entry?
