---
trigger: model_decision
description: >-
  Mandatory Pre-Sell Momentum & Anti-Breakevenitis Rule — Before selling or
  trimming any rebounding holding near personal breakeven, checks for Prior-Day
  Institutional Accumulation (>20SMA on >=1.3x volume), Pre-Conference Run-Up
  catalysts (0-48h), Peer Sympathy, and L2 Liquidity Vacuum (>5% to real Ask
  Wall), preferring 50/50 split + breakeven trailing stop over blind 100% flat
  exits. Use whenever evaluating a sell, trim, or breakeven exit.
---

# 🚀🛡️ MANDATORY RULE: PRE-SELL MOMENTUM CHECK & ANTI-BREAKEVENITIS EXIT STANDARD

## 🛑 Executive Directive
Never sell `100%` of a rebounding stock at a flat limit order solely because price returned to **your personal purchase price (Breakevenitis / Anchoring Bias)** — the market does not know or care what you paid; it only respects real moving averages, volume, catalysts, and Level-2 Ask Walls.

**Dec 1, 2026 Post-Mortem (`NVT` Lesson — Never Repeat):**
On `Nov 30, 2026`, `NVT` printed an **Institutional Accumulation Day** (reclaiming its 20-day SMA on `~1.44x` normal volume) right ahead of back-to-back CFO investor conferences (`UBS` Dec 1 `12:10 PM` + `Goldman Sachs` Dec 2 `10:50 AM`), while peers surged and the real L2 Ask Wall sat `~9%` higher. Exiting `100%` right at personal cost basis booked `$0` loss and funded the `SGOV` shield, **but** left immediate Day-2 conference follow-through profit on the table because momentum and upcoming conferences were not checked before clicking sell.

---

## 🔍 1. Mandatory 4-Point Pre-Sell Momentum Check (Run Before EVERY Sell / Trim!)

Before recommending a `100%` flat sell at breakeven or a small gain, check all **4 live signals** (Robinhood MCP + live `search_web`):

| # | Signal Name (Wall St Term) | Exact Live Check | Green = Runner Has Fuel | Red = Exhausted / Flat Exit OK |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **Institutional Accumulation Day** *(High-Volume 20-SMA Reclaim)* | Check prior 1–2 daily bars (`get_equity_historicals`) | Prior close **reclaimed 20-day SMA** on **`>= 1.3x` average volume** | Below 20-SMA or weak volume (`< 0.9x`) on bounce |
| **2** | **Pre-Conference / Event Run-Up** *(Catalyst Front-Running)* | Live `search_web` for company conferences, investor days, keynotes, or product launches in **next `0–48h`** | Positive investor conference / keynote / launch scheduled today or tomorrow | Negative probe, earnings cliff `< 72h`, or zero upcoming tailwind |
| **3** | **L2 Liquidity Vacuum** *(Distance to Real Ask Wall)* | Pull live `get_equity_price_book` | Nearest major L2 Ask Wall is **`> 5%` above** your breakeven price (thin ask book / air pocket up) | Heavy Ask Wall (`>= 1.25x` asks) sits right at or `< 2%` above breakeven |
| **4** | **Sector / Peer Sympathy** | Live `get_equity_quotes` on 2–3 direct peers | Direct sector leaders ripping **`>= +3%`** green together | Peers red or rolling over into hostile macro |

---

## ⚡ 2. Mandatory Exit Decision Matrix (Flat Sell vs. `$0`-Loss Runner)

* **If `0–1` Green Signals (Slamming Into a Real Wall / Hostile Macro Fade):**
  * **Flat Sell / Dynamic Harvest Approved** (apply [headline_spike_fade_and_dynamic_harvest_rule.md](file:///Users/karthik/Desktop/AI%20Resume/.agents/rules/headline_spike_fade_and_dynamic_harvest_rule.md)).
* **If `2+` Green Signals (Active Accumulation + Conference / Vacuum Runway):**
  * **BAN blind `100%` flat sell at `$0` loss (personal cost basis)!** Use one of these two **`$0`-Loss Profit-Capture Exits**:
    1. **Option A — `100%` `$0`-Loss Breakeven Stop-Loss / Ratchet *(DEFAULT — User Preferred!)*:**
       * **Never market/limit sell at `$0` loss** when momentum is active — instead, once price clears **`+1.0%` to `+1.5%` above cost basis** (avoiding instant 5-minute noise stop-hunts and `9:30–9:45 AM` opening wicks), place a **Stop-Loss right at `$0` loss (`Cost Basis`)**.
       * **Ratchet upward as it runs:** Every time price climbs another `+2%–3%` toward the real L2 Ask Wall, move the stop higher (e.g., `$116.00` breakeven ➔ `$117.50` ➔ `$118.50`) — guaranteeing **`$0` downside** while capturing `100%` of the Day-2 runner!
       * *(Important gap safeguard: Remember standard stop orders execute during regular hours `9:30 AM – 4:00 PM ET` and do not protect against overnight earnings/macro gaps — never hold a breakeven stop blindly into a `< 72h` earnings binary!)*
    2. **Option B — `50 / 50` Split + Breakeven Stop *(Only When Urgent Cash / Shield Rebuild Is Needed)*:**
       * Trim **`50%`** into strength to fund the `SGOV` Shield and protect the remaining **`50%`** with a `$0`-loss breakeven stop-loss.

---

## 📋 3. Mandatory Output Standard
Whenever advising on a sell or trim, explicitly state:
1. Prior-day **20-SMA & volume** check (`Accumulation Day` Yes/No),
2. Any **`0–48h` investor conference / micro catalyst** (`Pre-Conference Run-Up` Yes/No),
3. **Distance (`%`) to the nearest real L2 Ask Wall** (`Liquidity Vacuum` vs. `Overhead Wall`),
4. Clear choice between **Flat Exit**, **`50/50 + Breakeven Stop`**, or **Trailing Stop**, closed with `🟢 GREEN` / `🔴 RED` bullets pairing `Live Price` beside `Wall St Market Value` (`Cap / Shares`).
