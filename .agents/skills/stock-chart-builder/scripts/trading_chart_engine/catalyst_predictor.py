"""Pure domain engine for Micro + Macro Event Catalyst Prediction (MVVMC Service).

Fuses scheduled/same-day Micro Events (sector conferences like GTC / AWS re:Invent,
Congressional/regulatory hearings, direct-peer earnings, ex-dividend dates, own
earnings) with Macro Events (ISM, JOLTS, NFP, FOMC, CPI, oil/yield shocks) and
live L2 Bid/Ask depth to emit a plain-English, price-anchored If/Then forecast.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from .models import L2OrderBookSnapshot, SupportLevelAssessment

_TYPE_ICON = {
    "HEARING": "🏛️",
    "CONFERENCE": "🎤",
    "PEER_EARNINGS": "📡",
    "EARNINGS": "📊",
    "EX_DIV": "💵",
    "MACRO": "🌐",
    "FED": "🏦",
    "OIL": "🛢️",
    "LEGAL": "⚖️",
    "PRODUCT": "🚀",
}

_HIGH_IMPACT_TYPES = frozenset({"HEARING", "EARNINGS", "PEER_EARNINGS", "MACRO", "FED", "LEGAL"})


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _parse_iso_date(raw: Any) -> date | None:
    s = str(raw or "").strip()[:10]
    if len(s) != 10:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def _compute_l2_ratio(spot: float, l2_book: L2OrderBookSnapshot | None) -> float:
    if not l2_book or spot <= 0:
        return 1.0
    if l2_book.near_bid_usd > 0 or l2_book.near_ask_usd > 0:
        if l2_book.near_ask_usd <= 0:
            return 2.0 if l2_book.near_bid_usd > 0 else 1.0
        return round(l2_book.near_bid_usd / l2_book.near_ask_usd, 2)
    lo, hi = spot * 0.85, spot * 1.15
    bids = l2_book.all_bids or l2_book.bid_walls
    asks = l2_book.all_asks or l2_book.ask_walls
    bid_usd = sum(lv.notional_usd for lv in bids if lo <= lv.price <= spot * 1.01)
    ask_usd = sum(lv.notional_usd for lv in asks if spot * 0.99 <= lv.price <= hi)
    if ask_usd <= 0:
        return 2.0 if bid_usd > 0 else 1.0
    return round(bid_usd / ask_usd, 2)


class MicroMacroCatalystPredictor:
    """Implements CatalystPredictionProtocol to turn micro + macro catalysts into price paths."""

    def evaluate(
        self,
        symbol: str,
        spot: float,
        macro_events: list[dict[str, Any]] | None = None,
        micro_events: list[dict[str, Any]] | None = None,
        earnings_results: list[dict[str, Any]] | None = None,
        fundamentals: dict[str, Any] | None = None,
        l2_book: L2OrderBookSnapshot | None = None,
        support_levels: tuple[SupportLevelAssessment, ...] = (),
        active_neckline: dict[str, Any] | None = None,
        vix: float | None = None,
        macro_quotes: dict[str, Any] | None = None,
        as_of_date: str | None = None,
    ) -> dict[str, Any]:
        sym = str(symbol or "").upper()
        ref_date = _parse_iso_date(as_of_date) or date.today()
        normalized: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str]] = set()

        def _add_ev(
            *,
            scope: str,
            ev_type: str,
            title: str,
            when: str,
            tier: int = 2,
            impact: str = "",
            bias: str = "NEUTRAL",
            days_away: int | None = None,
        ) -> None:
            t_clean = str(title or "").strip()
            if not t_clean:
                return
            et = str(ev_type or "MACRO").upper().replace(" ", "_")
            key = (et, t_clean.lower()[:40])
            if key in seen_keys:
                return
            seen_keys.add(key)
            normalized.append(
                {
                    "scope": scope.upper(),
                    "type": et,
                    "icon": _TYPE_ICON.get(et, "📌"),
                    "title": t_clean,
                    "when": str(when or "Active").strip(),
                    "tier": int(tier) if tier in (1, 2, 3) else 2,
                    "impact": str(impact or "").strip(),
                    "bias": str(bias or "NEUTRAL").upper(),
                    "days_away": days_away,
                }
            )

        # 1. Explicit Micro Events (Conferences, Hearings, Peer Earnings, Legal/Product)
        for ev in micro_events or ():
            if not isinstance(ev, dict):
                continue
            ev_d = _parse_iso_date(ev.get("date"))
            days_away = (ev_d - ref_date).days if ev_d is not None else ev.get("days_away")
            _add_ev(
                scope="MICRO",
                ev_type=str(ev.get("type") or "PRODUCT"),
                title=str(ev.get("title") or ""),
                when=str(ev.get("when") or ev.get("date") or "Today"),
                tier=int(ev.get("tier") or (1 if str(ev.get("type", "")).upper() in _HIGH_IMPACT_TYPES else 2)),
                impact=str(ev.get("impact") or ""),
                bias=str(ev.get("bias") or "NEUTRAL"),
                days_away=days_away if isinstance(days_away, int) else None,
            )

        # 2. Explicit Macro Events (ISM, JOLTS, NFP, FOMC, CPI, Oil)
        for ev in macro_events or ():
            if not isinstance(ev, dict):
                continue
            ev_d = _parse_iso_date(ev.get("date"))
            days_away = (ev_d - ref_date).days if ev_d is not None else ev.get("days_away")
            _add_ev(
                scope="MACRO",
                ev_type=str(ev.get("type") or "MACRO"),
                title=str(ev.get("title") or ""),
                when=str(ev.get("when") or ev.get("date") or "Upcoming"),
                tier=int(ev.get("tier") or 1),
                impact=str(ev.get("impact") or ""),
                bias=str(ev.get("bias") or "NEUTRAL"),
                days_away=days_away if isinstance(days_away, int) else None,
            )

        # 3. Auto-derive Upcoming Ex-Dividend within 7 days from live fundamentals
        if isinstance(fundamentals, dict):
            ex_d = _parse_iso_date(fundamentals.get("ex_dividend_date"))
            div_amt = _safe_float(fundamentals.get("dividend_per_share"), 0.0)
            if ex_d is not None:
                d_away = (ex_d - ref_date).days
                if 0 <= d_away <= 7 and div_amt > 0:
                    when_lbl = "Today" if d_away == 0 else ("Tomorrow" if d_away == 1 else ex_d.isoformat())
                    _add_ev(
                        scope="MICRO",
                        ev_type="EX_DIV",
                        title=f"Ex-Div ${div_amt:.2f}/sh",
                        when=when_lbl,
                        tier=3,
                        impact="Minor support before ex-date; price adjusts by dividend on ex-date.",
                        bias="BULLISH",
                        days_away=d_away,
                    )

        # 4. Auto-derive Upcoming Earnings within 21 days from live earnings_results (strict symbol match)
        for row in earnings_results or ():
            if not isinstance(row, dict):
                continue
            row_sym = str(row.get("symbol") or sym).upper()
            if row_sym != sym:
                continue
            eps_obj = row.get("eps") if isinstance(row.get("eps"), dict) else {}
            rep_obj = row.get("report") if isinstance(row.get("report"), dict) else {}
            if eps_obj.get("actual") is not None:
                continue
            rep_d = _parse_iso_date(rep_obj.get("date"))
            if rep_d is None:
                continue
            d_away = (rep_d - ref_date).days
            if 0 <= d_away <= 21:
                est_val = eps_obj.get("estimate")
                est_str = f" (est ${float(est_val):.2f})" if est_val is not None else ""
                _add_ev(
                    scope="MICRO",
                    ev_type="EARNINGS",
                    title=f"Q{row.get('quarter', '?')} Earnings{est_str}",
                    when=rep_d.isoformat(),
                    tier=1,
                    impact="Binary post-earnings gap risk; avoid chasing into print.",
                    bias="VOLATILE",
                    days_away=d_away,
                )

        # Sort: Tier-1 closest first, then micro/macro
        normalized.sort(
            key=lambda e: (
                e["tier"],
                e["days_away"] if isinstance(e["days_away"], int) else 99,
                0 if e["scope"] == "MICRO" else 1,
            )
        )

        # Determine Risk Level (72h binary micro or macro catalyst)
        has_72h_tier1 = any(
            e["tier"] == 1 and (e["days_away"] is None or 0 <= e["days_away"] <= 3)
            for e in normalized
        )
        has_72h_micro_tier1 = any(
            e["scope"] == "MICRO" and e["tier"] == 1 and (e["days_away"] is None or 0 <= e["days_away"] <= 3)
            for e in normalized
        )
        has_near_event = any(
            e["days_away"] is None or 0 <= e["days_away"] <= 14
            for e in normalized
        )

        if has_72h_tier1:
            risk_level = "HIGH"
            risk_badge = "🔴 72H BINARY CATALYST"
        elif has_near_event:
            risk_level = "ELEVATED"
            risk_badge = "🟡 ACTIVE CATALYST WINDOW"
        else:
            risk_level = "CALM"
            risk_badge = "🟢 CLEAR CATALYST RUNWAY"

        # Compute Predictive Directional Bias fusing Catalysts + L2 Depth + Macro Tide
        l2_ratio = _compute_l2_ratio(spot, l2_book)
        mq = macro_quotes or {}
        tlt_pct = _safe_float((mq.get("TLT") or {}).get("pct"), 0.0)
        uso_pct = _safe_float((mq.get("USO") or {}).get("pct"), 0.0)
        bull_evs = sum(1 for e in normalized if e["bias"] == "BULLISH")
        bear_evs = sum(1 for e in normalized if e["bias"] in ("BEARISH", "HEADWIND"))
        vol_evs = sum(1 for e in normalized if e["bias"] in ("VOLATILE", "TWO_SIDED"))

        score = 0
        if l2_ratio >= 1.15:
            score += 2
        elif l2_ratio <= 0.70:
            score -= 2
        if bull_evs > bear_evs:
            score += 1
        elif bear_evs > bull_evs:
            score -= 1
        if vix is not None and vix >= 25.0:
            score -= 2
        elif vix is not None and vix < 18.5:
            score += 1
        if tlt_pct <= -1.0 or uso_pct >= 3.5:
            score -= 1

        if score <= -2:
            directional_bias = "HEADWIND_TRAP"
            bias_badge = "🔴 HEADWIND / SELLER WALL"
            bias_color = "rose"
        elif score >= 2 and not has_72h_tier1:
            directional_bias = "BULLISH_TAILWIND"
            bias_badge = "🟢 CATALYST TAILWIND"
            bias_color = "emerald"
        else:
            directional_bias = "TWO_SIDED_VOLATILITY"
            bias_badge = "🟡 TWO-SIDED SWING RISK"
            bias_color = "amber"

        # Price-anchored If Good / If Bad predictive paths
        s1_px = support_levels[0].price if len(support_levels) >= 1 else spot * 0.96
        s2_px = support_levels[1].price if len(support_levels) >= 2 else spot * 0.91
        neck_px = _safe_float((active_neckline or {}).get("price"), 0.0)
        up_target = neck_px if neck_px > spot * 1.015 else spot * 1.06

        # Find nearest strong ask wall (>= $1M) between spot and up_target if present
        ask_wall_px: float | None = None
        if l2_book and spot > 0:
            ask_src = l2_book.all_asks or l2_book.ask_walls
            strong_asks = [
                a for a in ask_src
                if spot * 1.005 <= a.price <= up_target * 1.03 and a.notional_usd >= 1_000_000
            ]
            if strong_asks:
                ask_wall_px = min(strong_asks, key=lambda a: a.price).price

        lead_micro = next((e for e in normalized if e["scope"] == "MICRO"), None)
        lead_macro = next((e for e in normalized if e["scope"] == "MACRO"), None)
        lead_label = (
            lead_micro["title"]
            if lead_micro
            else (lead_macro["title"] if lead_macro else "upcoming catalysts")
        )

        if ask_wall_px is not None and abs(ask_wall_px - up_target) / max(spot, 1.0) > 0.01:
            if_good_text = (
                f"If {lead_label} clears cleanly -> break ${ask_wall_px:.2f} ask wall toward ${up_target:.2f}"
            )
        else:
            if_good_text = f"If {lead_label} clears cleanly -> push toward ${up_target:.2f}"

        if_bad_text = (
            f"If {lead_label} or rates/oil disappoint -> retest S1 ${s1_px:.2f} / S2 ${s2_px:.2f}"
        )

        headline_summary = (
            f"{bias_badge} · {risk_badge} (L2 B/A {l2_ratio:.2f}x"
            + (f" · VIX {vix:.1f}" if vix is not None else "")
            + (f" · Oil {uso_pct:+.1f}%" if abs(uso_pct) >= 2.0 else "")
            + ")"
        )

        return {
            "symbol": sym,
            "risk_level": risk_level,
            "risk_badge": risk_badge,
            "has_72h_tier1": has_72h_tier1,
            "has_72h_micro_tier1": has_72h_micro_tier1,
            "directional_bias": directional_bias,
            "bias_badge": bias_badge,
            "bias_color": bias_color,
            "l2_ratio": l2_ratio,
            "if_good_target": round(up_target, 2),
            "if_bad_floor": round(s1_px, 2),
            "if_bad_deep_floor": round(s2_px, 2),
            "if_good_text": if_good_text,
            "if_bad_text": if_bad_text,
            "headline_summary": headline_summary,
            "micro_count": sum(1 for e in normalized if e["scope"] == "MICRO"),
            "macro_count": sum(1 for e in normalized if e["scope"] == "MACRO"),
            "events": normalized[:6],
        }
