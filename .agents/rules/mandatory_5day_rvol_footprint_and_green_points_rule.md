---
trigger: model_decision
description: >-
  Mandatory 5-Day RVOL Institutional Footprint, 1-Week Live RVOL Table & Green
  Points Reading Rule — Tracks the last 1 week (5-6 trading sessions) of live
  RVOL + Green/Red candle direction (never summing RVOL across days; RVOL is
  always >= 0 speed paired with candle/VWAP direction), classifies Wall Street's
  true footprint, and outputs BOTH the 1-Week Live RVOL Table and 4 plain-English
  Green Points before every buy, sell, stock read, or chart analysis.
---

# 📊🟢 MANDATORY RULE: 1-WEEK RVOL TABLE, INSTITUTIONAL FOOTPRINT & GREEN POINTS STANDARD

## 🛑 Executive Directive
Never judge Wall Street's intentions from **today's single RVOL number alone**, and **NEVER add two days' RVOL numbers together**. Whenever reading, analyzing, buying, selling, holding, or charting any stock, ALWAYS pull live Robinhood MCP data (`get_equity_historicals` `day` + `5minute`, `get_equity_fundamentals` consolidated `volume` & `average_volume_2_weeks`, and `get_equity_quotes`) and render **BOTH**:
1. The **1-Week Live RVOL & Footprint Table (`Nov/Mon → Today`, 5–6 trading sessions)**, AND
2. The **4-Bullet `🟢` Green Points Summary** directly beneath it in plain English.

---

## 🚗 1. The Speedometer Law (`RVOL >= 0` Speed vs. Buy/Sell Direction)
* **RVOL is a daily speed ratio, NOT a piggy bank — and can NEVER be negative (`>= 0`).** Every morning at `9:30 AM ET`, RVOL resets to `0` and compares **that single day's speed** against `1` normal day (`1.0x`).
* **Never sum RVOLs:** `Yesterday 1.44x + Today 0.38x` is **NOT `1.82x`** — across 2 days, combined RVOL is the **average (`0.91x`)**.
* **`1.0x` has ZERO built-in direction:** `1.0x` simply means normal traffic — it can be **🟢 Steady Buying** (green above VWAP), **🔴 Steady Selling** (red below VWAP), or **⚪ Tug-of-War / Absorption** (tight flat range on normal volume).
* **Half-Day & Morning Pacing:** On half-days (`3.5h` close) or live sessions, report **both** raw/clock-paced RVOL (vs. `2-Week Avg Vol`) and **True Time-of-Day RVOL** (5-minute same-clock window vs. prior `9–10` full days).

| RVOL Speed | Candle Direction + VWAP | What It Means (Positive vs. Negative) |
| :---: | :---: | :--- |
| **High (`1.5x – 3.0x+`)** | **🟢 Green (Up, > VWAP)** | **🟢 Strongly POSITIVE:** Institutions pressing the gas **forward** (real buying). |
| **High (`1.5x – 3.0x+`)** | **🔴 Red (Down, < VWAP)** | **🔴 Strongly NEGATIVE:** Institutions flooring it **in reverse** (real dumping). |
| **Normal (`~1.0x`)** | **🟢 Green / 🔴 Red / ⚪ Flat** | **Direction decides:** Steady buying, orderly selling, or tight institutional absorption. |
| **Low (`< 0.7x`)** | **🔴 Red (Down)** | **🟢 Quietly POSITIVE:** Big funds are **not** selling the dip. |
| **Low (`< 0.7x`)** | **🟢 Green (Up)** | **🟡 Thin Float / Cautious:** Moves easily on light volume (Seller Strike if after Day-1 Surge, else weak bounce). |

---

## 🕵️ 2. The 4 Institutional 5-Day RVOL Footprints (How to Read the Movie!)

Always inspect the last **1 week (`5–6` trading sessions)** pairing each bar's `RVOL` (`Bar Volume / 2-Week Avg Volume`) with its candle direction (`🟢 Green` vs. `🔴 Red`) and intraday `VWAP`:

