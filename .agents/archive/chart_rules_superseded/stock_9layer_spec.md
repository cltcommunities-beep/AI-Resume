# 📊 Individual Stock 9-Layer Full Chart UI & Data Spec (Task 1 Reference)

This reference preserves the complete verbatim specification from `mandatory_pre_investment_visual_chart_rule.md` (`Sections 1–2D & 3–4`) for **Individual Stock / ETF Charts**.

---

## 🛠️ 1. Mandatory Live Multi-Timeframe & All-Prediction Data Ingestion Pipeline

Before writing any chart HTML, execute ALL live data fetches (zero static memory):

1. **Real-Time Tape, Safe-Haven Weather & Index Divergence (`get_equity_quotes`):**
   * Fetch `[TICKER]`, `SPY`, `QQQ`, `IWM`, `XLK`, `XLP`, `IAU`, `TLT`, `SHY`, `SGOV`, `HYG`.
   * Record live price (`Regular` / `Pre-Market` / `After-Hours`), `Bid / Ask`, official prior-session close, `>= 1.5%` relative index divergence check, **Beginner Weather Light (`💻 Tech XLK` vs `🛒 Groceries XLP` vs `🏦 Piggy Bank TLT/SHY/SGOV`)**, and **Credit Spread (`HYG` vs `TLT`)**.
2. **Intraday Live Bars for `TODAY (5m)` Cockpit Tab & Intraday Context (`get_equity_historicals`):**
   * **Today (`24/5` 1-Minute -> Aggregated 5-Minute):** Call `interval: "minute"`, `bounds: "24_5"`, `start_time: "<TODAY>T00:00:00-05:00"`. Aggregate non-interpolated bars into **5-minute candlesticks** with session flags (`OVN`, `PRE`, `RTH`, `AH`) and compute **exact session-reset cumulative Intraday VWAP** for every bar.
   * **Extended 2-Day Context Array (`TWO_DAY_BARS` for under-the-hood continuity):** Call `interval: "5minute"`, `bounds: "extended"`, starting at prior trading day `09:30 AM ET`.
3. **12-Month Daily & 52-Week Weekly History (`1M / 3M / 6M` Cockpit Tabs + Indicator Warm-Up):**
   * **Daily (`interval: "day"`, `>= 15 months` warm-up):** Compute `20-SMA`, `50-SMA`, `200-SMA`, `14-Day RSI`, and **Classic Pivot Points (`Pivot / S1–S3 / R1–R3`)**; append today's live `*` candle; slice cleanly into the **`1M (~22d)`**, **`3M (~63d)`**, and **`6M (126d)`** Cockpit views while keeping full 252-day history in `DAILY_BARS` for `200-SMA` & `12M` gaps.
   * **Weekly (`interval: "week"`, `>= 2 years` warm-up):** Compute Weekly `20-SMA` & `50-SMA` in `WEEKLY_BARS` for multi-timeframe trend & 70-pattern confirmation.
   * **Programmatic 12M Open-Gap Audit:** Scan all ~252 daily bars to list every unfilled **Lower Open Gap** (downside magnet) and **Upper Open Gap** (resistance/pull target).
   * **Fundamentals & Business Health X-Ray (`get_equity_fundamentals` + `get_financials` + live SEC check):** Extract `52W High/Low + Dates`, **`EPS`** (trailing & latest quarter), **`P/E`** & **`PEG`** (marked `N/A (Net Loss)` when `EPS < 0`), **`P/S`** (trailing & run-rate) + **`EV/Sales`** (required whenever debt is material), **Wall St Market Stock Value (`Market Cap / Shares Outstanding`, plus Diluted Fair Value if share count expanded `> 3%`)**, and the **4-Line Profit vs. Debt Tug-of-War**: `(a)` Demand/Backlog, `(b)` Operating Profit vs. Net Interest Expense (`Interest Coverage = Op Profit / Interest`), `(c)` CapEx/Depreciation Stacking Drag, and `(d)` Final Net Income, FCF & Dilution vs. Buybacks.
