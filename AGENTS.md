# 🏛️ PROJECT MASTER BRIEFING & TASK-WISE ROUTER (AGENTS.md)

## 🎯 Executive Mission
This workspace governs **Robinhood Account `••••3782` (`868333782`)** and its **$10,000 to $20,000 Capital Compounding Engine**, paired with live **Robinhood MCP**, **web macro/wire audits**, and an **MVVMC Task-Wise Rule Router** so zero always-on budget overflow or cross-stock template leakage ever occurs.

---

## 📌 1. Persistent Account Identity, Privacy & 3-Bucket Capital Framework
* **Primary Margin Account:** `••••3782` (pass unmasked `868333782` to Robinhood MCP tools; **ALWAYS** display masked `••••3782` in prose/charts).
* **Secondary Agentic Cash Account:** `••••6246` ("Agentic").
* **Zero Hardcoded Balances, Prices, or Static Stock Rosters:** **NEVER** store static share counts, cash figures, spot prices, or frozen stock ticker rosters inside `AGENTS.md` or rule files. Always fetch live holdings/cash/orders/quotes via Robinhood MCP AND verify global sector leaders & US-listed foreign ADRs live via Robinhood MCP `search` + web search in the active turn.
* **The 3-Bucket Allocation Framework:**
  * **Bucket A — Anchor Monopolies (`40%`):** Debt-free / wide-moat structural compounders (`FCF Margin >= 20%`, classified live from MCP holdings/screens).
  * **Bucket B — High-Velocity Growth Swings (`45%`):** Tactically staged swing compounders passing live solvency, interest-coverage, and anti-dilution gates.
  * **Bucket C — Liquid War-Chest & Barbell Shield (`15%–30%` Safe End):** Robinhood Cash Sweep / ultra-short `SGOV` (zero duration seesaw drop), expanding to `25%–35%` during Flight-to-Safety storms.

---

## 🔄 2. Daily Standard Operating Procedure (Clock Discipline)
1. **8:00 AM – 9:30 AM ET (Pre-Market Macro & News Audit):** Audit Weather Light, `10Y`/VIX/Credit Spreads, Macro Calendar Gate, and 3 orthogonal web searches. Zero chasing thin pre-market pops into ask walls.
2. **9:30 AM – 9:45 AM ET (Strict Opening Trap Ban):** Observe only. Zero market buys, zero opening-spike chases, zero panic selling into opening 1m stop-hunts.
3. **9:45 AM – 10:30 AM ET (Confirmed Setup Morning Window):** Only stage/execute after confirmed support hold + expanding regular volume. **No confirmation = No trade (`$0.00`).**
4. **10:30 AM – 3:30 PM ET (Hard New-Entry Cutoff):** Do not initiate fresh dip chases after `10:30 AM ET`. Monitor open GTC limits (`S2`/Golden Pocket).
5. **3:30 PM – 4:00 PM ET (Power Hour Harvest):** Review R1/R2 limit sells and profit recycling into Bucket C / `SGOV` Shield.

---

## 🚦 3. Mandatory Output Contract (All Stock / Market / Portfolio Responses)
Every market-related reply **MUST** follow the **Tier 0 Always-On Capital Shield** (`< 15,000` tokens total, always fitting inside the `20,000`-token system budget):
* 🌦️ **Start with Current Market Situation & Beginner Weather Box + `🌧️ Market Drop Risk %` + Always-On `🟢` Green Points (Present Situation ➔ Future Prediction across ALL Regimes — NOT only Flight-to-Safety):** [mandatory_flight_to_safety_rotation_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_flight_to_safety_rotation_rule.md) (Weather Light + live 7-Pillar `🌧️ Market Drop Risk %` + 5-bullet `🟢` Green Points predicting **Today**, **Next 1–2 Weeks**, & **Next 1–4 Months** across Sunny, Chop, Correction, Bear, Rates, Geopolitics, & L2 Order Flow) + [mandatory_barbell_bond_and_liquidity_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_barbell_bond_and_liquidity_rule.md) (`SGOV` vs. `TLT` Seesaw & Liquidity Drains) + [mandatory_macro_calendar_gate_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_macro_calendar_gate_rule.md) (`72h / 14d` Economic Calendar Table).
* ⚖️ **Apply Fair Decision Split Verdict & Clean Formatting:** [mandatory_fair_decision_always_needed_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_fair_decision_always_needed_rule.md) (live Robinhood MCP first, unbiased Why Yes vs. Why No, Split Verdict `Existing Shares` vs. `New Cash`, plain text only — **ZERO LaTeX `$$` blocks**, backticked `$` prices, masked `••••3782`).
* 🟢 **Close with Green / Red Execution Bullets:** State `Live Price` right beside `Wall St Market Value` (`Market Cap / Shares Outstanding`, diluted if `> 3%`).
* 🧸 **End with 3-Bullet Kid-Level 30-Second Story:** [mandatory_kid_level_plain_english_explainer_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_kid_level_plain_english_explainer_rule.md).
* 💬 **Free Discussion Override (`"let's discuss"` = `≥ 1 Hour`):** Whenever the user says `"let's discuss"` / `"lets discuss"`, pause heavy Tier-0 report templates (Weather Boxes, Calendar tables, Kid Summaries) and stay in clean conversational mode for **at least 1 hour** (and while the discussion stays active) until the user asks to resume rules or requests a formal audit: [free_discussion_mode_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/free_discussion_mode_rule.md).
* 🙏 **Swami Saranam Greeting (`"swami"`):** Whenever the user says `"swami"` (case-insensitive, standalone or inside any message), ALWAYS respond with **"Swami Saranam"** (keep standalone greetings clean without heavy trading templates): [swami_saranam_greeting_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/swami_saranam_greeting_rule.md).

