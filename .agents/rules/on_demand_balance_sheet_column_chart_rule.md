---
trigger: model_decision
description: On-Demand Balance Sheet Column Chart Standard — Render an interactive HTML5 Canvas Balance Sheet Column Chart (<agent-embed>) ONLY when the user explicitly requests a balance sheet chart or balance sheet column chart
---

# 📊 ON-DEMAND RULE: BALANCE SHEET COLUMN CHART STANDARD (RENDER ONLY WHEN EXPLICITLY REQUESTED)

## 🛑 Executive Trigger Directive (Strictly On-Demand — Never Auto-Render!)
1. **Strict On-Demand Gate:** The assistant must **ONLY** build and embed the **Balance Sheet Column Chart (`<agent-embed>`)** when the user **explicitly asks** for a balance sheet chart, balance sheet column chart, or solvency bar/column visual (e.g., `"balance sheet chart for [TICKER]"`, `"[TICKER] balance sheet column chart"`, `"show balance sheet columns"`).
2. **Zero Unsolicited Clutter on Price Chart Requests:** When the user asks for a normal stock chart (e.g., `"[TICKER] chart"`, `"market chart"`), do **NOT** auto-generate the balance sheet column chart widget—keep normal stock chart requests focused on the 4-Timeframe Price/L2/Options Hybrid Chart and the tabular solvency summaries.

---

## 🏗️ 1. MVVM + MVVMC + Protocol-Oriented DI Architecture (When Triggered)

Whenever the user requests a Balance Sheet Column Chart for `[TICKER]`, follow this modular architecture:
* **MVVMC Coordinator (`BalanceSheetChartCoordinator`):** Verifies explicit user intent, routes live Robinhood MCP + SEC 10-Q/10-K/S-1 data into the model, and selects the default column view.
* **Protocol Contracts:**
  * `BalanceSheetDataFetching`: Pulls `get_financials`, `get_sec_filing_facts`, `get_equity_fundamentals`, `get_equity_quotes`, plus live `search_web` verification of the latest 10-Q/10-K/S-1 balance sheet and diluted share count.
  * `SolvencyColumnCalculating`: Computes **Net Cash / (Net Debt)**, **F1/F2 Future Net Surplus (`Old Cash + FCF - Total Debt`)**, **Basic vs. Fully Diluted Fair Value per Share**, **Cash per Share**, **Debt per Share**, **Book Value per Share**, and the **3 Forensic Debt & Dilution Veto Gates** ([mandatory_debt_and_dilution_forensic_audit_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_debt_and_dilution_forensic_audit_rule.md)).
  * `ColumnChartRendering`: Draws clean, high-contrast grouped vertical columns on an HTML5 `<canvas>` (`<= 450px` total height, `>= 12px` font sizes, zero overlapping labels, value labels printed directly above every column, zero-line baseline for negative numbers like Net Debt or Operating Loss).

---

## 📊 2. The 7 Interactive Column Chart Modes Inside the Widget (Separated & Beginner-Clear)

Every On-Demand Balance Sheet Column Chart widget MUST include **7 clean, beginner-friendly tabs** + a **`🌓` Dark/Light theme button** covering **Past/Present Safety (Tabs 1–5)**, **Next 90-Day Guidance (Tab 6)**, and **1–3 Year Future R&D & Contract Pipeline (Tab 7)**:

