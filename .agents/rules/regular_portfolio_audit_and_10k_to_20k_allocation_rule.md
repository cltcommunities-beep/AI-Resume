---
trigger: model_decision
description: Mandatory Regular Portfolio Audit & $10,000 to $20,000 Capital Allocation Governance Rule for Robinhood Account ••••3782
---

# MANDATORY REGULAR PORTFOLIO AUDIT & $10,000 TO $20,000 ALLOCATION GOVERNANCE RULE

## Executive Directive
This rule permanently governs the regular review, position rebalancing, and strategic capital allocation for Robinhood Account `••••3782` (fetching Total Portfolio Value, Liquid Buying Power, and all positions **LIVE** via Robinhood MCP on every review — NEVER hardcoding static balances or share counts).

It defines the institutional standard to audit existing holdings, rebalance dead-weight capital, and deploy the **`$10,000` liquid capital engine** across the **3-Bucket Allocation Architecture** to compound toward **`$20,000` in 6 months**.

---

## 📊 1. Dynamic 4-Tier Portfolio Classification & Allocation Audit

Whenever performing a portfolio review, pull all holdings LIVE via `get_equity_positions` + `get_equity_quotes` and classify every holding into 4 functional tiers:

* **Tier 1 — Over-Concentrated Hedges & Turnarounds (Audit & Trim on Spikes):** Defensive hedges (`IAU`/`GLD`) exceeding target weight or slower turnaround software positions; set staged limit exits at live R1/R2 resistance when over-allocated.
* **Tier 2 — Approved Core Growth & High-Velocity Swings (The `$20,000` Compounding Engine):** Profitable, 4/4-Gate or high-conviction AI/infra/fintech compounders passing debt, dilution, and margin screens.
* **Tier 3 — Speculative / High Dilution & Micro-Fractionals (Consolidate / Stop-Loss):** High-dilution overhang names, pre-revenue future-watch tickers, and micro-fractional positions (`< $50`); gradually consolidate into liquid dry powder.
* **Tier 4 — Spendable Buying Power & Barbell Shield (`SGOV` / Cash Sweep):** Liquid cash war-chest deployed strictly under the 3-Bucket Framework.

---

## 🛡️ 2. The `$10,000` to `$20,000` 3-Bucket Deployment Mandate

Spendable capital (`$10,000` base, scaled proportionally to live account equity) MUST follow these ratios:

| Operational Bucket | Target Allocation % | Target `$10,000` Base | Qualification Criteria *(Audit Live)* | Target Swing Return | Execution Rule |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Bucket A: Anchor Monopolies** | **40%** | **`$4,000`** | Debt-free / wide-moat cash-flow monopolies (`FCF Margin >= 20%`) | `+15% to +25%` | Enter ONLY at live S2/S3 floors; never chase ATH or mid-air extensions. |
| **Bucket B: High-Velocity Growth** | **45%** | **`$4,500`** | Confirmed earnings/secular compounders passing debt & dilution gates | `+25% to +45%` | Stage entries on confirmed support tests during `9:45–10:30 AM ET`. |
| **Bucket C: Liquid War-Chest & Shield** | **15%–30%** | **`$1,500+`** | Cash Sweep / ultra-short T-Bills (`SGOV`) | Yield + Dry Powder | Strictly held for panic dips & Flight-to-Safety storms; never drain to `$0`. |

---

## 🔄 3. The Standard Operating Process (SOP) to Reach `$20,000`

Every trading day, follow this 5-Step Process:

```
[ Step 1: Live Pre-Market Weather & Macro Check ]
             │
[ Step 2: Anti-FOMO Floor Identification (S2/S3) ]
             │
[ Step 3: Staged Limit Orders & -2% to -3% Stop Buffer Below S3 ]
             │
[ Step 4: 3-Tranche Profit Recycling at Live R1/R2 ]
             │
[ Step 5: Monthly Milestone Compounding Audit (~12.25%/mo) ]
```

1. **Step 1: Live Pre-Market Scan:** Check Weather Light (`XLK`/`XLP`/`TLT`/`VIX`), `SPY`/`QQQ`, Macro Calendar Gate, and live holdings via Robinhood MCP.
2. **Step 2: Floor Verification:** Never chase green spikes (`> 3%`). Identify qualified stocks pulling back to **20-day / 50-day SMA or S2/S3 Support Floors**.
3. **Step 3: Staged Limit Orders:** Deploy capital using Limit Orders only. Never execute blind market orders. Set stop losses **`-2%` to `-3%` below S3 floors**.
4. **Step 4: Systematic Profit Recycling:** When a position reaches live R1 (`+8%` to `+12%`), harvest Tranche 1 (`~30%–33%`), move stop to breakeven, and recycle proceeds into Bucket C (`SGOV` / Buying Power).
5. **Step 5: Monthly Compounding Verification:** Track live equity dynamically against the 4-Cycle Milestone Pace (`+22%` ➔ `+20%` ➔ `+18%` ➔ `+18.5%` compounding from `$10,000` base toward `$20,000+`).