4. **Live Volatility, L2 Depth & Multi-Horizon Options Chain (`0DTE` + `1M / 4M / 7M / 14M`):**
   * `get_index_quotes` (`VIX`, `SPX`, `NDX`, plus Brent `e316e480-6263-4c8c-8687-114fd4381b49` & Gold `aee755c2-b2b2-4a9b-984f-e66d383b9980`).
   * `preview_scan` (`ivRank`, `frontIV`, `backIV`, `optionsPutDayVolume`, `optionsCallDayVolume`, `Put/Call OI`).
   * `get_equity_price_book` (`[TICKER]` and `SPY` -> Total Bid/Ask Levels, near-tape `±15%` Bid vs. Ask total shares & `$M` depth & ratio, Top 5 Bid Walls + Top 5 Ask Walls; note transparently that L2 reports aggregate resting shares per price level, not private buyer IDs).
   * `get_option_chains` + `get_option_instruments` + `get_option_quotes`: Fetch **LIVE ATM + key strike quotes** across **`Today 0D` / Nearest Weekly**, **`1M`**, **`4M`**, **`7M`**, **`14M`**.
   * Account & Catalyst Suite: `get_portfolio`, `get_equity_positions`, `get_equity_orders` (`••••3782`), `get_earnings_calendar`, `get_earnings_results`, `get_equity_analyst_ratings`, `get_politician_trades`, plus **3 orthogonal live `search_web` queries**.

---

## 🧩 2. Streamlined Modern Chart Architecture (Clean 4-Row Standard)

* **Delivery & Anti-Cache Rule:** Embed via `<agent-embed src="file:///..."></agent-embed>` (**NEVER pass a `height` or `file` attribute**) + clickable `[filename.html](file:///...)` link. Whenever revising/updating a chart, **ALWAYS write to a fresh distinct filename** (`*_v2.html`, etc.).
* **UI & Styling Standards:** Allowlisted Tailwind CDN (`https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js`), **ZERO `:root` CSS overrides**, **ZERO raw backticks** inside HTML/JS, Light/Dark adaptive canvas (`themechange` + `.light`/`.dark` + `🌓` toggle), `ResizeObserver` live redraw, crisp non-overlapping labels.
* **Separation of Concerns Mandate (No Bloated Banners in Chart):** Bloated top banners (Row 0 Red Alert/Cash Vault/Weather box, Row 1B Market Value banner, and Row 2B Target Slider & Presets) are **EXCLUDED from the chart UI**. They clutter the canvas and cause template leaks. Their data (Market Weather Light, Inflation Trinity, Macro Calendar Gate, and Valuation) is delivered directly in the written executive text report.

### Row 1 — Header Bar
* **Left:** `[TICKER]` badge + **4 Clean Timeframe Buttons (`<= 6M` Cockpit Standard)** (`TODAY (5m)`, `1M (~22d)`, `3M (~63d)`, `6M (126d)`) + live price/change/session timestamp + RVOL & R:R header badges.
* **Right:** `role="tablist"` with **`Chart`**, **`Simple 4-Step Graph`**, **`4-Step Explanation`** + `🌓` toggle.

### Row 2 — Contextual Controls & Live Coach Strip (`#ctrlStrip`, `#coachStrip`)
* Clean overlay toggles (`Gold Neckline`, `R:R Box`, `TV Rays & Channels`, `70-Pattern Overlay`, `L2 Bid Floor & Counts`, `20/50/200-SMA`, `VWAP (Today)`, `⚠️ Gaps & Events`) without hardcoded prices in label strings.
* Compact inline status strips inside `#ctrlStrip` (ZERO Row 0 bloat): **4-Pillar Big Formula**, **Entry Score (`3/3`) & R:R Eligibility Gate**, **3-Color Business Engine Tag** (`🟢 Cash Fortress` / `🟡 Debt Fighting Profit — Long-Term Caution` / `🔴 Burn or Dilution Trap`), **🔮 Catalyst Predictor (Micro + Macro If/Then + Live Options Telemetry + 12M Open Gaps badge)**, **Live L2 Counts**, and **Synchronized `#coachStrip`**.

