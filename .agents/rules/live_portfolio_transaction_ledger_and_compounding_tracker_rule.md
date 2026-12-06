---
trigger: model_decision
description: Mandatory Live Portfolio Transaction Ledger & $10,000 to $20,000 Milestone Compounding Engine Rule for Account ••••3782
---

# MANDATORY LIVE PORTFOLIO TRANSACTION LEDGER & $10,000 TO $20,000 COMPOUNDING TRACKER

## Executive Directive
This rule permanently governs the live transaction audit workflow and compounding milestone tracker for Robinhood Account `••••3782`.

> **Zero Static Ledger Data Mandate:** NEVER store hardcoded share counts, historical execution rows, cash balances, or spot prices inside this rule file. On every trade audit or review, fetch real-time balances, positions, and order history LIVE via Robinhood MCP (`get_portfolio`, `get_equity_positions`, `get_equity_orders`, `get_realized_pnl`, `get_pnl_trade_history`) and compute progress toward the **`$10,000` ➔ `$20,000` Compounding Target** dynamically.

---

## 🎯 The `$10,000` ➔ `$20,000` Compounding Milestone Progress Tracker (Populate Live)

```
┌────────────────────────────────────────────────────────────────────────┐
│               $10,000 TO $20,000 COMPOUNDING METER                     │
├─────────────────────────┬──────────────────────────┬───────────────────┤
│ Starting Capital Base   │ Liquid Buying Power      │ Active Equity     │
│ $10,000.00              │ [Live MCP Buying Power]  │ [Live MCP Equity] │
├─────────────────────────┼──────────────────────────┼───────────────────┤
│ Active Cycle Milestone  │ Target Milestone Amount  │ Target Pace       │
│ [Current Cycle 1–4]     │ [Cycle Target $]         │ ~12.25% / Month   │
├─────────────────────────┼──────────────────────────┼───────────────────┤
│ Final Target Goal       │ Target Return            │ Cash Shield Min   │
│ $20,000.00              │ +100.0%                  │ >= 15% ($1,500+)  │
└─────────────────────────┴──────────────────────────┴───────────────────┘
```

---

## 📜 Live Transaction Ledger Output Schema (Fetch via `get_equity_orders`)

| Date & Timestamp | Ticker | Side | Order Type | Shares | Exec Price | Total Capital | Strategy & Compounding Objective | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `[Live MCP Order]` | `[TICKER]` | `BUY/SELL` | `Limit/Stop` | `[Qty]` | `$XX.XX` | `$X,XXX.XX` | `[Bucket A/B/C objective & catalyst]` | `[Live State]` |

---

## 🏗️ The 3-Bucket Capital Allocation Schema (`$10,000` Base — Populate Live)

* **Bucket A — Anchor Monopolies (`40%` Target):** Debt-free / wide-moat compounders passing 4/4 Solvency Gate (classify live holdings via MCP).
* **Bucket B — High-Velocity Growth Swings (`45%` Target):** Staged earnings/secular compounders with confirmed support floors and low dilution risk.
* **Bucket C — Liquid War-Chest & Barbell Shield (`15%–30%` Target):** Cash Sweep / ultra-short T-Bills (`SGOV`), expanding during Flight-to-Safety regimes.

---

## 🎯 Standard 3-Tranche Profit Recycling Directive (Applies to Any Core Swing)

For every active core swing position pulled from `get_equity_positions`:
* **Tranche 1 (`~33%` at Live `R1` Resistance):** Harvest initial gain; raise stop to breakeven.
* **Tranche 2 (`~33%` at Live `R2` / Prior Swing High):** Bank second profit tranche; trail stop to protect gains.
* **Tranche 3 (`~34%` Runner toward Live Wall St Target):** Ride structural trend while recycling Tranche 1–2 cash straight back into Bucket C (`SGOV` / Buying Power).

---

## 🔄 Mandatory Transaction Logging Protocol

For every transaction review:
1. **Never Execute Market Orders on Entries:** Always use Limit Orders at live S2/S3 support floors during confirmed windows (`9:45–10:30 AM ET`).
2. **Live Broker Pull First:** Pull filled and open orders dynamically via `get_equity_orders` — never trust cached trade history.
3. **Compounding Delta Calculation:** Compute live progress toward the active Cycle Target and Final `$20,000` Target from live `total_value` and `get_realized_pnl`.
4. **Enforce `15%+` Dry Powder:** Flag immediately whenever spendable cash / `SGOV` drops below `15%` (`$1,500` on `$10,000` base).
