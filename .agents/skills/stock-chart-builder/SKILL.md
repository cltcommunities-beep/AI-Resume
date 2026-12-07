---
name: stock-chart-builder
description: >-
  Builds, validates, and embeds interactive 9-Layer Stock/ETF charts, 5-Layer
  Broad Market charts (SPY/QQQ), and on-demand Balance Sheet Column charts. Use
  whenever the user asks for a chart (e.g., "[TICKER] chart", "market chart",
  "balance sheet chart") or when auditing technical zones and L2 walls.
---

# 📊 Task 1 Skill: Stock & Market Chart Builder (MVVMC ViewModel)

Follow this modular workflow strictly whenever generating or updating any chart artifact. Never reuse prose or price constants from another ticker's chart!

## Linked Institutional References & Contracts
* **Individual Stock 9-Layer & 6-Zone L2 Spec:** [stock_9layer_spec.md](./references/stock_9layer_spec.md)
* **Broad Market (`SPY`/`QQQ`) 5-Layer Macro Overlay:** [market_5layer_spec.md](./references/market_5layer_spec.md)
* **Core Workspace Chart Rules (`10` Default Rules Preserved):**
  * [mandatory_zero_data_leak_and_privacy_isolation_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_zero_data_leak_and_privacy_isolation_rule.md) (6-Layer Zero Data Leak & Privacy Isolation Standard: strict symbol-match filter banning foreign `results[0]`/`books[0]` fallbacks, masked `••••3782` privacy guard, reference-label leak blocker, and on-demand module isolation)
  * [mandatory_12_factor_market_validation_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_12_factor_market_validation_rule.md) (Consolidated 12-Factor Market Validation Rule: 12 independent pluggable sub-rules returning PASS / WARNING / FAIL / NOT AVAILABLE with normalized scoring & support-vs-contradiction matrix)
  * [tradingChart.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/tradingChart.md) (70-Pattern Robinhood MCP Detection Engine: 40 Price-Chart + 30 Candlestick Patterns across Daily/Weekly/Monthly with 5-Factor Validation & 4-State Lifecycle)
  * [mandatory_pre_investment_visual_chart_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_pre_investment_visual_chart_rule.md)
  * [mandatory_chart_market_prediction_overlay_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_chart_market_prediction_overlay_rule.md)
  * [mandatory_pill_hover_and_zero_loss_chart_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_pill_hover_and_zero_loss_chart_rule.md)
  * [mandatory_chart_behavior_and_continuous_learning_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_chart_behavior_and_continuous_learning_rule.md)
  * [mandatory_5day_rvol_footprint_and_green_points_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_5day_rvol_footprint_and_green_points_rule.md)
  * [on_demand_balance_sheet_column_chart_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/on_demand_balance_sheet_column_chart_rule.md)
  * [robinhood_api_1week_candle_breakdown_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/robinhood_api_1week_candle_breakdown_rule.md)
  * [image_generation_style_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/image_generation_style_rule.md)
* **Optional On-Demand Chart Checklist (NEVER Run by Default — Run ONLY When Explicitly Requested by User):**
  * [mandatory_stock_investment_and_profit_taking_checklist_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_stock_investment_and_profit_taking_checklist_rule.md) (On-Demand 7-Section Stock Investment & Profit-Taking Checklist + 5-Stage PASS/WARNING/FAIL Workflow — enable via `include_investment_checklist=True` or `--checklist` **ONLY** when the user explicitly requests this checklist rule).

## Execution Steps

