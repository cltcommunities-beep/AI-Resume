---
trigger: model_decision
description: >-
  Master Code-First Chart Rule (Single Source of Truth) for interactive 9-Layer
  Stock/ETF charts and 5-Layer Broad Market charts (SPY/QQQ). Python engine
  trading_chart_engine owns UI, 70-Pattern detection, 12-Factor validation, L2
  scoring, Pill-Hover, and 4-Gate verification; this rule governs live Robinhood
  MCP ingestion, HQ-country geopolitics, Business Health X-Ray, and 30-second
  human clarity.
---

# 📊 MASTER CODE-FIRST CHART RULE (SINGLE SOURCE OF TRUTH)

## 🛑 1. Architecture Contract (Zero Copy-Paste — Code IS the Spec)
* **Executable Single Source of Truth:** All chart UI (**Clean 4-Row Cockpit**: Rows 1–4, zero Row 0 bloat, `TODAY (5m) / 1M / 3M / 6M`, View A/B/C, Direct Pill-Hover, Always-On Purple Target `★`), **70-Pattern Engine** (`chart_patterns.py` + `candle_patterns.py`), **12-Factor Market Validation** (`market_validation.py`), **6-Factor L2 Bid Floor Scoring** (`support_levels.py`), **7-Pillar Market Drop Risk %** (`market_drop_risk.py`), **12M Open Gaps** (`open_gap_scanner.py`), and **4-Gate Verification** (`validate_chart_contract.py` + macOS `jsc`) are enforced directly in Python via **[render_chart_from_steps.py](file:///Users/karthik/Desktop/AI%20Resume/.agents/skills/stock-chart-builder/scripts/render_chart_from_steps.py) `--verify`**.
* **Non-Negotiable Prohibitions:**
  * NEVER reuse text, prices, bars, or labels from any prior ticker (`mandatory_zero_data_leak_and_privacy_isolation_rule.md`).
  * NEVER invent OHLC bars, L2 shares, options IV, or buyer headcount (L2 shows aggregate resting shares & `$` depth only; show `0B/0A Market Closed` transparently when markets are closed).
  * NEVER embed with `file=`, `height=`, or `title=` — ALWAYS use `<agent-embed src="file:///..."></agent-embed>` + clickable file link, writing revisions to a fresh anti-cache filename (`*_v2.html`).

---

## 📡 2. Mandatory Live Data Ingestion (100% Fresh Every Chart)
1. **Robinhood MCP Live Pull (Zero Static Fallbacks):**
   * `get_equity_quotes`: `[TICKER]`, `SPY`, `QQQ`, `IWM`, `XLK`, `XLP`, `XLV`, `XLU`, `XLE`, `TLT`, `SHY`, `SGOV`, `HYG`, `IAU`, plus `3–5` live sector peers (verify global leaders & US-listed foreign ADRs live via `search`).
   * `get_index_quotes`: `VIX`, `SPX`, `NDX` (plus commodity IDs Brent `e316e480-6263-4c8c-8687-114fd4381b49` & Gold `aee755c2-b2b2-4a9b-984f-e66d383b9980` when needed).
   * `get_equity_historicals`: `5minute/extended` (2-day intraday), `day` (`>= 15M` warm-up for `200-SMA` & `12M` gaps), `week` (`>= 2Y`), `month` (`>= 5Y`), plus `SPY` `day` (`>= 15M`).
   * `get_equity_price_book` (live L2 Bid/Ask walls), `get_equity_fundamentals`, `get_financials` (quarterly `limit: 4`), `get_earnings_results`, `get_equity_analyst_ratings`, and optional `get_option_chains`/`get_option_quotes` (`0D–14M`) & `preview_scan`.
   * Live Account `••••3782` (`868333782` masked): `get_portfolio`, `get_equity_positions`, `get_equity_orders` (`state_group: "open"`).
2. **3 Orthogonal Live `search_web` Queries:**
   * **(a) Macro & HQ-Country Geopolitics:** Next `72h/14d` economic calendar (`FOMC`, `CPI`, `PPI`, `NFP`, `10Y`, **BOTH live Kalshi / Robinhood Prediction Markets AND CME FedWatch** across next + forward 2–3 FOMC meetings, Brent oil) + **HQ-Country & Manufacturing-Region Geopolitical News** (e.g., Israel, Taiwan, South Korea, EU, Middle East, US tariffs — even when `[TICKER]` is not named in the headline, tagging impact as `🟢 Tailwind / 🟡 Volatility / 🔴 Headwind`).
   * **(b) Breaking Wire News:** Unfiltered latest company catalysts, product/contract news, and `>= 1.5%` relative index divergence check.
   * **(c) Adversarial & Solvency Sweep:** Latest 10-Q/10-K Operating Profit vs. Net Interest Expense (`Interest Coverage`), Total Debt vs. Cash, CapEx/Depreciation stacking, Share Dilution vs. Buybacks, and any regulatory/audit/legal probes.

---

## 🧱 3. Required 9 Stock Layers (or 5 Broad Market Layers) & 30-Second Master Clarity
* **Individual Stock Charts (9 Layers in Chart + Companion Report):**
  1. **Market Weather FIRST** (`XLK` vs `XLP` vs `TLT`/`SGOV`, `VIX`, Drop Risk %, `72h/14d` Calendar Gate).
  2. **Live News, HQ-Country Geopolitics & 3-Link Ecosystem** (Suppliers -> Customers -> Competitors).
  3. **Business Health X-Ray & Profit vs. Debt Tug-of-War:** Always report **`EPS`**, **`P/E`** & **`PEG`** (marked `N/A (Net Loss)` when `EPS < 0`), **`P/S`** (trailing & run-rate), **`EV / Sales`** (mandatory when debt is material), **Wall St Market Value (`Cap / Shares`, diluted if `> 3%`)**, **3-Color Engine Tag** (`🟢 Cash Fortress` / `🟡 Debt Fighting Profit — Long-Term Caution` / `🔴 Burn or Dilution Trap`), and **4-Line Tug-of-War** (`Demand/Backlog` · `Op Profit vs. Interest Coverage` · `CapEx/D&A Stacking` · `Net Income, FCF & Dilution vs. Buybacks`).
  4. **4-TF Technicals & 12M Map** (`TODAY / 1M / 3M / 6M`, `20/50/200-SMA`, `12M` Open Gaps, 4 Structural Zones `Floor -> Pivot -> Vacuum -> Neckline`).
  5. **Live L2 Order Flow, 70-Patterns & Options Odds** (transparent `0B/0A` when closed; 5-day live RVOL table via `mandatory_5day_rvol_footprint_and_green_points_rule.md`).
  6. **Account `••••3782` Reality** (shares, avg cost, open orders, Split Fair Decision `Existing Shares` vs. `New Cash`).
  7. **Corporate Events & Catalyst Calendar** (earnings, regulatory hearings, offerings, lockups).
  8. **Risk Ticket & Trade Validation** (Entry or `$0.00` Freeze, Stop, `T1–T3`, `R:R >= 2:1`, `1%` sizing).
  9. **Live Sector & `3–5` Competitor Matrix** (discovered live, including US-listed foreign ADRs).
* **Broad Market Charts (`SPY` / `QQQ` — `--is-market`):** Follow [market_5layer_spec.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/skills/stock-chart-builder/references/market_5layer_spec.md) for all 5 macro layers (Breadth, Liquidity/Credit, Volatility/Sentiment, Global Confirmation, Leadership/Rotation) and deliver the **Complete Daily Full Briefing** on `SPY` charts.
* **Chart-Only Output for Non-`SPY` Stock Charts:** When the user asks only for `"[TICKER] chart"`, deliver a **clean Chart-Only response** (`1`-line Breaking Catalyst if `>= 2%` move + `<agent-embed>` + `1`-line Quick Bar) since the chart itself already carries Row 1 Live Price/Market Value, Row 2 Compact Business Engine + Drop Risk + `S1/S2/R1` + `⚙️ More Details ▾`, View A clean overlays with live `S1/S2/S3/R1/R2` L2 counts, View B Support & Hold cards, and View C Health X-Ray & Kid Summary.
* **Master 30-Second Human Clarity Law:** Pair every metric (`L2`, `RVOL`, `VWAP`, `P/S`, `P/E`, `PEG`, `Interest Coverage`, `R:R`) with a 1-line plain-English translation; keep strict color language (🟢 Support/Safe · 🔴 Resistance/Danger · 🟣 Target `★` · 🟡 Pivot/Caution).

---

## ✅ 4. Mandatory 4-Gate Pre-Delivery Proof
Never deliver a chart unless `render_chart_from_steps.py --verify` exits `0`:
1. **Gate 1:** `8/8` Contract & `0` foreign-ticker/privacy leaks (`validate_chart_contract.py`)
2. **Gate 2:** `ZERO_TRUNCATE=PASS`
3. **Gate 3:** View B `0`-overlap across `680 / 920 / 1200 px` (macOS `jsc`)
4. **Gate 4:** `R:R Box` visibility proof + macOS `jsc` syntax check `exit 0`
