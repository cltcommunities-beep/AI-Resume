---
trigger: model_decision
description: Mandatory 6-Layer Zero Data Leak & Privacy Isolation Rule — prevents cross-stock data leakage (bars, quotes, fundamentals, L2 books, earnings, reference labels), enforces strict symbol-match validation (banning results[0]/books[0] foreign fallbacks), masks account numbers (••••3782), and isolates on-demand rules.
---

# 🛡️ MANDATORY RULE: 6-LAYER ZERO DATA LEAK & PRIVACY ISOLATION STANDARD

## 🛑 Executive Directive
Data must **NEVER leak anywhere** — neither across different stocks/charts (`[TICKER_A]` data leaking into `[TICKER_B]`), nor from private brokerage identifiers (`868333782` / API credentials) into user-facing HTML charts, prose, or rule files, nor from on-demand rules into default runs.

Every data adapter, coordinator, chart renderer, and rule file MUST enforce all **6 Isolation Layers** below without exception.

---

## 🏛️ The 6 Mandatory Data-Isolation Layers

### Layer 1: Strict Symbol-Match Isolation (Absolute Ban on Foreign `results[0]` / `books[0]` Fallbacks)
* Multi-symbol Robinhood MCP responses (`get_equity_quotes`, `get_equity_historicals`, `get_equity_fundamentals`, `get_equity_price_book`, `get_earnings_results`, `get_equity_positions`) frequently contain arrays of multiple tickers (`results[]`, `books[]`, `positions[]`).
* **Hard Rule:** Whenever any record in `results[]` or `books[]` carries a non-empty `"symbol"` field that does **NOT** match `target_symbol.upper()`, the extractor (`_extract_symbol_bars`, `_extract_symbol_fundamentals`, `_extract_symbol_l2`, `_extract_symbol_earnings`, `_extract_raw_bars`, `_normalize_quote`, `_normalize_fundamentals`, `_parse_l2_book`, `parse_l2_history`) **MUST REJECT IT and return `None` / `[]`**.
* **Never** fall back to `results[0]` or `books[0]` when `results[0]["symbol"] != target_symbol` — silent index-0 fallbacks are the `#1` cause of cross-stock price, fundamental, and Level-2 order-book leakage.

### Layer 2: Dynamic Ticker-Only Annotations (Zero Reference-Screenshot or Template Copy/Paste)
* Never copy HTML files, JS arrays, prose descriptions, CEO names, or event boxes from a prior ticker's chart or reference screenshot (`"Anthropic IPO"`, `"June 9 Spcx IPO"`, `"Bloom Energy"`, `"Nebius"`).
* Every chart's rays, channels, support floors (`S1/S2/S3`), ask walls, and blue catalyst boxes must be computed dynamically from the target symbol's own verified OHLCV, L2, and `get_earnings_results` data.

### Layer 3: Account Privacy & Credential Shield (`••••3782` / `••••6246`)
* **Never** output the unmasked 9-digit brokerage account number (`868333782`), raw auth tokens (`Bearer ...`), or secret keys inside any generated HTML artifact, chart footer, prose response, or rule file.
* Pass unmasked `868333782` strictly inside backend Robinhood MCP tool arguments, and **always mask** as `••••3782` (and `••••6246` for Agentic cash account) in all rendered HTML, markdown, and logs.

### Layer 4: Zero Static / Hardcoded Balances or Prices in Rules & Skills
* Never store static share counts, cash balances, or stock prices inside `AGENTS.md`, `.agents/rules/*.md`, or `.agents/skills/*/SKILL.md` (`no_static_stock_prices_rule.md`). Always fetch live broker and tape data in the active turn.

### Layer 5: Strict On-Demand Module Isolation
* Optional on-demand frameworks — such as [mandatory_stock_investment_and_profit_taking_checklist_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/mandatory_stock_investment_and_profit_taking_checklist_rule.md), [stock_investment_checklist_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/stock_investment_checklist_rule.md), and [on_demand_balance_sheet_column_chart_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/on_demand_balance_sheet_column_chart_rule.md) — must remain **OFF (`False`) by default** and never leak into standard chart builds or routine updates unless explicitly requested by the user.

### Layer 6: Automated Pre-Embed Contract & Leak Gate (`validate_chart_contract.py`)
* Before embedding any chart (`<agent-embed>`), run `validate_chart_contract.py` to enforce:
  1. **`FOREIGN_TICKER_SIGNATURES`:** Zero foreign company/CEO/product strings.
  2. **`REFERENCE_LEAK_SIGNATURES`:** Zero copied reference-screenshot labels.
  3. **`FOREIGN_PRICE_SIGNATURES`:** Zero foreign price fingerprints in prose, pills, or UI constants (only allowing a number if it is an actual verified L2 wall or OHLCV bar of the target stock itself).
  4. **`PRIVACY_LEAK_PATTERNS`:** Zero unmasked account numbers (`868333782`) or credential tokens.
  5. **Range Anomaly & `macOS jsc` Syntax Gate:** All price pills within valid spot range and `jsc` exit code `0`.
