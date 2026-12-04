---
trigger: model_decision
description: Mandatory Rule for Direct Pill-Hover Action Guidance, Explicit L2 Ask Wall & Bid Floor Standards, and Zero-Missing-Data Anti-Loss Chart Creation across ALL Stocks.
---

# 🎯 MANDATORY ALWAYS-ON RULE: DIRECT PILL-HOVER ACTION GUIDANCE, EXPLICIT L2 ASK/BID LABELING & ZERO-MISSING-DATA ANTI-LOSS STANDARD

## 🛑 Executive Directive (Applies to Every Single Stock Chart without Exception)
Whenever the assistant creates, updates, or renders an interactive visual chart (`<agent-embed>`) for **ANY stock or ETF (`[TICKER]`)**, the assistant is **STRICTLY PROHIBITED** from generating charts with ambiguous labels, non-interactive price pills, or omitted order-book details.

In institutional trading, **missing even small pieces of data (omitting an Ask Wall, hiding resting order sizes, overlooking open down gaps, or failing to give clear actionable trade instructions) directly causes retail capital losses.**

Every chart MUST unconditionally include:
1. **The Direct Pill-Hover Action Guidance Engine:** Hovering over any right-axis price pill MUST highlight the pill and display a dedicated pointing callout card explaining in plain, simple English **EXACTLY WHAT ACTION TO TAKE**.
2. **Explicit "ASK WALL" & "BID FLOOR" Standards:** Prohibits generic gap labels alone; mandates explicit Level-2 resting dollar values and share sizes on right-axis pills and canvas badges.
3. **Synchronized Dual Action Feedback:** Both the floating Canvas Callout Card and the live **Coach Strip above the canvas** MUST update dynamically in matching high-contrast colors (Red, Green, Amber).
4. **The Zero-Missing-Data Anti-Loss Checklist:** Strict pre-delivery verification to eliminate analytical blind spots.

---

## 👆 1. The Direct Pill-Hover Action Guidance Engine

### A. The Hover Boundary Law
The canvas mousemove event listener MUST NOT restrict tracking solely to the candlestick area (`x <= padL + cw`). It **MUST actively track cursor coordinates across the right y-axis padding (`pxLeft - 10` to `rect.width`)** where price pills reside.

```javascript
// 1. FIRST: Check if cursor is directly hovering over any of the RIGHT-AXIS PILLS!
let pillFound = -1;
if (x >= pxLeft - 10 && x <= rect.width) {
  for (let i = 0; i < lastRenderedPills.length; i++) {
    const p = lastRenderedPills[i];
    if (y >= p.y1 - 4 && y <= p.y2 + 4) {
      pillFound = i;
      break;
    }
  }
}
```

### B. Visual Feedback upon Pill Hover
When `pillFound >= 0`:
1. **Cursor State:** Change cursor to `pointer` (`mainC.style.cursor = 'pointer'`).
2. **Pill Glow:** Draw an outer glowing white/yellow border around the pill (`ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 1.8; ctx.strokeRect(pxLeft - 1, pillY - 1, pillW + 2, pillH + 2);`).
3. **Floating Callout Card with Pointer Arrow:** Render an interactive callout card positioned directly to the left of the pill (`pxLeft - cardW - 14`) with a triangular pointer arrow pointing right at the hovered pill.

---

## 📋 2. The Mandatory Pill Action Dictionary (Every Pill Must Carry Action Directives)

Every right-axis pill added to the `pills` collection MUST include these 6 core properties:
`{ text, y, bg, fg, actionHeader, actionDetails, actionTake, actionBg, actionBorder, actionColor }`.

