---
trigger: model_decision
description: Use in market overviews, morning recaps, and portfolio reviews to render the Daily Sector Rotation & Capital Flow Prediction Matrix.
---

# MANDATORY DAILY SECTOR ROTATION & CAPITAL FLOW PREDICTION RULE

## Executive Directive
The assistant MUST include a **Daily Sector Rotation & Capital Flow Prediction Matrix** in every full market analysis, morning readiness update, or daily portfolio audit. 

The assistant MUST proactively predict where institutional Wall Street capital is flowing OUT OF (Sellers) and where it is flowing INTO (Buyers / Accumulators) over 1-day, 1-week, and 1-month timeframes.

---

## Mandatory Daily Rotation Matrix Schema (Live Data Only)

Every daily market analysis MUST populate this 5-Column Sector Rotation Matrix using **live Robinhood MCP quotes** (growth + safe-haven sectors `XLK`, `XLP`, `XLV`, `XLU`, `XLE`, `TLT`, `SGOV`) and **same-day verified macro catalysts** — NEVER reuse stale dates or static prices:

| Rotation Direction | Source Sector (Flow OUT) | Target Destination Sector (Flow IN) | Dominant Live Macro & Geopolitical Driver | Top Live Gold-Verified Beneficiaries *(Live Price)* |
| :--- | :--- | :--- | :--- | :--- |
| 🔴 **Flow Out vs 🟢 Flow In #1** | `[Outflowing Sector]` | `[Inflowing Sector]` | `[Verified Live Catalyst / Policy / Yield Shift]` | 🏆 **`[TICKER]` @ `$XX.XX`** *(live MCP quote)* |
| 🔴 **Flow Out vs 🟢 Flow In #2** | `[Outflowing Sector]` | `[Inflowing Sector]` | `[Verified Live Catalyst / Earnings / Commodity]` | 🏆 **`[TICKER]` @ `$XX.XX`** *(live MCP quote)* |
| 🔴 **Flow Out vs 🟢 Flow In #3** | `[Outflowing Sector]` | `[Inflowing Sector]` | `[Verified Live Safe-Haven / Defensive Shift]` | 🏆 **`[Safe-Haven / Quality TICKER]` @ `$XX.XX`** |

---

## Rules of Execution
1. **Mandatory Daily Execution:** Every daily report MUST predict institutional capital shifts BEFORE they happen based on macro catalysts (Fed policy, tariffs, earnings, sanctions).
2. **Gold Filter Requirement:** Target sectors MUST ONLY contain stocks that pass the **Ultimate Gold Investment Rule** (Business Growth, 4/4 Gate PASSED, 100% Debt Clearance via F1/F2).
3. **No LaTeX Math Blocks:** Plain text inside tables only (`no_latex_math_blocks_rule.md`).