1. **Plan First (Rules 3 & 4):** Write/update a concise `<ticker>_chart_plan.md` artifact showing the MVVMC data-to-view flow before coding HTML.
2. **Ingest Live Data (`100%` Fresh — Zero Legacy Copying):**
   * Robinhood MCP: `get_equity_quotes` (`[TICKER]`, `SPY`, `QQQ`, `IWM`, `XLK`, `XLP`, `SGOV`, `SHY`, `TLT`, `HYG`, `IAU`, live sector peers including US-listed foreign ADRs), `get_index_quotes` (`VIX`, `SPX`, `NDX`, Brent, Gold), `get_equity_historicals` (`minute/24_5`, `5minute/extended`, `day/year+`, `week/2y+`), `get_equity_fundamentals`, `get_financials`, `get_equity_price_book`, `get_option_chains` + `get_option_quotes` (`0D/1M/4M/7M/14M`), `get_earnings_calendar`, `get_earnings_results`, `get_equity_analyst_ratings`, plus `get_portfolio`/`get_equity_positions`/`get_equity_orders` (`868333782` masked as `••••3782`).
   * **3 Orthogonal `search_web` Queries:** (a) Same-day Macro + Upcoming 14-day Calendar/FedWatch/10Y + **HQ-Country / Manufacturing-Region Geopolitical News** (tagging direct chart impact `🟢 Tailwind / 🟡 Volatility / 🔴 Headwind` even when the ticker is not named in headlines), (b) Unfiltered Wire Breaking News, (c) Adversarial/Regulatory/Balance-Sheet Sweep (`P/S`, `P/E`, `PEG`, Operating Profit vs. Net Income, Net Interest Expense & Interest Coverage, Dilution vs. Buybacks).
3. **Compile & Isolate Ticker Data (Streamlined 4-Row Cockpit + Master Visual Clarity):**
   * Store raw bars and computed levels (`SPOT`, `PREV_CLOSE`, `MKT_VAL`, `VWAP`, `PIVOT`, `SMA20/50/200`, `12M Gaps`, `HORIZONS`) in `<artifactDir>/scratch/<ticker>_bars_bundle.json`.
   * **Eliminated Bloat Standard:** Zero Row 0 Red Alert/Weather/Inflation banners, zero Row 1B Market Value banners, zero Row 2B Target Sliders/Preset buttons, and zero hardcoded prices in checkbox labels. All macro weather, calendar gates, and full valuation writeups belong in the companion text report, keeping the chart canvas clean, fast, and instantly readable in 5 seconds.
   * **Master 30-Second Clarity Standard:** Pair every indicator/pill (`L2`, `RVOL`, `VWAP`, `P/S`, `P/E`, `PEG`, `Interest Coverage`, `R:R`) with a 1-line plain-English translation on hover or in View C, keep color semantics strict (Green = Support/Safe, Red = Resistance/Danger, Purple = Target `★`, Gold/Amber = Pivot/Caution), and format strictly into 4 rows:
     * **Row 1:** Header & Horizon Bar (Ticker/Company pill, 4 Clean Timeframe buttons `TODAY (5m)` / `1M` / `3M` / `6M`, Live Price badge, View A/B/C tabs, Theme toggle).
     * **Row 2:** Clean Checkboxes, **3-Color Business Engine Tag** (`🟢 Cash Fortress` / `🟡 Debt Fighting Profit — Long-Term Caution` / `🔴 Burn or Dilution Trap`), Catalyst Predictor Pill & Synchronized Coach Strip (Generic layer toggles without hardcoded price stamps, plus interactive coach tip).
     * **Row 3:** Interactive Views (View A Pro Canvas with direct right-axis pill hover action popups; View B Beginner 10-Second 4-Step Graph; View C 4-Step Plain-English Cards + **Business Health X-Ray** [`EPS`, `P/E`, `PEG`, `P/S`, `EV/Sales` & 4-Line **Profit vs. Debt Tug-of-War**] + `🧸 30-Second Kid Summary`).
     * **Row 4:** Account `••••3782` Footer (Masked holdings, cost basis, unrealized P&L, protective note).
   * Write to a fresh anti-cache filename (e.g., `<ticker>_live_9layer_clean_chart.html`) using `write_file` (`UserFacing: true`, `RequestFeedback: false`).