| Pill Category | Label Syntax Example | Header & Order Book Details | Plain-English Action Directive (`actionTake`) |
| :--- | :--- | :--- | :--- |
| **🔴 Overhead Ask Wall** | **`$143.7 ASK WALL ($28.5M)`** | `🔴 OVERHEAD LIMIT SELL ASK WALL ($143.73–$145.98)`<br>`$28.5M in resting limit sell orders (200k+ trapped shares)` | **`👉 ACTION: TAKE PROFITS / TRIM 33%–50%. DO NOT BUY HERE!`**<br>Trapped buyers dump shares at breakeven; heavy resistance ceiling. |
| **🔴 Turning Switch Pivot** | **`$145.98 PIVOT ASK`** | `🔴 BREAKDOWN PIVOT & PRIOR CLOSE ($145.98)`<br>`Mathematical equilibrium switch between Bull & Bear quant models` | **`👉 ACTION: HARVEST PROFITS ON SPIKES.`**<br>Touching the pivot is NOT breaking it. Wait for daily close above before turning bullish. |
| **🟢 52-Week Low Floor** | **`$124.5 BID FLOOR ($10.6M)`** | `🟢 52-WEEK LOW BID FLOOR ($124.50 · $10.6M BIDS)`<br>`Absorbed capitulation selling · 0 unfilled lower open gaps below` | **`👉 ACTION: HOLD TIGHT / DO NOT PANIC-SELL!`**<br>RSI oversold extreme. Smart money accumulates at this floor. |
| **🟢 Institutional Bid Wall** | **`$120.0 BID WALL ($15.8M)`** | `🟢 INSTITUTIONAL BID WALL ($120.00 · $15.8M BIDS)`<br>`Outsized limit buy wall at attractive forward valuation multiple` | **`👉 ACTION: STAGE PATIENT ACCUMULATION LIMIT BUYS`** once scheduled Tier-1 macro releases digest. |
| **🟢 S2 Structural Floor** | **`$115.0 S2 FLOOR ($18.4M)`** | `🟢 S2 STRUCTURAL FLOOR ($115.00 · $18.4M BIDS)`<br>`Deep capitulation trap support with $44.8M total bid cushion` | **`👉 ACTION: MAXIMUM MARGIN OF SAFETY ENTRY`** during macro liquidity panics. |
| **💎 Market Stock Value** | **`$125.79 MKT VAL`** | `💎 WALL ST MARKET VALUE BASELINE ($125.79 · $3,094B CAP)`<br>`Fundamental baseline: Diluted Shares × P/E Multiple` | **`👉 ACTION: VALUE DEFENSE FLOOR.`**<br>Compare Live Price against Mkt Val to identify institutional mispricings. |
| **🟠 Intraday VWAP** | **`$133.99 VWAP`** | `🟠 INTRADAY VWAP BENCHMARK ($133.99)`<br>`Institutional volume equilibrium point across active trading` | **`👉 ACTION: BEARS IN CONTROL below VWAP.`**<br>Bulls must reclaim on expanding volume before chasing rallies. |
| **Moving Averages (1D/1W)** | **`$181.5 20-SMA`** / **`$203.4 200-SMA`** | `Overhead Moving Average Trend Resistance` | **`👉 ACTION: PROFIT EXIT TARGET on relief rallies.`**<br>Medium/long-term trend ceiling. Exit swing trades if rejected. |

---

## 🎨 3. Explicit Canvas Badges & Shaded Resistance/Support Bands

Every chart MUST explicitly render on the canvas:
1. **🟢 Prominent In-Canvas Bid Floor Badge:**
   ```javascript
   const lbl = '🟢 L2 Bid Floor $XX.XX–$YY.YY ($YY.YY: XX.Xk=$XM · $XX.XX: $YM S2)';
   // Rendered with dark-emerald fill (#064e3b), emerald border (#10b981), and light-emerald text (#34d399)
   ```
2. **🔴 Prominent In-Canvas Ask Wall Badge:**
   ```javascript
   const askLbl = '🔴 L2 Ask Wall $AA.AA–$BB.BB ($BM Limit Sells · Gap Wall / Prior Close)';
   // Rendered with dark-rose fill (#4c0519), rose border (#f43f5e), and light-rose text (#fda4af)
   ```
3. **Shaded Bands with Dashed Borders:**
   - Translucent Green (`rgba(16, 185, 129, 0.16)`) spanning the Bid Floor zone.
   - Translucent Red (`rgba(239, 68, 68, 0.16)`) spanning the Ask Wall zone.

---

## ⚡ 4. Live Synchronized Coach Strip (`#coachStrip`)

Positioned directly above the canvas, the Coach Strip MUST dynamically respond to pill and zone hovers:
* **Default State:** Summarizes whether price is above/below VWAP and which structural level is being tested.
* **Hovering Ask Wall:** Changes to a high-contrast **Red Border & Red Tint** (`border-rose-500 bg-rose-500/20`), shouting:
  `🔴 ASK WALL ($AA–$BB): Cursor over Limit Sells ($BM) 👉 ACTION: TAKE PROFITS / TRIM 33%–50%. DO NOT BUY HERE!`
* **Hovering Bid Floor:** Changes to a high-contrast **Green Border & Green Tint** (`border-emerald-500 bg-emerald-500/20`), shouting:
  `🟢 BID FLOOR ($XX–$YY): Cursor over Limit Buys ($YM) 👉 ACTION: ACCUMULATE / STAGE BIDS. DO NOT PANIC-SELL!`
* **Hovering Vacuum:** Changes to an **Amber Border & Amber Tint** (`border-amber-500 bg-amber-500/20`), stating:
  `🟡 LIQUIDITY VACUUM: Cursor over Thin Book 👉 ACTION: HOLD & RIDE MOMENTUM toward Ask Wall.`