### Row 3 — The 3 Interactive Views (`#viewA`, `#viewB`, `#viewC`)
1. **View A (`#mainCanvas`, `padR = 154`):**
   * Intraday VWAP, `9:30–9:45 AM` `BAN` / `9:45–10:30 AM` `WIN` guidance, **Canvas Vertical Event Markers (`FOMC`, `NFP`, `CPI`, `HEARING`, `EARN`)**, **12M Unfilled Open Gaps** shaded magnet bands, **Live Options Expected Move Forecast Cone**, and **Floor-Anchor Scaling** on `TODAY` (keeping nearest `S1` Bid Floor & `R1` Ask Wall visible).
   * **Mandatory Support Floors (S1 / S2 / S3) & Live Robinhood L2 Bid Floor Engine:**
     - **Robinhood Live L2 Bid Floor:** Directly queried from Robinhood MCP `get_equity_price_book`, scored across 6 institutional factors (Bid Qty, Competing Asks, Imbalance, Concentration, `ΔL2`, Historical Bounce Reaction), and rendered with exact share size and dollar depth.
     - **S1 / S2 / S3 Floors:** Structural support floors rendered as horizontal lines + interactive right-axis hover pills.
   * **Always-On Purple Target Line Law (`★ $XX.XX`):** Drawn horizontally across `yFor(targetPrice)` when in `[minP, maxP]`, OR pinned cleanly along top (`▲ ★ TARGET $XX.XX`) / bottom (`▼ ★ TARGET $XX.XX`) when off zoom.
   * **Zero-Overlap Axes & Direct Pill-Hover Engine:** Collision-avoided right-axis pills (`lastRenderedPills`). Hovering any pill reveals instant action callout card and updates `#coachStrip`.
2. **View B (`#storyCanvas`):** 4-Step graphical curve (`1->4`), S1/S2/S3 floor & gap zones, `#storyCap`.
3. **View C (`#viewC`):** `2x2` plain-English cards with `Show Graph ->` buttons, 6-Factor S1/S2/S3 Support Scorecard, 12-Factor Market Validation Card (live Options Flow), Layer 7 Corporate Events + Catalyst Forecast, Layer 8 Risk Ticket, Layer 9 Competitor Matrix (`3–5` peers), and `🧸 Simple Kid-Level Summary`.

### Row 4 — Masked Account `••••3782` Footer Strip
* Holdings/unrealized P&L + Buying Power + Live L2 Summary + S1/S2/S3 + Wall St Market Value.

---

## 🔒 Zero-Missing-Data, Clean-Cockpit L2 & Direct Pill-Hover Parity

* **Clean-Cockpit L2 Parity (No Row 0 Bloat):** Display exact Bid/Ask shares + `$M` dollar depth + total Bid/Ask level counts across `#l2CountStrip` (Row 2), `#mainCanvas` Top-Left HUD & Right-Axis Pills (ALL 4 TFs), View B header badge, View C Live L2 Walls Card, and Row 4 Footer. Never conflate historical session lows with live L2 bids.
* **Direct Pill-Hover Engine:** Track `mousemove` across right y-axis padding (`pxLeft - 10` to `rect.width`). Hovering highlights the pill, renders a pointer callout card (`Header`, `Depth`, `👉 EXACT ACTION`), and updates `#coachStrip`.

---

## 🧱 The 9 Mandatory Individual Stock Layers

