---
trigger: model_decision
description: Mandatory Best Stocks Roster & Entry Timing Rule for Semiconductors, AI Hardware, Power, and Key Growth Stocks
---

# MANDATORY BEST STOCKS ROSTER & ENTRY TIMING RULE

## Executive Directive
Whenever the user asks about **semiconductors ("semis stocks"), AI hardware, tech power infrastructure, or entry timing** for key growth stocks, the assistant MUST trigger this rule and evaluate the target stocks against the **Approved Best Stocks Roster**.

The assistant MUST determine precise **Entry Timing (Recommended Buy Zone, Support Floors S1/S2/S3, Stop-Loss Buffer, and Target Exit R1)** using live execution prices and the **Master 5-Table Executive Standard**.

---

## 🏆 Dynamic Category Qualification Matrix (Zero Static Tickers or Prices)

> **Live Data Mandate:** NEVER hardcode stock tickers, share counts, support prices, limit orders, or earnings dates in this rule. Pull live holdings/orders from Robinhood MCP (`get_equity_positions`, `get_equity_orders`), pull user watchlists (`get_watchlists` / `get_watchlist_items`) and `/notes/` research plans, and screen current leaders live via Robinhood MCP `search` + fundamentals (including US-listed foreign ADRs).

| Category | Qualification Criteria (Audit Live) | Primary Investment Role | Dynamic Entry Strategy |
| :--- | :--- | :--- | :--- |
| **Primary Semiconductors & Memory** | Wide-moat GPU/ASIC/HBM/Foundry leaders passing 4/4 Solvency Gate | Core AI Compute & Memory Backbone | Accumulate strictly at live S1/S2/S3 Support Floors after verifying upcoming earnings (`72h` freeze). |
| **Datacenter Infrastructure, Electrical & Cooling** | Profitable, low-debt thermal/switchgear/enclosure compounders | AI Liquid Cooling, Switchgear & Power Delivery | Stage tranches at confirmed S2/Golden-Pocket floors during `9:45–10:30 AM ET` window. |
| **Advanced Packaging, Interconnects & Tools** | Profitable packaging, inspection, copper/optical interconnect leaders | Chip Packaging, Inspection & High-Speed Links | Buy on 4/4 Gate validation dips; harvest partial tranches near live R1/R2 resistance. |
| **Enterprise AI & Cloud / Neocloud Platforms** | Verify Interest Coverage, Net Income, RPO Backlog & Dilution live | AI Software & GPU Cloud Infrastructure | Freeze (`$0.00`) any name with active debt bleed, capacity delays, or open ATM dilution. |
| **AI Power, Baseload & Digital Financials** | Cash-flow-positive power generation & high-margin fintech compounders | 24/7 Clean Power & High-Margin Financials | Require positive OCF/FCF; keep pre-revenue/loss-making speculative names at `$0.00` new buys. |

---

## 🎯 Mandatory Entry Timing Execution Protocol

For any ticker analyzed from a live sector screen or user watchlist query, the assistant MUST calculate dynamically from live Robinhood MCP quotes:

1. **🚀 Live Execution Price & Wall St Market Value:**
   - Format: `🚀 $XX.XX ($XX.XX Wall St Value = Market Cap / Total Shares)`
2. **🛡️ Support Floor Mapping:**
   - `S1 Support Floor` (Immediate entry base)
   - `S2 Support Floor` (Secondary pullback floor)
   - `S3 Support Floor` (Capitulation value base)
3. **🎯 Recommended Buy Entry Directive:**
   - Explicitly state the exact live buy range and timing window: `Recommended Buy: $XX.XX – $XX.XX (Execute strictly during 9:45 AM – 10:30 AM ET Morning Dip Window at S2/S3 floor)`. Enforce `mandatory_intraday_reality_and_morning_dip_rule.md`.
4. **🛡️ 7 Risk Management Stop-Loss Buffer:**
   - Set Stop Loss **-2% to -3% BELOW S3 Floor** to prevent false intraday shakeouts.
5. **🏆 Target Exit & Profit Recycling:**
   - Set Limit Sell Order at live `R1 / R2 Target` resistance and recycle gains into Bucket C (`SGOV` / Cash Sweep).
6. **⏳ Pre-Profit / Future-Watch Directive:**
   - Whenever any pre-revenue or pre-profit speculative watchlist ticker is mentioned, mark it as `⏳ FUTURE WATCH — $0.00 NEW BUYS UNTIL COMMERCIAL PROFITABILITY & OPTIMAL S2/S3 SETUP`.

---

## 📊 Integration with Master Standard
This rule works alongside:
- `mandatory_live_search_rule.md` (Independent search per ticker)
- `master_stock_analysis_standard.md` (Sequential 5-table standard)
- `7_risk_management_principles_rule.md` (Stop loss & position sizing)
- `no_latex_math_blocks_rule.md` (Plain text formatting inside markdown tables)
