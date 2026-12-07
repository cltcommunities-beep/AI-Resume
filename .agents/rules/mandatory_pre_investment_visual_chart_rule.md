---
trigger: model_decision
description: >-
  Mandatory 9-Layer Stock + 5-Layer Broad Market Chart Creation, Master Visual
  Clarity, & 4-Gate Validation Standard for interactive HTML/Canvas <agent-embed>
  charts. Load via stock-chart-builder skill whenever creating, updating, or
  auditing any chart.
---

# 📊 MANDATORY FULL CHART CREATION STANDARD (`TODAY / 1M / 3M / 6M` CLEAN 4-ROW COCKPIT)

> [!IMPORTANT]
> **Modular Task Routing (Under `24 KB` Limit):** Whenever creating, updating, or auditing any chart (`"[TICKER] chart"`, `"market chart"`, `"balance sheet chart"`), activate the **[stock-chart-builder](file:///Users/karthik/Desktop/AI%20Resume/.agents/skills/stock-chart-builder/SKILL.md)** skill and load its full detailed specifications:
> * [stock_9layer_spec.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/skills/stock-chart-builder/references/stock_9layer_spec.md)
> * [market_5layer_spec.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/skills/stock-chart-builder/references/market_5layer_spec.md)
> * [validate_chart_contract.py](file:///Users/karthik/Desktop/AI%20Resume/.agents/skills/stock-chart-builder/scripts/validate_chart_contract.py)

---

## 🛑 1. Core Prohibitions (Non-Negotiable Across Every Chart)
* **NEVER** reuse residual text, slider bounds, narrative copy, or prices from a prior stock template (e.g., `[FOREIGN_TICKER]` inside `[TARGET_TICKER]`). Every variable, label, pill dictionary, preset, and card must originate 100% from the target ticker's fresh live bundle.
* **NEVER** strip any of the **4 Clean Timeframe Tabs** (`TODAY (5m)`, `1M (~22d)`, `3M (~63d)`, `6M (126d)`) or **3 View Tabs** (`Chart`, `Simple 4-Step Graph`, `4-Step Explanation`).
* **NEVER** let the **Purple Dashed Target Line (`★ $XX.XX`)** vanish on zoomed intraday tabs (pin at top/bottom edge with `▲/▼` badge when out of range).
* **NEVER** invent OHLC bars, VWAPs, or options IV; ingest live Robinhood MCP + 3 orthogonal web searches in the current turn.
* **NEVER** embed with `file=...`, `height=...`, or `title=...` — ALWAYS use `<agent-embed src="file:///..."></agent-embed>` plus clickable markdown link, writing updates to a fresh anti-cache filename (`*_v2.html`).
* **NEVER** conflate a prior-day session low with a live L2 Bid Floor (label prior lows accurately and quote live L2 Bid/Ask depth transparently).

---

## 🧩 2. Required Clean 4-Row Cockpit Architecture & 9-Layer / 5-Layer Parity

1. **MVVMC Plan First (Rules 3 & 4):** Write a `<ticker>_chart_plan.md` artifact before HTML generation.
2. **Streamlined 4-Row Widget UI (Zero `:root` CSS overrides, Zero raw backticks inside HTML/JS, allowlisted `gstatic` Tailwind CDN, Light/Dark adaptive canvas):**
   * **Separation of Concerns (Zero Row 0 Bloat):** Bloated top banners (Row 0 Red Alert/Cash-Vault, Row 1B Market Value banner, and Row 2B Target Slider & Presets) are **EXCLUDED from the chart UI** to prevent clutter and template leaks. Full macro weather, inflation trinity, calendar tables, and valuation writeups live in the companion text report.
   * **Row 1 (Header Bar):** `[TICKER]`, 4 Timeframe Switchers (`TODAY (5m)`, `1M`, `3M`, `6M`), Live Tape Price/Change, RVOL & R:R badges, 3 View Tabs (`Chart`, `Simple 4-Step Graph`, `4-Step Explanation`) + `🌓` theme toggle.
   * **Row 2 (`#ctrlStrip` & `#coachStrip`):** Contextual overlay checkboxes (`Gold Neckline`, `R:R Box`, `TV Rays & Channels`, `70-Pattern Overlay`, `L2 Bid Floor & Counts`, `20/50/200-SMA`, `VWAP`, `⚠️ Gaps & Events`) + compact **4-Pillar Big Formula**, **Entry Score (`3/3`) & R:R Gate**, **Business Engine Tag** (`🟢 Cash Fortress` / `🟡 Debt Fighting Profit — Long-Term Caution` / `🔴 Burn or Dilution Trap`), **🔮 Catalyst Predictor** (Micro+Macro If/Then, Live Options Telemetry, 12M Gaps badge), **Live L2 Counts**, and Synchronized Coach Strip.
   * **Row 3 (`#viewA`, `#viewB`, `#viewC`):** View A candlestick canvas (Live Robinhood L2 Bid Floors `S1/S2/S3` + Floor-Anchor Scaling on `TODAY`, Canvas Vertical Calendar Event Markers, 12M Unfilled Open Gaps bands, Live Options Expected Move Cone, Always-On / Edge-Pinned `▲/▼ ★ TARGET`, VWAP, Direct Pill-Hover Guidance Engine), View B 4-Step Graph (`1->4`), View C `2x2` Explanation Cards + 12-Factor Market Validation + Layer 7 Corporate Events + Layer 8 Risk Ticket + Layer 9 3–5 Peer Matrix + `🧸 Kid-Level Summary`.
   * **Row 4:** Masked Account `••••3782` Footer Strip + Live L2 Summary + S1/S2/S3 + Wall St Market Value.
3. **Clean-Cockpit L2 Order Flow Parity:** Show Bid/Ask shares, `$M` depth, level counts, and `±15%` ratio across `#l2CountStrip`, View A Top-Left HUD & Right-Axis Pills (ALL 4 TFs), View B, View C L2 Card, and Row 4 Footer — noting transparently when closed/overnight L2 books show `0B/0A` levels.
4. **9 Individual Stock Layers (`stock_9layer_spec.md`):** `(1)` Market Weather First, `(2)` Live News, HQ-Country/Regional Geopolitical Impact (`🟢 Tailwind / 🟡 Volatility / 🔴 Headwind` even when ticker isn't named) & 3-Link Ecosystem, `(3)` Company Health X-Ray (`EPS`, `P/E`, `PEG`, `P/S`, `EV/Sales` when debt-heavy, 4-Line **Profit vs. Debt Tug-of-War** — Demand, Op Profit vs. Interest Coverage, CapEx/D&A Drag, Net Income & Dilution — plus Wall St Market Value), `(4)` 4-TF Technicals (`TODAY / 1M / 3M / 6M`) & `12M` Gaps (`252d` `200-SMA`), `(5)` Live L2 Order Flow & Options Odds, `(6)` Account `••••3782` Reality, `(7)` Corporate Events & Catalyst Calendar, `(8)` Risk Management & Trade Validation (`Entry/Stop/T1–T3/R:R/Size/MaxLoss/Invalidation`), `(9)` Sector & 3–5 Competitor Matrix.
5. **5 Broad Market Macro Layers for `SPY`/`QQQ` (`market_5layer_spec.md`):** `(1)` Breadth (`A/D`, `% > 50/200 SMA`, `52W H/L`, `RSP` vs `SPY`), `(2)` Liquidity & Credit (`2Y/10Y`, `HYG/JNK` vs `TLT`, Fed QE/QT, TGA/RRP), `(3)` Volatility/Sentiment (`VIX`, `VVIX`, Put/Call, Term Structure, Fear & Greed), `(4)` Global Confirmation (`DXY/UUP`, `GLD`, `USO`, `EFA`, `EEM`), `(5)` Leadership & Rotation (`VUG/VTV`, `IWM/SPY`, `XLK/SPY`, Defensive vs Cyclical).

---

## 🎨 2B. Master Visual Clarity & Instant Human Understanding Standard
A chart succeeds ONLY if **both a pro trader AND a total beginner understand the exact story in 30 seconds**:
1. **5-Second Glance Hierarchy:** Candlesticks, current live price, key Support Floors (`S1/S2/S3`), key Resistance/Ask Wall (`R1/R2`), and Purple Target (`★`) must dominate visually; secondary overlays stay cleanly toggleable so candles are never buried.
2. **Plain-English Dual-Label Law:** Every Wall Street term shown on hover or inside View C (`L2`, `RVOL`, `VWAP`, `P/S`, `P/E`, `PEG`, `Interest Coverage`, `R:R`) MUST pair its live number with a **1-line everyday translation** (e.g., `Interest Coverage 0.24x — Danger: operating profit covers only 24¢ per $1 of interest` vs. `10.3x — Safe fortress`).
3. **3-Audience Progressive Views:**
   * **View A (`Chart`):** Pro interactive cockpit — hover any right-axis price pill for an instant **Why It Matters + Exact Action** callout.
   * **View B (`Simple 4-Step Graph`):** 10-second visual story (`1. Where Price Is -> 2. Safe Floor -> 3. Target Ceiling -> 4. Exact Move`) with zero jargon.
   * **View C (`4-Step Explanation + Health X-Ray`):** Plain-English `2x2` cards, **Business Health X-Ray** (`EPS`, `P/E`, `PEG`, `P/S` + `EV/Sales` auto-fallback when `EPS` is negative, plus 4-Line **Profit vs. Debt Tug-of-War**: Demand, Op Profit vs. Interest Coverage, CapEx/D&A Drag, Net Income & Dilution), Risk Ticket, Peer Table, and `🧸 30-Second Kid Summary`.
4. **Strict Color Semantics (Never Mix Meanings):**
   * 🟢 **Green** = Support / Buyers / Healthy profit / Safe coverage
   * 🔴 **Red** = Resistance / Sellers / Warning / Debt or dilution danger
   * 🟣 **Purple** = Target (`★`) / Expected Move
   * 🟡 **Gold / Amber** = Breakout Pivot / Neckline / Caution Watch
5. **Zero-Overlap Multi-Width Readability:** Collision-avoided right-axis pills (`>= 12px`), `ZERO_TRUNCATE=PASS`, and zero label overlap across `680 / 920 / 1200 px`.

---

## ✅ 3. Mandatory Pre-Delivery Validation Gate (`render_chart_from_steps.py --verify`)
Run the built-in 4-Gate `--verify` suite (or standalone [validate_chart_contract.py](file:///Users/karthik/Desktop/AI%20Resume/.agents/skills/stock-chart-builder/scripts/validate_chart_contract.py)) on every generated HTML file before responding:
```bash
python3 "/Users/karthik/Desktop/AI Resume/.agents/skills/stock-chart-builder/scripts/validate_chart_contract.py" "<chart.html>" "<TICKER>" --peers "<PEER1,PEER2>"
```
Do **NOT** deliver any chart unless ALL **8/8** contract checks (zero foreign-ticker leaks, privacy mask, 4-TF buttons, 3 views, pill-hover + L2 floors, Kid Summary, bar arrays), `ZERO_TRUNCATE=PASS`, View B zero-overlap (`680/920/1200 px`), `R:R Box` visibility, and macOS `jsc` syntax validation exit `0`! Always pair `<agent-embed src="file:///..."></agent-embed>` with the companion 9-Layer summary, Split Fair Decision, Green/Red Bullets (`Live Price` beside `Wall St Market Value`), and 30s Kid Summary.