| # | 5-Day RVOL Footprint | Exact Tape Signature | What Wall Street Is Actually Doing | Exact Action (`Existing` vs. `New Cash`) |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **🟢 Real Institutional Accumulation** | **High RVOL (`>= 1.3x–1.5x`) on GREEN up days** + **Low RVOL (`< 0.8x`) on RED dip days** | Big funds are actively buying breakouts and refusing to sell pullbacks. | **Hold/trail winners**; buy quiet low-RVOL pullbacks to support (`>= 2:1` R:R). |
| **2** | **🔴 Real Distribution / Bear Trap** | **High RVOL (`>= 1.5x`) on RED drop days** + **Low RVOL (`< 0.8x`) on GREEN bounce days** | Big funds are dumping shares on drops; green bounces are hollow dead-cat traps. | **`$0.00` NEW BUYS (Falling Knife)**; trim weak/oversized stakes into green bounces. |
| **3** | **🟡 Day-1 High-RVOL Surge ➔ Day-2 Low-RVOL Float *(Seller Strike)*** | **Day 1 (`D-1`):** `>= 1.3x` GREEN reclaim of `20-SMA` · **Day 2 (`Today`):** `< 0.8x` GREEN jump on thin asks *(e.g. `1.4x+` 🟢 Day-1 reclaim followed by `< 0.5x` 🟢 Day-2 float)* | Big money already cleared out sellers yesterday; sellers pulled their offers, so price floats easily on tiny volume. | **Existing Shares:** Do NOT dump `100%` flat at breakeven — use `50/50` split or breakeven trailing stop.<br>**New Cash:** **`$0.00` DO NOT CHASE** thin Day-2 highs; wait for a pullback to Day-1 support. |
| **4** | **🟠 Churning / Exit Liquidity Trap** | **High RVOL (`>= 1.5x`)** while price stalls right beneath a major L2 Ask Wall or leaves long upper wicks | Retail is chasing headlines while institutions quietly sell inventory into the spike. | **Harvest profits / tighten stops**; zero chasing into overhead ask walls. |

---

## 📋🟢 3. Mandatory Output Pair: 1-Week Live RVOL Table + 4-Bullet Green Points

Whenever reading a stock's tape, volume, entry, or exit, ALWAYS render **Part A (Table)** immediately followed by **Part B (`🟢` Green Points)**:

### Part A — Mandatory 1-Week Live RVOL & Footprint Table (`[TICKER]`)
Header line: `Live Price $X.XX` vs. `Wall St Market Value $X.XX` · `2-Week Avg Vol` · `20-SMA` · Live ET Timestamp.

| Trading Day | Open ➔ Close (High / Low) | Day Change | Candle Color | Volume | RVOL (vs. `2W Avg`) | What Wall Street Did (Plain English) |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `[D-5 → Today]` | `$O ➔ $C ($H / $L)` | `[+/-X.XX%]` | 🟢/🔴/⚪ `(+/-%)` | `[Vol]` | **`[X.XXx]` (🟢 Green / 🔴 Red / ⚪ Flat)** *(+ paced/ToD)* | `[1-line plain-English institutional read]` |

*(Always put `(🟢 Green)`, `(🔴 Red)`, or `(⚪ Flat)` directly inside the **`RVOL`** column cell — e.g., **`0.94x (🔴 Red)`**, **`1.05x (🟢 Green)`** — so speed and buy/sell direction read together in a single glance. Footer line: `5-Session Rolling Avg RVOL` — never summed — plus `1-Week Price Move %`.)*

### Part B — Mandatory 4-Bullet `🟢` Green Points Summary
* 🟢 **5-Day RVOL Ribbon (`D-4 → Today`):** Exact 5-day sequence with candle colors (e.g., `0.68x🔴 ➔ 0.87x🟢 ➔ 0.30x🔴 ➔ 1.44x🟢 ➔ 0.38x🟢`) — reminding clearly that each day is its own speed, never summed.
* 🟢 **Who Is Winning Today (`Direction + VWAP`):** State whether volume is **BUYING (`🟢` Green > VWAP)**, **DUMPING (`🔴` Red < VWAP)**, or **Tug-of-War / Tight Digestion** (`~1.0x` flat shelf).
* 🟢 **Wall Street's True 1-Week Footprint:** Name the exact pattern (`Accumulation`, `Distribution`, `Day-1 Surge → Day-2 Seller Strike`, `Tight Bull-Flag Absorption`, or `Churning Trap`) in one plain sentence.
* 🟢 **Simple Action Reading (`Existing Shares` vs. `New Cash`):** Clear 1-line move connecting the 1-week volume movie directly to holding/trailing vs. waiting for a quiet pullback (`>= 2:1` R:R).

---

## 🖥️ 4. Chart Engine Integration
`TradingChartCoordinator._compute_rvol_info()` computes `last_5d` (last 5 bars' date, color, and RVOL ratio), `avg_5d_rvol`, and `footprint_label`, and `ReusableHtmlChartRenderer` displays the compact **`📊 5D RVOL`** ribbon (`id="fiveDayRvolStrip"`) cleanly inside `#catalystPredictorStrip` without cluttering the canvas.