---

## 🧭 4. MVVMC Task-Wise Router (On-Demand Progressive Disclosure)
Heavy procedures are modularized into **6 Task Skills** under `.agents/skills/` and clean `trigger: model_decision` rules under `.agents/rules/` so they load strictly for their matching task (**zero budget eviction, zero cross-template leakage**):

| Task Module | When Activated | Linked Task Skill & Validation Engine |
| :--- | :--- | :--- |
| **Task 1: Interactive Chart Builder** | User asks for `[TICKER] chart`, `market chart`, or `balance sheet chart` | [stock-chart-builder SKILL.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/skills/stock-chart-builder/SKILL.md) (9-Layer Stock + 5-Layer Market Specs, `validate_chart_contract.py` leak guard + `jsc` test, `<agent-embed src="file:///...">`) |
| **Task 2: Trade Entry & Order Audit** | Evaluating buys (every penny, `$1+`), trims, GTC limits, dips vs. falling knives, or open orders | [trade-entry-and-order-audit SKILL.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/skills/trade-entry-and-order-audit/SKILL.md) (4 Sequential Gates: Macro Veto, Every-Penny Past/Future Announcements + CapEx/Growth + Gov Impact Audit, Debt/Dilution/Contagion, Friday S1 Trap, `1%` Risk Sizing) |
| **Task 3: Earnings & Valuation Deep-Dive** | Auditing quarterly earnings, balance sheets, FCF, solvency tables, or models | [earnings-valuation-deep-dive SKILL.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/skills/earnings-valuation-deep-dive/SKILL.md) (5-Pillar Whisper Stretch, CapEx Reversal, Dual `5+17` Solvency Tables, Inflation Trinity, 5-Engine Score) |
| **Task 4: Portfolio & Compounding Review** | Reviewing `••••3782` holdings, losses/drawdowns, rebalancing, or regimes | [portfolio-compounding-review SKILL.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/skills/portfolio-compounding-review/SKILL.md) (Live MCP sync, `15%` cap, Tough-Love Co-Pilot, 1947 Cycle/Seasonal/Election/Gold Playbook) |
| **Task 5: Breaking News & Crisis Audit** | Auditing drops (`>= 1.5%` divergence), probes, lawsuits, or geopolitical news | [breaking-news-crisis-audit SKILL.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/skills/breaking-news-crisis-audit/SKILL.md) (3 Orthogonal Web Searches, 3-Day Escalating Scandal Freeze & Order Purge, Historical Analogs) |
| **Task 6: Never-Repeat Rule Codifier** | Writing a post-mortem lesson or auditing `.agents/rules/` hygiene | [post-mortem-rule-codifier SKILL.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/skills/post-mortem-rule-codifier/SKILL.md) (Never use `always_on` for domain rules; run `verify_task_wise_rules.py` after any rule edit) |

---

## 🛡️ 5. Git & Implementation Discipline
* Never execute `git commit` or `git push` automatically; propose the commit message and wait for user approval.
* Keep MVVM / MVVMC module boundaries and architectural plans intact across code and scripts; never delete or weaken existing trading protections.
