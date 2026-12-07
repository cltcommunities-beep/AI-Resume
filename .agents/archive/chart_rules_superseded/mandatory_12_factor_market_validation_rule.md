---
trigger: model_decision
description: Consolidated 12-Factor Market Validation Rule for Trading Charts and stock evaluations — runs 12 independent sub-rules (Volume Profile, RVOL, Multi-Timeframe, Relative Strength, Sector Rotation, Earnings, Fundamentals, Options Flow, Institutional/Insider Activity, Backtesting, Risk Management, Market Breadth) returning PASS, WARNING, FAIL, or NOT AVAILABLE with normalized scoring and support-vs-contradiction breakdown.
---

# 🛡️ CONSOLIDATED MASTER RULE: 12-FACTOR MARKET VALIDATION RULE

## 🛑 Executive Directive
Maintain all **12 market validation dimensions** inside **one consolidated, modular rule set** for every Trading Chart and stock setup audit. Each factor operates as an **independent sub-rule** returning **`PASS`**, **`WARNING`**, **`FAIL`**, or **`NOT AVAILABLE`** so the architecture stays organized, transparent, and easy to extend with future factors (`#13+`).

**Core Design Mandate:**
* **Never require all 12 factors to pass.**
* **Never fabricate or penalize unavailable data:** Factors such as Options Flow or Institutional/Insider Activity may lack reliable or live data for certain tickers (or when markets are closed). Those factors MUST return **`NOT AVAILABLE`** (`⚪`) and are **excluded from the overall score denominator**.
* **Always surface both sides:** Explicitly display which factors **Support** (`PASS`), which **Contradict / Warn** (`FAIL` / `WARNING`), and which are **`NOT AVAILABLE`**.

---

## 📋 The 12 Independent Sub-Rules

| # | Sub-Rule Factor | Primary Data Source (Live Only) | `🟢 PASS` Criteria | `🟡 WARNING` Criteria | `🔴 FAIL` Criteria | `⚪ NOT AVAILABLE` Condition |
| :---: | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **Volume Profile** | OHLCV Daily price-by-volume histogram (`POC`, `VAH`, `VAL`) | Spot sits above `POC` or holds cleanly at high-volume support (`VAL`/`POC`) | Spot trapped mid-range inside `VAL–VAH` or directly testing `POC` | Spot broke below `VAL` with heavy overhead `POC` supply ceiling | Fewer than `20` bars with valid volume |
| **2** | **Relative Volume (`RVOL`)** | Latest session volume vs. `20`-day average volume | Expanding volume (`RVOL >= 1.20x`) confirming green/supportive move | Normal/quiet tape (`0.75x–1.19x`) or thin holiday volume (`< 0.75x`) | Heavy distribution selling (`RVOL >= 1.25x` on a sharp red bar) | Missing session volume or `20`-day avg volume `<= 0` |
| **3** | **Multi-Timeframe Analysis** | `Daily` + `Weekly` + `Monthly` trends & `RSI-14` | `>= 2` timeframes in `UPTREND` (especially `Weekly`/`Monthly`) with healthy `RSI` (`40–68`) | Mixed alignment (e.g., `Daily DOWNTREND` inside `Monthly UPTREND` or overbought `RSI > 70`) | All `3` (`D/W/M`) in `DOWNTREND` or confirmed bearish breakdown | Fewer than `2` timeframe series available |
| **4** | **Relative Strength** | Target `%` change / 20d return vs. `SPY` & direct peers | Outperforming `SPY` and peer median (`>= +0.5%` relative alpha) | Inline with `SPY`/peers (`-1.49%` to `+0.49%`) | Lagging `SPY`/`QQQ` by `<= -1.5%` (triggers relative divergence alarm) | Missing benchmark (`SPY`) and peer quotes |
| **5** | **Sector Rotation** | Live `XLK`, `XLP`, `TLT`, `SGOV`, `VIX` rotation tape | Risk-On leadership (`XLK` leading `XLP`, `VIX < 20`, no bond-up/stock-down storm) | Transitional/elevated caution (`VIX 20–25` or mixed sector/bond signals) | Active Flight-to-Safety (`XLP - XLK >= +2.5%` or `VIX > 25` storm) | Missing sector & `VIX` macro snapshot |
| **6** | **Earnings Analysis** | Robinhood `get_earnings_results` (trailing beats + next date) | `>= 75%` trailing EPS beats (`>= 3/4` quarters) & next earnings `> 72h` away | Mixed beat/miss record (`50%–74%`) OR earnings `4–14d` away | Recent EPS miss streak (`< 50%` beats) OR Tier-1 earnings inside `72h` | Broad index ETF (`SPY`/`QQQ`) or no earnings history returned |
| **7** | **Fundamental Analysis** | Live `get_equity_fundamentals` (P/E, Market Value, profitability) | Positive earnings (`0 < P/E <= 40x`), solid capitalization, no valuation distress | Rich multiple (`P/E > 40x`) or minor compression/ex-div headwind | Negative trailing earnings (`P/E <= 0`) or severe profitability distress | Missing fundamentals payload |
| **8** | **Options Flow** | Live `get_option_chains` / `get_option_quotes` (`P/C`, OI Walls, IV) | Bullish/balanced Call/Put flow (`P/C <= 0.85`) with Put Wall floor below spot | Neutral/elevated IV (`P/C 0.86–1.15`) or heavy Call Wall cap directly above | Heavy bearish Put skew (`P/C > 1.15`) or negative-gamma liquidation risk | Options chain/flow data not fetched or unavailable |
| **9** | **Institutional & Insider Activity** | Live Form 4 / 13F / Politician trades / Wall St ratings | Net insider buying or `>= 65%` Buy analyst consensus with institutional accumulation | Balanced / Hold consensus (`45%–64%` Buy) or mixed insider activity | Heavy cluster insider selling or Wall St Sell downgrade wave (`< 45%` Buy) | No verified institutional, insider, or rating feed supplied |
| **10** | **Backtesting** | Empirical historical scan on this ticker's own `Daily` OHLCV (`10`-bar forward returns after matching `RSI`/support/trend states) | Historical sample (`n >= 5`) shows `>= 58%` win rate & positive avg forward return | Mixed historical edge (`45%–57%` win rate) or modest sample | Negative historical expectancy (`< 45%` win rate & negative avg return) | Insufficient bar history (`< 60` bars or `< 4` matching setups) |
| **11** | **Risk Management** | Distance from Spot to `S1/S2` invalidation vs. Overhead Resistance/Target (`R:R`) | Clean asymmetric `R:R >= 2.0x` with defined `S1/S2` floor within `<= 8%` risk buffer | Moderate `R:R` (`1.2x–1.99x`) or wide stop distance (`8%–14%`) | Poor `R:R < 1.2x` (chasing right under overhead resistance/Ask wall) or `> 14%` stop risk | Missing spot price, support floors, or overhead target |
| **12** | **Market Breadth** | Live `SPY`, `IWM` (small caps), `HYG` (credit), `VIX`, sector count | Broad participation (`IWM` keeping pace with `SPY`, `HYG` green/flat, `VIX < 20`) | Mixed breadth (`VIX 20–25` or mild small-cap lag) | `Narrow Breadth` (`IWM` lagging sharply) or credit stress (`HYG` red while `TLT` up) or `VIX > 25` | Missing `SPY`/`IWM`/`HYG`/`VIX` breadth inputs |

