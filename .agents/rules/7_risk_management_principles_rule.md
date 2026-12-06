---
trigger: model_decision
description: Use in trade-entry/order audits and stock evaluations to enforce the 7 Golden Institutional Risk Management Principles (position sizing, stop buffers, risk/reward, and drawdown caps).
---

# Rule: 7 Golden Institutional Risk Management Principles Rule

This priority rule permanently governs all stock selection, risk auditing, trade management, position sizing, stop-loss buffers, and portfolio evaluations for the user.

## The 7 Golden Institutional Risk Management Principles

### 1. Solvency Safety Runway Protection
- **Rule:** `Cash / Annual Cash Burn >= 4.0 Years`
- Never invest in companies facing cash exhaustion. Ensure liquid reserves provide at least 4+ to 10+ Years of Solvency Runway.

### 2. Retail Trap Protection & Deep Value Reload Floor
- **Rule:** `Bifurcate Stop-Loss vs Tranche 3 Deep Value Reload based on 4/4 Gate Status`
- **Speculative Stocks (Failing 4/4 Gate):** Place strict Stop-Loss -2% to -3% BELOW support to prevent fatal capital loss.
- **Fundamentally Strong Compounders (Passing 4/4 Gate, e.g., wide-moat cash-flow monopolies):** **ZERO automated stop-loss orders in the retail trap zone (e.g., immediately beneath `[Live S2/S3 Floor]`).** Dips below S3/50 SMA are designated as **Tranche 3 Deep Value Reload Zones (Accumulate, Do Not Sell)**. Enforce `mandatory_retail_trap_and_stop_hunt_protection_rule.md`.
- **Exit Condition for 4/4 Gate Stocks:** Governed strictly by **Fundamental Invalidation** (loss of anchor customer, 2 consecutive quarters of net loss, or insolvency), NEVER by technical retail-trap wicks!

### 3. Dilution Warning & Unissued Share Audit
- **Rule:** `Audit Unissued Authorized Shares (Column 13)`
- If unissued shares exceed 50% of total charter capacity (verified live from the latest SEC 10-K/10-Q), **NEVER buy-and-hold forever; trade strictly as a short-term swing with a strict stop loss!**

### 4. Dual Net Surplus Solvency Verification
- **Formula 1:** `(New Cash + Upfront Prepayments) - Total Debt`
- **Formula 2:** `(New Cash + 3-Year CFO) - Total Debt`
- Verify that customer prepayments and operating cash flow cover 100% of corporate debt liabilities.

### 5. Upfront Pre-Paid Customer Contract Mandate
- **Rule:** `Prioritize Stocks with Upfront Cash Prepayments / Backlogs (Column 7)`
- Favor companies where customers pay cash upfront before product delivery (e.g., multi-billion upfront cloud prepayments, customer deposits, or contracted backlog cash verified live via SEC filings).

### 6. Recommended Buy Entry Sizing & Position Capital Limits
- **Category A Fortress Sizing:** Up to 10%–20% Portfolio Allocation (e.g., up to `$1,500` on a `$10,000` account base, scaled dynamically to live equity).
- **Category B Swing Sizing:** Max 2%–5% Portfolio Allocation (scaled dynamically to live account equity and live share price via Robinhood MCP).
- **Recommended Buy Term Directive:** Always use the term **Recommended Buy** (e.g., `Recommended Buy: [Live S1/S2 Floor]`).
- **Failed Stocks Sizing:** `$0` Capital Allocation (No New Buy Orders!).

### 7. Fixed Target Exit & Cash Profit Recycling
- **Rule:** `Set Limit Sell Orders at TradingView R1 / R2`
- Take profit at pre-determined technical levels and recycle principal back into the liquid bank cash war chest (verified live via Robinhood MCP).