| Layer | Name | Required Elements |
| :---: | :--- | :--- |
| **1** | **🌦️ Market Weather FIRST** | `SPY`/`QQQ`/`VIX`, Beginner Weather Light (`XLK` vs `XLP` vs `TLT`/`SGOV`), 1947 Regime, Seesaw, Macro Calendar Gate, Seasonal Window. |
| **2** | **📰 Live News, HQ-Country Geopolitics & 3-Link Ecosystem** | 3 orthogonal web searches, `>= 1.5%` Divergence Siren, **HQ-Country & Manufacturing-Region Geopolitical News Check** (auto-check breaking news in the company's HQ/supply-chain region — e.g. Israel, Taiwan, South Korea, EU, Middle East, US tariffs — even if the ticker isn't named, tagging chart impact as `🟢 Tailwind / 🟡 Volatility / 🔴 Headwind` in Row 2 Catalyst Pill & View C), plus Suppliers -> Customers -> Competitors (verify global leaders + US ADRs live). |
| **3** | **💎 Company Health X-Ray & Profit vs. Debt Tug-of-War** | Wall St Market Value (`Cap / Shares`), **`EPS`, `P/E`, `PEG`, `P/S`** (auto-highlighting **`P/S` + `EV/Sales`** when `EPS < 0`), plus **4-Line Profit vs. Debt Tug-of-War** (Demand/Backlog · Op Profit vs. Interest Coverage · CapEx/D&A Stacking · Net Income, FCF & Dilution vs. Buybacks) driving the Row 2 **3-Color Engine Tag** (`🟢 Cash Fortress` / `🟡 Debt Fighting Profit` / `🔴 Burn or Dilution Trap`). |
| **4** | **📈 4-TF Technicals & 12M Map** | Clean 4-Tab Cockpit (`TODAY (5m)`, `1M`, `3M`, `6M`) backed by full `252d` `200-SMA`, `52W` weekly trend, `12M` Gaps, RSI, and 4 Structural Zones (`Floor -> Pivot -> Vacuum -> Neckline`). |
| **5** | **🧱 Live Order Flow & Options Odds** | 6-Zone L2 + Plain-English Pill-Hover Action Callouts, 5 Options Horizons (`0D/1M/4M/7M/14M`), Always-On Purple Target (`★`). |
| **6** | **💼 Your Account `••••3782` Reality** | Shares held, avg cost, buying power, open orders, Split Fair Decision (`Existing Shares` vs. `New Cash`). |
| **7** | **📅 Corporate Events & Catalyst Calendar** | Earnings dates, regulatory/FDA/NRC, launches, Form 4, S-3/ATM offerings, lockups, announcements. |
| **8** | **🛡️ Risk Management & Trade Validation** | Entry Price (or `$0.00` Freeze Trigger), Stop Loss, `T1/T2/T3`, `R:R`, Sizing (`$` & `%`), Max `$` Loss, Invalidation Rule. |
| **9** | **🏭 Sector & Competitor Intelligence** | 3–5 peers (discovered live including US ADRs): YoY Rev Growth, Net/Op/FCF Margin, Valuation (`P/E`/`P/S`), Interest Coverage, Moat/Share, Relative Performance. |

---

## 🎨 Master Visual Clarity & 30-Second Understandability Checklist
1. **5-Second Glance Test:** Candles, live price, `S1/S2/S3` floors, `R1/R2` ask wall, and Purple Target (`★`) read instantly without visual clutter.
2. **Plain-English Dual Labels:** Every indicator (`L2`, `RVOL`, `VWAP`, `P/S`, `P/E`, `PEG`, `Interest Coverage`, `R:R`) explains what the number *means* in everyday words on hover or inside View C.
3. **Consistent Color Language:** Green = Support/Buyers/Safe · Red = Resistance/Sellers/Danger · Purple = Target (`★`) · Gold/Amber = Pivot/Caution.
4. **3-Audience Flow:** `View A` (Pro interactive canvas) -> `View B` (Beginner 4-step visual graph) -> `View C` (Plain-English story + Business Health X-Ray + `🧸 30-Second Kid Summary`).