---

## 🧮 Normalized Scoring & Verdict Calculation
1. **Sub-Rule Numeric Score (Available Factors Only):**
   * `🟢 PASS`: `80 – 100`
   * `🟡 WARNING`: `45 – 75`
   * `🔴 FAIL`: `0 – 35`
   * `⚪ NOT AVAILABLE`: `None` (**excluded from overall denominator!**)
2. **Overall Validation Score (`0–100`):**
   * `Overall Score = Sum(score_i * weight_i for available checks) / Sum(weight_i for available checks)`
   * Minimum `3` available factors required to emit a composite score; otherwise emit `INSUFFICIENT DATA`.
3. **Overall Validation Tier:**
   * **`>= 75/100`:** 🟢 **STRONG SUPPORT** *(Majority of available factors confirm the setup)*
   * **`60–74.9/100`:** 🟡 **MODERATE SUPPORT** *(Constructive edge, but respect listed warnings)*
   * **`45–59.9/100`:** 🟠 **MIXED / CAUTION** *(Conflicting signals — wait for clearer confirmation)*
   * **`< 45/100`:** 🔴 **WEAK / CONTRADICTED** *(Predominantly bearish or high-risk alignment)*

---

## 🖥️ Engine & Chart Integration Standard (`MVVMC`)
* **Engine Module:** [market_validation.py](file:///Users/karthik/Desktop/AI%20Resume/.agents/skills/stock-chart-builder/scripts/trading_chart_engine/market_validation.py) implements `MarketValidationCheckProtocol` (12 pluggable classes) and `TwelveFactorMarketValidator` injected into [coordinator.py](file:///Users/karthik/Desktop/AI%20Resume/.agents/skills/stock-chart-builder/scripts/trading_chart_engine/coordinator.py).
* **Chart UI (`html_renderer.py`):**
  * **Row 2 Compact Badge:** Shows `🛡️ 12-Factor: XX/100 (N/12 avail · X PASS · Y WARN · Z FAIL · K N/A)`.
  * **View C Full 12-Factor Scorecard:** Displays all 12 rows (`#`, `Factor`, `Status`, `Metric`, `Supporting / Contradicting Note`) plus two explicit summary lists: **✅ Supporting Factors** vs. **⚠️ Contradicting / Caution Factors** (and **⚪ Not Available**).
* **Extensibility:** To add factor `#13+` later, implement one class conforming to `MarketValidationCheckProtocol` and append it to the validator's pluggable check tuple without breaking any existing check.
