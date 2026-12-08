---
name: stock-chart-builder
description: >-
  Builds, validates, and embeds interactive 9-Layer Stock/ETF charts, 5-Layer
  Broad Market charts (SPY/QQQ), and on-demand Balance Sheet Column charts. Use
  whenever the user asks for a chart (e.g., "[TICKER] chart", "market chart",
  "balance sheet chart") or when auditing technical zones and L2 walls.
---

# 📊 Task 1 Skill: Stock & Market Chart Builder (Code-First MVVMC Runbook)

Follow this lean 5-step execution pipeline whenever generating or updating any chart. **Zero duplicate specs:** the executable Python engine (`scripts/trading_chart_engine/`) is the single source of truth for UI, 70 patterns, 12-Factor validation, L2 scoring, Pill-Hover, and 4-Gate verification.

## Linked Active Specs (Zero-Overlap)
* **Master Chart Rule (9 Stock Layers, Live Ingestion, Health X-Ray & Clarity):** [mandatory_pre_investment_visual_chart_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_pre_investment_visual_chart_rule.md)
* **Broad Market (`SPY`/`QQQ`) 5-Layer Macro Spec:** [market_5layer_spec.md](./references/market_5layer_spec.md)
* **Shared Cross-Task Rules:**
  * [mandatory_zero_data_leak_and_privacy_isolation_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_zero_data_leak_and_privacy_isolation_rule.md) (6-Layer Zero Data Leak & `••••3782` Privacy Isolation)
  * [mandatory_5day_rvol_footprint_and_green_points_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_5day_rvol_footprint_and_green_points_rule.md) (1-Week Live RVOL Table & 4 Green Points)
* **On-Demand Specialty Charts (Run ONLY When Explicitly Requested):**
  * [on_demand_balance_sheet_column_chart_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/on_demand_balance_sheet_column_chart_rule.md)
  * [mandatory_stock_investment_and_profit_taking_checklist_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_stock_investment_and_profit_taking_checklist_rule.md) (`--checklist` opt-in ONLY)
  * [image_generation_style_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/image_generation_style_rule.md)

## 5-Step Execution Runbook
1. **Plan First (Rules 3 & 4):** Write a concise `<ticker>_chart_plan.md` MVVMC Mermaid diagram artifact.
2. **Pull 100% Live Data in Parallel:** Run all live Robinhood MCP tools + 3 orthogonal `search_web` queries (including HQ-Country/Regional Geopolitics) defined in [mandatory_pre_investment_visual_chart_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_pre_investment_visual_chart_rule.md).
3. **Render & Verify in 1 Command (`--verify`):**
   ```bash
   python3 "/Users/karthik/Desktop/AI Resume/.agents/skills/stock-chart-builder/scripts/render_chart_from_steps.py" \
     --symbol "<TICKER>" --steps-dir "<artifactDir>/.system_generated/steps" --artifacts-dir "<artifactDir>" \
     --out "<artifactDir>/<ticker>_live_chart.html" --quotes-step "<ID>" --index-step "<ID>" \
     --l2-step "<ID>" --fund-step "<ID>" --bars-5m-step "<ID>" \
     [--bars-d-step "<ID>" --bars-w-step "<ID>" --bars-m-step "<ID>" --spy-d-step "<ID>"] \
     [--earnings-step "<ID>" --financials-step "<ID>" --ratings-step "<ID>" --portfolio-step "<ID>" --positions-step "<ID>" --meta-json "<meta.json>"] \
     [--is-market] --peers "<PEER1,PEER2>" --default-tf TODAY --verify
   ```
   *(Same-day static histories cache cleanly per symbol+date via `SymbolIsolatedStaticCache`; live quotes, L2, 5m bars, VIX, and Account `••••3782` balances are NEVER cached.)*
4. **Embed Cleanly (2-Speed Output Contract):**
   * **Broad Market (`SPY` Chart):** Output full Tier-0 Daily Briefing (Weather Box + `🌧️ Drop Risk %` + `5` Green Points + Macro Calendar Gate Table + `<agent-embed src="file:///..."></agent-embed>` + Fair Decision + Green/Red Bullets + `🧸 30s Kid Summary`).
   * **All Other Stock Tickers (`[TICKER] chart`):** Output **Chart-Only** — `1`-line `🚨 Breaking Catalyst` *(if `>= 2%` move)* + `<agent-embed src="file:///..."></agent-embed>` + `1`-line Quick Chart Links Bar (`Live Price` vs. `Market Value`) with zero repetitive text walls. *(Never use `file=`, `height=`, or `title=` on `<agent-embed>`.)*
5. **Append Quick Chart Links Bar:** Include the auto-generated `QUICK_BAR` (`JsonlChartIndexStore`) on the final line linking to `[📚 Full Chart Index](file:///...)`.