---

## 📐 5. The Iframe Viewport Priority Standard & Floor-Anchor Scaling Law

### A. Iframe Viewport Priority (Chart & Bid Floor Front and Center)
In sandboxed webviews and chat embeds, default iframe viewports are ~250–320px tall. Placing multi-line text banners (like a 200px+ Red Alert or Macro box) above the canvas pushes the candlestick chart completely below the fold, causing user confusion (`"am unable to see the chart"`).
* **The Rule:** The **Interactive Candlestick Chart, Controls, and Green Bid Floor MUST BE PLACED AT THE VERY TOP OF THE WIDGET** (within the first 280px).
* **Positioning:** Row 1 (Timeframe controls & live quote) ➔ Row 3 (Target slider & coach) ➔ **Row 4 (The Canvas with Green Bid Floor)**.
* **Secondary Information:** Detailed Red Alert text, Macro Gate notes, and 7-Signal HUD strips MUST be placed **below the canvas** or made collapsible, ensuring they never push the chart out of view.

### B. The Floor-Anchor Scaling Law (Preventing Hidden Bid Floors)
Dynamic y-axis scaling derived solely from candlestick bars (`minP = min(bars.low)`) will clip out resting Bid Floors located just beneath the session low (e.g., if session low is `$100.29`, auto-scaling clips at `$99.89`, pushing an institutional `$98.50–$100.00` Bid Floor completely off the bottom of the canvas).
* **The Rule:** Canvas scaling on `Today (5m)` and `2D` MUST explicitly anchor `minP` below the resting Bid Floor:
  ```javascript
  // Ensure Bid Floor ($98.50-$100.29) and Ask Wall ($107-$108.1) are ALWAYS in view
  if (activeTF === 'TODAY' || activeTF === '2D') {
    minP = Math.min(minP, BID_FLOOR - buffer);
    maxP = Math.max(maxP, ASK_WALL_TOP + buffer);
  }
  ```
* This guarantees that the translucent green Bid Floor band, the canvas badge, and right-axis pills are permanently visible without clipping.

### C. Complete Level 2 Count Parity ($M, Shares, Level Counts)
Pills and canvas badges must never display ambiguous or unquantified labels alone:
* **Right-Axis Pills:** Must display exact dollar values: **`$100.0 BID FLOOR ($20.2M)`**, **`$107.0 ASK WALL ($15.9M)`**.
* **Canvas Badges:** Must display exact share sizes and level counts: `🟢 L2 Bid Floor $98.50–$100.29 ($100.00: 202.1k sh=$20.2M · 312 Bid Lvls)`.
* **Hover Callout:** Callout card must explicitly state resting shares and total level counts.

---

## 🛡️ 6. Zero-Missing-Data Anti-Loss Audit Checklist (Clean 4-Row Cockpit Standard)

Before embedding any chart, verify this strict zero-missing-data checklist (keeping bloated Row 0/1B/2B banners OUT of the HTML chart and in the companion written report):
1. [ ] **12-Month Open Gaps Audit:** Programmatically scanned and rendered via `OPEN_GAPS` (`#openGapsBadge` + toggleable `#chkGaps` translucent bands on canvas).
2. [ ] **L2 Depth Parity:** Exact shares, dollar values (`$M`), and total level counts present in `#l2CountStrip` (Row 2), View A canvas HUD, right-axis pills, View C L2 Card, and Row 4 Footer.
3. [ ] **Explicit Ask Wall & Bid Floor Labeling + Floor-Anchor Scaling:** Pills name explicit `$M`/share walls; `TODAY` intraday scaling anchors `S1` Bid Floor & nearest `R1` Ask Wall inside `[minP, maxP]` (within `12%` of spot), and off-zoom targets pin cleanly (`▲/▼ ★ TARGET`).
4. [ ] **Direct Pill-Hover Interaction:** Verified `lastRenderedPills` tracks pill hitboxes and updates callout cards + `#coachStrip` on `mousemove`.
5. [ ] **Macro & Micro Catalyst Markers + Options Telemetry:** Compact `#catalystPredictorStrip` + dashed vertical `CALENDAR_MARKERS` on View A canvas + live `OPTIONS_TELEMETRY` (`IV Rank`, `Front/Back IV`, `Put/Call`, `Expected Move Cone`) whenever supplied. *(Full Weather Box, Macro Calendar Gate Table, and Inflation Trinity live cleanly in the written report — never as Row 0 chart bloat.)*
6. [ ] **Syntax & Sandbox Verification:** Validated via `validate_chart_contract.py` (`8/8 PASS`) and macOS JavaScriptCore (`jsc`) with **Exit Code 0**.