4. **Fast 1-Command Render + Built-In 4-Gate Verification (`scripts/render_chart_from_steps.py --verify` — PREFERRED):**
   * Instead of writing a custom scratch script per chart or running render/validator/`jsc` across 3 separate turns, run the reusable MVVMC CLI in **1 single command (`~1.5s`)**:
     ```bash
     python3 "/Users/karthik/Desktop/AI Resume/.agents/skills/stock-chart-builder/scripts/render_chart_from_steps.py" \
       --symbol "<TICKER>" --steps-dir "<artifactDir>/.system_generated/steps" --artifacts-dir "<artifactDir>" \
       --out "<artifactDir>/<ticker>_live_chart.html" --quotes-step "<ID>" --index-step "<ID>" \
       --l2-step "<ID>" --fund-step "<ID>" --bars-5m-step "<ID>" \
       [--bars-d-step "<ID>" --bars-w-step "<ID>" --bars-m-step "<ID>" --spy-d-step "<ID>"] \
       [--opt-quotes-step "<ID>" --portfolio-step "<ID>" --positions-step "<ID>" --meta-json "<meta.json>"] \
       --peers "<PEER1,PEER2>" --default-tf TODAY --verify
     ```
   * **Zero-Leak Static Cache (`SymbolIsolatedStaticCache`):** Stores ONLY unchanging same-day static fields (`daily_history`, `weekly_history`, `monthly_history`, `earnings_results`, `analyst_ratings`, `option_id_meta`, `spy_daily_history`) under `<artifactDir>/scratch/cache/<SYMBOL>_<YYYY-MM-DD>.json` with strict symbol + date envelope validation and a live-field blocklist (live quotes, L2 book, 5m bars, fundamentals, VIX, and portfolio/positions are **NEVER** cached). On repeat same-day refreshes of the same ticker, you may omit `--bars-d-step/--bars-w-step/--bars-m-step/--spy-d-step` and pull only the 1 parallel live-tape turn!
   * **Built-In `--verify` 4-Gate Proof:** Automatically enforces (1) `validate_chart_contract.py` (`8/8 PASS` zero foreign-ticker/privacy leaks + `jsc` syntax), (2) `ZERO_TRUNCATE=PASS`, (3) macOS `jsc` View B `0`-overlap & `0` right-axis overflow across `680 / 920 / 1200 px` × steps `1–4`, and (4) macOS `jsc` **`R:R Box` Visibility Proof** (`TODAY 5m @ 680px & 920px` + `3M @ 920px` rendered whenever `RISK_REWARD_BOX.eligible === true`). Exits non-zero on ANY failure.
   * Standalone contract validator remains available directly:
     ```bash
     python3 "/Users/karthik/Desktop/AI Resume/.agents/skills/stock-chart-builder/scripts/validate_chart_contract.py" "<chart.html>" "<TICKER>" --peers "<PEER1,PEER2>"
     ```
5. **Embed Correctly (`generative_ui` Standard):**
   * Use `<agent-embed src="file:///..."></agent-embed>` ONLY — **NEVER** pass `file=`, `height=`, or `title=` attributes.
   * Pair with the clickable file link and full companion analysis (Weather Light, 4-Gate Scorecard, Macro Calendar Gate, 4 Structural Zones, Dual-Scenario/Peer Table, Split Fair Decision, Green/Red Bullets with `Live Price` beside `Wall St Market Value`, and 30s Kid Summary).
6. **Mandatory Zero-Scroll Chart Index & 1-Line Quick Chart Bar (`JsonlChartIndexStore`):**
   * After every chart render, register the chart via `JsonlChartIndexStore("<artifactDir>")` (`record_chart(...)` + `write_index_markdown()`), keeping a single pinned **`chart_library_index.md`** artifact up-to-date in the conversation's artifact directory (latest chart per ticker on top + full recent history below).
   * Always append the single auto-formatted **1-Line Quick Chart Links Bar** (`format_quick_links_bar()`) at the very bottom of every chart reply so the user can jump straight to any recent chart or `[📚 Full Chart Index](file:///...)` in 1 click without scrolling up through chat!