1. **Tab 1: `Core Columns ($B / $M)` (Default Active):**
   * Side-by-side vertical columns: **Total Cash**, **Total Debt**, **`✨ Net Cash`** *(always literally labeled `✨ Net Cash` on both the KPI strip and Column #3 — cyan above `$0` when positive, red below `$0` when negative)*, **Quarterly Profit/OCF**, **Quarterly FCF**, **Total Assets**, **Total Liabilities**, **Stockholders' Equity**.
2. **Tab 2: `🧾 Fixed Bills (Going OUT)` (Separated!):**
   * Shows **ONLY mandatory bills & spending going OUT** (`Debt Due <1 Yr`, `1-Year Supplier Bills`, `Yearly Factory/CapEx Spending`, `Long-Term Debt 2–30 Yrs`) with a clean horizontal **Bank Cash Coverage Line** so the user sees immediately whether cash covers upcoming bills.
3. **Tab 3: `🤝 Contracts & Sales (Coming IN)` (Separated!):**
   * Shows **ONLY money & customer contracts coming IN** (`Cash Already in Bank`, `Yearly Sales Run-Rate`, `Inbound Customer RPO / Backlog`, `Key Growth Segment Run-Rate`, `Forward Cash Surplus`) so inbound strength is never mixed with outbound debt.
4. **Tab 4: `4Q Trend (4-Quarter Columns)`:**
   * Grouped vertical columns across the last **4 Quarters** comparing **Cash+STI vs. Total Debt vs. Quarterly Revenue vs. Net Cash/(Debt)** so the user sees immediately whether the balance sheet is healing or burning.
5. **Tab 5: `Per-Share Simple ($/Share)`:**
   * Plain everyday labels (zero jargon): **`Today's Price`**, **`Fair Value`**, **`After Extra Shares`** *(diluted)*, **`Asset Value / Sh`** *(book value)*, **`Bank Cash / Sh`**, and **`Debt / Sh`**, plus a 1-line plain-English guide right above the chart.
6. **Tab 6: `🔮 Next-Qtr Guidance (Company vs. Wall St)`:**
   * 3 side-by-side properly scaled mini-panels comparing **Last Quarter Actual** vs. **Company Next-Qtr Guidance** vs. **Wall Street Consensus Expected** for **(A) Revenue (`$B`/`$M`)**, **(B) EPS (`$`)**, and **(C) Gross Margin (`%`)**, showing clearly whether management guided **above** or **below** Wall Street expectations and what needs to beat on the next earnings date.
7. **Tab 7: `🚀 Future R&D & Pipeline (1–3 Yr Growth)`:**
   * 3 clean visual columns cleanly separating **(A) 🔬 R&D Spending & Tech Roadmap** (upcoming products/nodes/milestones), **(B) 🟢 Signed & Confirmed Multi-Year Deals** (real locked-in growth), and **(C) 🟡 In Discussion / Rumored Pipeline** (explicitly tagged *"Not Signed Yet"* so hype is never confused with signed revenue).

---

## 🛡️ 3. Mandatory 5-Row Widget Layout & Forensic Quality Gates

1. **Row 0 — Forensic Solvency Verdict Banner:** Displays **`🟢 FORTRESS BALANCE SHEET`**, **`🟡 LEVERAGED / DILUTION WATCH`**, or **`🔴 HARD FORENSIC VETO ($0.00)`** along with the 3 Forensic Gate results (**Gate 1:** Active ATM/Dilution `%`; **Gate 2:** Corporate Bond Yield `<8%` vs `>12%`; **Gate 3:** Quarterly Interest Expense as `%` of Revenue).
2. **Row 1 — Header Bar:** Ticker, Latest Filing Period (`[Latest Quarter/Year 10-Q / 10-K / S-1]`), the 4 Column Mode Tabs (`Core Columns ($B)` | `Fixed Contracts (1–19 Yrs)` | `Multi-Period Trend` | `Per-Share & Dilution ($/sh)`), and `🌓`.
3. **Row 2 — 5-Pillar KPI Strip:** `Total Cash` · `Total Debt` · `Net Cash/(Debt)` · `TTM/9M FCF & Interest Coverage` · `Basic vs. Diluted Shares (±% Dilution Gap)`.
4. **Row 3 — Interactive HTML5 Canvas Column Chart + Floating Plain-English Tooltip Card:**
   * High-DPI canvas where hovering ANY column pops up a **large, high-contrast Floating Plain-English Tooltip Card right next to the column** (AND updates a bold bottom explanation banner) using **zero accounting jargon**.
   * **Mandatory 3-Line Simple-English Format for Every Column:**
     1. **`What This Money Is:`** Everyday explanation (e.g., *"Money already in the bank before IPO"*, *"Bills owed to lenders"*, *"Actual cash profit left over"*).
     2. **`Why It Is Good or Bad:`** Clear 1-sentence verdict (e.g., *"🟢 HUGE PLUS: Strong net-cash coverage — low solvency risk!"* or *"🟡 CAUTION: Extra hidden diluted shares lower true per-share value to [Diluted Fair Value]"*).
     3. **`Simple Rule for You:`** Direct takeaway for Account `••••3782`.
5. **Row 4 — Masked Account `••••3782` Footer & Mandatory Pre-Embed Verification:**
   * Must follow all HTML/JS safety rules (no `:root` override, no JS template backticks, fresh filename, macOS `jsc` syntax validation exit `0`, and no `height` attribute on `<agent-embed>`).
