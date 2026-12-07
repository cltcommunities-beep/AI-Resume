"""Reusable Ticker-Agnostic HTML5 Canvas Renderer (MVVMC Reusable UI Layer — Rule 7).

Generates a clean, zero-foreign-leak, 4-row interactive 70-Pattern TradingChart HTML
document directly from live Robinhood MCP bundles & TradingChartReport in ~50 ms,
guaranteed to satisfy all 8 checks in validate_chart_contract.py + macOS jsc.
"""

from __future__ import annotations

import html as html_lib
import json
from typing import Any

from .business_health import GOVERNANCE_FREEZE_KEYWORDS
from .entry_signal import rvol_direction_fields
from .support_levels import aggregate_l2_zone_depth

from .models import (
    FactorStatus,
    InvestmentChecklistReport,
    L2OrderBookSnapshot,
    PatternLifecycleState,
    SupportLevelAssessment,
    Timeframe,
    TimeframeSeries,
    TradingChartReport,
    TwelveFactorValidationReport,
)


def _esc(text: Any) -> str:
    return html_lib.escape(str(text), quote=True)


def _compact_series(series: TimeframeSeries | None, limit: int | None = None) -> list[dict[str, Any]]:
    if not series or not series.bars:
        return []
    bars = series.bars[-limit:] if (limit and len(series.bars) > limit) else series.bars
    return [
        {
            "t": b.timestamp[:16],
            "o": round(b.open, 2),
            "h": round(b.high, 2),
            "l": round(b.low, 2),
            "c": round(b.close, 2),
            "v": int(b.volume),
            "live": bool(b.is_live_incomplete),
        }
        for b in bars
    ]


def _normalize_bar_list(raw_bars: Any) -> list[dict[str, Any]]:
    """Normalizes raw Robinhood MCP bar dicts, OHLCVBar objects, or compact dicts to {t,o,h,l,c,v,live}."""
    if not raw_bars or not isinstance(raw_bars, (list, tuple)):
        return []
    out: list[dict[str, Any]] = []
    for b in raw_bars:
        if isinstance(b, dict):
            if b.get("interpolated"):
                continue
            if all(k in b for k in ("o", "h", "l", "c")):
                out.append(
                    {
                        "t": str(b.get("t", ""))[:16],
                        "o": round(float(b["o"]), 2),
                        "h": round(float(b["h"]), 2),
                        "l": round(float(b["l"]), 2),
                        "c": round(float(b["c"]), 2),
                        "v": int(float(b.get("v", 0) or 0)),
                        "live": bool(b.get("live", False)),
                    }
                )
            else:
                try:
                    o_v = float(b.get("open_price", b.get("open_value", b.get("open", 0))) or 0)
                    h_v = float(b.get("high_price", b.get("high_value", b.get("high", 0))) or 0)
                    l_v = float(b.get("low_price", b.get("low_value", b.get("low", 0))) or 0)
                    c_v = float(b.get("close_price", b.get("close_value", b.get("close", 0))) or 0)
                    v_v = int(float(b.get("volume", 0) or 0))
                except (TypeError, ValueError):
                    continue
                if o_v <= 0 or c_v <= 0:
                    continue
                out.append(
                    {
                        "t": str(b.get("begins_at", b.get("timestamp", "")))[:16],
                        "o": round(o_v, 2),
                        "h": round(max(h_v, o_v, c_v), 2),
                        "l": round(min(l_v, o_v, c_v), 2),
                        "c": round(c_v, 2),
                        "v": v_v,
                        "live": bool(b.get("is_live_incomplete", False)),
                    }
                )
        elif hasattr(b, "open") and hasattr(b, "close"):
            out.append(
                {
                    "t": str(getattr(b, "timestamp", ""))[:16],
                    "o": round(float(b.open), 2),
                    "h": round(float(b.high), 2),
                    "l": round(float(b.low), 2),
                    "c": round(float(b.close), 2),
                    "v": int(float(getattr(b, "volume", 0) or 0)),
                    "live": bool(getattr(b, "is_live_incomplete", False)),
                }
            )
    return out


def _fmt_shs_compact(shares: float) -> str:
    if shares >= 1_000_000:
        return f"{shares / 1_000_000:.1f}M"
    if shares >= 1_000:
        return f"{shares / 1_000:.1f}k"
    return f"{int(round(shares))}"


def _fmt_usd_compact(usd: float) -> str:
    if usd >= 1_000_000:
        return f"${usd / 1_000_000:.2f}M"
    if usd >= 1_000:
        return f"${usd / 1_000:.0f}k"
    return f"${usd:.0f}"


def _select_resistance_levels(
    spot: float,
    l2_book: L2OrderBookSnapshot | None,
    daily: TimeframeSeries | None,
    weekly: TimeframeSeries | None = None,
    *,
    is_market: bool = False,
) -> list[dict[str, Any]]:
    """Selects up to 2 realistic nearby overhead resistance ceilings (R1, R2) combining:
    1. Institutional L2 Ask Walls (>= spot * 1.001, filtering out distant tiny retail dust asks)
    2. Key technical overhead ceilings (20-SMA, 200-SMA, 50-SMA, 20d/60d swing highs)
    3. ATR fallback when neither L2 nor historical ceilings are available.
    Returns ascending list of dicts: [{price, shares, notional_usd, label, source}].
    """
    if spot <= 0:
        return []
    atr = (
        float(daily.latest_atr)
        if (daily and getattr(daily, "latest_atr", None))
        else max(spot * (0.015 if is_market else 0.03), 0.5)
    )
    max_ask_px = spot * (1.14 if is_market else 1.30)
    min_sep_pct = 0.0055 if is_market else 0.015

    # 1. Institutional L2 ask wall candidates (allow immediate walls from +0.1%, reject far dust asks)
    l2_cands: list[dict[str, Any]] = []
    if l2_book and l2_book.ask_walls:
        above_asks = [w for w in l2_book.ask_walls if spot * 1.001 <= w.price <= max_ask_px]
        max_notional = max((float(w.notional_usd) for w in above_asks), default=0.0)
        for w in above_asks:
            # Dust filter: far-away (>+3%) tiny retail asks (<$50k and <8% of top wall, or <100 shares) must not steal R1/R2
            is_far = w.price > spot * 1.03
            is_dust = is_far and (
                (float(w.notional_usd) < max(50_000.0, max_notional * 0.08))
                or (float(w.shares) < 100.0)
            )
            if is_dust:
                continue
            l2_cands.append(
                {
                    "price": round(float(w.price), 2),
                    "shares": float(w.shares),
                    "notional_usd": float(w.notional_usd),
                    "label": f"L2 Ask Wall ({_fmt_shs_compact(w.shares)} shs)",
                    "source": "L2",
                }
            )
    # Cluster nearby L2 walls within min_sep_pct keeping the strongest (tie-break: highest price inside tight cluster)
    l2_cands.sort(key=lambda x: (-x["notional_usd"], -x["price"]))
    clustered_l2: list[dict[str, Any]] = []
    for c in l2_cands:
        if all(abs(c["price"] - ex["price"]) / spot >= min_sep_pct for ex in clustered_l2):
            clustered_l2.append(c)
    clustered_l2.sort(key=lambda x: x["price"])

    # 2. Key technical overhead ceilings (20-SMA, 200-SMA, 50-SMA, 20d/60d swing highs)
    tech_cands: list[dict[str, Any]] = []
    if daily and daily.bars:
        sma_defs = [
            ("20-SMA", daily.sma20[-1] if daily.sma20 else None),
            ("200-SMA", daily.sma200[-1] if daily.sma200 else None),
            ("50-SMA", daily.sma50[-1] if daily.sma50 else None),
        ]
        for lbl, sv in sma_defs:
            if sv is not None and spot * 1.003 <= float(sv) <= max_ask_px:
                tech_cands.append(
                    {
                        "price": round(float(sv), 2),
                        "shares": 0.0,
                        "notional_usd": 0.0,
                        "label": f"{lbl} Resistance",
                        "source": "SMA",
                    }
                )
        for win, lbl in ((20, "20d High"), (60, "60d High")):
            if len(daily.bars) >= 5:
                hi = max(float(b.high) for b in daily.bars[-win:])
                if spot * 1.008 <= hi <= max_ask_px:
                    tech_cands.append(
                        {
                            "price": round(hi, 2),
                            "shares": 0.0,
                            "notional_usd": 0.0,
                            "label": f"{lbl} Ceiling",
                            "source": "SWING",
                        }
                    )
    elif weekly and weekly.bars:
        hi_w = max(float(b.high) for b in weekly.bars[-12:])
        if spot * 1.008 <= hi_w <= max_ask_px:
            tech_cands.append(
                {
                    "price": round(hi_w, 2),
                    "shares": 0.0,
                    "notional_usd": 0.0,
                    "label": "12W High Ceiling",
                    "source": "SWING",
                }
            )
    # Deduplicate close technical ceilings (preferring SMA over raw swing, then higher-priority 200/50/20-SMA)
    tech_cands.sort(key=lambda x: (x["price"], 0 if x["source"] == "SMA" else 1))

    # 3. Combine realistically: prioritize nearby L2 walls first, then fill/pair with nearest major SMAs/swings
    chosen: list[dict[str, Any]] = []
    # Keep up to 2 real L2 walls if they are well-separated; otherwise take nearest L2 wall + nearest major technical ceiling
    for c in clustered_l2:
        if len(chosen) >= 2:
            break
        if all(abs(c["price"] - ex["price"]) / spot >= min_sep_pct for ex in chosen):
            chosen.append(c)

    if len(chosen) < 2:
        # Prefer SMAs (200-SMA / 50-SMA / 20-SMA) before raw swing highs so R2 lands on institutional moving averages
        ordered_tech = sorted(
            tech_cands,
            key=lambda x: (0 if x["source"] == "SMA" else 1, x["price"]),
        )
        for tc in ordered_tech:
            if len(chosen) >= 2:
                break
            if all(abs(tc["price"] - ex["price"]) / spot >= min_sep_pct for ex in chosen):
                chosen.append(tc)

    if not chosen:
        chosen = [
            {"price": round(spot + 2.0 * atr, 2), "shares": 0.0, "notional_usd": 0.0, "label": "+2 ATR Ceiling", "source": "ATR"},
            {"price": round(spot + 4.0 * atr, 2), "shares": 0.0, "notional_usd": 0.0, "label": "+4 ATR Ceiling", "source": "ATR"},
        ]
    elif len(chosen) == 1:
        r1p = chosen[0]["price"]
        r2p = round(max(r1p * (1.015 if is_market else 1.04), r1p + 1.5 * atr), 2)
        chosen.append({"price": r2p, "shares": 0.0, "notional_usd": 0.0, "label": "Next Major Ceiling", "source": "ATR"})

    chosen.sort(key=lambda x: x["price"])
    return chosen[:2]


def _pick_dynamic_levels(
    spot: float,
    l2_book: L2OrderBookSnapshot | None,
    daily: TimeframeSeries | None,
    weekly: TimeframeSeries | None,
    support_levels: tuple[SupportLevelAssessment, ...] = (),
    is_market: bool = False,
) -> tuple[list[dict[str, Any]], float, float, float]:
    """Builds clean S1/S2/S3 Bid Floors (from 6-Factor Institutional Engine) and realistic Ask/Resistance Walls."""
    levels: list[dict[str, Any]] = []
    min_ok = spot * 0.55

    has_book_depth = bool(
        l2_book and (l2_book.effective_bid_levels > 0 or l2_book.effective_ask_levels > 0)
    )

    # Select up to 2 realistic nearby Resistance / Ask Walls (R1, R2) via shared institutional helper
    res_list = _select_resistance_levels(spot, l2_book, daily, weekly, is_market=is_market)
    tagged_res = [(f"R{i + 1}", rc) for i, rc in enumerate(res_list)]
    tagged_res.sort(key=lambda x: -float(x[1]["price"]))
    for idx, (rtier, rc) in enumerate(tagged_res):
        ap = float(rc["price"])
        lbl = str(rc.get("label", "Resistance"))
        zone_a = aggregate_l2_zone_depth(l2_book, ap, side="ask", band_pct=0.01) if has_book_depth else {}
        q_a = int(zone_a.get("queues", 0) or 0)
        shs = max(float(rc.get("shares", 0.0)), float(zone_a.get("shares", 0.0) or 0.0))
        notional = max(float(rc.get("notional_usd", 0.0)), float(zone_a.get("usd", 0.0) or 0.0))
        if shs > 0:
            q_tag = f"{q_a}A·" if q_a > 0 else "A·"
            pill_tag = f"${ap:.2f} {rtier} {q_tag}{_fmt_shs_compact(shs)}"
            not_txt = f" ({q_a}+ sell orders · {int(round(shs)):,} shs · {_fmt_usd_compact(notional)} resting)"
            hdr = f"🔴 {rtier} Ask Wall (${ap:.2f} · {q_a}+ sells · {int(round(shs)):,} shs)"
        elif has_book_depth:
            pill_tag = f"${ap:.2f} {rtier} 0A"
            not_txt = f" ({lbl} · 0 live L2 sell orders in ±1% zone)"
            hdr = f"🔴 {rtier} {lbl} (${ap:.2f} · 0 live asks)"
        else:
            pill_tag = f"${ap:.2f} {rtier} (0A)"
            not_txt = f" ({lbl} · L2 Closed: 0 live sells)"
            hdr = f"🔴 {rtier} {lbl} (${ap:.2f} · L2 Closed)"
        levels.append(
            {
                "price": round(ap, 2),
                "text": pill_tag,
                "color": "#f43f5e" if rtier == "R2" else "#f97316",
                "actionHeader": hdr,
                "actionTake": f"Overhead supply / resistance shelf{not_txt}. Profit-harvest / rejection zone — avoid chasing into overhead ceilings.",
            }
        )

    # Prefer 6-Factor Institutional SupportLevelAssessments when supplied
    if support_levels and len(support_levels) >= 3:
        tier_style = {
            "S1": ("#10b981", "🟢 S1 L2 Bid Floor"),
            "S2": ("#22d3ee", "🟢 S2 Deep L2 Bid Floor"),
            "S3": ("#38bdf8", "🛡️ S3 Structural Floor"),
        }
        ordered = sorted(support_levels[:3], key=lambda x: -x.price)
        for sup in ordered:
            col, hdr = tier_style.get(sup.tier, ("#38bdf8", f"🛡️ {sup.tier} Floor"))
            delta_tag = f"{sup.delta_status} ({sup.delta_pct:+.0f}%)" if sup.delta_pct is not None else sup.delta_status
            react_tag = (
                f"{sup.reaction_label} {sup.reaction_holds}/{sup.reaction_touches} (+{sup.reaction_avg_bounce_pct:.1f}%)"
                if sup.reaction_touches > 0
                else "UNTESTED"
            )
            zone_b = (
                aggregate_l2_zone_depth(l2_book, sup.price, side="bid", band_pct=0.01, support_assessment=sup)
                if has_book_depth
                else {}
            )
            q_b = max(int(sup.cluster_tick_count or 0), int(zone_b.get("queues", 0) or 0)) if has_book_depth else 0
            shs_int = int(round(max(float(sup.cluster_bid_shares or 0.0), float(zone_b.get("shares", 0.0) or 0.0)))) if has_book_depth else 0
            shs_label = (
                f"{q_b}+ bids · {shs_int:,} shs"
                if shs_int > 0
                else ("0 live shs (Mkt Closed)" if not has_book_depth else "0 live bids in ±1%")
            )
            if shs_int > 0:
                q_tag = f"{q_b}B·" if q_b > 0 else "B·"
                pill_cnt = f"{q_tag}{_fmt_shs_compact(shs_int)}"
            elif has_book_depth:
                pill_cnt = "0B"
            else:
                pill_cnt = "(0B)"
            levels.append(
                {
                    "price": round(sup.price, 2),
                    "text": f"${sup.price:.2f} {sup.tier} {pill_cnt}",
                    "color": col,
                    "actionHeader": f"{hdr} (${sup.price:.2f} · {shs_label} · {sup.factors.total_score:.1f}/100)",
                    "actionTake": (
                        f"Cluster ${sup.cluster_low:.2f}–${sup.cluster_high:.2f} ({q_b} bid ticks {sup.concentration_label}, {_fmt_usd_compact(sup.cluster_bid_usd)}) · "
                        f"Competing Asks {_fmt_usd_compact(sup.competing_ask_usd)} · B/A {sup.local_imbalance_ratio:.2f}x (Book {sup.book_imbalance_ratio:.2f}x) · "
                        f"ΔTime {delta_tag} · Price React {react_tag}. "
                        f"RVOL Rule: Quiet red (<0.9x) + green bounce (>=1.5x) = HOLD; heavy red (>=1.5x) slice = BROKEN, wait for next floor!"
                    ),
                }
            )
        return levels, round(ordered[0].price, 2), round(ordered[1].price, 2), round(ordered[2].price, 2)

    # Fallback path if caller invoked renderer directly without coordinator support_levels
    bid_prices: list[tuple[float, float, float]] = []
    if l2_book and l2_book.bid_walls:
        for w in l2_book.bid_walls:
            if min_ok <= w.price <= spot * 0.995:
                if all(abs(w.price - ep) / max(spot, 1e-6) >= 0.02 for ep, _, _ in bid_prices):
                    bid_prices.append((w.price, w.shares, w.notional_usd))
            if len(bid_prices) >= 3:
                break

    hist_lows: list[float] = []
    if daily and daily.bars:
        hist_lows.append(min(b.low for b in daily.bars[-20:]))
        hist_lows.append(min(b.low for b in daily.bars[-60:]))
        hist_lows.append(min(b.low for b in daily.bars))
    elif weekly and weekly.bars:
        hist_lows.append(min(b.low for b in weekly.bars[-12:]))
        hist_lows.append(min(b.low for b in weekly.bars))

    for hl in hist_lows:
        if len(bid_prices) >= 3:
            break
        if min_ok <= hl < spot * 0.995 and all(abs(hl - ep) / max(spot, 1e-6) >= 0.02 for ep, _, _ in bid_prices):
            bid_prices.append((hl, 0.0, 0.0))

    while len(bid_prices) < 3:
        mult = 0.94 - 0.04 * len(bid_prices)
        bid_prices.append((round(spot * mult, 2), 0.0, 0.0))

    bid_prices.sort(key=lambda x: -x[0])
    s1, s2, s3 = bid_prices[0][0], bid_prices[1][0], bid_prices[2][0]
    bid_meta = [
        ("S1 BID", "#10b981", "🟢 S1 L2 Bid Floor", "Primary institutional bid cushion — first staged demand watch."),
        ("S2 BID", "#22d3ee", "🟢 S2 Deep L2 Bid Floor", "Secondary deep institutional support — preferred risk/reward staging floor."),
        ("S3 FLOOR", "#38bdf8", "🛡️ S3 Structural Floor", "Multi-month structural defense — ultimate stop/invalidation watch."),
    ]
    for (bp, shs, notional), (tag, col, hdr, desc) in zip(bid_prices[:3], bid_meta):
        shs_pill = f" {_fmt_shs_compact(shs)}" if shs > 0 else ""
        not_txt = f" ({int(round(shs)):,} shs · {_fmt_usd_compact(notional)} resting)" if shs > 0 else ""
        levels.append(
            {
                "price": round(bp, 2),
                "text": f"${bp:.2f} {tag.split()[0]}{shs_pill}",
                "color": col,
                "actionHeader": f"{hdr} (${bp:.2f}" + (f" · {int(round(shs)):,} shs)" if shs > 0 else ")"),
                "actionTake": f"{desc}{not_txt}",
            }
        )

    return levels, round(s1, 2), round(s2, 2), round(s3, 2)


class ReusableHtmlChartRenderer:
    """Implements ChartHtmlRendererProtocol with zero hardcoded ticker/price leaks."""

    def render(self, report: TradingChartReport, render_ctx: dict[str, Any]) -> str:
        sym = report.symbol.upper()
        spot = report.live_price if report.live_price > 0 else 1.0
        mkt_val = report.market_value if report.market_value is not None else spot
        all_series: dict[Timeframe, TimeframeSeries] = render_ctx.get("all_series", {})
        l2_book: L2OrderBookSnapshot | None = render_ctx.get("l2_book")

        daily = all_series.get(Timeframe.DAILY)
        weekly = all_series.get(Timeframe.WEEKLY)
        monthly = all_series.get(Timeframe.MONTHLY)

        daily_limit = min(int(render_ctx.get("daily_limit", 126)), 126)
        all_daily_bars = _compact_series(daily, limit=260)
        daily_bars = _compact_series(daily, limit=daily_limit)
        weekly_bars = _compact_series(weekly, limit=160)
        monthly_bars = _compact_series(monthly, limit=120)

        # Intraday normalization: convert raw Robinhood 5m bars or compact dicts to {t,o,h,l,c,v,live}
        today_bars = _normalize_bar_list(render_ctx.get("today_bars")) or daily_bars[-5:] or daily_bars
        two_day_bars = _normalize_bar_list(render_ctx.get("two_day_bars")) or daily_bars[-10:] or daily_bars
        default_tf = str(render_ctx.get("default_tf", "3M")).upper()
        if default_tf == "1D":
            default_tf = "3M"
        if default_tf not in ("TODAY", "1M", "3M", "6M", "2D", "1W"):
            default_tf = "3M"

        # Background 50/200-SMA Death Cross / Golden Cross label (computed from full 1-year daily bars)
        sma_cross_tag = ""
        if daily and daily.sma50 and daily.sma200 and daily.sma50[-1] is not None and daily.sma200[-1] is not None:
            s50_v, s200_v = float(daily.sma50[-1]), float(daily.sma200[-1])
            sma_cross_tag = (
                f"(☠️ Death Cross 50 ${s50_v:.1f} &lt; 200 ${s200_v:.1f})"
                if s50_v < s200_v
                else f"(✨ Golden Cross 50 ${s50_v:.1f} &gt; 200 ${s200_v:.1f})"
            )

        # Live RVOL Header Pill
        rvol_info = render_ctx.get("rvol_info")
        if not rvol_info:
            vols_d = [float(b.volume) for b in (daily.bars if daily else ()) if float(b.volume) > 0]
            tv_d = vols_d[-1] if vols_d else 0.0
            av_d = (sum(vols_d[-21:-1]) / max(len(vols_d[-21:-1]), 1)) if len(vols_d) >= 6 else (sum(vols_d) / max(len(vols_d), 1) if vols_d else 0.0)
            rv_d = (tv_d / av_d) if av_d > 0 else 1.0
            last_bar_d = daily.bars[-1] if (daily and daily.bars) else None
            rvol_info = {
                "rvol": round(rv_d, 2),
                "today_vol": tv_d,
                "avg_vol_20d": av_d,
                "avg_vol_30d": av_d,
                **rvol_direction_fields(
                    rv_d,
                    float(last_bar_d.open) if last_bar_d else 0.0,
                    float(last_bar_d.close) if last_bar_d else 0.0,
                ),
            }
        rv_val = float(rvol_info.get("rvol", 1.0))
        rv_status = str(rvol_info.get("status", "QUIET"))
        if rv_status == "SELL SURGE":
            rv_cls = "border-rose-500/60 bg-rose-500/15 text-rose-300"
        elif rv_val >= 1.5:
            rv_cls = "border-emerald-500/50 bg-emerald-500/15 text-emerald-300"
        elif rv_val >= 0.8:
            rv_cls = "border-slate-500/50 bg-slate-700/40 text-slate-200"
        else:
            rv_cls = "border-amber-500/50 bg-amber-500/15 text-amber-300"
        tv_m = float(rvol_info.get("today_vol", 0.0)) / 1e6
        av_m = float(rvol_info.get("avg_vol_30d", rvol_info.get("avg_vol_20d", 0.0))) / 1e6
        rvol_vol_str = f" · {tv_m:.1f}M vs {av_m:.1f}M avg" if av_m > 0 else ""
        rvol_dir = rvol_info.get("direction")
        rvol_dir_str = f" · last candle {'GREEN (buyers)' if rvol_dir == 'BUY' else 'RED (sellers)'}" if rvol_dir else ""
        rvol_header_badge_html = (
            f'<span id="rvolHeaderBadge" title="Relative Volume (RVOL) = Today Shares / 30d Avg Shares (size of the crowd). '
            f'Candle color shows who won: 1.5x+ on GREEN = BUY SURGE, 1.5x+ on RED = SELL SURGE; under 0.8x = Quiet{rvol_dir_str}" '
            f'class="px-1.5 py-0.5 rounded border font-extrabold text-[10px] tab-num {rv_cls}">'
            f'{_esc(rvol_info.get("emoji", "🟡"))} RVOL {rv_val:.2f}x {_esc(rv_status)}{rvol_vol_str}</span>'
        )

        # Entry Score + Exit Watch strip (Location + Crowd + Winner + R:R gate)
        entry_signal = render_ctx.get("entry_signal")
        entry_score_strip_html = ""
        vwap_points: list[dict[str, Any]] = []
        if entry_signal and entry_signal.get("checks"):
            vwap_points = list(entry_signal.get("vwap_points") or [])

            def _st_cls(st: str) -> str:
                if st in ("PASS", "OK"):
                    return "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                if st in ("FAIL", "ALERT"):
                    return "border-rose-500/40 bg-rose-500/15 text-rose-300"
                return "border-amber-500/40 bg-amber-500/15 text-amber-300"

            es_pills: list[str] = []
            for c_idx, ck in enumerate(list(entry_signal["checks"]) + [entry_signal.get("rr_check")]):
                if not ck:
                    continue
                sep = '<span class="font-bold text-slate-400">+</span>' if c_idx > 0 else ""
                es_pills.append(
                    f'{sep}<span title="{_esc(ck["tip"])}" class="px-1.5 py-0.5 rounded border font-bold cursor-help {_st_cls(ck["status"])}">'
                    f'{_esc(ck["icon"])} {_esc(ck["name"])} {_esc(ck["mark"])} {_esc(ck["label"])}</span>'
                )
            vst_e = entry_signal.get("verdict_status", "WAIT")
            ve_cls = (
                "border-emerald-400 bg-emerald-500/20 text-emerald-200"
                if vst_e == "PASS"
                else ("border-rose-400 bg-rose-500/20 text-rose-200" if vst_e == "FAIL" else "border-amber-400 bg-amber-500/20 text-amber-200")
            )
            ex_pills: list[str] = []
            for ex in entry_signal.get("exit_watch") or []:
                ex_pills.append(
                    f'<span title="{_esc(ex["tip"])}" class="px-1.5 py-0.5 rounded border font-bold cursor-help {_st_cls(ex["status"])}">'
                    f'{_esc(ex["icon"])} {_esc(ex["label"])}</span>'
                )
            sess = entry_signal.get("session_state", "CLOSED")
            sess_lbl = {"OPEN": "🟢 Market open", "OPENING": "🟡 Opening window (9:30–9:45)", "CLOSED": "⚫ Market closed"}.get(sess, sess)
            pace = entry_signal.get("rvol_pace")
            pace_lbl = f" · RVOL pace {float(pace):.2f}x" if pace is not None else ""
            entry_score_strip_html = (
                '<div id="entryScoreStrip" class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-700/60 text-[10px] tab-num">'
                '<span class="font-extrabold text-sky-300" title="ENTER only when Location + Crowd + Winner are all ✅ and R:R is 2.0x or better. Checked after 9:45 AM ET.">🚦 ENTRY SCORE:</span>'
                + "".join(es_pills)
                + '<span class="font-bold text-slate-400">=</span>'
                + f'<span class="px-2 py-0.5 rounded border font-extrabold {ve_cls}">{_esc(entry_signal.get("verdict", ""))}</span>'
                + f'<span class="text-slate-400 font-semibold">{_esc(sess_lbl)}{_esc(pace_lbl)}</span>'
                + '</div>'
                + '<div id="exitWatchStrip" class="flex flex-wrap items-center gap-1.5 text-[10px] tab-num">'
                '<span class="font-extrabold text-rose-300" title="EXIT on any one: target hit, floor breaks on heavy red volume, or sellers take over below VWAP.">🚪 EXIT WATCH:</span>'
                + "".join(ex_pills)
                + '</div>'
            )

        # 1-Line 4-Pillar Big Formula Strip
        big_formula = render_ctx.get("big_formula")
        big_formula_strip_html = ""
        if big_formula and big_formula.get("pillars"):
            bf_pills: list[str] = []
            for p_idx, pf in enumerate(big_formula["pillars"]):
                pst = pf["status"]
                p_ico = "🟢" if pst == "PASS" else ("🟡" if pst == "WARNING" else "🔴")
                p_cls = (
                    "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                    if pst == "PASS"
                    else ("border-amber-500/40 bg-amber-500/15 text-amber-300" if pst == "WARNING" else "border-rose-500/40 bg-rose-500/15 text-rose-300")
                )
                plus_sep = '<span class="font-bold text-slate-400">+</span>' if p_idx > 0 else ""
                bf_pills.append(
                    f'{plus_sep}<span title="{_esc(pf["tip"])}" class="px-1.5 py-0.5 rounded border font-bold cursor-help {p_cls}">'
                    f'{_esc(pf["name"])}: {p_ico} {_esc(pf["label"])}</span>'
                )
            vst = big_formula.get("verdict_status", "WARNING")
            v_cls = (
                "border-emerald-400 bg-emerald-500/20 text-emerald-200"
                if vst == "PASS"
                else ("border-amber-400 bg-amber-500/20 text-amber-200" if vst == "WARNING" else "border-rose-400 bg-rose-500/20 text-rose-200")
            )
            big_formula_strip_html = (
                '<div id="bigFormulaStrip" class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-700/60 text-[10px] tab-num">'
                '<span class="font-extrabold text-amber-300">⚡ BIG FORMULA:</span>'
                + "".join(bf_pills)
                + '<span class="font-bold text-slate-400">=</span>'
                + f'<span class="px-2 py-0.5 rounded border font-extrabold {v_cls}">{_esc(big_formula.get("verdict", ""))}</span>'
                + '</div>'
            )

        active_neckline = render_ctx.get("active_neckline")
        risk_reward_box = render_ctx.get("risk_reward_box")
        rr_header_badge_html = ""
        rr_eligible = bool(risk_reward_box.get("eligible", True)) if risk_reward_box else False
        rr_chk_html = (
            '<label class="flex items-center gap-1 cursor-pointer font-semibold text-emerald-300">'
            '<input id="chkRrBox" type="checkbox" checked class="cursor-pointer" />'
            '<span>🎯 Risk/Reward Box</span>'
            '</label>'
        )
        if risk_reward_box:
            rr_r = float(risk_reward_box.get("rr_ratio", 0.0))
            if not rr_eligible:
                reasons_str = " · ".join(str(x) for x in (risk_reward_box.get("ineligible_reasons") or ())) or "Fails R:R eligibility gate"
                rr_tip = f"NOT ELIGIBLE for Risk/Reward (visual box hidden on chart): {reasons_str}"
                rr_header_badge_html = (
                    f'<span id="rrHeaderBadge" title="{_esc(rr_tip)}" '
                    f'class="px-1.5 py-0.5 rounded border font-extrabold text-[10px] tab-num cursor-help border-rose-500/60 bg-rose-500/15 text-rose-300">'
                    f'🚫 R:R NOT ELIGIBLE (Box Hidden)</span>'
                )
                rr_chk_html = (
                    f'<label class="flex items-center gap-1 cursor-help font-semibold text-rose-400/80" title="{_esc(rr_tip)}">'
                    f'<input id="chkRrBox" type="checkbox" disabled class="opacity-40 cursor-not-allowed" />'
                    f'<span class="line-through">🎯 Risk/Reward Box</span>'
                    f'<span class="text-[9px] font-extrabold text-rose-300">(Not Eligible)</span>'
                    f'</label>'
                )
            else:
                rr_st = risk_reward_box.get("status", "WARNING")
                rr_cls = (
                    "border-emerald-500/50 bg-emerald-500/15 text-emerald-300"
                    if rr_st == "PASS"
                    else ("border-amber-500/50 bg-amber-500/15 text-amber-300" if rr_st == "WARNING" else "border-rose-500/50 bg-rose-500/15 text-rose-300")
                )
                rr_tip = (
                    f"Long Risk/Reward ({rr_r:.2f}x — {risk_reward_box.get('verdict', '')}): "
                    f"Entry ${risk_reward_box['entry']:.2f} · Target ${risk_reward_box['target']:.2f} (+${risk_reward_box['reward_per_share']:.2f} / +{risk_reward_box['reward_pct']:.1f}%) · "
                    f"Stop ${risk_reward_box['stop']:.2f} (-${risk_reward_box['risk_per_share']:.2f} / -{risk_reward_box['risk_pct']:.1f}%) · "
                    f"1% Risk Size: {risk_reward_box['sized_shares']:.2f} shs{risk_reward_box.get('capped_note', '')}"
                )
                rr_header_badge_html = (
                    f'<span id="rrHeaderBadge" title="{_esc(rr_tip)}" '
                    f'class="px-1.5 py-0.5 rounded border font-extrabold text-[10px] tab-num cursor-help {rr_cls}">'
                    f'🎯 R:R {rr_r:.2f}x {_esc(risk_reward_box.get("emoji", "🟡"))} '
                    f'(Risk -${risk_reward_box["risk_per_share"]:.2f} · Rew +${risk_reward_box["reward_per_share"]:.2f})</span>'
                )

        change_pct = float(render_ctx.get("change_pct", 0.0))
        reg_close = float(render_ctx.get("reg_close", spot))
        as_of_short = str(render_ctx.get("as_of_short", report.as_of[:16]))
        vix_val = render_ctx.get("vix")
        vix_str = f"VIX {float(vix_val):.2f}" if vix_val is not None else "Check Live VIX"
        weather_tag = str(render_ctx.get("weather_tag", "Check Tier-0 Weather Light"))
        account_info = render_ctx.get("account", {})
        peers: list[dict[str, Any]] = render_ctx.get("peers", [])
        events: list[str] = render_ctx.get("corporate_events", [])

        support_levels: tuple[SupportLevelAssessment, ...] = tuple(render_ctx.get("support_levels") or ())
        l2_history: tuple[L2OrderBookSnapshot, ...] = tuple(render_ctx.get("l2_history") or ())
        tv_annotations: dict[str, Any] = dict(render_ctx.get("tv_annotations") or {})

        has_live_l2 = bool(
            l2_book and (l2_book.effective_bid_levels > 0 or l2_book.effective_ask_levels > 0)
        )
        last_open_l2 = next(
            (s for s in reversed(l2_history) if s.effective_bid_levels > 0 or s.effective_ask_levels > 0),
            None,
        )
        display_l2_book = l2_book if has_live_l2 else (last_open_l2 or l2_book)

        is_market_mode = bool(render_ctx.get("is_market", False))
        res_levels_hud = _select_resistance_levels(
            spot, display_l2_book, daily, weekly, is_market=is_market_mode
        )
        r1_hud_px = round(float(res_levels_hud[0]["price"]), 2) if res_levels_hud else round(spot * 1.04, 2)
        l2_levels, s1, s2, s3 = _pick_dynamic_levels(
            spot, display_l2_book, daily, weekly, support_levels, is_market=is_market_mode
        )
        l2_ratio = display_l2_book.bid_ask_ratio if display_l2_book else 1.0

        # Build compact L2 Canvas HUD payload for top-left Buyers vs Sellers overlay on View A
        if display_l2_book and (display_l2_book.effective_bid_levels > 0 or display_l2_book.effective_ask_levels > 0):
            top_b_w = next(
                (w for w in display_l2_book.bid_walls if abs(w.price - spot) / max(spot, 1e-6) <= 0.20),
                display_l2_book.bid_walls[0] if display_l2_book.bid_walls else None,
            )
            top_a_w = next(
                (w for w in display_l2_book.ask_walls if abs(w.price - spot) / max(spot, 1e-6) <= 0.20),
                display_l2_book.ask_walls[0] if display_l2_book.ask_walls else None,
            )
            ref_ts_hud = (
                display_l2_book.captured_at[5:16].replace("T", " ")
                if len(display_l2_book.captured_at) >= 16
                else (display_l2_book.captured_at or "Last Open")
            )
            l2_canvas_hud: dict[str, Any] = {
                "has_depth": True,
                "mode": "LIVE L2" if has_live_l2 else f"LAST OPEN L2 ({ref_ts_hud})",
                "bid_levels": int(display_l2_book.effective_bid_levels),
                "ask_levels": int(display_l2_book.effective_ask_levels),
                "bid_shares": int(round(display_l2_book.effective_bid_shares)),
                "ask_shares": int(round(display_l2_book.effective_ask_shares)),
                "bid_usd": _fmt_usd_compact(display_l2_book.total_bid_usd or display_l2_book.near_bid_usd),
                "ask_usd": _fmt_usd_compact(display_l2_book.total_ask_usd or display_l2_book.near_ask_usd),
                "top_bid_str": (
                    f"${top_b_w.price:.2f} ({_fmt_shs_compact(top_b_w.shares)} shs)"
                    if top_b_w
                    else f"S1 ${s1:.2f}"
                ),
                "top_ask_str": (
                    f"${top_a_w.price:.2f} ({_fmt_shs_compact(top_a_w.shares)} shs)"
                    if top_a_w
                    else f"R1 ${r1_hud_px:.2f}"
                ),
                "ratio": round(l2_ratio, 2),
                "inside_bid": float(render_ctx.get("inside_bid") or 0.0),
                "inside_ask": float(render_ctx.get("inside_ask") or 0.0),
            }
        else:
            l2_canvas_hud = {
                "has_depth": False,
                "mode": "L2 CLOSED",
                "bid_levels": 0,
                "ask_levels": 0,
                "bid_shares": 0,
                "ask_shares": 0,
                "bid_usd": "$0",
                "ask_usd": "$0",
                "top_bid_str": f"S1 ${s1:.2f}",
                "top_ask_str": f"R1 ${r1_hud_px:.2f}",
                "ratio": 1.0,
                "inside_bid": float(render_ctx.get("inside_bid") or 0.0),
                "inside_ask": float(render_ctx.get("inside_ask") or 0.0),
            }

        # Build always-visible Live L2 Bid (Buy) / Ask (Sell) Count Strip + Inside Quote + Closed-Market / Index Handling
        cash_index_syms = {"SPX", "VIX", "NDX", "DJI", "RUT", "IXIC", "COMP", "TNX"}
        inside_bid = float(render_ctx.get("inside_bid") or 0.0)
        inside_ask = float(render_ctx.get("inside_ask") or 0.0)
        inside_quote_time = str(render_ctx.get("inside_quote_time") or "")
        inside_quote_pill = ""
        if inside_bid > 0 and inside_ask > 0:
            spread_val = max(inside_ask - inside_bid, 0.0)
            inside_quote_pill = (
                '<span class="px-1.5 py-0.5 rounded border border-cyan-500/40 bg-cyan-500/10 text-cyan-300 font-semibold">'
                f'📌 Inside Quote: Buy (Bid) ${inside_bid:.2f} · Sell (Ask) ${inside_ask:.2f} (Spread ${spread_val:.2f})</span>'
            )

        is_cash_index = (sym in cash_index_syms) or (
            bool(render_ctx.get("is_market", False))
            and not has_live_l2
            and last_open_l2 is None
            and inside_bid <= 0
            and inside_ask <= 0
        )

        l2_delta_badge_html = ""
        if has_live_l2 and l2_book and l2_history:
            first_hist = next(
                (s for s in l2_history if s.effective_bid_levels > 0 or s.effective_ask_levels > 0),
                None,
            )
            if first_hist is not None:
                b0 = first_hist.near_bid_shares or first_hist.effective_bid_shares
                a0 = first_hist.near_ask_shares or first_hist.effective_ask_shares
                b1 = l2_book.near_bid_shares or l2_book.effective_bid_shares
                a1 = l2_book.near_ask_shares or l2_book.effective_ask_shares
                bd_pct = ((b1 - b0) / max(b0, 1.0)) * 100.0 if b0 > 0 else 0.0
                ad_pct = ((a1 - a0) / max(a0, 1.0)) * 100.0 if a0 > 0 else 0.0
                n_snaps = 1 + len(l2_history)
                d_cls = "border-emerald-500/40 bg-emerald-500/15 text-emerald-300" if bd_pct > ad_pct + 10 else (
                    "border-rose-500/40 bg-rose-500/15 text-rose-300" if ad_pct > bd_pct + 10 else "border-sky-500/40 bg-sky-500/15 text-sky-300"
                )
                l2_delta_badge_html = (
                    f'<span class="px-1.5 py-0.5 rounded border font-bold {d_cls}">'
                    f'⏱️ ΔL2 ({n_snaps} snaps): Bids {bd_pct:+.0f}% shs · Asks {ad_pct:+.0f}% shs</span>'
                )

        def _build_l2_walls_card(
            book: L2OrderBookSnapshot,
            title_txt: str,
            border_cls: str,
            notice_html: str,
        ) -> str:
            cb_lvls = book.effective_bid_levels
            ca_lvls = book.effective_ask_levels
            ctb_shs = book.effective_bid_shares
            cta_shs = book.effective_ask_shares
            cnb_shs = book.near_bid_shares or ctb_shs
            cna_shs = book.near_ask_shares or cta_shs
            cnb_usd = book.near_bid_usd
            cna_usd = book.near_ask_usd
            ctb_usd = book.total_bid_usd or cnb_usd
            cta_usd = book.total_ask_usd or cna_usd
            c_ratio = book.bid_ask_ratio
            c_shs_ratio = book.share_ratio
            top5_b = [w for w in book.bid_walls if abs(w.price - spot) / max(spot, 1e-6) <= 0.20][:5] or list(book.bid_walls[:5])
            top5_a = [w for w in book.ask_walls if abs(w.price - spot) / max(spot, 1e-6) <= 0.20][:5] or list(book.ask_walls[:5])
            b_rows = "".join(
                f'<div class="flex justify-between border-b border-slate-800/60 py-0.5">'
                f'<span class="text-emerald-400 font-bold">${w.price:.2f}</span>'
                f'<span>{int(round(w.shares)):,} shs waiting to buy</span>'
                f'<span class="font-semibold text-emerald-300">{_fmt_usd_compact(w.notional_usd)}</span></div>'
                for w in top5_b
            ) or '<div class="muted-txt italic">No resting bids inside -20%</div>'
            a_rows = "".join(
                f'<div class="flex justify-between border-b border-slate-800/60 py-0.5">'
                f'<span class="text-rose-400 font-bold">${w.price:.2f}</span>'
                f'<span>{int(round(w.shares)):,} shs waiting to sell</span>'
                f'<span class="font-semibold text-rose-300">{_fmt_usd_compact(w.notional_usd)}</span></div>'
                for w in top5_a
            ) or '<div class="muted-txt italic">No resting asks inside +20%</div>'
            return (
                f'<div id="l2OrderBookCard" class="panel-bg rounded-lg border {border_cls} p-2.5 space-y-1.5 text-[10px] tab-num">'
                '<div class="flex flex-wrap items-center justify-between gap-1">'
                f'<span class="font-bold text-sky-400">{title_txt}</span>'
                f'<span class="font-semibold muted-txt">Buyers vs Sellers: <b class="text-emerald-400">{cb_lvls:,} Bid lvls / min {cb_lvls:,}+ buy orders</b> ({int(round(ctb_shs)):,} shs waiting to buy · {_fmt_usd_compact(ctb_usd)}) vs '
                f'<b class="text-rose-400">{ca_lvls:,} Ask lvls / min {ca_lvls:,}+ sell orders</b> ({int(round(cta_shs)):,} shs waiting to sell · {_fmt_usd_compact(cta_usd)}) · '
                f'±15%: {int(round(cnb_shs)):,}B vs {int(round(cna_shs)):,}A shs · Ratio <b>{c_ratio:.2f}x $</b> / <b>{c_shs_ratio:.2f}x shs</b></span>'
                '</div>'
                '<div class="grid grid-cols-1 sm:grid-cols-2 gap-2">'
                f'<div class="strip-bg rounded border p-2"><div class="font-bold text-emerald-400 mb-1">🟢 Top 5 Resting Bid Walls (Buyers Waiting · within -20%)</div>{b_rows}</div>'
                f'<div class="strip-bg rounded border p-2"><div class="font-bold text-rose-400 mb-1">🔴 Top 5 Resting Ask Walls (Sellers Waiting · within +20%)</div>{a_rows}</div>'
                '</div>'
                f'{notice_html}'
                '</div>'
            )

        if has_live_l2 and l2_book:
            b_lvls = l2_book.effective_bid_levels
            a_lvls = l2_book.effective_ask_levels
            nb_lvls = l2_book.near_bid_levels or b_lvls
            na_lvls = l2_book.near_ask_levels or a_lvls
            tb_shs = l2_book.effective_bid_shares
            ta_shs = l2_book.effective_ask_shares
            nb_shs = l2_book.near_bid_shares or tb_shs
            na_shs = l2_book.near_ask_shares or ta_shs
            nb_usd = l2_book.near_bid_usd
            na_usd = l2_book.near_ask_usd
            tb_usd = l2_book.total_bid_usd or nb_usd
            ta_usd = l2_book.total_ask_usd or na_usd
            shs_ratio = l2_book.share_ratio
            if l2_ratio >= 1.25:
                ratio_cls = "bg-emerald-500/15 border-emerald-500/40 text-emerald-300"
                ratio_lbl = f"Bid-Heavy {l2_ratio:.2f}x $"
            elif l2_ratio <= 0.80:
                ratio_cls = "bg-rose-500/15 border-rose-500/40 text-rose-300"
                ask_x = (1.0 / l2_ratio) if l2_ratio > 0 else 1.0
                ratio_lbl = f"Ask-Heavy {l2_ratio:.2f}x $ (Ask {ask_x:.2f}x)"
            else:
                ratio_cls = "bg-amber-500/15 border-amber-500/40 text-amber-300"
                ratio_lbl = f"Balanced {l2_ratio:.2f}x $"

            l2_count_strip_html = (
                '<div id="l2CountStrip" class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-700/60 text-[10px] tab-num">'
                '<span class="font-bold text-slate-300">🧱 Buyers &amp; Sellers Waiting (L2):</span>'
                f'<span class="px-1.5 py-0.5 rounded border border-emerald-500/40 bg-emerald-500/15 text-emerald-300 font-bold">'
                f'🟢 Buyers Waiting (Bids): {b_lvls:,} lvls ({b_lvls:,}+ buy orders) · {int(round(tb_shs)):,} shs waiting to buy ({_fmt_usd_compact(tb_usd)})</span>'
                f'<span class="px-1.5 py-0.5 rounded border border-rose-500/40 bg-rose-500/15 text-rose-300 font-bold">'
                f'🔴 Sellers Waiting (Asks): {a_lvls:,} lvls ({a_lvls:,}+ sell orders) · {int(round(ta_shs)):,} shs waiting to sell ({_fmt_usd_compact(ta_usd)})</span>'
                f'{inside_quote_pill}'
                f'<span class="px-1.5 py-0.5 rounded border border-slate-600/60 bg-slate-800/70 text-slate-200">'
                f'±15%: {nb_lvls:,}B ({int(round(nb_shs)):,} shs to buy · {_fmt_usd_compact(nb_usd)}) vs '
                f'{na_lvls:,}A ({int(round(na_shs)):,} shs to sell · {_fmt_usd_compact(na_usd)})</span>'
                f'<span class="px-1.5 py-0.5 rounded border font-bold {ratio_cls}">'
                f'⚖️ {ratio_lbl} · {shs_ratio:.2f}x shs</span>'
                f'{l2_delta_badge_html}'
                '</div>'
            )
            l2_viewc_card_html = _build_l2_walls_card(
                l2_book,
                f"🧱 Live Level-2 Order Book — Buyers &amp; Sellers Waiting ({_esc(sym)})",
                "border-sky-500/40",
                f'<div class="muted-txt text-[9.5px]">ℹ️ Exchanges combine multiple people bidding/offering the exact same price penny into one price queue — so <b>{b_lvls:,} Bid price queues = at least {b_lvls:,}+ buy orders waiting to buy {int(round(tb_shs)):,} shares</b>, and <b>{a_lvls:,} Ask price queues = at least {a_lvls:,}+ sell orders waiting to sell {int(round(ta_shs)):,} shares</b>.</div>',
            )
            l2_footer_badge = f"L2 {b_lvls:,}B Buy ({_fmt_shs_compact(tb_shs)} shs) / {a_lvls:,}A Sell ({_fmt_shs_compact(ta_shs)} shs) · {l2_ratio:.2f}x"
        elif not is_cash_index:
            if last_open_l2 is not None:
                rb_lvls = last_open_l2.effective_bid_levels
                ra_lvls = last_open_l2.effective_ask_levels
                rnb_lvls = last_open_l2.near_bid_levels or rb_lvls
                rna_lvls = last_open_l2.near_ask_levels or ra_lvls
                rtb_shs = last_open_l2.effective_bid_shares
                rta_shs = last_open_l2.effective_ask_shares
                rnb_shs = last_open_l2.near_bid_shares or rtb_shs
                rna_shs = last_open_l2.near_ask_shares or rta_shs
                rnb_usd = last_open_l2.near_bid_usd
                rna_usd = last_open_l2.near_ask_usd
                rtb_usd = last_open_l2.total_bid_usd or rnb_usd
                rta_usd = last_open_l2.total_ask_usd or rna_usd
                r_ratio = last_open_l2.bid_ask_ratio
                r_shs_ratio = last_open_l2.share_ratio
                ref_ts = (
                    last_open_l2.captured_at[11:16]
                    if len(last_open_l2.captured_at) >= 16
                    else (last_open_l2.captured_at or "Last Open Session")
                )
                l2_count_strip_html = (
                    '<div id="l2CountStrip" class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-700/60 text-[10px] tab-num">'
                    '<span class="font-bold text-slate-300">🧱 Buyers &amp; Sellers Waiting (L2):</span>'
                    f'<span class="px-1.5 py-0.5 rounded border border-emerald-500/40 bg-emerald-500/15 text-emerald-300 font-bold">'
                    f'🟢 Buyers Waiting (Bids · {_esc(ref_ts)}): {rb_lvls:,} lvls ({rb_lvls:,}+ buy orders) · {int(round(rtb_shs)):,} shs waiting to buy ({_fmt_usd_compact(rtb_usd)})</span>'
                    f'<span class="px-1.5 py-0.5 rounded border border-rose-500/40 bg-rose-500/15 text-rose-300 font-bold">'
                    f'🔴 Sellers Waiting (Asks · {_esc(ref_ts)}): {ra_lvls:,} lvls ({ra_lvls:,}+ sell orders) · {int(round(rta_shs)):,} shs waiting to sell ({_fmt_usd_compact(rta_usd)})</span>'
                    f'<span class="px-1.5 py-0.5 rounded border border-slate-600/60 bg-slate-800/70 text-slate-200">'
                    f'±15%: {rnb_lvls:,}B ({int(round(rnb_shs)):,} shs to buy · {_fmt_usd_compact(rnb_usd)}) vs '
                    f'{rna_lvls:,}A ({int(round(rna_shs)):,} shs to sell · {_fmt_usd_compact(rna_usd)}) · ⚖️ {r_ratio:.2f}x $ ({r_shs_ratio:.2f}x shs)</span>'
                    f'{inside_quote_pill}'
                    f'<span class="px-1.5 py-0.5 rounded border border-amber-500/40 bg-amber-500/15 text-amber-300 font-semibold">'
                    f'⏰ Mkt Closed (Live: 0 Buy lvls / 0 Sell lvls · Last Open L2 ({_esc(ref_ts)}) shown)</span>'
                    '</div>'
                )
                inside_note = (
                    f'Last Closing Inside Quote: <b class="text-emerald-400">Buy (Bid) ${inside_bid:.2f}</b> · '
                    f'<b class="text-rose-400">Sell (Ask) ${inside_ask:.2f}</b>. '
                    if inside_bid > 0 and inside_ask > 0
                    else ""
                )
                l2_viewc_card_html = _build_l2_walls_card(
                    last_open_l2,
                    f"🧱 Level-2 Buyers &amp; Sellers Waiting — Last Open Session {_esc(ref_ts)} ({_esc(sym)})",
                    "border-sky-500/40",
                    f'<div class="text-amber-300/90 text-[9.5px]">ℹ️ <b>How to Read Buyers &amp; Sellers Waiting:</b> Exchanges merge multiple people bidding at the same price penny into one queue — so <b>{rb_lvls:,} Bid price queues = at least {rb_lvls:,}+ buy orders waiting to buy {int(round(rtb_shs)):,} shares ({_fmt_usd_compact(rtb_usd)})</b>, and <b>{ra_lvls:,} Ask price queues = at least {ra_lvls:,}+ sell orders waiting to sell {int(round(rta_shs)):,} shares ({_fmt_usd_compact(rta_usd)})</b>. {inside_note}Live post-close book is currently 0B/0A while the market is closed; snapshot above is from {_esc(last_open_l2.captured_at or ref_ts)}.</div>',
                )
                l2_footer_badge = (
                    f"L2 {rb_lvls:,}B Buy ({_fmt_shs_compact(rtb_shs)} shs) / {ra_lvls:,}A Sell ({_fmt_shs_compact(rta_shs)} shs) ({ref_ts})"
                    + (f" · Inside ${inside_bid:.2f}/${inside_ask:.2f}" if inside_bid > 0 and inside_ask > 0 else "")
                )
            else:
                inside_card_line = (
                    f'<div class="text-cyan-300 font-semibold">📌 Last Closing Inside Quote: Buy (Bid) ${inside_bid:.2f} · Sell (Ask) ${inside_ask:.2f}'
                    + (f' (as of {_esc(inside_quote_time[:16].replace("T", " "))})' if inside_quote_time else "")
                    + '</div>'
                    if inside_bid > 0 and inside_ask > 0
                    else ""
                )
                l2_viewc_card_html = (
                    '<div id="l2OrderBookCard" class="panel-bg rounded-lg border border-amber-500/40 p-2.5 space-y-1 text-[10px] tab-num">'
                    f'<div class="font-bold text-amber-300">🧱 Level-2 Buyers &amp; Sellers Waiting ({_esc(sym)}) — ⏰ Market Closed (Live Book Cleared)</div>'
                    '<div class="muted-txt">Live Robinhood L2 currently reports <b class="text-emerald-400">0 Bid levels (Buy · 0 shs waiting to buy)</b> and <b class="text-rose-400">0 Ask levels (Sell · 0 shs waiting to sell)</b> because exchange order books clear after extended-hours close and repopulate when trading reopens.</div>'
                    f'{inside_card_line}'
                    '</div>'
                )
                l2_footer_badge = (
                    f"L2 Closed (0B Buy / 0A Sell) · Inside ${inside_bid:.2f}/${inside_ask:.2f}"
                    if inside_bid > 0 and inside_ask > 0
                    else "L2 Closed (0B Buy / 0A Sell)"
                )
                l2_count_strip_html = (
                    '<div id="l2CountStrip" class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-700/60 text-[10px] tab-num">'
                    '<span class="font-bold text-slate-300">🧱 Buyers &amp; Sellers Waiting (L2):</span>'
                    '<span class="px-1.5 py-0.5 rounded border border-amber-500/40 bg-amber-500/15 text-amber-300 font-bold">⏰ Market Closed (Live Book Cleared)</span>'
                    '<span class="px-1.5 py-0.5 rounded border border-emerald-500/40 bg-emerald-500/10 text-emerald-300 font-bold">🟢 Live Bid Levels (Buy): 0 lvls · 0 shs waiting to buy</span>'
                    '<span class="px-1.5 py-0.5 rounded border border-rose-500/40 bg-rose-500/10 text-rose-300 font-bold">🔴 Live Ask Levels (Sell): 0 lvls · 0 shs waiting to sell</span>'
                    f'{inside_quote_pill}'
                    '</div>'
                )
        else:
            l2_count_strip_html = (
                '<div id="l2CountStrip" class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-700/60 text-[10px] muted-txt">'
                '<span class="font-bold text-slate-300">🧱 L2 Bid/Ask Count:</span>'
                '<span>Cash Index / No Direct Equity L2 Book — monitor SPY/QQQ ETF L2 depth.</span>'
                '</div>'
            )
            l2_viewc_card_html = ""
            l2_footer_badge = "Cash Index (No Direct L2)"

        # Build View C 6-Factor S1/S2/S3 Institutional Support Scorecard Table
        if support_levels:
            sup_rows = []
            for sup in support_levels:
                sc = sup.factors.total_score
                sc_cls = "text-emerald-400" if sc >= 70 else ("text-amber-300" if sc >= 50 else "text-rose-400")
                d_cls = (
                    "text-emerald-400" if sup.delta_status in ("BUILDING", "STICKY")
                    else ("text-rose-400" if sup.delta_status in ("PULLED", "DRAINING") else "muted-txt")
                )
                r_cls = (
                    "text-emerald-400" if sup.reaction_label in ("PROVEN BOUNCE", "TESTED & HELD")
                    else ("text-rose-400" if sup.reaction_label == "SLICED" else "muted-txt")
                )
                delta_str = f"{sup.delta_status} ({sup.delta_pct:+.0f}%)" if sup.delta_pct is not None else sup.delta_status
                react_str = (
                    f"{sup.reaction_label} ({sup.reaction_holds}/{sup.reaction_touches} · +{sup.reaction_avg_bounce_pct:.1f}%)"
                    if sup.reaction_touches > 0
                    else "UNTESTED"
                )
                sup_rows.append(
                    '<tr class="border-t border-slate-800/70">'
                    f'<td class="py-1 pr-2 font-bold text-cyan-300">{_esc(sup.tier)} ${sup.price:.2f}<div class="text-[9px] muted-txt">${sup.cluster_low:.2f}–${sup.cluster_high:.2f}</div></td>'
                    f'<td class="py-1 pr-2 font-extrabold {sc_cls}">{sc:.1f}/100</td>'
                    f'<td class="py-1 pr-2">{int(round(sup.cluster_bid_shares)):,} shs<div class="text-[9px] muted-txt">{_fmt_usd_compact(sup.cluster_bid_usd)} · {sup.factors.bid_qty_score:.0f}/20</div></td>'
                    f'<td class="py-1 pr-2">{int(round(sup.competing_ask_shares)):,} shs<div class="text-[9px] muted-txt">{_fmt_usd_compact(sup.competing_ask_usd)} · {sup.factors.competing_ask_score:.0f}/15</div></td>'
                    f'<td class="py-1 pr-2">{sup.local_imbalance_ratio:.2f}x loc<div class="text-[9px] muted-txt">{sup.book_imbalance_ratio:.2f}x bk · {sup.factors.imbalance_score:.0f}/15</div></td>'
                    f'<td class="py-1 pr-2">{_esc(sup.concentration_label)}<div class="text-[9px] muted-txt">{sup.cluster_tick_count}t · {sup.concentration_share_pct:.1f}% · HHI {sup.concentration_hhi:.2f}</div></td>'
                    f'<td class="py-1 pr-2 font-semibold {d_cls}">{_esc(delta_str)}<div class="text-[9px] muted-txt">{sup.delta_snapshots_used} snap · {sup.factors.liquidity_delta_score:.0f}/15</div></td>'
                    f'<td class="py-1 font-semibold {r_cls}">{_esc(react_str)}<div class="text-[9px] muted-txt">{sup.factors.price_reaction_score:.0f}/20</div></td>'
                    '</tr>'
                )
            s123_card_html = (
                '<div class="panel-bg rounded-lg border border-cyan-500/40 p-2.5 space-y-1.5 text-[10px] tab-num overflow-x-auto">'
                '<div class="flex flex-wrap items-center justify-between gap-1">'
                f'<span class="font-bold text-cyan-400">🛡️ 6-Factor Institutional S1 / S2 / S3 Support Scorecard ({_esc(sym)})</span>'
                '<span class="muted-txt text-[9.5px]">Bid Qty (20) · Competing Asks (15) · Imbalance (15) · Concentration (15) · ΔTime (15) · Price Reaction (20)</span>'
                '</div>'
                '<table class="w-full text-left border-collapse">'
                '<thead><tr class="text-[9.5px] muted-txt border-b border-slate-700/70">'
                '<th class="py-1 pr-2">Tier &amp; Zone</th><th class="py-1 pr-2">Score</th>'
                '<th class="py-1 pr-2">1. Bid Qty</th><th class="py-1 pr-2">2. Overhead Asks</th>'
                '<th class="py-1 pr-2">3. Imbalance</th><th class="py-1 pr-2">4. Concentration</th>'
                '<th class="py-1 pr-2">5. Δ Liquidity</th><th class="py-1">6. Price Reaction</th>'
                '</tr></thead>'
                f'<tbody>{"".join(sup_rows)}</tbody></table>'
                '</div>'
            )
            l2_viewc_card_html = l2_viewc_card_html + s123_card_html

        # 12-Factor Market Validation Rule — Row 2 summary pill + View C full matrix card
        twelve_factor: TwelveFactorValidationReport | None = render_ctx.get("twelve_factor")
        tf12_strip_html = ""
        if twelve_factor and twelve_factor.checks:
            sc_str = f"{twelve_factor.overall_score:.0f}/100" if twelve_factor.overall_score is not None else "N/A"
            if twelve_factor.overall_score is not None and twelve_factor.overall_score >= 75:
                v_cls = "border-emerald-500/50 bg-emerald-500/15 text-emerald-300"
            elif twelve_factor.overall_score is not None and twelve_factor.overall_score >= 60:
                v_cls = "border-sky-500/50 bg-sky-500/15 text-sky-300"
            elif twelve_factor.overall_score is not None and twelve_factor.overall_score >= 45:
                v_cls = "border-amber-500/50 bg-amber-500/15 text-amber-300"
            else:
                v_cls = "border-rose-500/50 bg-rose-500/15 text-rose-300"

            sup_list = ", ".join(twelve_factor.supporting) or "None yet"
            con_list = ", ".join(twelve_factor.contradicting) or "None"
            caut_list = ", ".join(twelve_factor.caution) or "None"
            na_list = ", ".join(twelve_factor.unavailable) or "None"

            tf12_strip_html = (
                '<div id="twelveFactorStrip" class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-700/60 text-[10px] tab-num">'
                '<span class="font-bold text-slate-300">🛡️ 12-Factor Validation:</span>'
                f'<span class="px-1.5 py-0.5 rounded border font-extrabold {v_cls}">'
                f'{sc_str} · {_esc(twelve_factor.verdict)} ({twelve_factor.available_count}/{twelve_factor.total_count} avail)</span>'
                f'<span class="px-1.5 py-0.5 rounded border border-emerald-500/40 bg-emerald-500/10 text-emerald-300 font-bold">🟢 {twelve_factor.pass_count} PASS</span>'
                f'<span class="px-1.5 py-0.5 rounded border border-amber-500/40 bg-amber-500/10 text-amber-300 font-bold">🟡 {twelve_factor.warning_count} WARN</span>'
                f'<span class="px-1.5 py-0.5 rounded border border-rose-500/40 bg-rose-500/10 text-rose-300 font-bold">🔴 {twelve_factor.fail_count} FAIL</span>'
                f'<span class="px-1.5 py-0.5 rounded border border-slate-600/60 bg-slate-800/70 text-slate-400 font-semibold">⚪ {twelve_factor.na_count} N/A</span>'
                '</div>'
            )

            tf12_rows: list[str] = []
            for chk in twelve_factor.checks:
                if chk.status == FactorStatus.PASS:
                    st_badge = '<span class="px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 font-bold">🟢 PASS</span>'
                elif chk.status == FactorStatus.WARNING:
                    st_badge = '<span class="px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 font-bold">🟡 WARNING</span>'
                elif chk.status == FactorStatus.FAIL:
                    st_badge = '<span class="px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-300 font-bold">🔴 FAIL</span>'
                else:
                    st_badge = '<span class="px-1.5 py-0.5 rounded bg-slate-700/70 text-slate-400 font-semibold">⚪ NOT AVAILABLE</span>'
                c_sc = f"{chk.score:.0f}" if chk.score is not None else "—"
                tf12_rows.append(
                    '<tr class="border-t border-slate-800/70">'
                    f'<td class="py-1 pr-2 font-bold muted-txt">{chk.factor_id}</td>'
                    f'<td class="py-1 pr-2 font-bold text-slate-200">{_esc(chk.name)}</td>'
                    f'<td class="py-1 pr-2 whitespace-nowrap">{st_badge}</td>'
                    f'<td class="py-1 pr-2 font-bold">{c_sc}</td>'
                    f'<td class="py-1 pr-2 text-cyan-300">{_esc(chk.metric)}</td>'
                    f'<td class="py-1 muted-txt">{_esc(chk.detail)}</td>'
                    '</tr>'
                )

            tf12_card_html = (
                '<div id="twelveFactorCard" class="panel-bg rounded-lg border border-violet-500/40 p-2.5 space-y-2 text-[10px] tab-num overflow-x-auto">'
                '<div class="flex flex-wrap items-center justify-between gap-1">'
                f'<span class="font-bold text-violet-300">🛡️ 12-Factor Market Validation Rule ({_esc(sym)} · {sc_str} {_esc(twelve_factor.verdict)})</span>'
                f'<span class="muted-txt text-[9.5px]">{twelve_factor.available_count}/{twelve_factor.total_count} available scored · N/A excluded from denominator</span>'
                '</div>'
                '<div class="grid grid-cols-1 sm:grid-cols-3 gap-1.5 text-[10px]">'
                f'<div class="strip-bg rounded border border-emerald-500/30 p-1.5"><div class="font-bold text-emerald-400">✅ Supports ({twelve_factor.pass_count})</div><div class="muted-txt">{_esc(sup_list)}</div></div>'
                f'<div class="strip-bg rounded border border-rose-500/30 p-1.5"><div class="font-bold text-rose-400">❌ Contradicts ({twelve_factor.fail_count}) · ⚠️ Caution ({twelve_factor.warning_count})</div><div class="muted-txt">Fail: {_esc(con_list)} · Warn: {_esc(caut_list)}</div></div>'
                f'<div class="strip-bg rounded border border-slate-600/50 p-1.5"><div class="font-bold text-slate-300">⚪ Not Available ({twelve_factor.na_count})</div><div class="muted-txt">{_esc(na_list)}</div></div>'
                '</div>'
                '<table class="w-full text-left border-collapse">'
                '<thead><tr class="text-[9.5px] muted-txt border-b border-slate-700/70">'
                '<th class="py-1 pr-2">#</th><th class="py-1 pr-2">Factor</th><th class="py-1 pr-2">Status</th>'
                '<th class="py-1 pr-2">Score</th><th class="py-1 pr-2">Metric</th><th class="py-1">Live Validation Note</th>'
                '</tr></thead>'
                f'<tbody>{"".join(tf12_rows)}</tbody></table>'
                '</div>'
            )
            l2_viewc_card_html = tf12_card_html + l2_viewc_card_html
            l2_count_strip_html = l2_count_strip_html + tf12_strip_html

        # 5-Stage Stock Investment & Profit-Taking Checklist — Row 2 strip + View C master card
        inv_chk: InvestmentChecklistReport | None = render_ctx.get("investment_checklist")
        if inv_chk and inv_chk.stages:
            tp = inv_chk.trade_plan
            if inv_chk.overall_status == FactorStatus.PASS:
                ov_cls = "border-emerald-500/50 bg-emerald-500/15 text-emerald-300"
                ov_ico = "🟢 PASS"
            elif inv_chk.overall_status == FactorStatus.WARNING:
                ov_cls = "border-amber-500/50 bg-amber-500/15 text-amber-300"
                ov_ico = "🟡 WARNING"
            else:
                ov_cls = "border-rose-500/50 bg-rose-500/15 text-rose-300"
                ov_ico = "🔴 FAIL"

            stage_pills: list[str] = []
            stage_rows: list[str] = []
            for st in inv_chk.stages:
                if st.status == FactorStatus.PASS:
                    p_cls = "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                    b_html = '<span class="px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 font-bold">🟢 PASS</span>'
                    ico = "🟢"
                elif st.status == FactorStatus.WARNING:
                    p_cls = "border-amber-500/40 bg-amber-500/10 text-amber-300"
                    b_html = '<span class="px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 font-bold">🟡 WARNING</span>'
                    ico = "🟡"
                else:
                    p_cls = "border-rose-500/40 bg-rose-500/10 text-rose-300"
                    b_html = '<span class="px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-300 font-bold">🔴 FAIL</span>'
                    ico = "🔴"
                stage_pills.append(
                    f'<span class="px-1.5 py-0.5 rounded border font-bold {p_cls}">'
                    f'{ico} {_esc(st.name)}: {st.status.value}</span>'
                )
                bullets_html = "".join(f"<li>{_esc(it)}</li>" for it in st.items)
                stage_rows.append(
                    '<tr class="border-t border-slate-800/70 align-top">'
                    f'<td class="py-1.5 pr-2 font-bold text-slate-200 whitespace-nowrap">{_esc(st.name)}<div class="text-[9px] muted-txt">{st.score:.0f}/100</div></td>'
                    f'<td class="py-1.5 pr-2 whitespace-nowrap">{b_html}</td>'
                    f'<td class="py-1.5 pr-2 text-cyan-300 font-semibold">{_esc(st.headline)}</td>'
                    f'<td class="py-1.5 pr-2"><ul class="list-disc pl-3.5 space-y-0.5 muted-txt">{bullets_html}</ul></td>'
                    f'<td class="py-1.5 font-semibold text-slate-200">{_esc(st.action_note)}</td>'
                    '</tr>'
                )

            chk_strip_html = (
                '<div id="investmentChecklistStrip" class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-700/60 text-[10px] tab-num">'
                '<span class="font-bold text-slate-300">📋 5-Stage Investment &amp; Profit Checklist:</span>'
                f'<span class="px-1.5 py-0.5 rounded border font-extrabold {ov_cls}">{ov_ico} ({inv_chk.overall_score:.0f}/100)</span>'
                + "".join(stage_pills)
                + '<span class="px-1.5 py-0.5 rounded border border-cyan-500/40 bg-cyan-500/10 text-cyan-300 font-semibold">'
                f'🎯 Plan: Entry ${tp.entry_price:.2f} · Stop ${tp.stop_price:.2f} · T1 ${tp.target_1_price:.2f} (+{tp.target_1_r_multiple:.1f}R) · T2 ${tp.target_2_price:.2f} (+{tp.target_2_r_multiple:.1f}R)</span>'
                '</div>'
            )

            hold_lis = "".join(f"<li>{_esc(h)}</li>" for h in inv_chk.holding_monitor_checks)
            rev_lis = "".join(f"<li>{_esc(r)}</li>" for r in inv_chk.post_trade_review_prompts)

            # Build Dual Inline SVG Pie/Donut Charts:
            # Pie 1: 5-Stage Checklist Readiness Wheel (5 equal 20% slices around r=15.9155 circumference=100)
            stage_colors = {
                FactorStatus.PASS: "#10b981",
                FactorStatus.WARNING: "#f59e0b",
                FactorStatus.FAIL: "#f43f5e",
            }
            pie1_segments: list[str] = []
            pie1_legend: list[str] = []
            for idx_s, st in enumerate(inv_chk.stages):
                col = stage_colors.get(st.status, "#64748b")
                offset = 25 - (idx_s * 20)
                pie1_segments.append(
                    f'<circle cx="21" cy="21" r="15.9155" fill="transparent" stroke="{col}" stroke-width="6.5" '
                    f'stroke-dasharray="18.8 81.2" stroke-dashoffset="{offset}">'
                    f'<title>{_esc(st.name)}: {st.status.value} ({st.score:.0f}/100) — {_esc(st.headline)}</title></circle>'
                )
                dot_cls = (
                    "text-emerald-400" if st.status == FactorStatus.PASS
                    else ("text-amber-400" if st.status == FactorStatus.WARNING else "text-rose-400")
                )
                pie1_legend.append(
                    f'<div class="flex items-center justify-between gap-2">'
                    f'<span><b class="{dot_cls}">●</b> {_esc(st.name)} (20%)</span>'
                    f'<span class="font-bold {dot_cls}">{st.status.value} ({st.score:.0f})</span></div>'
                )

            # Pie 2: Predefined Profit-Taking Tranche Split Pie (33% Target 1 · 33% Target 2 · 34% Trailing Runner)
            pie2_svg = (
                '<svg viewBox="0 0 42 42" class="w-20 h-20 shrink-0">'
                '<circle cx="21" cy="21" r="15.9155" fill="transparent" stroke="#1e293b" stroke-width="6.5"></circle>'
                f'<circle cx="21" cy="21" r="15.9155" fill="transparent" stroke="#10b981" stroke-width="6.5" stroke-dasharray="32 68" stroke-dashoffset="25">'
                f'<title>Tranche 1 (33% Partial Profit): Sell at Target 1 ${tp.target_1_price:.2f} (+{tp.target_1_r_multiple:.1f}R) &amp; move stop to breakeven ${tp.entry_price:.2f}</title></circle>'
                f'<circle cx="21" cy="21" r="15.9155" fill="transparent" stroke="#a855f7" stroke-width="6.5" stroke-dasharray="32 68" stroke-dashoffset="-8">'
                f'<title>Tranche 2 (33% Second Profit): Sell at Target 2 ${tp.target_2_price:.2f} (+{tp.target_2_r_multiple:.1f}R)</title></circle>'
                f'<circle cx="21" cy="21" r="15.9155" fill="transparent" stroke="#38bdf8" stroke-width="6.5" stroke-dasharray="33 67" stroke-dashoffset="-41">'
                f'<title>Tranche 3 (34% Core Runner): Trail stop below 20-SMA; hard invalidation ${tp.stop_price:.2f}</title></circle>'
                f'<text x="21" y="20" text-anchor="middle" fill="#e2e8f0" font-size="5.5" font-weight="bold">{tp.reward_risk_ratio:.1f}x R:R</text>'
                f'<text x="21" y="25.5" text-anchor="middle" fill="#94a3b8" font-size="4.2">3-Slice Exit</text>'
                '</svg>'
            )

            pie_grid_html = (
                '<div id="checklistPieCharts" class="grid grid-cols-1 sm:grid-cols-2 gap-2">'
                '<div class="strip-bg rounded border border-emerald-500/30 p-2 flex items-center gap-3">'
                '<svg viewBox="0 0 42 42" class="w-20 h-20 shrink-0">'
                '<circle cx="21" cy="21" r="15.9155" fill="transparent" stroke="#1e293b" stroke-width="6.5"></circle>'
                + "".join(pie1_segments)
                + f'<text x="21" y="20" text-anchor="middle" fill="#e2e8f0" font-size="6" font-weight="bold">{inv_chk.overall_score:.0f}/100</text>'
                f'<text x="21" y="25.5" text-anchor="middle" fill="#94a3b8" font-size="4.2">{inv_chk.pass_count}P·{inv_chk.warning_count}W·{inv_chk.fail_count}F</text>'
                '</svg>'
                '<div class="flex-1 space-y-0.5 text-[9.5px]">'
                '<div class="font-bold text-emerald-300 mb-0.5">🥧 Pie 1: 5-Stage Readiness Wheel (5 × 20%)</div>'
                + "".join(pie1_legend)
                + '</div></div>'
                '<div class="strip-bg rounded border border-violet-500/30 p-2 flex items-center gap-3">'
                + pie2_svg
                + '<div class="flex-1 space-y-0.5 text-[9.5px]">'
                '<div class="font-bold text-violet-300 mb-0.5">🥧 Pie 2: Profit-Taking Exit Split (100% Position)</div>'
                f'<div class="flex items-center justify-between gap-2"><span><b class="text-emerald-400">●</b> Slice 1 (33% @ T1 ${tp.target_1_price:.2f})</span><span class="font-bold text-emerald-400">+{tp.target_1_r_multiple:.1f}R Partial</span></div>'
                f'<div class="flex items-center justify-between gap-2"><span><b class="text-purple-400">●</b> Slice 2 (33% @ T2 ${tp.target_2_price:.2f})</span><span class="font-bold text-purple-300">+{tp.target_2_r_multiple:.1f}R Target 2</span></div>'
                f'<div class="flex items-center justify-between gap-2"><span><b class="text-sky-400">●</b> Slice 3 (34% Runner)</span><span class="font-bold text-sky-300">Trail &gt; ${tp.stop_price:.2f}</span></div>'
                f'<div class="text-[9px] muted-txt pt-0.5">1% Risk Size: {tp.position_shares:.2f} shs (${tp.position_dollars:,.2f}) · Max Risk ${tp.max_dollar_risk:.2f}</div>'
                '</div></div>'
                '</div>'
            )

            chk_card_html = (
                '<div id="investmentChecklistCard" class="panel-bg rounded-lg border border-emerald-500/40 p-2.5 space-y-2 text-[10px] tab-num overflow-x-auto">'
                '<div class="flex flex-wrap items-center justify-between gap-1">'
                f'<span class="font-bold text-emerald-300">📋 Stock Investment &amp; Profit-Taking Checklist ({_esc(sym)} · {inv_chk.overall_score:.0f}/100 · {inv_chk.overall_status.value})</span>'
                '<span class="muted-txt text-[9.5px]">Core Rule: Never buy based only on a chart pattern — Market, Company, Technical, Risk &amp; Profit Plan must align</span>'
                '</div>'
                f'<div class="rounded border px-2 py-1 font-semibold {ov_cls}">{_esc(inv_chk.master_verdict)}</div>'
                + pie_grid_html
                + '<div class="grid grid-cols-2 sm:grid-cols-4 gap-1.5 text-[10px]">'
                f'<div class="strip-bg rounded border border-sky-500/40 p-1.5"><div class="muted-txt font-semibold">1. Planned Entry</div><div class="text-sm font-extrabold text-sky-300">${tp.entry_price:.2f}</div><div class="text-[9px] muted-txt">Confirmed floor setup</div></div>'
                f'<div class="strip-bg rounded border border-rose-500/40 p-1.5"><div class="muted-txt font-semibold">2. Stop-Loss / Invalidation</div><div class="text-sm font-extrabold text-rose-400">${tp.stop_price:.2f}</div><div class="text-[9px] muted-txt">Below ${tp.invalidation_price:.2f} thesis invalid (-${tp.risk_per_share:.2f}/sh)</div></div>'
                f'<div class="strip-bg rounded border border-emerald-500/40 p-1.5"><div class="muted-txt font-semibold">3. Target 1 (Partial Profit)</div><div class="text-sm font-extrabold text-emerald-400">${tp.target_1_price:.2f} (+{tp.target_1_r_multiple:.1f}R)</div><div class="text-[9px] muted-txt">Sell 25%–33% &amp; stop to breakeven</div></div>'
                f'<div class="strip-bg rounded border border-violet-500/40 p-1.5"><div class="muted-txt font-semibold">4. Target 2 (Next Resistance)</div><div class="text-sm font-extrabold text-violet-300">${tp.target_2_price:.2f} (+{tp.target_2_r_multiple:.1f}R)</div><div class="text-[9px] muted-txt">Take more profit &amp; trail stop</div></div>'
                '</div>'
                '<div class="strip-bg rounded border border-slate-700/80 px-2 py-1 text-[10px]">'
                f'<span class="font-bold text-amber-300">🧮 Position Sizing Formula (Number of shares = Maximum dollar risk / (Entry price - Stop price)):</span> '
                f'<span class="text-slate-200 font-semibold">{_esc(tp.sizing_formula_str)}</span> · '
                f'<span class="muted-txt">{_esc(tp.trailing_stop_rule)}</span>'
                '</div>'
                '<table class="w-full text-left border-collapse">'
                '<thead><tr class="text-[9.5px] muted-txt border-b border-slate-700/70">'
                '<th class="py-1 pr-2">Workflow Stage</th><th class="py-1 pr-2">Result</th>'
                '<th class="py-1 pr-2">Key Metric</th><th class="py-1 pr-2">Checklist Verification Items</th><th class="py-1">Stage Action Rule</th>'
                '</tr></thead>'
                f'<tbody>{"".join(stage_rows)}</tbody></table>'
                '<div class="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">'
                f'<div class="strip-bg rounded border border-cyan-500/30 p-2"><div class="font-bold text-cyan-300 mb-1">🔍 6. Monitor the Investment (While Holding)</div><ul class="list-disc pl-4 space-y-0.5 muted-txt">{hold_lis}</ul></div>'
                f'<div class="strip-bg rounded border border-violet-500/30 p-2"><div class="font-bold text-violet-300 mb-1">📝 7. Post-Trade Review (Before &amp; After Selling)</div><ul class="list-disc pl-4 space-y-0.5 muted-txt">{rev_lis}</ul></div>'
                '</div>'
                '</div>'
            )
            l2_viewc_card_html = chk_card_html + l2_viewc_card_html
            l2_count_strip_html = l2_count_strip_html + chk_strip_html

        # Build dynamic ATR-scaled horizons (or caller-provided options moves)
        atr_d = daily.latest_atr if daily else max(spot * 0.025, 0.25)
        horizons = render_ctx.get("horizons") or {
            "0D": {"exp": "1-Day", "move": round(atr_d * 0.85, 2)},
            "1M": {"exp": "1-Month", "move": round(atr_d * 3.8, 2)},
            "4M": {"exp": "4-Month", "move": round(atr_d * 7.5, 2)},
            "7M": {"exp": "7-Month", "move": round(atr_d * 10.0, 2)},
            "14M": {"exp": "14-Month", "move": round(atr_d * 13.5, 2)},
        }

        # Summarize top signals by lifecycle state for View B & View C
        confirmed = [d for d in report.detections if d.lifecycle_state == PatternLifecycleState.CONFIRMED_BREAKOUT]
        forming = [d for d in report.detections if d.lifecycle_state == PatternLifecycleState.FORMING]
        failed = [d for d in report.detections if d.lifecycle_state == PatternLifecycleState.FAILED_BREAKOUT]
        invalidated = [d for d in report.detections if d.lifecycle_state == PatternLifecycleState.INVALIDATED]

        def _fmt_top(items: list, fallback: str) -> str:
            if not items:
                return fallback
            top = items[0]
            c = top.candidate
            return (
                f"[{c.timeframe.value}] {c.name} ({top.resolved_bias.value}, {top.validation.total_score:.1f}/100) — "
                f"Trigger ${c.breakout_level:.2f}, Stop ${c.invalidation_level:.2f}, Target ${c.target_price:.2f} "
                f"(Vol {top.validation.volume_ratio:.2f}x)."
            )

        step1_txt = _fmt_top(
            confirmed,
            f"No confirmed volume-backed breakout yet on {sym}; higher timeframes govern until a >=1.3x volume close confirms.",
        )
        step2_txt = _fmt_top(
            failed,
            f"No active failed-breakout trap in the latest bars; monitor S1 ${s1:.2f} and S2 ${s2:.2f} L2 Bid Floors for stop-hunt wicks.",
        )
        step3_txt = _fmt_top(
            forming,
            f"No developing pattern inside boundaries; watch fresh swings between S1 ${s1:.2f} and overhead ask walls.",
        )
        open_gaps = render_ctx.get("open_gaps") or {"scanned_bars": 0, "lower_gaps": [], "upper_gaps": [], "lower_count": 0, "upper_count": 0, "summary_badge": "12M Gaps Below: 0 ✅"}
        options_telemetry = render_ctx.get("options_telemetry") or {"has_live_data": False, "horizons": [], "primary_cone": None, "summary_pill": ""}
        calendar_markers = render_ctx.get("calendar_markers") or []

        gap_badge_txt = str(open_gaps.get("summary_badge") or "12M Gaps Below: 0 ✅")
        gap_badge_cls = (
            "border-rose-500/40 bg-rose-500/10 text-rose-300"
            if int(open_gaps.get("lower_count", 0) or 0) > 0
            else "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
        )
        gap_pill_html = (
            f'<span id="openGapsBadge" title="12-Month Unfilled Open Gaps scan across {int(open_gaps.get("scanned_bars", 0) or 0)} daily bars" '
            f'class="px-1.5 py-0.5 rounded border {gap_badge_cls} font-semibold cursor-help">{_esc(gap_badge_txt)}</span>'
        )
        opt_pill_html = ""
        if options_telemetry.get("has_live_data") and options_telemetry.get("summary_pill"):
            inv_cls = (
                "border-amber-500/50 bg-amber-500/15 text-amber-200"
                if options_telemetry.get("inverted_term_structure")
                else "border-cyan-500/40 bg-cyan-500/10 text-cyan-200"
            )
            opt_pill_html = (
                f'<span id="optionsTelemetryBadge" title="Live Robinhood Options Telemetry (IV Rank, Front/Back IV, Put/Call, Expected Move)" '
                f'class="px-1.5 py-0.5 rounded border {inv_cls} font-bold cursor-help">🎲 {_esc(options_telemetry["summary_pill"])}</span>'
            )

        rvol_last5 = (rvol_info or {}).get("last_5d") or []
        five_day_rvol_pill_html = ""
        if rvol_last5:
            fp_code = str((rvol_info or {}).get("footprint_code", "QUIET_MIXED"))
            fp_lbl = str((rvol_info or {}).get("footprint_label", ""))
            fp_note = str((rvol_info or {}).get("footprint_note", ""))
            fp_cls = (
                "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                if fp_code == "ACCUMULATION"
                else (
                    "border-rose-500/40 bg-rose-500/10 text-rose-300"
                    if fp_code == "DISTRIBUTION"
                    else (
                        "border-amber-500/40 bg-amber-500/10 text-amber-200"
                        if fp_code == "DAY1_SURGE_DAY2_FLOAT"
                        else "border-slate-600/60 bg-slate-800/70 text-slate-200"
                    )
                )
            )
            seq_txt = " · ".join(f"{x['rvol']:.2f}x{x['icon']}" for x in rvol_last5)
            five_day_rvol_pill_html = (
                f'<span id="fiveDayRvolStrip" title="5-Day RVOL Speedometer (never summed across days): {_esc(fp_note)}" '
                f'class="px-1.5 py-0.5 rounded border {fp_cls} font-semibold cursor-help">'
                f'📊 5D RVOL: {_esc(seq_txt)} ({_esc(fp_lbl)})</span>'
            )

        cat_pred = render_ctx.get("catalyst_prediction") or {}
        cat_events = cat_pred.get("events") or []
        catalyst_predictor_strip_html = ""
        if cat_events or cat_pred.get("risk_level") in ("HIGH", "ELEVATED") or opt_pill_html or five_day_rvol_pill_html or int(open_gaps.get("lower_count", 0) or 0) > 0:
            b_col = str(cat_pred.get("bias_color") or "amber")
            b_cls = (
                "border-rose-500/50 bg-rose-500/15 text-rose-300"
                if b_col == "rose"
                else (
                    "border-emerald-500/50 bg-emerald-500/15 text-emerald-300"
                    if b_col == "emerald"
                    else "border-amber-500/50 bg-amber-500/15 text-amber-300"
                )
            )
            ev_chips: list[str] = []
            for ce in cat_events[:4]:
                sc_cls = (
                    "border-violet-500/40 bg-violet-500/10 text-violet-200"
                    if ce.get("scope") == "MICRO"
                    else "border-sky-500/40 bg-sky-500/10 text-sky-200"
                )
                tip_txt = f"[{ce.get('scope', '')} · {ce.get('type', '')} · {ce.get('when', '')}] {ce.get('title', '')}"
                if ce.get("impact"):
                    tip_txt += f" — {ce['impact']}"
                ev_chips.append(
                    f'<span title="{_esc(tip_txt)}" class="px-1.5 py-0.5 rounded border {sc_cls} font-semibold cursor-help">'
                    f'{_esc(ce.get("icon", "📌"))} {_esc(ce.get("title", ""))} ({_esc(ce.get("when", ""))})</span>'
                )
            good_px = float(cat_pred.get("if_good_target", 0.0) or 0.0)
            bad_px = float(cat_pred.get("if_bad_floor", 0.0) or 0.0)
            good_tip = _esc(cat_pred.get("if_good_text", ""))
            bad_tip = _esc(cat_pred.get("if_bad_text", ""))
            catalyst_predictor_strip_html = (
                '<div id="catalystPredictorStrip" class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-700/60 text-[10px] tab-num">'
                '<span class="font-bold text-slate-300">🔮 Catalyst Predictor:</span>'
                + (
                    f'<span title="{_esc(cat_pred.get("headline_summary", ""))}" class="px-1.5 py-0.5 rounded border {b_cls} font-extrabold cursor-help">{_esc(cat_pred.get("bias_badge", "🟡 TWO-SIDED"))}</span>'
                    if (cat_events or cat_pred.get("risk_level") in ("HIGH", "ELEVATED"))
                    else ""
                )
                + "".join(ev_chips)
                + (
                    f'<span title="{good_tip}" class="px-1.5 py-0.5 rounded border border-emerald-500/40 bg-emerald-500/10 text-emerald-300 font-bold cursor-help">📈 If Good → ${good_px:.2f}</span>'
                    if good_px > 0
                    else ""
                )
                + (
                    f'<span title="{bad_tip}" class="px-1.5 py-0.5 rounded border border-rose-500/40 bg-rose-500/10 text-rose-300 font-bold cursor-help">📉 If Bad → ${bad_px:.2f}</span>'
                    if bad_px > 0
                    else ""
                )
                + opt_pill_html
                + five_day_rvol_pill_html
                + gap_pill_html
                + "</div>"
            )

        step4_txt = (
            f"{report.macro_gate_note} "
            + (
                f"Catalyst Forecast: {cat_pred.get('if_good_text', '')}; {cat_pred.get('if_bad_text', '')}. "
                if cat_pred.get("if_good_text")
                else ""
            )
            + f"Stage any fresh entries strictly after Tier-1 macro/micro events digest near S1 ${s1:.2f} / S2 ${s2:.2f} / S3 ${s3:.2f}."
        )

        # Account ••••3782 footer line
        qty = float(account_info.get("quantity", 0.0))
        avg_cost = float(account_info.get("average_buy_price", 0.0))
        cash_bp = float(account_info.get("buying_power", 0.0))
        acct_total = float(account_info.get("total_value", 0.0))
        if qty > 0:
            live_val = qty * spot
            cost_val = qty * avg_cost
            pnl = live_val - cost_val
            pnl_pct = (pnl / cost_val * 100.0) if cost_val > 0 else 0.0
            pnl_cls = "text-emerald-400" if pnl >= 0 else "text-rose-400"
            acct_pos_html = (
                f"<span>{qty:.4f} shs {_esc(sym)} @ ${avg_cost:.2f} avg</span> · "
                f'<span class="font-bold text-slate-200">Live ${live_val:,.2f}</span> '
                f'<span class="{pnl_cls} font-bold">({pnl:+,.2f} / {pnl_pct:+.2f}%)</span> · '
            )
        else:
            acct_pos_html = f"<span>0 shs {_esc(sym)} held</span> · "
        acct_meta_html = f'<span class="muted-txt">Cash/BP ${cash_bp:,.2f} · Total Acct ${acct_total:,.2f}</span>'

        # Peer grid HTML (Layer 9 / Broad Market Breadth, Credit, VIX, Rotation)
        is_market = bool(render_ctx.get("is_market", False))
        if is_market:
            layer9_title = "🌐 Layer 5 — Broad Market Telemetry (Breadth · Credit · VIX · Rotation)"
            if peers:
                peer_cards = "".join(
                    f'<div class="strip-bg rounded px-2 py-1 border"><b>{_esc(p["symbol"])}</b> '
                    f'${float(p["price"]):.2f} '
                    f'<span class="{"text-emerald-400" if float(p.get("pct", 0)) >= 0 else "text-rose-400"}">'
                    f'{float(p.get("pct", 0)):+.2f}%</span></div>'
                    for p in peers[:6]
                )
            else:
                peer_cards = (
                    f'<div class="strip-bg rounded px-2 py-1 border col-span-2 muted-txt">'
                    f'Breadth · Credit · VIX ({_esc(vix_str)}) · Rotation Telemetry Active</div>'
                )
        else:
            layer9_title = "🛰️ Layer 9 — Peer Context &amp; MTF Trend Alignment"
            if peers:
                peer_cards = "".join(
                    f'<div class="strip-bg rounded px-2 py-1 border"><b>{_esc(p["symbol"])}</b> '
                    f'${float(p["price"]):.2f} '
                    f'<span class="{"text-emerald-400" if float(p.get("pct", 0)) >= 0 else "text-rose-400"}">'
                    f'{float(p.get("pct", 0)):+.2f}%</span></div>'
                    for p in peers[:4]
                )
            else:
                peer_cards = (
                    f'<div class="strip-bg rounded px-2 py-1 border col-span-2 muted-txt">'
                    f'Fast-scan mode active for {_esc(sym)} — pass --peers for live peer comparison grid.</div>'
                )

        # Corporate & Micro/Macro Catalyst Predictor HTML (Layer 7)
        formatted_evs: list[str] = []
        if cat_pred.get("if_good_text"):
            formatted_evs.append(
                f'<li><b>🔮 Catalyst Forecast ({_esc(cat_pred.get("bias_badge", ""))}):</b> '
                f'<span class="text-emerald-400">{_esc(cat_pred.get("if_good_text", ""))}</span> · '
                f'<span class="text-rose-400">{_esc(cat_pred.get("if_bad_text", ""))}</span></li>'
            )
        for ce in cat_events[:5]:
            imp_part = f" — <i>{_esc(ce.get('impact', ''))}</i>" if ce.get("impact") else ""
            formatted_evs.append(
                f'<li><b>{_esc(ce.get("icon", "📌"))} [{_esc(ce.get("scope", ""))} · {_esc(ce.get("type", ""))} · {_esc(ce.get("when", ""))}]:</b> '
                f'{_esc(ce.get("title", ""))}{imp_part}</li>'
            )
        if events:
            for ev in events[:4]:
                if isinstance(ev, dict):
                    d_s = _esc(ev.get("date", ""))
                    tp_s = _esc(ev.get("type", "EVENT"))
                    ti_s = _esc(ev.get("title", ""))
                    im_s = _esc(ev.get("impact", ""))
                    imp_part = f" — <i>{im_s}</i>" if im_s else ""
                    formatted_evs.append(f"<li><b>{d_s} [{tp_s}]:</b> {ti_s}{imp_part}</li>")
                else:
                    formatted_evs.append(f"<li>{_esc(ev)}</li>")
        if formatted_evs:
            event_lis = "".join(formatted_evs)
        else:
            event_lis = (
                f"<li><b>Macro Gate:</b> {_esc(report.macro_gate_note)}</li>"
                f"<li><b>L2 Bid/Ask Ratio:</b> {l2_ratio:.2f}x near ±15% book depth (S1 ${s1:.2f} · S2 ${s2:.2f} · S3 ${s3:.2f}).</li>"
                f"<li><b>Lifecycle Counts:</b> {len(confirmed)} Confirmed · {len(forming)} Forming · {len(failed)} Failed · {len(invalidated)} Invalidated.</li>"
            )

        chg_cls = "text-emerald-400" if change_pct >= 0 else "text-rose-400"
        d_trend = daily.trend_direction if daily else "SIDEWAYS"
        w_trend = weekly.trend_direction if weekly else "SIDEWAYS"
        m_trend = monthly.trend_direction if monthly else "SIDEWAYS"

        # Build compact detections array offset-aligned to exported daily_bars slice
        daily_offset = (len(daily.bars) - len(daily_bars)) if daily else 0
        weekly_offset = (len(weekly.bars) - len(weekly_bars)) if weekly else 0
        monthly_offset = (len(monthly.bars) - len(monthly_bars)) if monthly else 0
        tf_offsets = {"Daily": daily_offset, "Weekly": weekly_offset, "Monthly": monthly_offset}

        detections_payload = []
        for d in report.detections:
            dd = d.to_dict()
            off = tf_offsets.get(dd["timeframe"], 0)
            dd["geometry_points"] = [[pt[0] - off, pt[1]] for pt in dd["geometry_points"] if pt[0] - off >= 0]
            detections_payload.append(dd)

        for td in render_ctx.get("today_detections") or []:
            td_copy = dict(td)
            td_copy["timeframe"] = "Today"
            detections_payload.append(td_copy)

        res_levels = _select_resistance_levels(
            spot, display_l2_book, daily, weekly, is_market=is_market_mode
        )
        r1_price = round(float(res_levels[0]["price"]), 2) if res_levels else round(spot * 1.04, 2)
        neck_p = float((active_neckline or {}).get("price") or (risk_reward_box or {}).get("target") or 0.0)
        if len(res_levels) >= 2 and float(res_levels[1]["price"]) > r1_price * 1.004:
            r2_price = round(float(res_levels[1]["price"]), 2)
        elif neck_p > r1_price * 1.012:
            r2_price = round(neck_p, 2)
        else:
            r2_price = round(r1_price * (1.02 if is_market_mode else 1.05), 2)

        story_nodes = [
            {"x": 0.10, "y": 0.82, "lbl": f"S3 ${s3:.1f}", "c": "#818cf8"},
            {"x": 0.30, "y": 0.66, "lbl": f"S2 ${s2:.1f}", "c": "#22d3ee"},
            {"x": 0.50, "y": 0.50, "lbl": f"S1 ${s1:.1f}", "c": "#10b981"},
            {"x": 0.70, "y": 0.40, "lbl": f"Live ${spot:.2f}", "c": "#38bdf8"},
            {"x": 0.90, "y": 0.22, "lbl": f"R1 ${r1_price:.1f}", "c": "#f97316"},
        ]
        target_p = round(neck_p, 2) if neck_p > r2_price * 1.015 else r2_price
        sup_by_tier = {s.tier.upper(): s for s in support_levels}
        s1_obj = sup_by_tier.get("S1")
        s2_obj = sup_by_tier.get("S2")
        s3_obj = sup_by_tier.get("S3")
        def _sup_score_txt(obj: Any, fallback: str) -> str:
            if not obj:
                return fallback
            sd = obj.to_dict() if hasattr(obj, "to_dict") else (obj if isinstance(obj, dict) else {})
            sc = sd.get("composite_score", sd.get("overall_score"))
            return f"{float(sc):.0f}/100" if sc is not None else fallback

        s1_score_txt = _sup_score_txt(s1_obj, "L2/Tech")
        s2_score_txt = _sup_score_txt(s2_obj, "L2/Tech")
        s3_score_txt = _sup_score_txt(s3_obj, "Deep")
        s1_dist = ((s1 - spot) / spot * 100.0) if spot > 0 else 0.0
        s2_dist = ((s2 - spot) / spot * 100.0) if spot > 0 else 0.0
        r1_dist = ((r1_price - spot) / spot * 100.0) if spot > 0 else 0.0
        r2_dist = ((r2_price - spot) / spot * 100.0) if spot > 0 else 0.0

        # Detect active Storm / Macro Gate / Scandal Freeze so Hold Badge never contradicts a $0.00 Buy Freeze
        mdr_ctx = render_ctx.get("market_drop_risk") or {}
        mdr_pct_val = float(mdr_ctx.get("drop_risk_pct", 0.0) or 0.0)
        mg_state_up = str(render_ctx.get("macro_gate_state", "") or "").strip().upper()
        gov_blob = str(report.macro_gate_note or "").lower()
        gov_freeze = any(k in gov_blob for k in GOVERNANCE_FREEZE_KEYWORDS)
        freeze_tags: list[str] = []
        if gov_freeze:
            freeze_tags.append("Scandal / Filing Freeze")
        if mdr_pct_val >= 55.0:
            freeze_tags.append(f"Drop Risk {mdr_pct_val:.0f}%")
        if any(k in mg_state_up for k in ("PRE-EVENT", "DAY-OF", "DAY-1", "FREEZE", "STORM")):
            freeze_tags.append(f"{mg_state_up} Gate")
        severe_freeze = gov_freeze or mdr_pct_val >= 75.0

        if spot >= s1:
            if freeze_tags:
                ft_short = " · ".join(freeze_tags[:2])
                hold_badge = f"🟠 ABOVE S1 (${s1:.2f}) — $0 NEW BUYS ({ft_short})"
                hold_cls = (
                    "border-rose-500/50 bg-rose-500/15 text-rose-200"
                    if severe_freeze
                    else "border-amber-500/50 bg-amber-500/15 text-amber-200"
                )
                hold_rule = (
                    f"FREEZE ACTIVE ({', '.join(freeze_tags)}): $0.00 NEW BUYS! "
                    f"Existing shares may hold while above S1 ${s1:.2f} (Must-Hold S2 ${s2:.2f}); "
                    f"ceilings R1 ${r1_price:.2f} & R2 ${r2_price:.2f}."
                )
                hold_color = "#f43f5e" if severe_freeze else "#f59e0b"
            else:
                hold_badge = f"🟢 HOLDING ABOVE S1 (${s1:.2f})"
                hold_cls = "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                hold_rule = f"HOLD while above S1 ${s1:.2f} (Must-Hold S2 ${s2:.2f}); upside ceilings R1 ${r1_price:.2f} & R2 ${r2_price:.2f}."
                hold_color = "#10b981"
        elif spot >= s2:
            if freeze_tags:
                ft_short = " · ".join(freeze_tags[:2])
                hold_badge = f"🟠 HOLD ZONE (${s2:.2f}–${s1:.2f}) — $0 NEW BUYS ({ft_short})"
                hold_cls = "border-rose-500/50 bg-rose-500/15 text-rose-200"
                hold_rule = (
                    f"FREEZE ACTIVE ({', '.join(freeze_tags)}): $0.00 NEW BUYS! "
                    f"Defend Must-Hold S2 ${s2:.2f}; reclaim S1 ${s1:.2f} -> R1 ${r1_price:.2f} / R2 ${r2_price:.2f}."
                )
                hold_color = "#f43f5e"
            else:
                hold_badge = f"🟡 INSIDE HOLD ZONE (${s2:.2f}–${s1:.2f})"
                hold_cls = "border-amber-500/40 bg-amber-500/10 text-amber-300"
                hold_rule = f"Testing Support Hold Zone; defend S2 ${s2:.2f} (reclaim S1 ${s1:.2f} -> R1 ${r1_price:.2f} / R2 ${r2_price:.2f})."
                hold_color = "#f59e0b"
        else:
            hold_badge = f"🔴 BELOW S2 FLOOR (${s2:.2f})"
            hold_cls = "border-rose-500/40 bg-rose-500/10 text-rose-300"
            hold_rule = f"Lost S2 ${s2:.2f} Hold floor; protect capital & watch S3 ${s3:.2f} (ceilings R1 ${r1_price:.2f} / R2 ${r2_price:.2f})."
            hold_color = "#f43f5e"

        # Build Row 2 Compact Business Engine Tag Strip + View C Business Health X-Ray Card
        b_health = render_ctx.get("business_health") or None
        business_health_strip_html = ""
        business_health_viewc_card_html = ""
        if isinstance(b_health, dict) and b_health.get("engine_tag"):
            bh_col = str(b_health.get("engine_color", "slate"))
            bh_cls_map = {
                "emerald": "border-emerald-500/50 bg-emerald-500/15 text-emerald-300",
                "amber": "border-amber-500/50 bg-amber-500/15 text-amber-200",
                "rose": "border-rose-500/50 bg-rose-500/15 text-rose-200",
                "sky": "border-sky-500/50 bg-sky-500/15 text-sky-200",
                "slate": "border-slate-600/60 bg-slate-800/70 text-slate-200",
            }
            bh_cls = bh_cls_map.get(bh_col, bh_cls_map["slate"])
            bh_val = b_health.get("valuation") or {}
            bh_short_pill = str(b_health.get("short_pill") or b_health.get("engine_tag"))
            bh_val_pill = str(bh_val.get("summary_pill") or "")
            bh_hq_note = str(b_health.get("hq_geopolitical_note") or "")
            bh_hq_short = (
                (bh_hq_note[:72].rsplit(" ", 1)[0] + "…")
                if len(bh_hq_note) > 72
                else bh_hq_note
            )
            business_health_strip_html = (
                '<div id="businessHealthStrip" class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-700/60 text-[10px] tab-num">'
                '<span class="font-bold text-slate-300">🏥 Business Engine:</span>'
                f'<span title="{_esc(b_health.get("engine_tag", ""))}" class="px-1.5 py-0.5 rounded border font-extrabold cursor-help {bh_cls}">{_esc(bh_short_pill)}</span>'
                + (
                    f'<span title="Live Valuation Snapshot: EPS {_esc(bh_val.get("eps_str", "N/A"))} · P/E {_esc(bh_val.get("pe_str", "N/A"))} · PEG {_esc(bh_val.get("peg_str", "N/A"))} · P/S TTM {_esc(bh_val.get("ps_ttm_str", "N/A"))} · EV/Sales {_esc(bh_val.get("ev_sales_str", "N/A"))}" '
                    f'class="px-1.5 py-0.5 rounded border border-slate-600/60 bg-slate-800/70 text-slate-200 font-semibold cursor-help">📊 {_esc(bh_val_pill)}</span>'
                    if bh_val_pill
                    else ""
                )
                + (
                    f'<span title="{_esc(bh_hq_note)}" class="px-1.5 py-0.5 rounded border border-amber-500/40 bg-amber-500/10 text-amber-200 font-semibold cursor-help">🌍 {_esc(bh_hq_short)}</span>'
                    if bh_hq_short
                    else ""
                )
                + '</div>'
            )

            tug_rows_html: list[str] = []
            for tl in (b_health.get("tug_of_war") or []):
                tst = str(tl.get("status", "INFO"))
                t_cls = (
                    "border-emerald-500/35 bg-emerald-500/10"
                    if tst == "PASS"
                    else (
                        "border-amber-500/35 bg-amber-500/10"
                        if tst == "WARNING"
                        else (
                            "border-rose-500/35 bg-rose-500/10"
                            if tst == "FAIL"
                            else "border-slate-700/70 bg-slate-800/50"
                        )
                    )
                )
                tug_rows_html.append(
                    f'<div class="rounded border p-2 {t_cls} space-y-0.5">'
                    f'<div class="font-bold text-slate-100">{_esc(tl.get("icon", "•"))} {int(tl.get("num", 0))}. {_esc(tl.get("title", ""))}</div>'
                    f'<div class="font-semibold text-cyan-200 leading-snug break-words">{_esc(tl.get("metric", ""))}</div>'
                    f'<div class="muted-txt text-[9.5px] leading-snug break-words">{_esc(tl.get("meaning", ""))}</div>'
                    f'</div>'
                )

            business_health_viewc_card_html = (
                f'<div id="businessHealthCard" class="panel-bg rounded-lg border border-cyan-500/40 p-2.5 space-y-2 text-[10px] tab-num">'
                '<div class="flex flex-wrap items-center justify-between gap-1.5">'
                f'<span class="font-bold text-cyan-300">🏥 Business Health X-Ray &amp; Profit-vs-Debt Tug-of-War ({_esc(sym)})</span>'
                f'<span class="px-2 py-0.5 rounded border font-extrabold {bh_cls}">{_esc(b_health.get("engine_tag", ""))}</span>'
                '</div>'
                '<div class="grid grid-cols-2 sm:grid-cols-5 gap-1.5">'
                f'<div class="strip-bg rounded border border-slate-700/80 px-2 py-1"><div class="muted-txt text-[9px]">EPS</div><div class="font-bold text-slate-100">{_esc(bh_val.get("eps_str", "N/A"))}</div></div>'
                f'<div class="strip-bg rounded border border-slate-700/80 px-2 py-1"><div class="muted-txt text-[9px]">P/E Ratio</div><div class="font-bold text-slate-100">{_esc(bh_val.get("pe_str", "N/A"))}</div></div>'
                f'<div class="strip-bg rounded border border-slate-700/80 px-2 py-1"><div class="muted-txt text-[9px]">PEG Ratio</div><div class="font-bold text-slate-100">{_esc(bh_val.get("peg_str", "N/A"))}</div></div>'
                f'<div class="strip-bg rounded border border-slate-700/80 px-2 py-1"><div class="muted-txt text-[9px]">P/S (TTM / RR)</div><div class="font-bold text-slate-100">{_esc(bh_val.get("ps_ttm_str", "N/A"))} / {_esc(bh_val.get("ps_runrate_str", "N/A"))}</div></div>'
                f'<div class="strip-bg rounded border border-slate-700/80 px-2 py-1"><div class="muted-txt text-[9px]">EV / Sales</div><div class="font-bold text-slate-100">{_esc(bh_val.get("ev_sales_str", "N/A"))}</div></div>'
                '</div>'
                '<div class="grid grid-cols-1 sm:grid-cols-2 gap-1.5">'
                + "".join(tug_rows_html)
                + '</div>'
                + (
                    f'<div class="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-1 text-amber-200"><b>🌍 HQ-Country Geopolitical Lens:</b> {_esc(bh_hq_note)}</div>'
                    if bh_hq_note
                    else ""
                )
                + '</div>'
            )

        surge_conf = render_ctx.get("surge_confidence") or None
        surge_confidence_strip_html = ""
        story_surge_strip_html = ""
        surge_viewc_card_html = ""
        surge_canvas_meta: dict[str, Any] | None = None
        if isinstance(surge_conf, dict) and surge_conf.get("r1_prob") is not None:
            sc_r1p = int(round(float(surge_conf.get("r1_prob", 50.0))))
            sc_r2p = int(round(float(surge_conf.get("r2_prob", 25.0))))
            sc_s2b = int(round(float(surge_conf.get("s2_break_prob", 30.0))))
            sc_ltp = int(round(float(surge_conf.get("long_term_pct", 50.0))))
            sc_unc = int(round(float(surge_conf.get("uncertainty_band", 6))))
            sc_tf = float(surge_conf.get("tape_net", surge_conf.get("tape_fuel", 50.0)))
            sc_bp = float(surge_conf.get("business_net", surge_conf.get("business_power", 50.0)))
            sc_dt = surge_conf.get("data_trust") or {}
            sc_dt_tier = str(sc_dt.get("tier", "MEDIUM"))
            sc_dt_lbl = str(sc_dt.get("label", sc_dt_tier))
            sc_cbadge = str(surge_conf.get("contract_badge", ""))
            sc_driver = str(surge_conf.get("top_green_driver", "Balanced Tape"))
            sc_brake = str(surge_conf.get("top_red_brake", "✅ No Major Red Brakes"))
            sc_sq = bool(surge_conf.get("squeeze_warning", False))
            sc_cal = surge_conf.get("calibration") or {}

            def _sc_cls(col: str) -> str:
                if col == "emerald":
                    return "border-emerald-500/45 bg-emerald-500/15 text-emerald-300"
                if col == "rose":
                    return "border-rose-500/45 bg-rose-500/15 text-rose-300"
                return "border-amber-500/45 bg-amber-500/15 text-amber-300"

            s_cls = _sc_cls(str(surge_conf.get("short_color", "amber")))
            lt_cls = _sc_cls(str(surge_conf.get("long_term_color", "amber")))
            dt_cls = (
                "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                if sc_dt_tier == "HIGH"
                else ("border-rose-500/40 bg-rose-500/10 text-rose-300" if sc_dt_tier == "LOW" else "border-amber-500/40 bg-amber-500/10 text-amber-300")
            )
            sq_pill = (
                '<span class="px-1.5 py-0.5 rounded border border-orange-500/50 bg-orange-500/15 text-orange-300 font-bold" '
                'title="High short interest (>=15%): upside spikes can move fast but often fade once shorts finish covering.">🔥 Squeeze Fuel</span>'
                if sc_sq
                else ""
            )
            c_pill = (
                f'<span class="px-1.5 py-0.5 rounded border border-cyan-500/40 bg-cyan-500/10 text-cyan-200 font-semibold">{_esc(sc_cbadge)}</span>'
                if sc_cbadge and "N/A" not in sc_cbadge
                else ""
            )
            surge_confidence_strip_html = (
                '<div id="surgeConfidenceStrip" class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-700/60 text-[10px] tab-num">'
                '<span class="font-extrabold text-cyan-300" title="3-Layer Surge Confidence: Layer 1 Tape & Timing (RVOL, L2, Options, Support/Gaps, Weather, Spark, Short Squeeze) + Layer 2 Business Power (Earnings, Growth, Future Need, Signed Contracts, Valuation Room) + Layer 3 Reality Brakes & Data Trust.">🚀 SURGE CONFIDENCE:</span>'
                f'<span class="px-1.5 py-0.5 rounded border font-extrabold {s_cls}" title="Short-term (1–5D) volatility-adjusted probability of reaching R1 ${r1_price:.2f} / R2 ${r2_price:.2f} (80% Tape + 20% Business Power minus Reality Brakes; capped in storms/72h events).">'
                f'⚡ 1–5D R1 {sc_r1p}% (±{sc_unc}%) · R2 {sc_r2p}%</span>'
                f'<span class="px-1.5 py-0.5 rounded border border-rose-500/40 bg-rose-500/10 text-rose-300 font-bold" title="Estimated 1–5D downside break probability to Must-Hold S2 ${s2:.2f}.">'
                f'🛡️ S2 Break {sc_s2b}%</span>'
                f'<span class="px-1.5 py-0.5 rounded border font-extrabold {lt_cls}" title="Medium-term (1–6M) structural surge conviction (70% Business Power: Earnings, Growth, Future Need, Contracts, Valuation + 30% Trend/Macro).">'
                f'🏆 1–6M Business {sc_ltp}%</span>'
                + c_pill
                + sq_pill
                + f'<span class="px-1.5 py-0.5 rounded border border-slate-600/60 bg-slate-800/70 text-slate-200 font-semibold" title="Top active Reality Brake / risk limiter.">🛑 {_esc(sc_brake[:40])}</span>'
                + f'<span class="px-1.5 py-0.5 rounded border font-bold {dt_cls}" title="Live input coverage and market session reliability.">🧪 Trust: {_esc(sc_dt_tier)}</span>'
                + '</div>'
            )

            story_surge_strip_html = (
                '<div id="storySurgeConfidenceStrip" class="grid grid-cols-2 sm:grid-cols-4 gap-1.5 text-[10px] tab-num">'
                f'<div class="rounded border px-2 py-1.5 {s_cls}">'
                f'<div class="font-bold">⚡ 1–5D SURGE ODDS</div>'
                f'<div class="font-extrabold leading-snug">R1 {sc_r1p}% · R2 {sc_r2p}% <span class="font-normal opacity-80">(±{sc_unc}%)</span></div>'
                f'<div class="text-[9.5px] opacity-90 leading-snug break-words">Tape Net {sc_tf:.0f}/100 · S2 Break {sc_s2b}%</div>'
                f'</div>'
                f'<div class="rounded border px-2 py-1.5 {lt_cls}">'
                f'<div class="font-bold">🏆 1–6M BUSINESS POWER</div>'
                f'<div class="font-extrabold leading-snug">{sc_ltp}% Conviction <span class="font-normal opacity-80">(Biz {sc_bp:.0f}/100)</span></div>'
                f'<div class="text-[9.5px] opacity-90 leading-snug break-words">{_esc(sc_cbadge or "Earnings·Growth·Need·Contracts·Val")}</div>'
                f'</div>'
                f'<div class="rounded border border-rose-500/35 bg-rose-500/10 text-rose-200 px-2 py-1.5">'
                f'<div class="font-bold">🛑 TOP REALITY BRAKE</div>'
                f'<div class="font-semibold leading-snug break-words">{_esc(sc_brake)}</div>'
                f'<div class="text-[9.5px] opacity-85 leading-snug break-words">Cap R1 ≤{float(surge_conf.get("max_r1_cap", 82)):.0f}% · R2 ≤{float(surge_conf.get("max_r2_cap", 68)):.0f}%</div>'
                f'</div>'
                f'<div class="rounded border px-2 py-1.5 {dt_cls}">'
                f'<div class="font-bold">🧪 DATA TRUST &amp; DRIVER</div>'
                f'<div class="font-semibold leading-snug break-words">{_esc(sc_dt_lbl)}</div>'
                f'<div class="text-[9.5px] opacity-90 leading-snug break-words">🟢 {_esc(sc_driver)}</div>'
                f'</div>'
                '</div>'
            )

            def _pillar_rows(plist: list[dict[str, Any]]) -> str:
                r_out: list[str] = []
                for p in plist:
                    st = p.get("status", "NA")
                    ico = "🟢" if st == "PASS" else ("🟡" if st == "WARNING" else ("🔴" if st == "FAIL" else "⚪"))
                    pts_s = f"{p['score']:.1f}/{p['max']:.0f}" if p.get("score") is not None else "N/A"
                    r_out.append(
                        '<tr class="border-t border-slate-800/70">'
                        f'<td class="py-1 pr-1.5 font-bold text-slate-200">{ico} {_esc(p.get("name", ""))}</td>'
                        f'<td class="py-1 pr-1.5 font-bold whitespace-nowrap">{pts_s}</td>'
                        f'<td class="py-1 muted-txt">{_esc(p.get("detail", ""))}</td>'
                        '</tr>'
                    )
                return "".join(r_out)

            brakes_list = list(surge_conf.get("brakes") or [])
            if brakes_list:
                br_rows = "".join(
                    '<li class="py-0.5">'
                    f'<span class="font-bold {"text-emerald-300" if float(b.get("penalty", 0)) > 0 else "text-rose-300"}">'
                    f'{_esc(b.get("label", ""))} ({float(b.get("penalty", 0)):+.0f})</span> '
                    f'<span class="muted-txt">— {_esc(b.get("detail", ""))}</span></li>'
                    for b in brakes_list
                )
            else:
                br_rows = '<li class="text-emerald-300 font-semibold">✅ No dilution, scandal, policy, or overstretch brakes triggered.</li>'

            surge_viewc_card_html = (
                '<div id="surgeConfidenceCard" class="panel-bg rounded-lg border border-cyan-500/45 p-2.5 space-y-2 text-[10px] tab-num overflow-x-auto">'
                '<div class="flex flex-wrap items-center justify-between gap-1">'
                f'<span class="font-bold text-cyan-300">🚀 3-Layer Surge Confidence Audit ({_esc(sym)} · 1–5D R1 {sc_r1p}% / R2 {sc_r2p}% · S2 Break {sc_s2b}% · 1–6M Business {sc_ltp}%)</span>'
                f'<span class="muted-txt text-[9.5px]">🧪 {_esc(sc_dt_lbl)} · 📊 {_esc(sc_cal.get("summary_label", "Calibration Ready"))}</span>'
                '</div>'
                '<div class="grid grid-cols-1 lg:grid-cols-3 gap-2">'
                '<div class="strip-bg rounded border border-sky-500/30 p-2 space-y-1">'
                f'<div class="font-bold text-sky-300">⚡ Layer 1: Tape &amp; Timing Fuel ({float(surge_conf.get("tape_fuel", 50)):.0f} -> Net {sc_tf:.0f}/100)</div>'
                '<table class="w-full text-left border-collapse"><tbody>'
                + _pillar_rows(list(surge_conf.get("tape_pillars") or []))
                + '</tbody></table></div>'
                '<div class="strip-bg rounded border border-emerald-500/30 p-2 space-y-1">'
                f'<div class="font-bold text-emerald-300">🏗️ Layer 2: Business Power ({float(surge_conf.get("business_power", 50)):.0f} -> Net {sc_bp:.0f}/100)</div>'
                '<table class="w-full text-left border-collapse"><tbody>'
                + _pillar_rows(list(surge_conf.get("business_pillars") or []))
                + '</tbody></table></div>'
                '<div class="strip-bg rounded border border-rose-500/30 p-2 space-y-1">'
                f'<div class="font-bold text-rose-300">🛑 Layer 3: Reality Brakes, Caps &amp; Calibration</div>'
                f'<ul class="list-disc pl-3.5 space-y-0.5">{br_rows}</ul>'
                f'<div class="pt-1 border-t border-slate-700/60 muted-txt text-[9.5px]">'
                f'<b>5D Expected Move:</b> ±${float(surge_conf.get("em_5d", 0.0)):.2f} · '
                f'<b>Caps:</b> R1 ≤{float(surge_conf.get("max_r1_cap", 82)):.0f}%, R2 ≤{float(surge_conf.get("max_r2_cap", 68)):.0f}% · '
                f'<b>Calibration:</b> {_esc(sc_cal.get("summary_label", ""))}</div>'
                '</div>'
                '</div>'
                '</div>'
            )
            surge_canvas_meta = {
                "r1_prob": sc_r1p,
                "r2_prob": sc_r2p,
                "s2_break_prob": sc_s2b,
                "long_term_pct": sc_ltp,
                "uncertainty": sc_unc,
                "trust": sc_dt_tier,
            }

        market_drop_risk = render_ctx.get("market_drop_risk") or None
        if isinstance(market_drop_risk, dict) and market_drop_risk.get("drop_risk_pct") is not None:
            dr_pct = int(round(float(market_drop_risk.get("drop_risk_pct", 50.0))))
            dr_code = str(market_drop_risk.get("band_code", "ELEVATED"))
            dr_lbl = str(market_drop_risk.get("band_label", "🟡 ELEVATED CAUTION"))
            dr_col = str(market_drop_risk.get("band_color", "amber"))
            dr_act = str(market_drop_risk.get("action_summary", ""))
            dr_top_risk = str(market_drop_risk.get("top_risk_driver", ""))
            dr_top_buf = str(market_drop_risk.get("top_safety_buffer", ""))
            dr_dt = market_drop_risk.get("data_trust") or {}
            dr_dt_lbl = str(dr_dt.get("label", dr_dt.get("tier", "MEDIUM")))

            if dr_col == "emerald":
                dr_cls = "border-emerald-500/45 bg-emerald-500/15 text-emerald-300"
            elif dr_col == "rose":
                dr_cls = "border-rose-500/50 bg-rose-500/15 text-rose-300"
            elif dr_col == "orange":
                dr_cls = "border-orange-500/50 bg-orange-500/15 text-orange-300"
            else:
                dr_cls = "border-amber-500/45 bg-amber-500/15 text-amber-300"

            dr_pill_html = (
                f'<span id="marketDropRiskPill" class="px-1.5 py-0.5 rounded border font-extrabold {dr_cls}" '
                f'title="7-Pillar Market Drop Risk ({dr_pct}% · {_esc(dr_code)}): Top Threat: {_esc(dr_top_risk)} | Top Buffer: {_esc(dr_top_buf)} | Action: {_esc(dr_act)}">'
                f'🌧️ Drop Risk: {dr_pct}% ({_esc(dr_code)})</span>'
            )
            if surge_confidence_strip_html and surge_confidence_strip_html.endswith("</div>"):
                surge_confidence_strip_html = surge_confidence_strip_html[:-6] + dr_pill_html + "</div>"
            else:
                surge_confidence_strip_html = (
                    '<div id="marketDropRiskStrip" class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-700/60 text-[10px] tab-num">'
                    + dr_pill_html
                    + f'<span class="muted-txt">{_esc(dr_act[:110])}</span>'
                    + '</div>'
                )

            dr_story_banner = (
                f'<div id="storyMarketDropRiskStrip" class="rounded border px-2 py-1.5 text-[10px] tab-num flex flex-wrap items-center justify-between gap-1.5 leading-snug {dr_cls}">'
                f'<span class="font-extrabold">🌧️ MARKET DROP RISK: {dr_pct}% — {_esc(dr_lbl)}</span>'
                f'<span class="text-[9.5px] opacity-90 break-words">Top Threat: {_esc(dr_top_risk)} · Action: {_esc(dr_act)}</span>'
                '</div>'
            )
            story_surge_strip_html = dr_story_banner + story_surge_strip_html

            dr_rows_list: list[str] = []
            for p in list(market_drop_risk.get("pillars") or []):
                pst = p.get("status", "NA")
                pico = "🟢" if pst == "PASS" else ("🟡" if pst == "WARNING" else ("🔴" if pst == "FAIL" else "⚪"))
                p_pts = f"{float(p['score']):.1f}/{float(p['max']):.0f}" if p.get("score") is not None else "N/A"
                dr_rows_list.append(
                    '<tr class="border-t border-slate-800/70">'
                    f'<td class="py-1 pr-2 font-bold text-slate-200 whitespace-nowrap">{pico} {_esc(p.get("name", ""))}</td>'
                    f'<td class="py-1 pr-2 font-bold whitespace-nowrap">{p_pts}</td>'
                    f'<td class="py-1 muted-txt">{_esc(p.get("detail", ""))}</td>'
                    '</tr>'
                )
            dr_viewc_card_html = (
                f'<div id="marketDropRiskCard" class="panel-bg rounded-lg border p-2.5 space-y-1.5 text-[10px] tab-num overflow-x-auto {dr_cls.split()[0]}">'
                '<div class="flex flex-wrap items-center justify-between gap-1">'
                f'<span class="font-bold">🌧️ 7-Pillar Market Drop Risk Audit — {dr_pct}% ({_esc(dr_lbl)})</span>'
                f'<span class="muted-txt text-[9.5px]">🧪 {_esc(dr_dt_lbl)}</span>'
                '</div>'
                f'<div class="rounded border px-2 py-1 text-[10px] {dr_cls}">'
                f'<b>🚦 Auto Action:</b> {_esc(dr_act)} &nbsp;|&nbsp; <b>🚨 Top Threat:</b> {_esc(dr_top_risk)} &nbsp;|&nbsp; <b>🛡️ Top Buffer:</b> {_esc(dr_top_buf)}'
                '</div>'
                '<table class="w-full text-left border-collapse"><tbody>'
                + "".join(dr_rows_list)
                + '</tbody></table>'
                '</div>'
            )
            if is_market:
                surge_viewc_card_html = dr_viewc_card_html + surge_viewc_card_html
            else:
                surge_viewc_card_html = surge_viewc_card_html + dr_viewc_card_html

        lower_gaps_list = list((open_gaps or {}).get("lower_gaps") or [])
        near_gap = lower_gaps_list[0] if lower_gaps_list else None

        # Live Level-2 Buyer & Seller Queue Counts for View B (S1/S2/S3 buyers waiting + R1/R2 sellers waiting)
        story_l2_src = l2_book if (has_live_l2 and l2_book) else (last_open_l2 if not is_cash_index else None)
        if is_cash_index:
            story_l2_mode = "INDEX"
        elif has_live_l2 and l2_book:
            story_l2_mode = "LIVE"
        elif last_open_l2 is not None:
            story_l2_mode = "LAST_OPEN"
        else:
            story_l2_mode = "CLOSED"

        s1_depth = aggregate_l2_zone_depth(story_l2_src, s1, side="bid", band_pct=0.01, support_assessment=s1_obj if has_live_l2 else None)
        s2_depth = aggregate_l2_zone_depth(story_l2_src, s2, side="bid", band_pct=0.01, support_assessment=s2_obj if has_live_l2 else None)
        s3_depth = aggregate_l2_zone_depth(story_l2_src, s3, side="bid", band_pct=0.01, support_assessment=s3_obj if has_live_l2 else None)
        r1_depth = aggregate_l2_zone_depth(story_l2_src, r1_price, side="ask", band_pct=0.01)
        r2_depth = aggregate_l2_zone_depth(story_l2_src, r2_price, side="ask", band_pct=0.01)

        def _depth_payload(d: dict[str, Any], side_word: str) -> dict[str, Any]:
            q_cnt = int(d.get("queues", 0))
            shs = float(d.get("shares", 0))
            usd = float(d.get("usd", 0.0))
            shs_c = _fmt_shs_compact(shs)
            usd_c = _fmt_usd_compact(usd)
            if story_l2_mode == "INDEX":
                short_tag = "Index (No L2)"
                card_line = "Cash Index — track SPY/QQQ L2"
            elif story_l2_mode == "CLOSED":
                short_tag = "L2 Closed"
                card_line = f"⏰ L2 Closed (0 live {side_word}s)"
            elif q_cnt > 0 and shs > 0:
                suf = " (Last)" if story_l2_mode == "LAST_OPEN" else ""
                short_tag = f"{q_cnt}+ {side_word} ({shs_c}){suf}"
                card_line = f"👥 {q_cnt}+ {side_word} orders · {shs_c} shs ({usd_c}){suf}"
            else:
                suf = " (Last)" if story_l2_mode == "LAST_OPEN" else ""
                short_tag = f"0 L2 {side_word}s{suf}"
                card_line = f"👥 0 L2 {side_word} orders in ±1% zone{suf}"
            return {
                "queues": q_cnt,
                "shares": int(round(shs)),
                "shares_compact": shs_c,
                "usd": round(usd, 2),
                "usd_compact": usd_c,
                "short_tag": short_tag,
                "card_line": card_line,
                "peak_price": float(d.get("peak_price", 0.0)),
                "peak_shares": int(d.get("peak_shares", 0)),
            }

        s1_dp = _depth_payload(s1_depth, "buy")
        s2_dp = _depth_payload(s2_depth, "buy")
        s3_dp = _depth_payload(s3_depth, "buy")
        r1_dp = _depth_payload(r1_depth, "sell")
        r2_dp = _depth_payload(r2_depth, "sell")

        if story_l2_src is not None:
            bk_b_q = int(story_l2_src.effective_bid_levels)
            bk_a_q = int(story_l2_src.effective_ask_levels)
            bk_b_shs = float(story_l2_src.effective_bid_shares)
            bk_a_shs = float(story_l2_src.effective_ask_shares)
            bk_b_usd = float(story_l2_src.total_bid_usd or story_l2_src.near_bid_usd)
            bk_a_usd = float(story_l2_src.total_ask_usd or story_l2_src.near_ask_usd)
            if story_l2_mode == "LIVE":
                book_hud_line = (
                    f"👥 LIVE BUYERS WAITING: {bk_b_q:,}+ buy orders ({_fmt_shs_compact(bk_b_shs)} shs · {_fmt_usd_compact(bk_b_usd)})  "
                    f"vs  SELLERS: {bk_a_q:,}+ sell orders ({_fmt_shs_compact(bk_a_shs)} shs · {_fmt_usd_compact(bk_a_usd)})"
                )
                book_card_line = f"👥 Book: {bk_b_q:,}+ buy ({_fmt_shs_compact(bk_b_shs)}) vs {bk_a_q:,}+ sell ({_fmt_shs_compact(bk_a_shs)})"
            else:
                book_hud_line = (
                    f"⏰ MARKET CLOSED (Last Open L2): {bk_b_q:,}+ buy orders ({_fmt_shs_compact(bk_b_shs)} shs)  "
                    f"vs  {bk_a_q:,}+ sell orders ({_fmt_shs_compact(bk_a_shs)} shs)"
                )
                book_card_line = f"⏰ Last Open: {bk_b_q:,}+ buy vs {bk_a_q:,}+ sell"
        elif story_l2_mode == "INDEX":
            bk_b_q = bk_a_q = 0
            bk_b_shs = bk_a_shs = bk_b_usd = bk_a_usd = 0.0
            book_hud_line = "ℹ️ Cash Index (No Direct Equity L2 Book) — monitor SPY/QQQ ETF depth"
            book_card_line = "Cash Index — monitor SPY/QQQ L2"
        else:
            bk_b_q = bk_a_q = 0
            bk_b_shs = bk_a_shs = bk_b_usd = bk_a_usd = 0.0
            book_hud_line = "⏰ MARKET CLOSED — 0 live buyers / 0 live sellers waiting (L2 book cleared until reopen)"
            book_card_line = "⏰ L2 Closed (0 live bids / 0 live asks)"

        story_l2_counts = {
            "mode": story_l2_mode,
            "book_bid_queues": bk_b_q,
            "book_ask_queues": bk_a_q,
            "book_bid_shares": int(round(bk_b_shs)),
            "book_ask_shares": int(round(bk_a_shs)),
            "book_bid_usd": round(bk_b_usd, 2),
            "book_ask_usd": round(bk_a_usd, 2),
            "book_hud_line": book_hud_line,
            "book_hud_compact": book_card_line,
            "s1": s1_dp,
            "s2": s2_dp,
            "s3": s3_dp,
            "r1": r1_dp,
            "r2": r2_dp,
        }

        story_support_hold = {
            "spot": round(spot, 2),
            "s1": round(s1, 2),
            "s2": round(s2, 2),
            "s3": round(s3, 2),
            "r1": round(r1_price, 2),
            "r2": round(r2_price, 2),
            "target": round(target_p, 2),
            "s1_meta": s1_score_txt,
            "s2_meta": s2_score_txt,
            "s3_meta": s3_score_txt,
            "hold_badge": hold_badge,
            "hold_rule": hold_rule,
            "hold_color": hold_color,
            "surge": surge_canvas_meta,
            "l2_counts": story_l2_counts,
            "gap": {
                "low": round(float(near_gap["low"]), 2),
                "high": round(float(near_gap["high"]), 2),
                "date": str(near_gap.get("date", "")),
            } if near_gap else None,
        }
        story_support_hold_strip_html = (
            '<div id="storySupportHoldStrip" class="grid grid-cols-2 sm:grid-cols-5 gap-1.5 text-[10px] tab-num">'
            f'<div class="rounded border px-2 py-1.5 {hold_cls}" title="{_esc(hold_rule)}">'
            f'<div class="font-bold">🛡️ HOLD STATUS</div>'
            f'<div class="font-semibold leading-snug break-words">{_esc(hold_badge)}</div>'
            f'<div class="text-[9.5px] opacity-90 leading-snug break-words">{_esc(book_card_line)}</div>'
            f'</div>'
            f'<div class="rounded border border-emerald-500/40 bg-emerald-500/10 text-emerald-300 px-2 py-1.5" title="Exchange L2 queues = minimum distinct resting buy orders in the S1 support zone.">'
            f'<div class="font-bold">🟢 S1 SUPPORT (BUYERS)</div>'
            f'<div class="font-semibold leading-snug break-words">${s1:.2f} ({s1_dist:+.1f}%) · {s1_score_txt}</div>'
            f'<div class="text-[9.5px] opacity-95 leading-snug break-words">{_esc(s1_dp["card_line"])}</div>'
            f'</div>'
            f'<div class="rounded border border-cyan-500/40 bg-cyan-500/10 text-cyan-300 px-2 py-1.5" title="Resting buy orders waiting in S2 Must-Hold and S3 Base zones.">'
            f'<div class="font-bold">🟦 S2 MUST-HOLD (BUYERS)</div>'
            f'<div class="font-semibold leading-snug break-words">${s2:.2f} ({s2_dist:+.1f}%) · S3 ${s3:.2f}</div>'
            f'<div class="text-[9.5px] opacity-95 leading-snug break-words">S2: {_esc(s2_dp["short_tag"])} · S3: {_esc(s3_dp["short_tag"])}</div>'
            f'</div>'
            f'<div class="rounded border border-orange-500/40 bg-orange-500/10 text-orange-300 px-2 py-1.5" title="Resting sell orders waiting in the R1 Resistance ceiling zone.">'
            f'<div class="font-bold">🟠 R1 RESISTANCE (SELLERS)</div>'
            f'<div class="font-semibold leading-snug break-words">${r1_price:.2f} ({r1_dist:+.1f}%) · 1st Ceiling</div>'
            f'<div class="text-[9.5px] opacity-95 leading-snug break-words">{_esc(r1_dp["card_line"])}</div>'
            f'</div>'
            f'<div class="rounded border border-rose-500/40 bg-rose-500/10 text-rose-300 px-2 py-1.5" title="Resting sell orders waiting in the R2 Major Wall zone.">'
            f'<div class="font-bold">🔴 R2 RESISTANCE (SELLERS)</div>'
            f'<div class="font-semibold leading-snug break-words">${r2_price:.2f} ({r2_dist:+.1f}%) · Major Wall</div>'
            f'<div class="text-[9.5px] opacity-95 leading-snug break-words">{_esc(r2_dp["card_line"])}</div>'
            f'</div>'
            '</div>'
        )

        # Build 1-Line Always-Visible Compact Summary Strip (Business Engine + Valuation + Drop Risk + Next Catalyst + Key Floors/Ceiling)
        boss_parts: list[str] = []
        if isinstance(b_health, dict) and b_health.get("short_pill"):
            bh_val_b = b_health.get("valuation") or {}
            bh_vs = str(bh_val_b.get("summary_pill") or "")
            bh_c_map = {
                "emerald": "border-emerald-500/50 bg-emerald-500/15 text-emerald-300",
                "amber": "border-amber-500/50 bg-amber-500/15 text-amber-200",
                "rose": "border-rose-500/50 bg-rose-500/15 text-rose-200",
                "sky": "border-sky-500/50 bg-sky-500/15 text-sky-200",
                "slate": "border-slate-600/60 bg-slate-800/70 text-slate-200",
            }
            bh_bc = bh_c_map.get(str(b_health.get("engine_color", "slate")), bh_c_map["slate"])
            bh_lbl = str(b_health["short_pill"]) + (f" · {bh_vs}" if bh_vs else "")
            boss_parts.append(
                f'<span title="{_esc(b_health.get("engine_tag", ""))} (Click 4-Step Explanation for full Health X-Ray)" '
                f'class="px-1.5 py-0.5 rounded border font-bold cursor-help {bh_bc}">{_esc(bh_lbl)}</span>'
            )
        if mdr_pct_val > 0:
            dr_cls = (
                "border-rose-500/50 bg-rose-500/15 text-rose-200"
                if mdr_pct_val >= 55.0
                else ("border-amber-500/50 bg-amber-500/15 text-amber-200" if mdr_pct_val >= 30.0 else "border-emerald-500/40 bg-emerald-500/10 text-emerald-300")
            )
            boss_parts.append(
                f'<span title="7-Pillar Market Drop Risk % (click More Details for full breakdown)" '
                f'class="px-1.5 py-0.5 rounded border font-bold cursor-help {dr_cls}">🌧️ Drop Risk {mdr_pct_val:.0f}%</span>'
            )
        if cat_events:
            c0 = cat_events[0]
            boss_parts.append(
                f'<span title="{_esc(c0.get("title", ""))} ({_esc(c0.get("when", ""))})" '
                f'class="px-1.5 py-0.5 rounded border border-sky-500/40 bg-sky-500/10 text-sky-200 font-semibold cursor-help">'
                f'🔮 Next: {_esc(c0.get("title", ""))} ({_esc(c0.get("when", ""))})</span>'
            )
        boss_parts.append(
            f'<span class="px-1.5 py-0.5 rounded border border-slate-600/60 bg-slate-800/70 text-slate-200 font-semibold">'
            f'S1 ${s1:.2f} · S2 ${s2:.2f} · R1 ${r1_price:.2f}</span>'
        )
        boss_summary_strip_html = (
            '<div id="bossSummaryStrip" class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-700/60 text-[10px] tab-num">'
            + "".join(boss_parts)
            + '</div>'
        )

        template = r"""<!DOCTYPE html>
<html lang="en" class="dark">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>__SYM__ tradingChart — Live 70-Pattern Engine (Daily · Weekly · Monthly)</title>
<script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>
<style>
  html, body { margin: 0; padding: 0; font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
  .tab-num { font-variant-numeric: tabular-nums; }
  .theme-dark { background-color: #0b1120; color: #e2e8f0; }
  .theme-light { background-color: #f8fafc; color: #0f172a; }
  .theme-dark .panel-bg { background-color: #0f172a; border-color: #1e293b; }
  .theme-light .panel-bg { background-color: #ffffff; border-color: #cbd5e1; }
  .theme-dark .strip-bg { background-color: #111827; border-color: #1f2937; }
  .theme-light .strip-bg { background-color: #f1f5f9; border-color: #cbd5e1; }
  .theme-dark .muted-txt { color: #94a3b8; }
  .theme-light .muted-txt { color: #475569; }
  .theme-dark .btn-idle { background-color: #1e293b; color: #cbd5e1; border-color: #334155; }
  .theme-light .btn-idle { background-color: #e2e8f0; color: #334155; border-color: #cbd5e1; }
  .theme-dark .btn-idle:hover { background-color: #334155; }
  .theme-light .btn-idle:hover { background-color: #cbd5e1; }
</style>
</head>
<body class="theme-dark antialiased selection:bg-violet-500/30">
<div id="appRoot" class="w-full max-w-[1160px] mx-auto p-1.5 sm:p-2 space-y-1.5 text-[11px] leading-tight">

  <!-- ROW 1: CLEAN HEADER & <=6-MONTH 4-TIMEFRAME SWITCHER + LIVE RVOL BADGE -->
  <div class="panel-bg rounded-lg border px-2.5 py-1.5 flex flex-wrap items-center justify-between gap-2">
    <div class="flex flex-wrap items-center gap-2">
      <div class="flex items-center gap-1.5">
        <span class="px-2 py-0.5 rounded bg-violet-600 text-white font-extrabold tracking-wide text-xs">__SYM__</span>
        <span class="font-bold text-xs hidden sm:inline">tradingChart · ≤6M Cockpit</span>
      </div>
      <div role="group" aria-label="Timeframe Selector" class="flex flex-wrap items-center gap-1">
        <button type="button" data-tf="TODAY" class="tf-btn px-2 py-1 rounded border text-[11px] font-semibold cursor-pointer btn-idle">Today (5m)</button>
        <button type="button" data-tf="1M" class="tf-btn px-2 py-1 rounded border text-[11px] font-semibold cursor-pointer btn-idle">1M (~22d)</button>
        <button type="button" data-tf="3M" class="tf-btn px-2 py-1 rounded border text-[11px] font-bold cursor-pointer bg-emerald-600 text-white border-emerald-400">3M (~63d)</button>
        <button type="button" data-tf="6M" class="tf-btn px-2 py-1 rounded border text-[11px] font-semibold cursor-pointer btn-idle">6M (__D_CNT__d)</button>
      </div>
      <div class="flex flex-wrap items-baseline gap-1.5 tab-num">
        <span class="text-sm font-extrabold __CHG_CLS__" id="livePriceDisplay">$__SPOT_STR__</span>
        <span class="text-[11px] font-bold __CHG_CLS__">__CHG_STR__ (RTH $__REG_STR__ · Mkt Val $__MKT_VAL__)</span>
        __RVOL_HEADER_BADGE__
        __RR_HEADER_BADGE__
        <span class="px-1.5 py-0.5 rounded bg-sky-500/15 border border-sky-500/40 text-sky-300 font-semibold text-[10px]">__AS_OF__</span>
      </div>
    </div>
    <div class="flex items-center gap-1" role="tablist">
      <button id="btnViewA" type="button" role="tab" aria-selected="true" class="view-btn px-2.5 py-1 rounded border text-[11px] font-bold cursor-pointer bg-violet-600 text-white border-violet-400">Chart</button>
      <button id="btnViewB" type="button" role="tab" aria-selected="false" class="view-btn px-2.5 py-1 rounded border text-[11px] font-semibold cursor-pointer btn-idle">Simple 4-Step Graph</button>
      <button id="btnViewC" type="button" role="tab" aria-selected="false" class="view-btn px-2.5 py-1 rounded border text-[11px] font-semibold cursor-pointer btn-idle">4-Step Explanation</button>
      <button id="btnTheme" type="button" title="Toggle Light / Dark Theme" class="px-2 py-1 rounded border btn-idle cursor-pointer text-xs">🌓</button>
    </div>
  </div>

  <!-- ROW 2: CLEAN OVERLAY CHECKBOXES, BIG FORMULA STRIP, L2 COUNTS & PATTERN PILLS -->
  <div id="ctrlStrip" class="strip-bg rounded-lg border px-2.5 py-1.5 space-y-1.5 text-[10px]">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div class="flex flex-wrap items-center gap-3">
        <label class="flex items-center gap-1 cursor-pointer font-semibold text-yellow-300">
          <input id="chkNeckline" type="checkbox" checked class="cursor-pointer" />
          <span>🟡 Gold Neckline</span>
        </label>
        __RR_CHK_HTML__
        <label class="flex items-center gap-1 cursor-pointer font-semibold text-amber-300" title="Optional: Historical TradingView swing rays & diagonal channels">
          <input id="chkTvRays" type="checkbox" class="cursor-pointer" />
          <span>📐 TV Rays &amp; Channels</span>
        </label>
        <label class="flex items-center gap-1 cursor-pointer font-semibold text-violet-400" title="Optional: 70-Pattern geometry & breakout triggers">
          <input id="chkPat" type="checkbox" class="cursor-pointer" />
          <span>🔷 70-Pattern Overlay</span>
        </label>
        <label class="flex items-center gap-1 cursor-pointer font-semibold text-emerald-400">
          <input id="chkL2" type="checkbox" checked class="cursor-pointer" />
          <span>🟢 L2 Bid Floor &amp; Counts</span>
        </label>
        <label class="flex items-center gap-1 cursor-pointer font-semibold text-orange-300">
          <input id="chkSma" type="checkbox" checked class="cursor-pointer" />
          <span>🟠 20/50/200-SMA __SMA_CROSS_TAG__</span>
        </label>
        <label class="flex items-center gap-1 cursor-pointer font-semibold text-fuchsia-300" title="VWAP = today's average price weighted by volume (resets every morning). Shown on the TODAY 5m view.">
          <input id="chkVwap" type="checkbox" checked class="cursor-pointer" />
          <span>🟣 VWAP (Today)</span>
        </label>
        <label class="flex items-center gap-1 cursor-pointer font-semibold text-rose-300" title="Optional: 12M Unfilled Open Gaps shaded bands & Options Expected Move Cone">
          <input id="chkGaps" type="checkbox" class="cursor-pointer" />
          <span>⚠️ Open Gaps &amp; Cone</span>
        </label>
      </div>
      <div class="flex items-center gap-1.5">
        <button id="btnMoreDetails" type="button" class="px-2 py-0.5 rounded border border-violet-500/50 bg-violet-500/15 text-violet-200 font-bold cursor-pointer text-[10px]">⚙️ More Details ▾</button>
        <button id="btnDrawRay" type="button" class="px-2 py-0.5 rounded border btn-idle font-bold cursor-pointer text-[10px]">✏️ + Draw Line</button>
        <button id="btnClearRays" type="button" class="px-2 py-0.5 rounded border btn-idle font-semibold cursor-pointer text-[10px]">Clear</button>
      </div>
    </div>
    __BOSS_SUMMARY_STRIP__
    <div id="moreDetailsDrawer" class="hidden space-y-1.5">
      __BIG_FORMULA_STRIP__
      __ENTRY_SCORE_STRIP__
      __BUSINESS_HEALTH_STRIP__
      __CATALYST_PREDICTOR_STRIP__
      __SURGE_CONFIDENCE_STRIP__
      __L2_COUNT_STRIP__
      <div id="patternBar" class="flex flex-wrap items-center gap-1.5"></div>
    </div>
  </div>

  <div id="coachStrip" class="rounded-lg border border-amber-500/50 bg-amber-500/10 px-2.5 py-1 text-[11px] font-semibold text-amber-200 transition-colors">
    🟡 Hover any blue Event Box, white Trend Channel line, or right-axis pill for instant plain-English explanations — or click ✏️ + Draw Line to drop your own ray.
  </div>

  <!-- ROW 3: THE 3 INTERACTIVE VIEWS -->
  <div id="viewA" class="panel-bg rounded-lg border p-1.5 relative">
    <canvas id="mainCanvas" class="w-full block" style="height:445px;"></canvas>
    <div id="hoverTip" class="hidden pointer-events-none absolute z-20 rounded-md border border-slate-600 bg-slate-900/95 text-slate-100 px-2 py-1.5 text-[10px] shadow-xl tab-num max-w-[360px]"></div>
  </div>

  <div id="viewB" class="hidden panel-bg rounded-lg border p-2 space-y-2">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div class="flex flex-wrap items-center gap-1.5">
        <button type="button" data-step="1" class="step-btn px-2 py-1 rounded border btn-idle text-[11px] font-semibold cursor-pointer">1. Confirmed Signals</button>
        <button type="button" data-step="2" class="step-btn px-2 py-1 rounded border btn-idle text-[11px] font-semibold cursor-pointer">2. Failed Traps</button>
        <button type="button" data-step="3" class="step-btn px-2 py-1 rounded border btn-idle text-[11px] font-semibold cursor-pointer">3. Forming Setups</button>
        <button type="button" data-step="4" class="step-btn px-2 py-1 rounded border bg-violet-600 text-white border-violet-400 text-[11px] font-bold cursor-pointer">4. Support &amp; Hold Plan</button>
      </div>
      <span class="text-[10px] text-cyan-400 font-bold tab-num">__L2_FOOTER_BADGE__ · S1 $__S1__ · S2 $__S2__ · S3 $__S3__ · R1 $__R1__ · R2 $__R2__</span>
    </div>
    __STORY_SUPPORT_HOLD_STRIP__
    __STORY_SURGE_STRIP__
    <canvas id="storyCanvas" class="w-full block" style="height:340px;"></canvas>
    <div id="storyCap" class="rounded bg-slate-800/70 border border-slate-700 px-2.5 py-1.5 text-[11px] text-slate-200"></div>
  </div>

  <div id="viewC" class="hidden space-y-2">
    __SURGE_VIEWC_CARD__
    __BUSINESS_HEALTH_VIEWC_CARD__
    __L2_VIEWC_CARD__
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
      <div class="panel-bg rounded-lg border border-emerald-500/50 p-2.5 space-y-1">
        <div class="flex items-center justify-between">
          <span class="font-bold text-emerald-400">1. Confirmed Breakouts (__CONF_CNT__)</span>
          <button type="button" data-jump="1" class="jump-btn px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 text-[10px] font-bold cursor-pointer">Show Graph →</button>
        </div>
        <p class="muted-txt">__STEP1_TXT__</p>
      </div>
      <div class="panel-bg rounded-lg border border-orange-500/50 p-2.5 space-y-1">
        <div class="flex items-center justify-between">
          <span class="font-bold text-orange-400">2. Failed Breakouts / Traps (__FAIL_CNT__)</span>
          <button type="button" data-jump="2" class="jump-btn px-1.5 py-0.5 rounded bg-orange-500/20 text-orange-300 text-[10px] font-bold cursor-pointer">Show Graph →</button>
        </div>
        <p class="muted-txt">__STEP2_TXT__</p>
      </div>
      <div class="panel-bg rounded-lg border border-amber-500/50 p-2.5 space-y-1">
        <div class="flex items-center justify-between">
          <span class="font-bold text-amber-400">3. Forming Watchlist Setups (__FORM_CNT__)</span>
          <button type="button" data-jump="3" class="jump-btn px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 text-[10px] font-bold cursor-pointer">Show Graph →</button>
        </div>
        <p class="muted-txt">__STEP3_TXT__</p>
      </div>
      <div class="panel-bg rounded-lg border border-violet-500/50 p-2.5 space-y-1">
        <div class="flex items-center justify-between">
          <span class="font-bold text-violet-400">4. What Could Change This (Macro &amp; MTF Gate)</span>
          <button type="button" data-jump="4" class="jump-btn px-1.5 py-0.5 rounded bg-violet-500/20 text-violet-300 text-[10px] font-bold cursor-pointer">Show Graph →</button>
        </div>
        <p class="muted-txt">__STEP4_TXT__</p>
      </div>
    </div>

    <div class="grid grid-cols-1 md:grid-cols-2 gap-2">
      <div class="panel-bg rounded-lg border p-2.5 space-y-1">
        <div class="font-bold text-amber-400">📅 Layer 7 — Corporate Events &amp; Layer 8 Risk Ticket</div>
        <ul class="space-y-0.5 muted-txt text-[10px] list-disc pl-4">
          __EVENT_LIS__
        </ul>
      </div>
      <div class="panel-bg rounded-lg border p-2.5 space-y-1">
        <div class="font-bold text-cyan-400">__LAYER9_TITLE__</div>
        <div class="text-[10px] muted-txt mb-1">MTF Slopes: Daily <b>__D_TREND__</b> · Weekly <b>__W_TREND__</b> · Monthly <b>__M_TREND__</b> · L2 Ratio <b>__L2_RATIO__x</b></div>
        <div class="grid grid-cols-2 gap-1 text-[10px] tab-num">
          __PEER_CARDS__
        </div>
      </div>
    </div>

    <div class="panel-bg rounded-lg border border-emerald-500/40 p-2.5 space-y-1">
      <div class="font-bold text-emerald-400">🧸 Simple Kid-Level Summary (30-Second Story)</div>
      <ul class="space-y-0.5 muted-txt text-[10px] list-disc pl-4">
        <li><b>🌦️ Weather:</b> __WEATHER_TAG__ (__VIX_STR__) — always check the playground weather before spending new lunch money.</li>
        <li><b>🔍 What the 70-pattern scanner sees:</b> __SYM__ is in a Daily __D_TREND__ / Weekly __W_TREND__ / Monthly __M_TREND__ with __CONF_CNT__ confirmed breakout(s), __FORM_CNT__ forming setup(s), __FAIL_CNT__ failed trap(s), and __INV_CNT__ invalidated setup(s).</li>
        <li><b>🚦 Simple Move:</b> Never chase unconfirmed Forming patterns — respect S1 $__S1__ / S2 $__S2__ / S3 $__S3__ L2 Bid Floors and wait for Tier-0 macro clarity.</li>
      </ul>
    </div>
  </div>

  <!-- ROW 4: MASKED ACCOUNT FOOTER -->
  <div class="panel-bg rounded-lg border px-2.5 py-1.5 flex flex-wrap items-center justify-between gap-2 text-[10px] tab-num">
    <div>
      <span class="font-bold text-violet-400">Account ••••3782:</span>
      __ACCT_POS__ __ACCT_META__
    </div>
    <div class="font-semibold text-amber-300">
      🛡️ __L2_FOOTER_BADGE__ · L2 Bid Floor S1 $__S1__ · S2 $__S2__ · S3 $__S3__ · Mkt Val $__MKT_VAL__
    </div>
  </div>

</div>

<script>
var TODAY_BARS = __TODAY_JSON__;
var TWO_DAY_BARS = __TWODAY_JSON__;
var ALL_DAILY_BARS = __ALL_DAILY_JSON__;
var DAILY_BARS = __DAILY_JSON__;
var WEEKLY_BARS = __WEEKLY_JSON__;
var MONTHLY_BARS = __MONTHLY_JSON__;
var DETECTIONS = __DETECTIONS_JSON__;

var SPOT = __SPOT_NUM__;
var MKT_VAL = __MKT_VAL_NUM__;
var SYM_LABEL = "__SYM__";
var HORIZONS = __HORIZONS_JSON__;
var L2_LEVELS = __L2_LEVELS_JSON__;
var TV_ANNOTATIONS = __TV_ANNOTATIONS_JSON__;
var ACTIVE_NECKLINE = __ACTIVE_NECKLINE_JSON__;
var RISK_REWARD_BOX = __RISK_REWARD_BOX_JSON__;
var OPEN_GAPS = __OPEN_GAPS_JSON__;
var OPTIONS_TELEMETRY = __OPTIONS_TELEMETRY_JSON__;
var CALENDAR_MARKERS = __CALENDAR_MARKERS_JSON__;
var L2_CANVAS_HUD = __L2_CANVAS_HUD_JSON__;
var RVOL_INFO = __RVOL_INFO_JSON__;
var VWAP_POINTS = __VWAP_POINTS_JSON__;
var STORY_NODES = __STORY_NODES_JSON__;
var STORY_CAPS = __STORY_CAPS_JSON__;
var STORY_SUPPORT_HOLD = __STORY_SUPPORT_HOLD_JSON__;
var LIVE_ACTION_TAKE = __LIVE_ACTION_JSON__;
var customUserRays = [];
var drawRayMode = false;
var lastPlotMeta = { padL: 12, padR: 152, padT: 18, priceH: 330, candlesW: 500, minP: 0, maxP: 100 };

var STATE_COLORS = {
  "Confirmed Breakout": "#10b981",
  "Forming": "#f59e0b",
  "Failed Breakout": "#f97316",
  "Invalidated": "#ef4444"
};

var activeTf = __DEFAULT_TF_JSON__;
var activePatternIdx = 0;
var lastRenderedPills = [];
var hoveredPillIdx = -1;
var lastRenderedBoxes = [];
var hoveredBoxIdx = -1;
var lastRenderedChannels = [];
var hoveredChannelIdx = -1;
var lastRenderedRrRect = null;
var activeStoryStep = 4;

function distToSeg(px, py, x1, y1, x2, y2) {
  var dx = x2 - x1, dy = y2 - y1;
  var lenSq = dx * dx + dy * dy;
  if (lenSq < 1e-6) return Math.hypot(px - x1, py - y1);
  var t = Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / lenSq));
  return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
}

function isDark() { return document.body.classList.contains("theme-dark"); }

function tfKeyForDetections(tf) {
  if (tf === "TODAY" && DETECTIONS.some(function(d) { return d.timeframe === "Today"; })) return "Today";
  if (tf === "1W") return "Weekly";
  return "Daily";
}

function getSeriesForTf(tf) {
  if (tf === "TODAY") return TODAY_BARS;
  if (tf === "2D") return TWO_DAY_BARS;
  if (tf === "1M") return DAILY_BARS.slice(-22);
  if (tf === "3M") return DAILY_BARS.slice(-63);
  if (tf === "6M") return DAILY_BARS.slice(-126);
  if (tf === "1W") return WEEKLY_BARS;
  return DAILY_BARS.slice(-63);
}

function getDailySliceOffset(tf, barsLen) {
  if (tf === "1M" || tf === "3M" || tf === "6M" || tf === "1D") {
    return Math.max(0, DAILY_BARS.length - barsLen);
  }
  return 0;
}

function getDetectionsForTf(tf) {
  var key = tfKeyForDetections(tf);
  return DETECTIONS.filter(function(d) { return d.timeframe === key; });
}

function renderPatternBar() {
  var bar = document.getElementById("patternBar");
  var list = getDetectionsForTf(activeTf);
  if (activePatternIdx >= list.length) activePatternIdx = 0;

  var htmlParts = ['<span class="muted-txt font-bold mr-1">' + tfKeyForDetections(activeTf) + ' Patterns (' + list.length + '):</span>'];
  if (!list.length) {
    htmlParts.push('<span class="muted-txt italic">No qualifying formation in active window.</span>');
    bar.innerHTML = htmlParts.join("");
    updateCoachForPattern(null);
    return;
  }

  for (var idx = 0; idx < list.length; idx++) {
    var det = list[idx];
    var col = STATE_COLORS[det.lifecycle_state] || "#94a3b8";
    var selected = idx === activePatternIdx;
    var icon = det.lifecycle_state === "Confirmed Breakout" ? "🟢" :
               det.lifecycle_state === "Forming" ? "🟡" :
               det.lifecycle_state === "Failed Breakout" ? "🟠" : "🔴";
    var styleStr = selected
      ? ("background-color:" + col + ";border-color:#ffffff;color:#ffffff;")
      : ("border-color:" + col + ";");
    var cls = "pat-btn px-2 py-0.5 rounded border text-[10px] font-bold cursor-pointer tab-num " + (selected ? "shadow" : "btn-idle");
    htmlParts.push(
      '<button type="button" data-pidx="' + idx + '" class="' + cls + '" style="' + styleStr + '">' +
      icon + " " + det.name + " (" + det.bias + " · " + det.lifecycle_state + " · " + det.confidence_score + "/100)</button>"
    );
  }
  bar.innerHTML = htmlParts.join("");
  updateCoachForPattern(list[activePatternIdx]);
}

function updateCoachForPattern(det) {
  var strip = document.getElementById("coachStrip");
  if (!det) {
    strip.textContent = "⚪ Clean tape on this timeframe — zero forced signals.";
    return;
  }
  var icon = det.lifecycle_state === "Confirmed Breakout" ? "🟢" :
             det.lifecycle_state === "Forming" ? "🟡" :
             det.lifecycle_state === "Failed Breakout" ? "🟠" : "🔴";
  var s = det.scores;
  strip.textContent = icon + " [" + det.timeframe + "] " + det.name + " (" + det.bias + " · " + det.lifecycle_state +
    " · Score " + det.confidence_score + "/100 [G:" + s.geometry + " V:" + s.volume + " B:" + s.breakout + " L2:" + s.sr_l2 + " MTF:" + s.mtf_trend + "]) — " +
    det.action_summary;
}

function drawRoundedBox(ctx, x, y, w, h, r) {
  if (typeof ctx.roundRect === "function") {
    ctx.beginPath();
    ctx.roundRect(x, y, w, h, r);
    ctx.fill();
  } else {
    ctx.fillRect(x, y, w, h);
  }
}

function computeSMA(bars, period) {
  var out = [];
  var sum = 0;
  for (var i = 0; i < bars.length; i++) {
    sum += bars[i].c;
    if (i >= period) sum -= bars[i - period].c;
    out.push(i + 1 >= period ? sum / period : null);
  }
  return out;
}

function drawMain() {
  var canvas = document.getElementById("mainCanvas");
  var dpr = window.devicePixelRatio || 1;
  var rect = canvas.getBoundingClientRect();
  if (rect.width < 10) return;
  canvas.width = Math.round(rect.width * dpr);
  canvas.height = Math.round(rect.height * dpr);
  var ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);

  var W = rect.width;
  var H = rect.height;
  var hasCalStrip = (CALENDAR_MARKERS && CALENDAR_MARKERS.length > 0);
  var padL = 12, padR = 156, padT = hasCalStrip ? 26 : 18, padB = 26;
  var plotW = W - padL - padR;
  var plotH = H - padT - padB;
  var volH = 56;
  var priceH = plotH - volH - 12;

  var dark = isDark();
  ctx.fillStyle = dark ? "#0b1220" : "#ffffff";
  ctx.fillRect(0, 0, W, H);

  var bars = getSeriesForTf(activeTf);
  if (!bars || !bars.length) return;
  var sliceOff = getDailySliceOffset(activeTf, bars.length);
  var list = getDetectionsForTf(activeTf);
  var det = list.length ? list[Math.min(activePatternIdx, list.length - 1)] : null;
  var hasOwnTodayDet = (activeTf === "TODAY" && det && det.timeframe === "Today");
  var isIntradayFallback = (activeTf === "2D" || (activeTf === "TODAY" && !hasOwnTodayDet));

  var showNeckline = document.getElementById("chkNeckline") ? document.getElementById("chkNeckline").checked !== false : true;
  var showRrBox = document.getElementById("chkRrBox") ? document.getElementById("chkRrBox").checked !== false : true;
  var showTvRays = document.getElementById("chkTvRays") ? document.getElementById("chkTvRays").checked === true : false;
  var showPat = document.getElementById("chkPat") ? document.getElementById("chkPat").checked === true : false;
  var showL2 = document.getElementById("chkL2") ? document.getElementById("chkL2").checked !== false : true;
  var showSma = document.getElementById("chkSma") ? document.getElementById("chkSma").checked !== false : true;
  var showGaps = document.getElementById("chkGaps") ? document.getElementById("chkGaps").checked === true : false;

  var tvKey = activeTf === "TODAY" ? "Today" : tfKeyForDetections(activeTf);
  var tvBundle = (TV_ANNOTATIONS && TV_ANNOTATIONS[tvKey]) ? TV_ANNOTATIONS[tvKey] : null;
  var futureW = (showTvRays || showGaps || hasCalStrip || (showRrBox && RISK_REWARD_BOX && RISK_REWARD_BOX.eligible !== false))
    ? Math.max(135, Math.round(plotW * 0.24))
    : 0;
  var candlesW = Math.max(120, plotW - futureW);

  var minP = Infinity, maxP = -Infinity, maxV = 1, sumV = 0, cntV = 0;
  bars.forEach(function(b) {
    if (b.l < minP) minP = b.l;
    if (b.h > maxP) maxP = b.h;
    if (b.v > maxV) maxV = b.v;
    if (b.v > 0) { sumV += b.v; cntV += 1; }
  });
  var avgVolRef = (activeTf !== "TODAY" && RVOL_INFO && RVOL_INFO.avg_vol_20d > 0)
    ? RVOL_INFO.avg_vol_20d
    : (cntV > 0 ? (sumV / cntV) : 0);
  if (avgVolRef > maxV) maxV = avgVolRef * 1.15;

  var isIntradayView = (activeTf === "TODAY" || activeTf === "2D");
  var loClamp = isIntradayView ? 0.92 : 0.65;
  var hiClamp = isIntradayView ? 1.08 : 1.45;
  if (showNeckline && ACTIVE_NECKLINE && ACTIVE_NECKLINE.price > minP * loClamp && ACTIVE_NECKLINE.price < maxP * hiClamp) {
    if (ACTIVE_NECKLINE.price < minP) minP = ACTIVE_NECKLINE.price;
    if (ACTIVE_NECKLINE.price > maxP) maxP = ACTIVE_NECKLINE.price;
  }
  if (showTvRays && tvBundle && tvBundle.rays) {
    tvBundle.rays.forEach(function(r) {
      if (r.price > minP * loClamp && r.price < maxP * hiClamp) {
        if (r.price < minP) minP = r.price;
        if (r.price > maxP) maxP = r.price;
      }
    });
  }
  if (showPat && det && !isIntradayFallback) {
    [det.breakout_level, det.invalidation_level, det.target_price].forEach(function(lv) {
      if (lv > minP * loClamp && lv < maxP * hiClamp) {
        if (lv < minP) minP = lv;
        if (lv > maxP) maxP = lv;
      }
    });
  }

  // Gap 4: Floor-Anchor Scaling Law on TODAY/2D so nearest L2 S1 Bid Floor & R1 Ask Wall never clip off-canvas
  if (isIntradayView && showL2 && L2_LEVELS && L2_LEVELS.length && SPOT > 0) {
    var anchorBidFloor = null;
    var anchorAskWall = null;
    L2_LEVELS.forEach(function(lv) {
      var lp = lv.price || 0;
      if (lp > 0 && lp < SPOT && ((SPOT - lp) / SPOT) <= 0.12) {
        if (anchorBidFloor === null || lp > anchorBidFloor) anchorBidFloor = lp;
      }
      if (lp > SPOT && ((lp - SPOT) / SPOT) <= 0.12) {
        if (anchorAskWall === null || lp < anchorAskWall) anchorAskWall = lp;
      }
    });
    if (anchorBidFloor !== null && anchorBidFloor < minP) minP = anchorBidFloor;
    if (anchorAskWall !== null && anchorAskWall > maxP) maxP = anchorAskWall;
  }

  var padSpan = (maxP - minP) * 0.08 || Math.max(SPOT * 0.04, 1);
  minP = Math.max(0, minP - padSpan);
  maxP = maxP + padSpan;
  lastPlotMeta = { padL: padL, padR: padR, padT: padT, priceH: priceH, candlesW: candlesW, minP: minP, maxP: maxP };

  function xFor(i) { return padL + ((i + 0.5) / Math.max(bars.length, 1)) * candlesW; }
  function yFor(p) { return padT + ((maxP - p) / Math.max(maxP - minP, 0.01)) * priceH; }

  // Subtle TradingView grid
  ctx.strokeStyle = dark ? "#172033" : "#e2e8f0";
  ctx.lineWidth = 1;
  ctx.font = "10px ui-monospace, SFMono-Regular, Menlo, monospace";
  for (var g = 0; g <= 5; g++) {
    var gp = minP + ((maxP - minP) * g) / 5;
    var gy = yFor(gp);
    ctx.beginPath();
    ctx.moveTo(padL, gy);
    ctx.lineTo(W - padR, gy);
    ctx.stroke();
    ctx.fillStyle = "#64748b";
    var gLbl = gp >= 100 ? ("$" + gp.toFixed(0)) : ("$" + gp.toFixed(2));
    ctx.fillText(gLbl, W - padR + 6, gy + 3);
  }

  // Subtle center TradingView Watermark
  ctx.fillStyle = dark ? "rgba(148,163,184,0.09)" : "rgba(15,23,42,0.06)";
  ctx.font = "bold 36px ui-sans-serif, system-ui, sans-serif";
  var wmTxt = SYM_LABEL + ", " + (activeTf === "TODAY" ? "1D (5m)" : activeTf);
  var wmX = padL + Math.max(40, candlesW * 0.50 - 90);
  var wmY = padT + priceH * 0.52;
  ctx.fillText(wmTxt, wmX, wmY);
  ctx.font = "600 12px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText("TradingChart · Institutional S/R Rays & 70-Pattern Engine", wmX - 42, wmY + 20);

  // Subtle divider separating historical candles from right-side open projection zone
  if ((showTvRays || showGaps) && futureW > 0) {
    var divX = padL + candlesW + 4;
    ctx.strokeStyle = dark ? "rgba(148,163,184,0.18)" : "rgba(100,116,139,0.22)";
    ctx.setLineDash([3, 4]);
    ctx.beginPath();
    ctx.moveTo(divX, padT);
    ctx.lineTo(divX, padT + priceH);
    ctx.stroke();
    ctx.setLineDash([]);
  }

  // Gap 2: 12-Month Unfilled Open Gaps Shaded Magnet Bands (Lower = amber/rose magnet, Upper = indigo fill target)
  var gapPillsPending = [];
  if (showGaps && OPEN_GAPS) {
    var allGaps = [].concat(OPEN_GAPS.lower_gaps || [], OPEN_GAPS.upper_gaps || []);
    allGaps.forEach(function(gp) {
      if (!gp || gp.high < minP || gp.low > maxP) return;
      var gyTop = Math.max(padT, yFor(Math.min(maxP, gp.high)));
      var gyBot = Math.min(padT + priceH, yFor(Math.max(minP, gp.low)));
      var gh = Math.max(4, gyBot - gyTop);
      var isLower = gp.side === "LOWER";
      ctx.fillStyle = isLower
        ? (dark ? "rgba(244,63,94,0.13)" : "rgba(244,63,94,0.12)")
        : (dark ? "rgba(99,102,241,0.12)" : "rgba(99,102,241,0.10)");
      ctx.fillRect(padL, gyTop, W - padL - padR, gh);
      ctx.strokeStyle = isLower ? "rgba(251,113,133,0.55)" : "rgba(129,140,248,0.55)";
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 4]);
      ctx.strokeRect(padL, gyTop, W - padL - padR, gh);
      ctx.setLineDash([]);
      ctx.fillStyle = isLower ? (dark ? "#fda4af" : "#be123c") : (dark ? "#c7d2fe" : "#3730a3");
      ctx.font = "bold 9.5px ui-monospace, SFMono-Regular, Menlo, monospace";
      ctx.fillText(gp.label + " (" + gp.date + ")", padL + 8, Math.max(padT + 10, gyTop + Math.min(11, gh - 2)));
      gapPillsPending.push({
        y: (gyTop + gyBot) / 2,
        text: "$" + gp.high.toFixed(2) + (isLower ? " GAP DN" : " GAP UP"),
        color: isLower ? "#e11d48" : "#6366f1",
        actionHeader: (isLower ? "⚠️ Unfilled Lower Open Gap Magnet ($" : "🎯 Unfilled Upper Open Gap ($") + gp.low.toFixed(2) + "–$" + gp.high.toFixed(2) + ")",
        actionTake: (isLower
          ? "Unfilled lower gap from " + gp.date + " (" + gp.gap_pct.toFixed(1) + "% void, " + gp.dist_pct.toFixed(1) + "% below spot) — acts as a downside price magnet during selloffs; wait for gap fill before sizing full."
          : "Unfilled upper gap from " + gp.date + " (" + gp.gap_pct.toFixed(1) + "% void, +" + gp.dist_pct.toFixed(1) + "% above spot) — serves as an upside fill magnet & profit-taking checkpoint.")
      });
    });
  }

  // Gap 1: Clean Top-Band Calendar Event Markers (reserved strip ABOVE padT — ZERO collision with price rays or candles!)
  if (CALENDAR_MARKERS && CALENDAR_MARKERS.length) {
    var dateToIdx = {};
    bars.forEach(function(b, idx) {
      if (b.t) dateToIdx[String(b.t).slice(0, 10)] = idx;
    });
    var placedTagRight = -999;
    var calShow = CALENDAR_MARKERS.filter(function(mk) { return mk.days_away >= -2; }).slice(0, 4);
    calShow.forEach(function(mk) {
      var mx = null;
      if (!isIntradayView && dateToIdx[mk.date] !== undefined) {
        mx = xFor(dateToIdx[mk.date]);
      } else if (mk.days_away >= 0 && futureW >= 80) {
        var frac = Math.max(0.08, Math.min(0.90, (mk.days_away + 1) / 16.0));
        mx = padL + candlesW + 8 + frac * (futureW - 18);
      }
      if (mx === null || mx < padL + 8 || mx > W - padR - 12) return;
      ctx.strokeStyle = mk.color || "#f59e0b";
      ctx.globalAlpha = 0.42;
      ctx.lineWidth = 1.0;
      ctx.setLineDash([3, 4]);
      ctx.beginPath();
      ctx.moveTo(mx, padT);
      ctx.lineTo(mx, padT + priceH);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.globalAlpha = 1.0;

      ctx.font = "bold 9px ui-monospace, SFMono-Regular, Menlo, monospace";
      var mTxt = mk.short_label + (mk.days_away === 0 ? " 0d" : (mk.days_away > 0 ? (" +" + mk.days_away + "d") : ""));
      var mTw = Math.ceil(ctx.measureText(mTxt).width) + 8;
      var mBx = Math.max(padL + 4, Math.min(W - padR - mTw - 4, mx - mTw / 2));
      if (mBx < placedTagRight + 5) mBx = placedTagRight + 5;
      if (mBx + mTw > W - padR - 2) return;
      placedTagRight = mBx + mTw;
      var mBy = 5;
      ctx.fillStyle = dark ? "rgba(15,23,42,0.94)" : "rgba(255,255,255,0.96)";
      drawRoundedBox(ctx, mBx, mBy, mTw, 15, 3);
      ctx.strokeStyle = mk.color || "#f59e0b";
      ctx.lineWidth = 1;
      ctx.strokeRect(mBx, mBy, mTw, 15);
      ctx.fillStyle = mk.color || "#f59e0b";
      ctx.fillText(mTxt, mBx + 4, mBy + 10.5);
    });
  }

  // Gap 3: Live Options Expected Move Forecast Cone in Right-Hand Future Zone
  if (showGaps && OPTIONS_TELEMETRY && OPTIONS_TELEMETRY.primary_cone && futureW >= 95 && SPOT >= minP && SPOT <= maxP) {
    var cone = OPTIONS_TELEMETRY.primary_cone;
    var cStartX = xFor(bars.length - 1);
    var cEndX = Math.min(W - padR - 8, padL + candlesW + Math.min(futureW - 10, 118));
    var cStartY = yFor(SPOT);
    var cBullY = yFor(Math.max(minP, Math.min(maxP, cone.bull_target)));
    var cBearY = yFor(Math.max(minP, Math.min(maxP, cone.bear_target)));
    ctx.fillStyle = dark ? "rgba(168,85,247,0.12)" : "rgba(147,51,234,0.10)";
    ctx.beginPath();
    ctx.moveTo(cStartX, cStartY);
    ctx.lineTo(cEndX, cBullY);
    ctx.lineTo(cEndX, cBearY);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = "rgba(192,132,252,0.65)";
    ctx.lineWidth = 1.1;
    ctx.setLineDash([3, 3]);
    ctx.beginPath();
    ctx.moveTo(cStartX, cStartY);
    ctx.lineTo(cEndX, cBullY);
    ctx.moveTo(cStartX, cStartY);
    ctx.lineTo(cEndX, cBearY);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = dark ? "#d8b4fe" : "#7e22ce";
    ctx.font = "bold 9px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.fillText("OPT +" + cone.expected_move_pct.toFixed(1) + "% ($" + cone.bull_target.toFixed(2) + ")", padL + candlesW + 8, Math.max(padT + 24, cBullY - 3));
    ctx.fillText("OPT -" + cone.expected_move_pct.toFixed(1) + "% ($" + cone.bear_target.toFixed(2) + ")", padL + candlesW + 8, Math.min(padT + priceH - 4, cBearY + 10));
  }

  // TradingView-Style Green Reward / Red Risk Visual Box in open right projection zone (works on TODAY 5m + 1M/3M/6M; HIDDEN only when stock fails R:R eligibility gate!)
  lastRenderedRrRect = null;
  if (showRrBox && RISK_REWARD_BOX && RISK_REWARD_BOX.eligible !== false && futureW >= 80) {
    var rr = RISK_REWARD_BOX;
    var yEntRaw = yFor(Math.max(minP, Math.min(maxP, rr.entry)));
    var yEnt = Math.max(padT + 28, Math.min(padT + priceH - 26, yEntRaw));
    var tgtOffScale = rr.target > maxP;
    var stpOffScale = rr.stop < minP;
    var yTgt = tgtOffScale ? (padT + 4) : Math.min(yEnt - 22, yFor(Math.max(minP, Math.min(maxP, rr.target))));
    var yStp = stpOffScale ? (padT + priceH - 4) : Math.max(yEnt + 20, yFor(Math.max(minP, Math.min(maxP, rr.stop))));
    var rrX = padL + candlesW + 8;
    var rrW = Math.max(76, futureW - 14);
    var rewTop = Math.max(padT + 4, yTgt);
    var rewH = Math.max(20, yEnt - rewTop);
    var rskBot = Math.min(padT + priceH - 4, yStp);
    var rskH = Math.max(18, rskBot - yEnt);

    // High-contrast Green Reward Box (Entry -> Target)
    ctx.fillStyle = dark ? "rgba(16,185,129,0.28)" : "rgba(16,185,129,0.26)";
    ctx.fillRect(rrX, rewTop, rrW, rewH);
    ctx.strokeStyle = dark ? "rgba(52,211,153,0.95)" : "rgba(5,150,105,0.92)";
    ctx.lineWidth = 1.6;
    ctx.strokeRect(rrX, rewTop, rrW, rewH);
    if (rewH >= 14) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(rrX + 2, rewTop, rrW - 4, rewH);
      ctx.clip();
      ctx.fillStyle = dark ? "#d1fae5" : "#064e3b";
      ctx.font = "bold 9.5px ui-monospace, SFMono-Regular, Menlo, monospace";
      var rewTxt = (rrW >= 145)
        ? ("🟢 REW +$" + rr.reward_per_share.toFixed(2) + " (" + rr.rr_ratio.toFixed(2) + "x)" + (tgtOffScale ? (" ↑$" + rr.target.toFixed(0)) : ""))
        : ("🟢 +" + rr.reward_pct.toFixed(0) + "% (" + rr.rr_ratio.toFixed(1) + "x)");
      ctx.fillText(rewTxt, rrX + 5, rewTop + rewH / 2 + 3);
      ctx.restore();
    }

    // High-contrast Red Risk Box (Entry -> Stop)
    ctx.fillStyle = dark ? "rgba(244,63,94,0.28)" : "rgba(244,63,94,0.26)";
    ctx.fillRect(rrX, yEnt, rrW, rskH);
    ctx.strokeStyle = dark ? "rgba(251,113,133,0.95)" : "rgba(225,29,72,0.92)";
    ctx.lineWidth = 1.6;
    ctx.strokeRect(rrX, yEnt, rrW, rskH);
    if (rskH >= 13) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(rrX + 2, yEnt, rrW - 4, rskH);
      ctx.clip();
      ctx.fillStyle = dark ? "#ffe4e6" : "#881337";
      ctx.font = "bold 9.5px ui-monospace, SFMono-Regular, Menlo, monospace";
      var rskTxt = (rrW >= 145)
        ? ("🔴 RISK -$" + rr.risk_per_share.toFixed(2) + " (-" + rr.risk_pct.toFixed(1) + "%)" + (stpOffScale ? (" ↓$" + rr.stop.toFixed(0)) : ""))
        : ("🔴 -" + rr.risk_pct.toFixed(1) + "% ↓$" + rr.stop.toFixed(0));
      ctx.fillText(rskTxt, rrX + 5, yEnt + rskH / 2 + 3);
      ctx.restore();
    }

    // Crisp Entry divider line separating Reward (green) and Risk (red)
    ctx.strokeStyle = dark ? "#f8fafc" : "#0f172a";
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(rrX, yEnt);
    ctx.lineTo(rrX + rrW, yEnt);
    ctx.stroke();

    lastRenderedRrRect = {
      x0: rrX, y0: rewTop, x1: rrX + rrW, y1: yEnt + rskH,
      actionText: "🎯 Long Risk/Reward Box (" + rr.rr_ratio.toFixed(2) + "x R:R · " + rr.emoji + " " + rr.verdict + "): " +
        "Entry $" + rr.entry.toFixed(2) + " → Target $" + rr.target.toFixed(2) + " (" + rr.target_label + ", +$" + rr.reward_per_share.toFixed(2) + " / +" + rr.reward_pct.toFixed(1) + "%) · " +
        "Stop $" + rr.stop.toFixed(2) + " (" + rr.stop_tier + ", -$" + rr.risk_per_share.toFixed(2) + " / -" + rr.risk_pct.toFixed(1) + "%) · " +
        "1% Risk Size: " + rr.sized_shares.toFixed(2) + " shs" + rr.capped_note + " (Max Risk $" + rr.max_risk_usd.toFixed(2) + ")."
    };
  }

  // Event Highlight Boxes (TradingView catalyst rectangles, behind candles — hoverable!)
  lastRenderedBoxes = [];
  if (showTvRays && tvBundle && tvBundle.event_boxes && tvBundle.event_boxes.length) {
    tvBundle.event_boxes.forEach(function(bx) {
      var sIdxAdj = bx.start_idx - sliceOff;
      var eIdxAdj = bx.end_idx - sliceOff;
      if (eIdxAdj < 0 || sIdxAdj >= bars.length) return;
      var i0 = Math.max(0, sIdxAdj);
      var i1 = Math.min(bars.length - 1, eIdxAdj);
      var x0 = Math.max(padL, xFor(i0) - 6);
      var x1 = Math.min(padL + candlesW + 22, xFor(i1) + 8);
      var y0 = Math.max(padT, yFor(Math.min(maxP, bx.price_high)));
      var y1 = Math.min(padT + priceH, yFor(Math.max(minP, bx.price_low)));
      var bIdx = lastRenderedBoxes.length;
      var isHov = (bIdx === hoveredBoxIdx);
      ctx.fillStyle = isHov
        ? (dark ? "rgba(56,189,248,0.22)" : "rgba(56,189,248,0.18)")
        : (dark ? "rgba(59,130,246,0.09)" : "rgba(59,130,246,0.08)");
      ctx.fillRect(x0, y0, Math.max(12, x1 - x0), Math.max(12, y1 - y0));
      ctx.strokeStyle = isHov ? "#38bdf8" : "rgba(96,165,250,0.72)";
      ctx.lineWidth = isHov ? 2.2 : 1.2;
      ctx.strokeRect(x0, y0, Math.max(12, x1 - x0), Math.max(12, y1 - y0));
      ctx.fillStyle = isHov ? "#38bdf8" : (bx.color || "#f43f5e");
      ctx.font = "bold 10.5px ui-sans-serif, system-ui, sans-serif";
      ctx.fillText(bx.label, x0 + 4, Math.min(padT + priceH - 4, y1 + 13));

      var sD = bars[i0].t.slice(0, 10);
      var eD = bars[i1].t.slice(0, 10);
      var oStart = bars[i0].o || bars[i0].c;
      var cEnd = bars[i1].c;
      var mvPct = oStart > 0 ? ((cEnd - oStart) / oStart * 100) : 0;
      var winLo = Infinity, winHi = -Infinity;
      for (var k = i0; k <= i1; k++) {
        if (bars[k].l < winLo) winLo = bars[k].l;
        if (bars[k].h > winHi) winHi = bars[k].h;
      }
      var dirNote = mvPct >= 1.5
        ? "Buyers absorbed the catalyst and pushed higher (+" + mvPct.toFixed(1) + "%), turning this box into a demand zone."
        : (mvPct <= -1.5
          ? "Sellers drove price lower (" + mvPct.toFixed(1) + "%) during this catalyst — marks an overhead supply / shakeout zone."
          : "Price chopped sideways (" + (mvPct >= 0 ? "+" : "") + mvPct.toFixed(1) + "%) while digesting the catalyst.");
      var notePart = bx.note ? (bx.note + " · ") : "";
      lastRenderedBoxes.push({
        x0: x0, y0: y0, x1: Math.max(x0 + 14, x1), y1: Math.max(y0 + 14, y1) + 16,
        actionText: "📦 Event Box — " + bx.label + " (" + sD + " → " + eD + "): " + notePart +
          "Window range $" + winLo.toFixed(2) + "–$" + winHi.toFixed(2) + " (" + (mvPct >= 0 ? "+" : "") + mvPct.toFixed(1) + "%). " +
          "How to read: " + dirNote
      });
    });
  }

  var bw = Math.max(2, Math.min(16, (candlesW / Math.max(bars.length, 1)) * 0.68));
  var volTop = padT + priceH + 10;
  ctx.strokeStyle = dark ? "#1e293b" : "#cbd5e1";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(padL, volTop - 2);
  ctx.lineTo(W - padR, volTop - 2);
  ctx.stroke();

  bars.forEach(function(b, i) {
    var cx = xFor(i);
    var vh = (b.v / maxV) * volH;
    var isSurge = avgVolRef > 0 && b.v >= avgVolRef * 1.5;
    ctx.fillStyle = b.c >= b.o
      ? (isSurge ? "rgba(16,185,129,0.78)" : "rgba(16,185,129,0.34)")
      : (isSurge ? "rgba(244,63,94,0.78)" : "rgba(244,63,94,0.34)");
    ctx.fillRect(cx - bw / 2, volTop + (volH - vh), bw, vh);
  });

  // Crisp 20-Day Average Volume Dashed Line (RVOL 1.0x reference) right across the volume pane
  if (avgVolRef > 0 && maxV > 0) {
    var avgY = volTop + (volH - Math.min(1, avgVolRef / maxV) * volH);
    ctx.strokeStyle = dark ? "rgba(250,204,21,0.78)" : "rgba(180,83,9,0.75)";
    ctx.lineWidth = 1.25;
    ctx.setLineDash([4, 3]);
    ctx.beginPath();
    ctx.moveTo(padL, avgY);
    ctx.lineTo(W - padR, avgY);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = dark ? "#facc15" : "#92400e";
    ctx.font = "bold 9.5px ui-monospace, SFMono-Regular, Menlo, monospace";
    var rvolValLbl = (RVOL_INFO && RVOL_INFO.rvol) ? ("RVOL " + RVOL_INFO.rvol.toFixed(2) + "x") : "1.0x Avg";
    ctx.fillText("20d Avg Vol (" + (avgVolRef / 1e6).toFixed(1) + "M) · " + rvolValLbl, padL + 4, Math.max(volTop + 10, avgY - 3));
  }

  lastRenderedPills = [];
  var pillsToDraw = [];
  var rayPricesDrawn = [];

  // 1 Clean Gold Dashed NECKLINE Line (Boss-Level Breakout / Breakdown Line)
  if (showNeckline && ACTIVE_NECKLINE && ACTIVE_NECKLINE.price >= minP && ACTIVE_NECKLINE.price <= maxP) {
    var ny = yFor(ACTIVE_NECKLINE.price);
    ctx.strokeStyle = "#facc15";
    ctx.lineWidth = 1.8;
    ctx.setLineDash([7, 4]);
    ctx.beginPath();
    ctx.moveTo(padL, ny);
    ctx.lineTo(W - padR, ny);
    ctx.stroke();
    ctx.setLineDash([]);
    if (futureW >= 110) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(padL + candlesW + 6, padT, futureW - 10, priceH);
      ctx.clip();
      ctx.fillStyle = dark ? "#fde047" : "#a16207";
      ctx.font = "bold 10px ui-sans-serif, system-ui, sans-serif";
      ctx.fillText("NECKLINE $" + ACTIVE_NECKLINE.price.toFixed(2), padL + candlesW + 8, Math.max(padT + 12, ny - 5));
      ctx.restore();
    }
    rayPricesDrawn.push(ACTIVE_NECKLINE.price);
    pillsToDraw.push({
      y: ny,
      text: ACTIVE_NECKLINE.pill,
      color: "#ca8a04",
      actionHeader: ACTIVE_NECKLINE.actionHeader,
      actionTake: ACTIVE_NECKLINE.actionTake
    });
  }

  // Session VWAP (purple dotted, resets each trading day) on the TODAY 5m view
  var showVwap = document.getElementById("chkVwap") ? document.getElementById("chkVwap").checked !== false : true;
  if (showVwap && activeTf === "TODAY" && VWAP_POINTS && VWAP_POINTS.length) {
    var vwapMap = {};
    VWAP_POINTS.forEach(function(p) { vwapMap[p.t] = p.vwap; });
    ctx.strokeStyle = dark ? "rgba(217,70,239,0.95)" : "rgba(162,28,175,0.95)";
    ctx.lineWidth = 1.6;
    ctx.setLineDash([3, 3]);
    ctx.beginPath();
    var vwapStarted = false, prevDay = "", lastVwapVal = null, lastVwapY = null;
    bars.forEach(function(b, i) {
      var vv = vwapMap[b.t];
      if (vv === undefined || vv < minP || vv > maxP) { vwapStarted = false; return; }
      var day = String(b.t).slice(0, 10);
      var vx = xFor(i), vy = yFor(vv);
      if (!vwapStarted || day !== prevDay) { ctx.moveTo(vx, vy); vwapStarted = true; }
      else { ctx.lineTo(vx, vy); }
      prevDay = day; lastVwapVal = vv; lastVwapY = vy;
    });
    ctx.stroke();
    ctx.setLineDash([]);
    if (lastVwapVal !== null) {
      ctx.fillStyle = dark ? "#f0abfc" : "#86198f";
      ctx.font = "bold 10px ui-sans-serif, system-ui, sans-serif";
      ctx.fillText("VWAP $" + lastVwapVal.toFixed(2), padL + candlesW + 8, Math.min(padT + priceH - 4, lastVwapY + 12));
    }
  }

  // TradingView-Style Solid Anchored Rays + Golden-Yellow Direct Labels in Open Future Zone
  if (showTvRays && tvBundle && tvBundle.rays && tvBundle.rays.length) {
    var sortedRays = tvBundle.rays.slice().sort(function(a, b) { return b.price - a.price; });
    var lastLabelY = -999;
    sortedRays.forEach(function(r) {
      if (r.price < minP || r.price > maxP) return;
      if (showNeckline && ACTIVE_NECKLINE && Math.abs(r.price - ACTIVE_NECKLINE.price) / Math.max(SPOT, 1) < 0.012) return;
      var y = yFor(r.price);
      var ox = xFor(Math.max(0, Math.min(bars.length - 1, r.origin_idx - sliceOff)));
      ctx.strokeStyle = r.color;
      ctx.lineWidth = r.kind === "target" ? 1.5 : 1.4;
      ctx.setLineDash([]);
      ctx.beginPath();
      ctx.moveTo(ox, y);
      ctx.lineTo(W - padR, y);
      ctx.stroke();

      // Anchor dot at historical swing origin candle
      ctx.fillStyle = r.color;
      ctx.beginPath();
      ctx.arc(ox, y, 2.8, 0, Math.PI * 2);
      ctx.fill();

      // Direct golden-yellow TradingView label in open right-side future zone (collision-avoided)
      var lblY = y - 4;
      if (Math.abs(lblY - lastLabelY) < 14) lblY = lastLabelY + 14;
      if (lblY >= padT + 11 && lblY <= padT + priceH - 3) {
        lastLabelY = lblY;
        ctx.font = "bold 11px ui-sans-serif, system-ui, sans-serif";
        var lblX = padL + candlesW + 10;
        var maxLblW = Math.max(110, futureW - 14);
        var txt = r.label;
        while (txt.length > 8 && ctx.measureText(txt).width > maxLblW) {
          txt = txt.slice(0, -2) + "…";
        }
        ctx.fillStyle = dark ? "#facc15" : "#b45309";
        ctx.fillText(txt, lblX, lblY);
      }

      rayPricesDrawn.push(r.price);
      pillsToDraw.push({
        y: y,
        text: r.pill_text,
        color: r.color,
        actionHeader: r.actionHeader,
        actionTake: r.actionTake
      });
    });
  }

  // Custom user-drawn rays from interactive + Draw Line mode
  if (customUserRays.length) {
    customUserRays.forEach(function(cr) {
      if (cr.price < minP || cr.price > maxP) return;
      var cy = yFor(cr.price);
      var cx0 = Math.max(padL, Math.min(W - padR - 20, cr.startX));
      ctx.strokeStyle = cr.color;
      ctx.lineWidth = 1.7;
      ctx.setLineDash([]);
      ctx.beginPath();
      ctx.moveTo(cx0, cy);
      ctx.lineTo(W - padR, cy);
      ctx.stroke();
      ctx.fillStyle = "#fde047";
      ctx.font = "bold 11px ui-sans-serif, system-ui, sans-serif";
      ctx.fillText(cr.label, padL + candlesW + 10, Math.max(padT + 12, cy - 4));
      pillsToDraw.push({
        y: cy,
        text: "$" + cr.price.toFixed(2) + " USER",
        color: cr.color,
        actionHeader: "✏️ Custom Drawn Line ($" + cr.price.toFixed(2) + ")",
        actionTake: cr.label + " — click Clear in toolbar to remove custom lines."
      });
    });
  }

  // Existing L2 dashed levels (auto-skip duplicates already covered by Gold Neckline or solid TV rays)
  if (showL2) {
    L2_LEVELS.forEach(function(lv) {
      if (lv.price < minP || lv.price > maxP) return;
      var dup = rayPricesDrawn.some(function(rp) { return Math.abs(rp - lv.price) / Math.max(SPOT, 1) < 0.015; });
      if (dup) return;
      var y = yFor(lv.price);
      ctx.strokeStyle = lv.color;
      ctx.lineWidth = 1.1;
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(W - padR, y);
      ctx.stroke();
      ctx.setLineDash([]);
      pillsToDraw.push({ y: y, text: lv.text, color: lv.color, actionHeader: lv.actionHeader, actionTake: lv.actionTake });
    });
  }

  // Candlesticks
  bars.forEach(function(b, i) {
    var cx = xFor(i);
    var col = b.c >= b.o ? "#10b981" : "#f43f5e";
    ctx.strokeStyle = col;
    ctx.lineWidth = 1.1;
    ctx.beginPath();
    ctx.moveTo(cx, yFor(b.h));
    ctx.lineTo(cx, yFor(b.l));
    ctx.stroke();
    var y1 = yFor(Math.max(b.o, b.c));
    var y2 = yFor(Math.min(b.o, b.c));
    ctx.fillStyle = b.live ? "#38bdf8" : col;
    ctx.fillRect(cx - bw / 2, y1, bw, Math.max(1.8, y2 - y1));
  });

  // Thin crisp white Diagonal Pullback / Trend Channels + golden bounce touch dots (hoverable!)
  lastRenderedChannels = [];
  if (showTvRays && tvBundle && tvBundle.channels && tvBundle.channels.length) {
    tvBundle.channels.forEach(function(ch) {
      var cStart = ch.start_idx - sliceOff;
      var cEnd = ch.end_idx - sliceOff;
      if (cStart < 0 || cEnd >= bars.length) return;
      var ux0 = xFor(cStart), uy0 = yFor(ch.upper_start);
      var ux1 = xFor(cEnd), uy1 = yFor(ch.upper_end);
      var lx0 = xFor(cStart), ly0 = yFor(ch.lower_start);
      var lx1 = xFor(cEnd), ly1 = yFor(ch.lower_end);
      var cIdx = lastRenderedChannels.length;
      var isHov = (cIdx === hoveredChannelIdx);
      if (isHov) {
        ctx.fillStyle = dark ? "rgba(56,189,248,0.12)" : "rgba(56,189,248,0.14)";
        ctx.beginPath();
        ctx.moveTo(ux0, uy0);
        ctx.lineTo(ux1, uy1);
        ctx.lineTo(lx1, ly1);
        ctx.lineTo(lx0, ly0);
        ctx.closePath();
        ctx.fill();
      }
      ctx.strokeStyle = isHov ? "#38bdf8" : (dark ? "rgba(226,232,240,0.82)" : "rgba(51,65,85,0.75)");
      ctx.lineWidth = isHov ? 2.5 : 1.25;
      ctx.setLineDash([]);
      ctx.beginPath();
      ctx.moveTo(ux0, uy0);
      ctx.lineTo(ux1, uy1);
      ctx.moveTo(lx0, ly0);
      ctx.lineTo(lx1, ly1);
      ctx.stroke();
      var dotPts = [];
      if (ch.touch_points && ch.touch_points.length) {
        ch.touch_points.forEach(function(tp) {
          var tAdj = tp[0] - sliceOff;
          if (tAdj < 0 || tAdj >= bars.length) return;
          var dxp = xFor(tAdj), dyp = yFor(tp[1]) + 5;
          dotPts.push([dxp, dyp]);
          ctx.fillStyle = isHov ? "#fde047" : "#facc15";
          ctx.beginPath();
          ctx.arc(dxp, dyp, isHov ? 4.4 : 3.0, 0, Math.PI * 2);
          ctx.fill();
        });
      }
      var lblX = (lx0 + lx1) / 2 - 16;
      var lblY = Math.min(padT + priceH - 4, Math.max(ly0, ly1) + 14);
      if (ch.label) {
        ctx.fillStyle = isHov ? "#38bdf8" : (dark ? "#facc15" : "#b45309");
        ctx.font = "bold 10px ui-sans-serif, system-ui, sans-serif";
        ctx.fillText(ch.label, lblX, lblY);
      }

      var isUp = ch.lower_end >= ch.lower_start;
      var sD = bars[cStart].t.slice(0, 10);
      var eD = bars[cEnd].t.slice(0, 10);
      var pctSlope = ch.lower_start > 0 ? ((ch.lower_end - ch.lower_start) / ch.lower_start * 100) : 0;
      var tCnt = dotPts.length;
      var kindTitle = isUp ? "Upward Trend Channel" : "Pullback Support Channel";
      var howRead = isUp
        ? "Buyers repeatedly defended the rising lower rail (" + tCnt + " golden bounces) while taking profit at the top rail — healthy uptrend while inside; a break below the bottom rail warns momentum cracked."
        : "Controlled downward pullback channel where buyers stepped in along the lower rail (" + tCnt + " golden bounces) — a strong-volume breakout above the top white rail signals buyers taking back control.";
      lastRenderedChannels.push({
        ux0: ux0, uy0: uy0, ux1: ux1, uy1: uy1,
        lx0: lx0, ly0: ly0, lx1: lx1, ly1: ly1,
        dots: dotPts, lblX: lblX, lblY: lblY,
        actionText: "📐 " + kindTitle + " (" + sD + " → " + eD + "): Lower rail $" + ch.lower_start.toFixed(2) + " → $" + ch.lower_end.toFixed(2) +
          " · Upper rail $" + ch.upper_start.toFixed(2) + " → $" + ch.upper_end.toFixed(2) +
          " (" + (pctSlope >= 0 ? "+" : "") + pctSlope.toFixed(1) + "%). " + howRead
      });
    });
  }

  if (showSma && bars.length >= 5) {
    var smaBase = (activeTf === "1M" || activeTf === "3M" || activeTf === "6M") && ALL_DAILY_BARS.length >= bars.length
      ? ALL_DAILY_BARS
      : bars;
    var smaSpecs = [
      { p: 20, col: "#f59e0b", lw: 1.5, dash: [] },
      { p: 50, col: "#38bdf8", lw: 1.35, dash: [4, 2] },
      { p: 200, col: "#a855f7", lw: 1.35, dash: [2, 2] }
    ];
    smaSpecs.forEach(function(sp) {
      if (smaBase.length < sp.p) return;
      var fullArr = computeSMA(smaBase, sp.p);
      var visArr = fullArr.slice(fullArr.length - bars.length);
      ctx.strokeStyle = sp.col;
      ctx.lineWidth = sp.lw;
      ctx.setLineDash(sp.dash);
      ctx.beginPath();
      var started = false;
      visArr.forEach(function(val, i) {
        if (val === null || val < minP || val > maxP) return;
        if (!started) { ctx.moveTo(xFor(i), yFor(val)); started = true; }
        else ctx.lineTo(xFor(i), yFor(val));
      });
      ctx.stroke();
      ctx.setLineDash([]);
    });
  }

  if (showPat && det) {
    var pCol = STATE_COLORS[det.lifecycle_state] || "#a855f7";
    if (!isIntradayFallback && det.geometry_points && det.geometry_points.length >= 2) {
      ctx.strokeStyle = pCol;
      ctx.lineWidth = 2.4;
      ctx.beginPath();
      var moved = false;
      det.geometry_points.forEach(function(pt) {
        var pi = pt[0] - sliceOff;
        if (pi < 0 || pi >= bars.length) return;
        if (!moved) { ctx.moveTo(xFor(pi), yFor(pt[1])); moved = true; }
        else ctx.lineTo(xFor(pi), yFor(pt[1]));
      });
      ctx.stroke();

      det.geometry_points.forEach(function(pt) {
        var pi = pt[0] - sliceOff;
        if (pi < 0 || pi >= bars.length) return;
        ctx.fillStyle = "#ffffff";
        ctx.strokeStyle = pCol;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(xFor(pi), yFor(pt[1]), 4.2, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      });
    }

    var isBear = det.bias === "Bearish";
    var patLines = [
      { p: det.breakout_level, lbl: (isBear ? "BRK <" : "BUY >") + det.breakout_level.toFixed(0), col: pCol, dash: [], hdr: (isBear ? "🟠 Bearish Breakdown Trigger (<" : "🔷 Bullish Breakout Trigger (>") + det.breakout_level.toFixed(2) + ")", take: det.name + " [" + det.lifecycle_state + "]: " + det.action_summary },
      { p: det.invalidation_level, lbl: (isBear ? "CANC >" : "STOP <") + det.invalidation_level.toFixed(0), col: "#ef4444", dash: [5, 3], hdr: (isBear ? "✅ Bear Cancel / Invalidation (>" : "🛑 Stop / Invalidation (<") + det.invalidation_level.toFixed(2) + ")", take: "Clean close past this level cancels/invalidates " + det.name + "." },
      { p: det.target_price, lbl: "TGT " + det.target_price.toFixed(0), col: "#a855f7", dash: [2, 3], hdr: "🎯 Measured Target (" + det.target_price.toFixed(2) + ")", take: "Classical height projection IF breakout confirms on >=1.3x volume." }
    ];
    patLines.forEach(function(pl) {
      if (pl.p < minP || pl.p > maxP) return;
      var y = yFor(pl.p);
      ctx.strokeStyle = pl.col;
      ctx.lineWidth = 1.6;
      ctx.setLineDash(pl.dash);
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(W - padR, y);
      ctx.stroke();
      ctx.setLineDash([]);
      pillsToDraw.push({ y: y, text: pl.lbl, color: pl.col, actionHeader: pl.hdr, actionTake: pl.take });
    });

    var hudTxt = det.name + " · " + det.bias + " · " + det.lifecycle_state + " · " + det.confidence_score + "/100";
    ctx.font = "bold 11px ui-sans-serif, system-ui, sans-serif";
    var tw = ctx.measureText(hudTxt).width + 16;
    ctx.fillStyle = dark ? "rgba(15,23,42,0.9)" : "rgba(255,255,255,0.92)";
    drawRoundedBox(ctx, padL + 4, padT + 2, tw, 22, 6);
    ctx.strokeStyle = pCol;
    ctx.strokeRect(padL + 4, padT + 2, tw, 22);
    ctx.fillStyle = pCol;
    ctx.fillText(hudTxt, padL + 12, padT + 16);
  }

  // Compact, Clipped Top-Left L2 Buyers vs. Sellers HUD Box (zero text overflow!)
  if (showL2 && L2_CANVAS_HUD) {
    var l2Y = (showPat && det) ? (padT + 28) : (padT + 4);
    ctx.font = "bold 9.5px ui-monospace, SFMono-Regular, Menlo, monospace";
    if (L2_CANVAS_HUD.has_depth) {
      var l2Line1 = "🟢 Buyers (" + L2_CANVAS_HUD.mode + "): " + L2_CANVAS_HUD.bid_levels.toLocaleString() + " lvls · " + L2_CANVAS_HUD.bid_usd + " · Top " + L2_CANVAS_HUD.top_bid_str;
      var l2Line2 = "🔴 Sellers (" + L2_CANVAS_HUD.ratio.toFixed(2) + "x): " + L2_CANVAS_HUD.ask_levels.toLocaleString() + " lvls · " + L2_CANVAS_HUD.ask_usd + " · Top " + L2_CANVAS_HUD.top_ask_str;
      var l2W = Math.min(candlesW - 10, Math.max(ctx.measureText(l2Line1).width, ctx.measureText(l2Line2).width) + 16);
      ctx.fillStyle = dark ? "rgba(15,23,42,0.88)" : "rgba(255,255,255,0.94)";
      drawRoundedBox(ctx, padL + 4, l2Y, l2W, 32, 6);
      ctx.strokeStyle = dark ? "rgba(56,189,248,0.45)" : "rgba(2,132,199,0.45)";
      ctx.lineWidth = 1;
      ctx.strokeRect(padL + 4, l2Y, l2W, 32);
      ctx.save();
      ctx.beginPath();
      ctx.rect(padL + 6, l2Y, l2W - 6, 32);
      ctx.clip();
      ctx.fillStyle = dark ? "#6ee7b7" : "#047857";
      ctx.fillText(l2Line1, padL + 10, l2Y + 12.5);
      ctx.fillStyle = dark ? "#fda4af" : "#be123c";
      ctx.fillText(l2Line2, padL + 10, l2Y + 26);
      ctx.restore();
    } else {
      var insTxt = (L2_CANVAS_HUD.inside_bid > 0 && L2_CANVAS_HUD.inside_ask > 0)
        ? (" · Inside $" + L2_CANVAS_HUD.inside_bid.toFixed(2) + "/$" + L2_CANVAS_HUD.inside_ask.toFixed(2))
        : "";
      var closedLine = "⏰ L2 Closed · " + L2_CANVAS_HUD.top_bid_str + " · " + L2_CANVAS_HUD.top_ask_str + insTxt;
      var l2Wc = Math.min(candlesW - 10, ctx.measureText(closedLine).width + 16);
      ctx.fillStyle = dark ? "rgba(15,23,42,0.88)" : "rgba(255,255,255,0.94)";
      drawRoundedBox(ctx, padL + 4, l2Y, l2Wc, 20, 5);
      ctx.strokeStyle = dark ? "rgba(148,163,184,0.45)" : "rgba(100,116,139,0.45)";
      ctx.lineWidth = 1;
      ctx.strokeRect(padL + 4, l2Y, l2Wc, 20);
      ctx.save();
      ctx.beginPath();
      ctx.rect(padL + 6, l2Y, l2Wc - 6, 20);
      ctx.clip();
      ctx.fillStyle = dark ? "#cbd5e1" : "#334155";
      ctx.fillText(closedLine, padL + 10, l2Y + 13.5);
      ctx.restore();
    }
  }

  if (SPOT >= minP && SPOT <= maxP) {
    var ySpot = yFor(SPOT);
    ctx.strokeStyle = "#38bdf8";
    ctx.setLineDash([2, 2]);
    ctx.beginPath();
    ctx.moveTo(padL, ySpot);
    ctx.lineTo(W - padR, ySpot);
    ctx.stroke();
    ctx.setLineDash([]);
    pillsToDraw.push({
      y: ySpot,
      text: "$" + SPOT.toFixed(2) + " LIVE",
      color: "#0284c7",
      actionHeader: "⚡ Live Price $" + SPOT.toFixed(2),
      actionTake: LIVE_ACTION_TAKE
    });
  }

  // Gap 5: Always-On Purple Target Line Law (drawn in range OR pinned ▲/▼ at top/bottom edge when off-zoom!)
  var primaryTargetPx = (RISK_REWARD_BOX && RISK_REWARD_BOX.target > 0)
    ? RISK_REWARD_BOX.target
    : ((ACTIVE_NECKLINE && ACTIVE_NECKLINE.price > SPOT) ? ACTIVE_NECKLINE.price : (det && det.target_price > 0 ? det.target_price : 0));
  if (primaryTargetPx > 0 && SPOT > 0) {
    var tgtPctDiff = ((primaryTargetPx - SPOT) / SPOT) * 100.0;
    var tgtPctStr = (tgtPctDiff >= 0 ? "+" : "") + tgtPctDiff.toFixed(1) + "%";
    if (primaryTargetPx >= minP && primaryTargetPx <= maxP) {
      var dupTgt = rayPricesDrawn.some(function(rp) { return Math.abs(rp - primaryTargetPx) / Math.max(SPOT, 1) < 0.012; });
      if (!dupTgt) {
        var yTgtLine = yFor(primaryTargetPx);
        ctx.strokeStyle = "#a855f7";
        ctx.lineWidth = 1.5;
        ctx.setLineDash([6, 4]);
        ctx.beginPath();
        ctx.moveTo(padL, yTgtLine);
        ctx.lineTo(W - padR, yTgtLine);
        ctx.stroke();
        ctx.setLineDash([]);
        pillsToDraw.push({
          y: yTgtLine,
          text: "★ $" + primaryTargetPx.toFixed(2) + " TGT",
          color: "#9333ea",
          actionHeader: "★ Purple Target Line ($" + primaryTargetPx.toFixed(2) + " · " + tgtPctStr + ")",
          actionTake: "Primary upside target level (" + tgtPctStr + " from live spot $" + SPOT.toFixed(2) + "). Plan profit-harvesting here."
        });
      }
    } else {
      var isAbove = primaryTargetPx > maxP;
      var pinY = isAbove ? (padT + 4) : (padT + priceH - 20);
      var pinTxt = (isAbove ? "▲ " : "▼ ") + "★ TARGET $" + primaryTargetPx.toFixed(2) + " (" + tgtPctStr + ")";
      ctx.font = "bold 10px ui-monospace, SFMono-Regular, Menlo, monospace";
      var pinW = ctx.measureText(pinTxt).width + 14;
      var pinX = Math.max(padL + 6, W - padR - pinW - 8);
      ctx.fillStyle = "rgba(147,51,234,0.92)";
      drawRoundedBox(ctx, pinX, pinY, pinW, 17, 4);
      ctx.strokeStyle = "#e9d5ff";
      ctx.lineWidth = 1;
      ctx.strokeRect(pinX, pinY, pinW, 17);
      ctx.fillStyle = "#ffffff";
      ctx.fillText(pinTxt, pinX + 7, pinY + 11.5);
      pillsToDraw.push({
        y: isAbove ? (padT + 10) : (padT + priceH - 12),
        text: (isAbove ? "▲★" : "▼★") + "$" + primaryTargetPx.toFixed(2),
        color: "#9333ea",
        actionHeader: "★ Edge-Pinned Target ($" + primaryTargetPx.toFixed(2) + " · " + tgtPctStr + ")",
        actionTake: "Target sits off the current " + activeTf + " zoom range — switch to 3M/6M to see full target path."
      });
    }
  }

  if (gapPillsPending && gapPillsPending.length) {
    gapPillsPending.forEach(function(gp) { pillsToDraw.push(gp); });
  }

  pillsToDraw.sort(function(a, b) { return a.y - b.y; });
  var lastY = -999;
  pillsToDraw.forEach(function(pl, idx) {
    var drawY = Math.max(padT + 9, pl.y);
    if (drawY - lastY < 18) drawY = lastY + 18;
    if (drawY > padT + priceH - 8) return;
    lastY = drawY;
    var rx = W - padR + 4;
    var rw = padR - 8;
    var rh = 16;
    var ry = drawY - rh / 2;
    ctx.fillStyle = pl.color;
    drawRoundedBox(ctx, rx, ry, rw, rh, 4);
    if (idx === hoveredPillIdx) {
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 1.5;
      ctx.strokeRect(rx, ry, rw, rh);
    }
    ctx.save();
    ctx.beginPath();
    ctx.rect(rx + 2, ry, rw - 4, rh);
    ctx.clip();
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 9.5px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.fillText(pl.text, rx + 4, ry + 11.5);
    ctx.restore();
    lastRenderedPills.push({ x: rx, y: ry, w: rw, h: rh, actionHeader: pl.actionHeader, actionTake: pl.actionTake });
  });

  ctx.fillStyle = "#94a3b8";
  ctx.font = "9.5px ui-monospace, SFMono-Regular, Menlo, monospace";
  var tickStep = Math.max(1, Math.floor(bars.length / 6));
  for (var ti = 0; ti < bars.length; ti += tickStep) {
    var tLbl = (activeTf === "TODAY" && bars[ti].t.length >= 16) ? bars[ti].t.slice(11, 16) : bars[ti].t.slice(5, 10);
    ctx.fillText(tLbl, xFor(ti) - 14, H - 6);
  }
}

function drawStory(step) {
  activeStoryStep = step;
  var canvas = document.getElementById("storyCanvas");
  var dpr = window.devicePixelRatio || 1;
  var rect = canvas.getBoundingClientRect();
  if (rect.width < 10) return;
  canvas.width = Math.round(rect.width * dpr);
  canvas.height = Math.round(rect.height * dpr);
  var ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  var W = rect.width, H = rect.height;
  var dark = isDark();
  ctx.fillStyle = dark ? "#0f172a" : "#ffffff";
  ctx.fillRect(0, 0, W, H);

  var sh = STORY_SUPPORT_HOLD || { spot: SPOT, s1: SPOT * 0.98, s2: SPOT * 0.93, s3: SPOT * 0.87, r1: SPOT * 1.04, r2: SPOT * 1.09, target: SPOT * 1.12 };
  var l2c = sh.l2_counts || null;
  var r1p = sh.r1 || SPOT * 1.04;
  var r2p = (sh.r2 && sh.r2 > r1p * 1.005) ? sh.r2 : (r1p * 1.05);
  var padL = 14, padR = (W >= 620) ? 212 : 164, padT = 44, padB = 28;
  var plotW = Math.max(140, W - padL - padR);
  var plotH = Math.max(130, H - padT - padB);

  var vals = [sh.s3, sh.s2, sh.s1, sh.spot, r1p, r2p];
  if (sh.target && sh.target > r2p * 1.01 && sh.target <= sh.spot * 1.45) vals.push(sh.target);
  if (sh.gap && sh.gap.low >= sh.s3 * 0.92 && sh.gap.high <= r2p * 1.08) {
    vals.push(sh.gap.low, sh.gap.high);
  }
  var minP = Math.min.apply(null, vals);
  var maxP = Math.max.apply(null, vals);
  var span = Math.max(maxP - minP, Math.max(1.0, sh.spot * 0.05));
  minP -= span * 0.16;
  maxP += span * 0.16;
  function yP(p) { return padT + (1 - (p - minP) / Math.max(maxP - minP, 1e-6)) * plotH; }

  // 2D Bounding-Box Collision Registry so ZERO labels ever overlap each other or become unreadable
  var placedBoxes = [];
  function boxesOverlap(a, b) {
    return !(a.x + a.w + 4 <= b.x || b.x + b.w + 4 <= a.x || a.y + a.h + 3 <= b.y || b.y + b.h + 3 <= a.y);
  }
  function drawTagPill(text, prefX, prefY, textCol, borderCol, bgCol, preferBelow) {
    ctx.font = "bold 10.5px ui-sans-serif, system-ui, sans-serif";
    var tw = Math.max(44, Math.ceil((ctx.measureText(text).width || text.length * 6.2)) + 12);
    var th = 17;
    var bx = Math.max(padL + 2, Math.min(padL + plotW - tw - 2, prefX));
    var by = Math.max(padT + 2, Math.min(H - padB - th + 12, prefY));
    var cand = { x: bx, y: by, w: tw, h: th };
    var stepDir = preferBelow ? 1 : -1;
    var offsets = [0, stepDir * 19, -stepDir * 19, stepDir * 38, -stepDir * 38, stepDir * 57, -stepDir * 57, stepDir * 76, -stepDir * 76];
    for (var oi = 0; oi < offsets.length; oi++) {
      var ty = Math.max(padT + 2, Math.min(H - th - 4, by + offsets[oi]));
      var test = { x: bx, y: ty, w: tw, h: th };
      var hit = false;
      for (var pi = 0; pi < placedBoxes.length; pi++) {
        if (boxesOverlap(test, placedBoxes[pi])) { hit = true; break; }
      }
      if (!hit) { cand = test; break; }
    }
    placedBoxes.push(cand);
    ctx.fillStyle = bgCol || (dark ? "rgba(15, 23, 42, 0.94)" : "rgba(255, 255, 255, 0.96)");
    ctx.fillRect(cand.x, cand.y, cand.w, cand.h);
    ctx.strokeStyle = borderCol || (dark ? "#475569" : "#94a3b8");
    ctx.lineWidth = 1.1;
    ctx.strokeRect(cand.x, cand.y, cand.w, cand.h);
    ctx.fillStyle = textCol || (dark ? "#f8fafc" : "#0f172a");
    ctx.fillText(text, cand.x + 6, cand.y + 12);
    return cand;
  }

  // 1A. Shaded Red RESISTANCE ZONE (R1 <-> R2)
  var yS1 = yP(sh.s1), yS2 = yP(sh.s2), yS3 = yP(sh.s3), ySpot = yP(sh.spot), yR1 = yP(r1p), yR2 = yP(r2p);
  var resTop = Math.min(yR1, yR2);
  var resH = Math.max(12, Math.abs(yR1 - yR2));
  ctx.fillStyle = dark ? "rgba(244, 63, 94, 0.12)" : "rgba(244, 63, 94, 0.11)";
  ctx.fillRect(padL, resTop, plotW, resH);
  ctx.strokeStyle = dark ? "rgba(244, 63, 94, 0.38)" : "rgba(225, 29, 72, 0.36)";
  ctx.lineWidth = 1;
  ctx.strokeRect(padL, resTop, plotW, resH);

  // 1B. Shaded Green SUPPORT & HOLD ZONE (S2 Must-Hold Floor <-> S1 Immediate Support)
  var holdTop = Math.min(yS1, yS2);
  var holdH = Math.max(14, Math.abs(yS2 - yS1));
  ctx.fillStyle = dark ? "rgba(16, 185, 129, 0.13)" : "rgba(16, 185, 129, 0.14)";
  ctx.fillRect(padL, holdTop, plotW, holdH);
  ctx.strokeStyle = dark ? "rgba(16, 185, 129, 0.42)" : "rgba(5, 150, 105, 0.42)";
  ctx.lineWidth = 1;
  ctx.strokeRect(padL, holdTop, plotW, holdH);

  // 2. Optional Unfilled Gap Magnet Band
  if (sh.gap && sh.gap.high >= minP && sh.gap.low <= maxP) {
    var gTop = Math.max(padT, yP(sh.gap.high));
    var gBot = Math.min(padT + plotH, yP(sh.gap.low));
    if (gBot - gTop >= 5) {
      ctx.fillStyle = dark ? "rgba(245, 158, 11, 0.13)" : "rgba(245, 158, 11, 0.16)";
      ctx.fillRect(padL, gTop, plotW, gBot - gTop);
    }
  }

  // 3. Horizontal R2 / R1 / LIVE / S1 / S2 / S3 Lines + Collision-Avoided Right-Axis Pills with Live L2 Buyer/Seller Counts
  function _axisLbl(prefix, price, tierKey) {
    var base = prefix + " $" + price.toFixed(2);
    if (!l2c || !l2c[tierKey] || W < 620) return base;
    var tag = l2c[tierKey].short_tag || "";
    if (!tag || tag === "Index (No L2)") return base;
    return base + " · " + tag;
  }
  var levelLines = [
    { p: r2p,     y: yR2,   col: "#e11d48", dash: [5, 4], lbl: _axisLbl("R2", r2p, "r2") },
    { p: r1p,     y: yR1,   col: "#f97316", dash: [5, 4], lbl: _axisLbl("R1", r1p, "r1") },
    { p: sh.spot, y: ySpot, col: "#38bdf8", dash: [],     lbl: "LIVE $" + sh.spot.toFixed(2) },
    { p: sh.s1,   y: yS1,   col: "#10b981", dash: [6, 3], lbl: _axisLbl("S1", sh.s1, "s1") },
    { p: sh.s2,   y: yS2,   col: "#06b6d4", dash: [6, 3], lbl: _axisLbl("S2", sh.s2, "s2") },
    { p: sh.s3,   y: yS3,   col: "#818cf8", dash: [4, 4], lbl: _axisLbl("S3", sh.s3, "s3") }
  ];
  if (sh.target && sh.target > r2p * 1.015 && sh.target <= maxP) {
    levelLines.unshift({ p: sh.target, y: yP(sh.target), col: "#a855f7", dash: [4, 3], lbl: "TARGET $" + sh.target.toFixed(2) });
  }

  levelLines.forEach(function(lv) {
    ctx.strokeStyle = lv.col;
    ctx.lineWidth = lv.dash.length === 0 ? 1.8 : 1.25;
    ctx.setLineDash(lv.dash);
    ctx.beginPath();
    ctx.moveTo(padL, lv.y);
    ctx.lineTo(padL + plotW, lv.y);
    ctx.stroke();
    ctx.setLineDash([]);
  });

  // Right-axis price + buyer/seller count pills spaced strictly with zero overlap
  var pills = levelLines.slice().sort(function(a, b) { return a.y - b.y; });
  var pillH = 17;
  var prevBot = padT - 6;
  pills.forEach(function(lv) {
    var py = Math.max(prevBot + 2.5, Math.min(H - pillH - 4, lv.y - pillH / 2));
    prevBot = py + pillH;
    var px = padL + plotW + 6;
    var pw = padR - 12;
    ctx.fillStyle = lv.col;
    ctx.fillRect(px, py, pw, pillH);
    ctx.fillStyle = "#ffffff";
    ctx.font = (W >= 620) ? "bold 9.2px ui-sans-serif, system-ui, sans-serif" : "bold 9.5px ui-sans-serif, system-ui, sans-serif";
    ctx.fillText(lv.lbl, px + 5, py + 12, Math.max(40, pw - 8));
  });

  // 4. Price-Scaled 4-Step Story Trajectory (S3 Base -> S2 Must-Hold -> S1 Support -> Live Now) with Live Buyer Counts
  function _nodeLbl(base, tierKey) {
    if (!l2c || !l2c[tierKey]) return base;
    var tag = l2c[tierKey].short_tag || "";
    if (!tag || tag === "Index (No L2)") return base;
    return base + " · " + tag;
  }
  var pts = [
    { x: padL + plotW * 0.08, y: yS3,   lbl: _nodeLbl("1. S3 Base", "s3"),      c: "#818cf8", below: true },
    { x: padL + plotW * 0.28, y: yS2,   lbl: _nodeLbl("2. S2 Must-Hold", "s2"), c: "#06b6d4", below: true },
    { x: padL + plotW * 0.47, y: yS1,   lbl: _nodeLbl("3. S1 Support", "s1"),   c: "#10b981", below: false },
    { x: padL + plotW * 0.64, y: ySpot, lbl: "4. Live Now",                     c: "#38bdf8", below: false }
  ];

  ctx.strokeStyle = dark ? "#94a3b8" : "#475569";
  ctx.lineWidth = 2.4;
  ctx.setLineDash([]);
  ctx.beginPath();
  pts.forEach(function(pt, i) {
    if (i === 0) ctx.moveTo(pt.x, pt.y);
    else ctx.lineTo(pt.x, pt.y);
  });
  ctx.stroke();

  // 5. Dual Forward Action Paths from Live Now: IF HOLD -> R1 -> R2 (2-Stage) vs IF BREAK -> S2
  var fxR1 = padL + plotW * 0.80;
  var fxR2 = padL + plotW * 0.94;
  var holdY1 = Math.min(yR1, ySpot - 12);
  var holdY2 = Math.min(yR2, holdY1 - 12);
  var breakTargetY = Math.max(yS2, ySpot + 20);

  // Green Up Path: Live -> R1 -> R2
  ctx.strokeStyle = "#10b981";
  ctx.lineWidth = 2.0;
  ctx.setLineDash([5, 3]);
  ctx.beginPath();
  ctx.moveTo(pts[3].x, pts[3].y);
  ctx.lineTo(fxR1, holdY1);
  ctx.lineTo(fxR2, holdY2);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.fillStyle = "#f97316";
  ctx.beginPath();
  ctx.arc(fxR1, holdY1, 5, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#e11d48";
  ctx.beginPath();
  ctx.arc(fxR2, holdY2, 5.5, 0, Math.PI * 2);
  ctx.fill();

  // Red Down Path: Live -> S2
  ctx.strokeStyle = "#f43f5e";
  ctx.lineWidth = 2.0;
  ctx.setLineDash([5, 3]);
  ctx.beginPath();
  ctx.moveTo(pts[3].x, pts[3].y);
  ctx.lineTo(fxR2, breakTargetY);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.fillStyle = "#f43f5e";
  ctx.beginPath();
  ctx.arc(fxR2, breakTargetY, 5, 0, Math.PI * 2);
  ctx.fill();

  // Draw the 4 step dots first so opaque label pills sit cleanly on top
  pts.forEach(function(pt, i) {
    var hl = (i === Math.max(0, Math.min(3, step - 1)));
    if (hl) {
      ctx.fillStyle = dark ? "rgba(139, 92, 246, 0.32)" : "rgba(139, 92, 246, 0.22)";
      ctx.beginPath();
      ctx.arc(pt.x, pt.y, 13, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.fillStyle = pt.c;
    ctx.beginPath();
    ctx.arc(pt.x, pt.y, hl ? 7.5 : 5.5, 0, Math.PI * 2);
    ctx.fill();
  });

  // 6. Place ALL opaque, collision-free pill tags in priority order (ZERO text overlaps!)
  // Top-left Resistance Zone pill inside shaded red R1-R2 band
  drawTagPill(
    "RES ZONE R1 $" + r1p.toFixed(0) + " - R2 $" + r2p.toFixed(0),
    padL + 6,
    resTop + Math.max(2, (resH - 17) / 2),
    dark ? "#fda4af" : "#9f1239",
    dark ? "rgba(244, 63, 94, 0.65)" : "rgba(225, 29, 72, 0.65)",
    dark ? "rgba(136, 19, 55, 0.88)" : "rgba(255, 241, 242, 0.96)",
    false
  );

  // Far-left Hold Zone pill inside shaded green S2-S1 band
  drawTagPill(
    "HOLD ZONE $" + sh.s2.toFixed(0) + "-$" + sh.s1.toFixed(0),
    padL + 6,
    holdTop + Math.max(2, (holdH - 17) / 2),
    dark ? "#6ee7b7" : "#065f46",
    dark ? "rgba(16, 185, 129, 0.65)" : "rgba(5, 150, 105, 0.65)",
    dark ? "rgba(6, 78, 59, 0.90)" : "rgba(236, 253, 245, 0.96)",
    false
  );

  // Optional Gap label pill
  if (sh.gap && sh.gap.high >= minP && sh.gap.low <= maxP) {
    var gTop2 = Math.max(padT, yP(sh.gap.high));
    var gBot2 = Math.min(padT + plotH, yP(sh.gap.low));
    if (gBot2 - gTop2 >= 5) {
      drawTagPill(
        "GAP $" + sh.gap.low.toFixed(0) + "-$" + sh.gap.high.toFixed(0),
        padL + plotW * 0.56,
        gTop2 + 2,
        dark ? "#fcd34d" : "#92400e",
        "rgba(245, 158, 11, 0.70)",
        dark ? "rgba(120, 53, 15, 0.88)" : "rgba(255, 251, 235, 0.96)",
        true
      );
    }
  }

  // Forward arrow pills: HOLD -> R1 (XX%) -> R2 (YY%) & BREAK -> S2 (ZZ%)
  var sg = sh.surge || null;
  var holdPillTxt = sg
    ? ("HOLD -> R1 $" + r1p.toFixed(0) + " (" + sg.r1_prob + "%) -> R2 $" + r2p.toFixed(0) + " (" + sg.r2_prob + "%)")
    : ("IF HOLD -> R1 $" + r1p.toFixed(0) + " -> R2 $" + r2p.toFixed(0));
  var breakPillTxt = sg
    ? ("BREAK -> S2 $" + sh.s2.toFixed(0) + " (" + sg.s2_break_prob + "%)")
    : ("IF BREAK -> S2 $" + sh.s2.toFixed(0));
  drawTagPill(
    holdPillTxt,
    fxR2 - 215,
    holdY2 - 24,
    dark ? "#6ee7b7" : "#065f46",
    "#10b981",
    dark ? "rgba(6, 78, 59, 0.94)" : "rgba(236, 253, 245, 0.98)",
    false
  );
  drawTagPill(
    breakPillTxt,
    fxR2 - 145,
    breakTargetY + 10,
    dark ? "#fda4af" : "#9f1239",
    "#f43f5e",
    dark ? "rgba(136, 19, 55, 0.92)" : "rgba(255, 241, 242, 0.98)",
    true
  );

  // Step 1-4 node pills placed cleanly ABOVE or BELOW their dots
  pts.forEach(function(pt, i) {
    var hl = (i === Math.max(0, Math.min(3, step - 1)));
    var prefY = pt.below ? (pt.y + 11) : (pt.y - 26);
    var prefX = (i < 3 && l2c) ? (pt.x - 68) : (pt.x - 42);
    drawTagPill(
      pt.lbl,
      prefX,
      prefY,
      dark ? "#f8fafc" : "#0f172a",
      hl ? "#a855f7" : pt.c,
      dark ? "rgba(15, 23, 42, 0.95)" : "rgba(255, 255, 255, 0.97)",
      pt.below
    );
  });

  // Top-left Hold Status HUD header + Live Buyers/Sellers Waiting Crowd Line inside Story Canvas
  ctx.fillStyle = sh.hold_color || "#10b981";
  ctx.font = "bold 11px ui-sans-serif, system-ui, sans-serif";
  var hudMaxW = Math.max(200, W - padL - 10);
  ctx.fillText(SYM_LABEL + " SIMPLE 4-STEP SUPPORT, HOLD & R1/R2 MAP  |  " + (sh.hold_badge || ""), padL + 2, 16, hudMaxW);
  if (l2c && l2c.book_hud_line) {
    ctx.fillStyle = dark ? "#38bdf8" : "#0369a1";
    ctx.font = "bold 9.8px ui-sans-serif, system-ui, sans-serif";
    var hudCrowdTxt = (W < 780 && l2c.book_hud_compact) ? l2c.book_hud_compact : l2c.book_hud_line;
    ctx.fillText(hudCrowdTxt, padL + 2, 31, hudMaxW);
  }

  document.getElementById("storyCap").textContent = STORY_CAPS[String(step)] || STORY_CAPS["4"];
}

document.getElementById("patternBar").addEventListener("click", function(e) {
  var target = e.target;
  if (target && target.getAttribute && target.getAttribute("data-pidx") !== null) {
    activePatternIdx = parseInt(target.getAttribute("data-pidx"), 10) || 0;
    renderPatternBar();
    drawMain();
  }
});

document.getElementById("mainCanvas").addEventListener("mousemove", function(e) {
  var rect = e.target.getBoundingClientRect();
  var mx = e.clientX - rect.left;
  var my = e.clientY - rect.top;
  var tip = document.getElementById("hoverTip");

  var hit = -1;
  for (var i = 0; i < lastRenderedPills.length; i++) {
    var hb = lastRenderedPills[i];
    if (mx >= hb.x && mx <= hb.x + hb.w && my >= hb.y && my <= hb.y + hb.h) {
      hit = i;
      tip.textContent = hb.actionHeader + " — " + hb.actionTake;
      tip.style.left = Math.max(8, Math.min(rect.width - 330, mx - 260)) + "px";
      tip.style.top = Math.max(8, my - 38) + "px";
      tip.classList.remove("hidden");
      break;
    }
  }
  if (hit !== hoveredPillIdx) {
    hoveredPillIdx = hit;
    drawMain();
  }
  if (hit >= 0) return;

  // Priority 1b: Hovering the TradingView-Style Green Reward / Red Risk Visual Box
  if (lastRenderedRrRect && mx >= lastRenderedRrRect.x0 && mx <= lastRenderedRrRect.x1 && my >= lastRenderedRrRect.y0 && my <= lastRenderedRrRect.y1) {
    tip.textContent = lastRenderedRrRect.actionText;
    tip.style.left = Math.max(8, Math.min(rect.width - 365, mx - 280)) + "px";
    tip.style.top = Math.max(8, Math.min(rect.height - 96, my - 44)) + "px";
    tip.classList.remove("hidden");
    document.getElementById("coachStrip").textContent = lastRenderedRrRect.actionText;
    return;
  }

  // Priority 2: Hovering a white diagonal Trend Channel / Support Channel line, golden bounce dot, or label
  var hitCh = -1;
  for (var ci = 0; ci < lastRenderedChannels.length; ci++) {
    var ch = lastRenderedChannels[ci];
    var dTop = distToSeg(mx, my, ch.ux0, ch.uy0, ch.ux1, ch.uy1);
    var dBot = distToSeg(mx, my, ch.lx0, ch.ly0, ch.lx1, ch.ly1);
    var nearDot = ch.dots.some(function(dp) { return Math.hypot(mx - dp[0], my - dp[1]) <= 9; });
    var nearLbl = (mx >= ch.lblX - 6 && mx <= ch.lblX + 86 && my >= ch.lblY - 12 && my <= ch.lblY + 5);
    if (dTop <= 9 || dBot <= 9 || nearDot || nearLbl) {
      hitCh = ci;
      break;
    }
  }

  // Priority 3: Hovering a blue Event / Earnings Highlight Box or its label
  var hitBx = -1;
  if (hitCh < 0) {
    for (var bi = 0; bi < lastRenderedBoxes.length; bi++) {
      var bx = lastRenderedBoxes[bi];
      if (mx >= bx.x0 && mx <= bx.x1 && my >= bx.y0 && my <= bx.y1) {
        hitBx = bi;
        break;
      }
    }
  }

  if (hitCh !== hoveredChannelIdx || hitBx !== hoveredBoxIdx) {
    hoveredChannelIdx = hitCh;
    hoveredBoxIdx = hitBx;
    drawMain();
  }

  if (hitCh >= 0) {
    var chMsg = lastRenderedChannels[hitCh].actionText;
    tip.textContent = chMsg;
    tip.style.left = Math.max(8, Math.min(rect.width - 365, mx + 14)) + "px";
    tip.style.top = Math.max(8, Math.min(rect.height - 96, my - 44)) + "px";
    tip.classList.remove("hidden");
    document.getElementById("coachStrip").textContent = chMsg;
    return;
  }

  var bars = getSeriesForTf(activeTf);
  var padL = lastPlotMeta.padL, padR = lastPlotMeta.padR;
  var candlesW = lastPlotMeta.candlesW;
  var barSuffix = "";
  if (mx >= padL && mx <= padL + candlesW && bars.length) {
    var idx = Math.floor(((mx - padL) / candlesW) * bars.length);
    if (idx >= 0 && idx < bars.length) {
      var b = bars[idx];
      var avgVBar = (RVOL_INFO && RVOL_INFO.avg_vol_20d > 0) ? RVOL_INFO.avg_vol_20d : 0;
      var barRvolTxt = (avgVBar > 0 && activeTf !== "TODAY") ? (" (RVOL " + (b.v / avgVBar).toFixed(2) + "x)") : "";
      barSuffix = b.t + (b.live ? " (LIVE)" : "") +
        " · O $" + b.o.toFixed(2) + " H $" + b.h.toFixed(2) + " L $" + b.l.toFixed(2) + " C $" + b.c.toFixed(2) +
        " · Vol " + (b.v / 1e6).toFixed(2) + "M" + barRvolTxt;
      if (hitBx >= 0) {
        var bxMsg = lastRenderedBoxes[hitBx].actionText;
        tip.textContent = bxMsg + " | " + barSuffix;
        tip.style.left = Math.max(8, Math.min(rect.width - 365, mx + 14)) + "px";
        tip.style.top = Math.max(8, Math.min(rect.height - 104, my - 44)) + "px";
        tip.classList.remove("hidden");
        document.getElementById("coachStrip").textContent = bxMsg;
        return;
      }
      tip.textContent = barSuffix;
      tip.style.left = Math.max(8, Math.min(rect.width - 320, mx + 12)) + "px";
      tip.style.top = Math.max(8, my - 28) + "px";
      tip.classList.remove("hidden");
      return;
    }
  }
  if (hitBx >= 0) {
    var bxOnly = lastRenderedBoxes[hitBx].actionText;
    tip.textContent = bxOnly;
    tip.style.left = Math.max(8, Math.min(rect.width - 365, mx + 14)) + "px";
    tip.style.top = Math.max(8, Math.min(rect.height - 96, my - 44)) + "px";
    tip.classList.remove("hidden");
    document.getElementById("coachStrip").textContent = bxOnly;
    return;
  }
  tip.classList.add("hidden");
});

document.getElementById("mainCanvas").addEventListener("click", function(e) {
  if (!drawRayMode) return;
  var rect = e.target.getBoundingClientRect();
  var mx = e.clientX - rect.left;
  var my = e.clientY - rect.top;
  if (my < lastPlotMeta.padT || my > lastPlotMeta.padT + lastPlotMeta.priceH) return;
  var frac = (my - lastPlotMeta.padT) / Math.max(lastPlotMeta.priceH, 1);
  var price = lastPlotMeta.maxP - frac * (lastPlotMeta.maxP - lastPlotMeta.minP);
  if (price <= 0) return;
  var isRes = price >= SPOT;
  var lbl = isRes ? ("Resistance $" + price.toFixed(2) + " (Custom)") : ("Support $" + price.toFixed(2) + " (Custom)");
  customUserRays.push({
    price: price,
    startX: mx,
    color: isRes ? "#ef4444" : "#22c55e",
    label: lbl
  });
  drawRayMode = false;
  var b = document.getElementById("btnDrawRay");
  b.className = "px-2 py-0.5 rounded border btn-idle font-bold cursor-pointer text-[10px]";
  b.textContent = "✏️ + Draw Line";
  document.getElementById("coachStrip").textContent = "✅ Added custom " + lbl + " — click ✏️ + Draw Line again to add more or Clear to remove.";
  drawMain();
});

document.getElementById("btnDrawRay").addEventListener("click", function() {
  drawRayMode = !drawRayMode;
  var b = document.getElementById("btnDrawRay");
  if (drawRayMode) {
    b.className = "px-2 py-0.5 rounded border bg-yellow-500 text-slate-950 border-yellow-300 font-extrabold cursor-pointer text-[10px]";
    b.textContent = "🎯 Click Chart...";
    document.getElementById("coachStrip").textContent = "🎯 Draw Mode Active: Click any price level on the chart canvas to anchor a solid TradingView horizontal ray!";
  } else {
    b.className = "px-2 py-0.5 rounded border btn-idle font-bold cursor-pointer text-[10px]";
    b.textContent = "✏️ + Draw Line";
  }
});

document.getElementById("btnClearRays").addEventListener("click", function() {
  customUserRays = [];
  drawMain();
});

document.getElementById("mainCanvas").addEventListener("mouseleave", function() {
  hoveredPillIdx = -1;
  hoveredBoxIdx = -1;
  hoveredChannelIdx = -1;
  document.getElementById("hoverTip").classList.add("hidden");
  drawMain();
});

function syncTfButtons() {
  document.querySelectorAll(".tf-btn").forEach(function(b) {
    var on = b.getAttribute("data-tf") === activeTf;
    b.className = "tf-btn px-2 py-1 rounded border text-[11px] cursor-pointer " +
      (on ? "font-bold bg-emerald-600 text-white border-emerald-400" : "font-semibold btn-idle");
  });
}

document.querySelectorAll(".tf-btn").forEach(function(btn) {
  btn.addEventListener("click", function() {
    activeTf = btn.getAttribute("data-tf");
    activePatternIdx = 0;
    hoveredPillIdx = -1;
    hoveredBoxIdx = -1;
    hoveredChannelIdx = -1;
    syncTfButtons();
    renderPatternBar();
    drawMain();
  });
});

["chkNeckline", "chkRrBox", "chkTvRays", "chkPat", "chkL2", "chkSma", "chkVwap", "chkGaps"].forEach(function(id) {
  var el = document.getElementById(id);
  if (el) el.addEventListener("change", drawMain);
});

function setView(which) {
  ["viewA", "viewB", "viewC"].forEach(function(v) {
    document.getElementById(v).classList.toggle("hidden", v !== which);
  });
  var map = { viewA: "btnViewA", viewB: "btnViewB", viewC: "btnViewC" };
  Object.keys(map).forEach(function(v) {
    var b = document.getElementById(map[v]);
    var on = v === which;
    b.className = "view-btn px-2.5 py-1 rounded border text-[11px] cursor-pointer " +
      (on ? "font-bold bg-violet-600 text-white border-violet-400" : "font-semibold btn-idle");
  });
  if (which === "viewA") drawMain();
  if (which === "viewB") drawStory(activeStoryStep);
}

document.getElementById("btnViewA").addEventListener("click", function() { setView("viewA"); });
document.getElementById("btnViewB").addEventListener("click", function() { setView("viewB"); });
document.getElementById("btnViewC").addEventListener("click", function() { setView("viewC"); });

document.querySelectorAll(".step-btn").forEach(function(btn) {
  btn.addEventListener("click", function() {
    var st = parseInt(btn.getAttribute("data-step"), 10);
    document.querySelectorAll(".step-btn").forEach(function(b) {
      var on = parseInt(b.getAttribute("data-step"), 10) === st;
      b.className = "step-btn px-2 py-1 rounded border text-[11px] cursor-pointer " +
        (on ? "bg-violet-600 text-white border-violet-400 font-bold" : "btn-idle font-semibold");
    });
    drawStory(st);
  });
});

document.querySelectorAll(".jump-btn").forEach(function(btn) {
  btn.addEventListener("click", function() {
    var st = parseInt(btn.getAttribute("data-jump"), 10);
    setView("viewB");
    drawStory(st);
  });
});

document.getElementById("btnTheme").addEventListener("click", function() {
  document.body.classList.toggle("theme-dark");
  document.body.classList.toggle("theme-light");
  drawMain();
  if (!document.getElementById("viewB").classList.contains("hidden")) drawStory(activeStoryStep);
});

var btnMoreEl = document.getElementById("btnMoreDetails");
if (btnMoreEl) {
  btnMoreEl.addEventListener("click", function() {
    var drw = document.getElementById("moreDetailsDrawer");
    if (!drw) return;
    drw.classList.toggle("hidden");
    var open = !drw.classList.contains("hidden");
    btnMoreEl.textContent = open ? "⚙️ Hide Details ▴" : "⚙️ More Details ▾";
  });
}

window.addEventListener("resize", function() {
  drawMain();
  if (!document.getElementById("viewB").classList.contains("hidden")) drawStory(activeStoryStep);
});

syncTfButtons();
renderPatternBar();
drawMain();
</script>
</body>
</html>
"""

        live_action_take = (
            f"RTH ${reg_close:.2f} vs Wall St Market Value ${mkt_val:.2f}. "
            f"{weather_tag} ({vix_str}). {report.macro_gate_note}"
        )
        story_caps = {
            "1": f"Step 1 — Confirmed Breakouts ({len(confirmed)}) & S3 Base (${s3:.2f}): {step1_txt}",
            "2": f"Step 2 — Failed Traps ({len(failed)}) & S2 Must-Hold Floor (${s2:.2f}): {step2_txt}",
            "3": f"Step 3 — Forming Setups ({len(forming)}) & S1 Support (${s1:.2f}): {step3_txt}",
            "4": f"Step 4 — Support & Hold Plan ({hold_badge}): {hold_rule} {step4_txt}",
        }

        replacements = {
            "__SYM__": _esc(sym),
            "__D_CNT__": str(len(daily_bars)),
            "__W_CNT__": str(len(weekly.bars) if weekly else 0),
            "__M_CNT__": str(len(monthly.bars) if monthly else 0),
            "__CHG_CLS__": chg_cls,
            "__SPOT_STR__": f"{spot:.2f}",
            "__CHG_STR__": f"{change_pct:+.2f}%",
            "__REG_STR__": f"{reg_close:.2f}",
            "__AS_OF__": _esc(as_of_short),
            "__S1__": f"{s1:.2f}",
            "__S2__": f"{s2:.2f}",
            "__S3__": f"{s3:.2f}",
            "__R1__": f"{r1_price:.2f}",
            "__R2__": f"{r2_price:.2f}",
            "__MKT_VAL__": f"{mkt_val:.2f}",
            "__L2_COUNT_STRIP__": l2_count_strip_html,
            "__BOSS_SUMMARY_STRIP__": boss_summary_strip_html,
            "__BIG_FORMULA_STRIP__": big_formula_strip_html,
            "__ENTRY_SCORE_STRIP__": entry_score_strip_html,
            "__BUSINESS_HEALTH_STRIP__": business_health_strip_html,
            "__CATALYST_PREDICTOR_STRIP__": catalyst_predictor_strip_html,
            "__SURGE_CONFIDENCE_STRIP__": surge_confidence_strip_html,
            "__RVOL_HEADER_BADGE__": rvol_header_badge_html,
            "__RR_HEADER_BADGE__": rr_header_badge_html,
            "__RR_CHK_HTML__": rr_chk_html,
            "__SMA_CROSS_TAG__": sma_cross_tag,
            "__L2_VIEWC_CARD__": l2_viewc_card_html,
            "__SURGE_VIEWC_CARD__": surge_viewc_card_html,
            "__BUSINESS_HEALTH_VIEWC_CARD__": business_health_viewc_card_html,
            "__L2_FOOTER_BADGE__": _esc(l2_footer_badge),
            "__CONF_CNT__": str(len(confirmed)),
            "__FAIL_CNT__": str(len(failed)),
            "__FORM_CNT__": str(len(forming)),
            "__INV_CNT__": str(len(invalidated)),
            "__STEP1_TXT__": _esc(step1_txt),
            "__STEP2_TXT__": _esc(step2_txt),
            "__STEP3_TXT__": _esc(step3_txt),
            "__STEP4_TXT__": _esc(step4_txt),
            "__EVENT_LIS__": event_lis,
            "__D_TREND__": _esc(d_trend),
            "__W_TREND__": _esc(w_trend),
            "__M_TREND__": _esc(m_trend),
            "__L2_RATIO__": f"{l2_ratio:.2f}",
            "__PEER_CARDS__": peer_cards,
            "__LAYER9_TITLE__": layer9_title,
            "__WEATHER_TAG__": _esc(weather_tag),
            "__VIX_STR__": _esc(vix_str),
            "__ACCT_POS__": acct_pos_html,
            "__ACCT_META__": acct_meta_html,
            "__TODAY_JSON__": json.dumps(today_bars),
            "__TWODAY_JSON__": json.dumps(two_day_bars),
            "__ALL_DAILY_JSON__": json.dumps(all_daily_bars),
            "__DAILY_JSON__": json.dumps(daily_bars),
            "__WEEKLY_JSON__": json.dumps(weekly_bars),
            "__MONTHLY_JSON__": json.dumps(monthly_bars),
            "__DETECTIONS_JSON__": json.dumps(detections_payload),
            "__SPOT_NUM__": f"{spot:.4f}",
            "__MKT_VAL_NUM__": f"{mkt_val:.4f}",
            "__HORIZONS_JSON__": json.dumps(horizons),
            "__L2_LEVELS_JSON__": json.dumps(l2_levels),
            "__TV_ANNOTATIONS_JSON__": json.dumps(tv_annotations),
            "__ACTIVE_NECKLINE_JSON__": json.dumps(active_neckline),
            "__RISK_REWARD_BOX_JSON__": json.dumps(risk_reward_box),
            "__OPEN_GAPS_JSON__": json.dumps(open_gaps),
            "__OPTIONS_TELEMETRY_JSON__": json.dumps(options_telemetry),
            "__CALENDAR_MARKERS_JSON__": json.dumps(calendar_markers),
            "__L2_CANVAS_HUD_JSON__": json.dumps(l2_canvas_hud),
            "__RVOL_INFO_JSON__": json.dumps(rvol_info),
            "__VWAP_POINTS_JSON__": json.dumps(vwap_points),
            "__STORY_NODES_JSON__": json.dumps(story_nodes),
            "__STORY_CAPS_JSON__": json.dumps(story_caps),
            "__STORY_SUPPORT_HOLD_JSON__": json.dumps(story_support_hold),
            "__STORY_SUPPORT_HOLD_STRIP__": story_support_hold_strip_html,
            "__STORY_SURGE_STRIP__": story_surge_strip_html,
            "__LIVE_ACTION_JSON__": json.dumps(live_action_take),
            "__DEFAULT_TF_JSON__": json.dumps(default_tf),
        }
        out = template
        for k, v in replacements.items():
            out = out.replace(k, v)
        return out
