"""7-Pillar Market Drop Risk % (0-100%) Engine — Mirror Twin of Surge Confidence %.

Combines live Robinhood MCP macro quotes, 10Y yield/rate gravity, credit spreads (HYG vs TLT),
VIX fear, SPY trend/RVOL/breadth, 72h Tier-1 macro cluster & liquidity drains, and SPY options
hedging into a single transparent, normalized 0-100% Drop Risk probability meter.
"""

from __future__ import annotations

from typing import Any

from .models import TimeframeSeries


def _to_f(val: Any) -> float | None:
    if val in (None, ""):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _q_pct(macro_quotes: dict[str, Any], sym: str) -> float | None:
    row = macro_quotes.get(sym) or macro_quotes.get(sym.upper())
    if isinstance(row, dict):
        return _to_f(row.get("pct"))
    return None


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


class SevenPillarMarketDropRiskEngine:
    """Deterministic, N/A-normalized 7-Pillar Market Drop Risk Evaluator (0-100%)."""

    def evaluate(
        self,
        *,
        macro_quotes: dict[str, Any] | None = None,
        vix: float | None = None,
        ten_year_yield: float | None = None,
        fed_hike_odds_pct: float | None = None,
        spy_daily: TimeframeSeries | None = None,
        spy_rvol_info: dict[str, Any] | None = None,
        macro_gate_state: str = "",
        catalyst_prediction: dict[str, Any] | None = None,
        spy_options_telemetry: dict[str, Any] | None = None,
        liquidity_drain_active: bool = False,
        as_of: str = "",
    ) -> dict[str, Any]:
        mq = macro_quotes or {}
        cat = catalyst_prediction or {}
        opt = spy_options_telemetry or {}
        rvol_meta = spy_rvol_info or {}

        spy_pct = _q_pct(mq, "SPY")
        qqq_pct = _q_pct(mq, "QQQ")
        iwm_pct = _q_pct(mq, "IWM")
        xlk_pct = _q_pct(mq, "XLK")
        xlp_pct = _q_pct(mq, "XLP")
        tlt_pct = _q_pct(mq, "TLT")
        shy_pct = _q_pct(mq, "SHY")
        hyg_pct = _q_pct(mq, "HYG")
        y10 = _to_f(ten_year_yield)
        hike_odds = _to_f(fed_hike_odds_pct)
        vix_v = _to_f(vix)

        pillars: list[dict[str, Any]] = []

        # D1: Defensive vs Tech Rotation (XLP - XLK, max 20)
        if xlp_pct is not None and xlk_pct is not None:
            spread = xlp_pct - xlk_pct
            if spread >= 2.5:
                d1_score, d1_st = 20.0, "FAIL"
                d1_det = f"XLP {xlp_pct:+.2f}% vs XLK {xlk_pct:+.2f}% ({spread:+.2f}% Day-1 Flight-to-Safety alarm!)"
            elif spread >= 1.5:
                d1_score, d1_st = 14.0, "WARNING"
                d1_det = f"XLP {xlp_pct:+.2f}% beating XLK {xlk_pct:+.2f}% by {spread:+.2f}% (quiet defensive rotation)"
            elif spread >= 0.5:
                d1_score, d1_st = 8.0, "WARNING"
                d1_det = f"Mild defensive tilt: XLP {xlp_pct:+.2f}% vs XLK {xlk_pct:+.2f}% ({spread:+.2f}%)"
            elif spread >= -0.5:
                d1_score, d1_st = 4.0, "PASS"
                d1_det = f"Balanced store check: XLP {xlp_pct:+.2f}% vs XLK {xlk_pct:+.2f}% ({spread:+.2f}%)"
            else:
                d1_score, d1_st = 1.5, "PASS"
                d1_det = f"Risk-On Tech lead: XLK {xlk_pct:+.2f}% outperforming XLP {xlp_pct:+.2f}% ({spread:+.2f}%)"
            pillars.append({"id": "D1", "name": "D1. Defensive vs Tech (XLP-XLK)", "score": d1_score, "max": 20.0, "status": d1_st, "detail": d1_det})
        else:
            pillars.append({"id": "D1", "name": "D1. Defensive vs Tech (XLP-XLK)", "score": None, "max": 20.0, "status": "NA", "detail": "Live XLP/XLK quotes unavailable"})

        # D2: Bond-Up / Stock-Down & 10Y Yield Gravity (max 18)
        d2_sub_a: float | None = None
        d2_sub_b: float | None = None
        d2_notes: list[str] = []
        if tlt_pct is not None and (spy_pct is not None or qqq_pct is not None):
            eq_ref = min(x for x in (spy_pct, qqq_pct) if x is not None)
            if tlt_pct >= 0.35 and eq_ref <= -0.8:
                d2_sub_a = 17.0 if (shy_pct is not None and shy_pct > 0) else 15.5
                d2_notes.append(f"Bond-Up/Stock-Down fear: TLT {tlt_pct:+.2f}% while stocks {eq_ref:+.2f}%")
            elif tlt_pct >= 0.25 and eq_ref <= -0.35:
                d2_sub_a = 11.5
                d2_notes.append(f"Early bond safety bid: TLT {tlt_pct:+.2f}% vs equities {eq_ref:+.2f}%")
            elif tlt_pct <= -1.2:
                d2_sub_a = 14.0
                d2_notes.append(f"Bond yield spike: TLT {tlt_pct:+.2f}% (rates jumping!)")
            elif tlt_pct <= -0.5:
                d2_sub_a = 7.5
                d2_notes.append(f"Mild yield pressure: TLT {tlt_pct:+.2f}%")
            else:
                d2_sub_a = 3.0
                d2_notes.append(f"Calm Treasury tape: TLT {tlt_pct:+.2f}%")
        if y10 is not None:
            if y10 >= 5.00:
                base_y = 16.5
                d2_notes.append(f"10Y {y10:.2f}% (>=5.0% valuation gravity!)")
            elif y10 >= 4.80:
                base_y = 12.0
                d2_notes.append(f"10Y {y10:.2f}% (near 5.0% danger ceiling)")
            elif y10 >= 4.55:
                base_y = 8.0
                d2_notes.append(f"10Y {y10:.2f}% (elevated rate gravity)")
            else:
                base_y = 2.0
                d2_notes.append(f"10Y {y10:.2f}% (cool rate backdrop)")
            if hike_odds is not None and hike_odds >= 75.0:
                base_y = min(18.0, base_y + 2.0)
                d2_notes.append(f"Fed hike {hike_odds:.0f}% priced")
            d2_sub_b = base_y
        elif hike_odds is not None and hike_odds >= 75.0:
            d2_sub_b = 11.0
            d2_notes.append(f"Hawkish Fed hike {hike_odds:.0f}% priced")

        avail_d2 = [x for x in (d2_sub_a, d2_sub_b) if x is not None]
        if avail_d2:
            d2_score = round(_clamp(max(avail_d2), 0.0, 18.0), 1)
            d2_st = "FAIL" if d2_score >= 14.0 else ("WARNING" if d2_score >= 7.5 else "PASS")
            pillars.append({"id": "D2", "name": "D2. Bonds & 10Y Yield Gravity", "score": d2_score, "max": 18.0, "status": d2_st, "detail": " · ".join(d2_notes)})
        else:
            pillars.append({"id": "D2", "name": "D2. Bonds & 10Y Yield Gravity", "score": None, "max": 18.0, "status": "NA", "detail": "Live TLT & 10Y yield unavailable"})

        # D3: Corporate Credit Spreads (HYG vs TLT, max 14)
        if hyg_pct is not None:
            t_ref = tlt_pct if tlt_pct is not None else 0.0
            spread_c = t_ref - hyg_pct
            if hyg_pct <= -1.0 or (hyg_pct <= -0.4 and t_ref >= 0.3):
                d3_score, d3_st = 13.0, "FAIL"
                d3_det = f"Credit stress cracking: HYG {hyg_pct:+.2f}% vs TLT {t_ref:+.2f}% (risk-off widening)"
            elif hyg_pct <= -0.25 or spread_c >= 0.6:
                d3_score, d3_st = 8.0, "WARNING"
                d3_det = f"Mild credit widening: HYG {hyg_pct:+.2f}% vs TLT {t_ref:+.2f}%"
            elif hyg_pct >= 0.15:
                d3_score, d3_st = 1.5, "PASS"
                d3_det = f"Healthy credit tape: HYG {hyg_pct:+.2f}% (junk bonds calm)"
            else:
                d3_score, d3_st = 4.0, "PASS"
                d3_det = f"Steady credit: HYG {hyg_pct:+.2f}% vs TLT {t_ref:+.2f}%"
            pillars.append({"id": "D3", "name": "D3. Credit Spreads (HYG vs TLT)", "score": d3_score, "max": 14.0, "status": d3_st, "detail": d3_det})
        else:
            pillars.append({"id": "D3", "name": "D3. Credit Spreads (HYG vs TLT)", "score": None, "max": 14.0, "status": "NA", "detail": "Live HYG quote unavailable"})

        # D4: Fear & Volatility (VIX, max 16)
        if vix_v is not None and vix_v > 0:
            if vix_v >= 30.0:
                d4_score, d4_st, d4_det = 16.0, "FAIL", f"VIX {vix_v:.2f} (>=30 panic capitulation zone)"
            elif vix_v >= 25.0:
                d4_score, d4_st, d4_det = 13.0, "FAIL", f"VIX {vix_v:.2f} (25-30 Full Storm active)"
            elif vix_v >= 20.0:
                d4_score, d4_st, d4_det = 9.5, "WARNING", f"VIX {vix_v:.2f} (20-25 Storm Clouds / high volatility)"
            elif vix_v >= 17.5:
                d4_score, d4_st, d4_det = 5.5, "WARNING", f"VIX {vix_v:.2f} (17.5-20 mildly twitchy / guarded)"
            elif vix_v >= 14.5:
                d4_score, d4_st, d4_det = 2.5, "PASS", f"VIX {vix_v:.2f} (calm normal range)"
            else:
                d4_score, d4_st, d4_det = 1.0, "PASS", f"VIX {vix_v:.2f} (<14.5 sunny complacency)"
            pillars.append({"id": "D4", "name": "D4. Fear Gauge (VIX)", "score": d4_score, "max": 16.0, "status": d4_st, "detail": d4_det})
        else:
            pillars.append({"id": "D4", "name": "D4. Fear Gauge (VIX)", "score": None, "max": 16.0, "status": "NA", "detail": "Live VIX quote unavailable"})

        # D5: SPY Trend, Red-Volume Distribution & Narrow Breadth (max 14)
        d5_parts = 0.0
        d5_has_data = False
        d5_notes: list[str] = []
        if spy_pct is not None or qqq_pct is not None or iwm_pct is not None:
            d5_has_data = True
            sp = spy_pct if spy_pct is not None else 0.0
            qp = qqq_pct if qqq_pct is not None else sp
            ip = iwm_pct if iwm_pct is not None else sp
            if sp <= -1.5 or qp <= -2.0 or ip <= -2.0:
                d5_parts += 6.0
                d5_notes.append(f"Broad index bleed (SPY {sp:+.2f}%, QQQ {qp:+.2f}%, IWM {ip:+.2f}%)")
            elif sp <= -0.4 or qp <= -0.7 or (ip <= -0.7 and sp >= 0):
                d5_parts += 3.5
                d5_notes.append(f"Narrow/soft breadth (SPY {sp:+.2f}%, QQQ {qp:+.2f}%, IWM {ip:+.2f}%)")
            elif sp >= 0.2 and qp >= 0.2 and ip >= 0.2:
                d5_parts += 0.5
                d5_notes.append(f"Healthy broad participation (SPY {sp:+.2f}%, QQQ {qp:+.2f}%, IWM {ip:+.2f}%)")
            else:
                d5_parts += 2.0
                d5_notes.append(f"Mixed breadth (SPY {sp:+.2f}%, QQQ {qp:+.2f}%, IWM {ip:+.2f}%)")

        if spy_daily and spy_daily.bars:
            d5_has_data = True
            last_c = float(spy_daily.bars[-1].close)
            sma20 = spy_daily.sma20[-1] if spy_daily.sma20 else None
            sma50 = spy_daily.sma50[-1] if spy_daily.sma50 else None
            if sma20 is not None and last_c < sma20:
                d5_parts += 2.5
                d5_notes.append(f"SPY below 20-SMA (${sma20:.2f})")
            elif sma20 is not None:
                d5_notes.append(f"SPY above 20-SMA (${sma20:.2f})")
            if sma50 is not None and last_c < sma50:
                d5_parts += 2.5
                d5_notes.append(f"below 50-SMA (${sma50:.2f})")

        fp_code = str(rvol_meta.get("footprint_code", "")).upper()
        rv_val = _to_f(rvol_meta.get("rvol"))
        rv_dir = str(rvol_meta.get("direction", "")).upper()
        if fp_code or rv_val is not None:
            d5_has_data = True
            if fp_code == "DISTRIBUTION" or (rv_val is not None and rv_val >= 1.3 and rv_dir == "SELL"):
                d5_parts += 3.5
                d5_notes.append(f"Red-volume distribution ({rvol_meta.get('footprint_label', f'RVOL {rv_val:.2f}x SELL')})")
            elif fp_code == "ACCUMULATION":
                d5_parts += 0.5
                d5_notes.append("5D Green Accumulation")
            else:
                d5_parts += 1.5
                if rv_val is not None:
                    d5_notes.append(f"RVOL {rv_val:.2f}x {rv_dir or 'MIXED'}")

        if d5_has_data:
            d5_score = round(_clamp(d5_parts, 1.0, 14.0), 1)
            d5_st = "FAIL" if d5_score >= 9.5 else ("WARNING" if d5_score >= 5.0 else "PASS")
            pillars.append({"id": "D5", "name": "D5. Trend, RVOL & Breadth", "score": d5_score, "max": 14.0, "status": d5_st, "detail": " · ".join(d5_notes)})
        else:
            pillars.append({"id": "D5", "name": "D5. Trend, RVOL & Breadth", "score": None, "max": 14.0, "status": "NA", "detail": "SPY breadth/trend data unavailable"})

        # D6: 72h Tier-1 Macro Cluster & Liquidity Drain (max 10)
        g_up = str(macro_gate_state or "").strip().upper()
        has_72h = bool(cat.get("has_72h_tier1"))
        has_14d = bool(cat.get("events"))
        if liquidity_drain_active or g_up in ("DAY-OF", "DAY-1", "RED", "FAIL"):
            d6_score, d6_st = 9.5, "FAIL"
            d6_det = "Active Tier-1 shock / mega-IPO liquidity drain ($0.00 chase freeze)"
        elif has_72h or g_up in ("PRE-EVENT", "ORANGE"):
            d6_score, d6_st = 7.5, "WARNING"
            d6_det = "Tier-1 catalyst inside 72h (NFP/FOMC/CPI/Hearing) — event-gap risk elevated"
        elif has_14d or g_up in ("CAUTION", "YELLOW", "WARNING"):
            d6_score, d6_st = 4.5, "WARNING"
            d6_det = "Tier-1 macro cluster inside 14 days — stage patient S2 limits only"
        elif g_up in ("CLEAR", "GREEN", "PASS"):
            d6_score, d6_st = 1.0, "PASS"
            d6_det = "Macro calendar clear (>14d to Tier-1)"
        else:
            d6_score, d6_st = 3.5, "WARNING"
            d6_det = "Verify live 72h/14d macro calendar prints"
        pillars.append({"id": "D6", "name": "D6. 72h Macro Cluster & Drain", "score": d6_score, "max": 10.0, "status": d6_st, "detail": d6_det})

        # D7: SPY Options Hedging Stress (Put/Call & IV Term, max 8)
        pcr = _to_f(opt.get("put_call_vol_ratio")) or _to_f(opt.get("put_call_oi_ratio"))
        if pcr is None and isinstance(opt.get("market_validation_flow"), dict):
            pcr = _to_f(opt["market_validation_flow"].get("put_call_ratio"))
        front_iv = _to_f(opt.get("front_iv_pct"))
        back_iv = _to_f(opt.get("back_iv_pct"))
        iv_rank = _to_f(opt.get("iv_rank_pct"))
        if pcr is not None or (front_iv is not None and back_iv is not None) or iv_rank is not None:
            inverted = bool(front_iv is not None and back_iv is not None and back_iv > 0 and front_iv > back_iv * 1.12)
            if (pcr is not None and pcr >= 1.50) or inverted:
                d7_score, d7_st = 7.5, "FAIL"
                d7_det = f"Heavy institutional put hedging (P/C {pcr:.2f}" + (", inverted front IV" if inverted else "") + ")" if pcr else "Inverted front-month SPY IV (near-term crash hedge)"
            elif (pcr is not None and pcr >= 1.20) or (iv_rank is not None and iv_rank >= 65.0):
                d7_score, d7_st = 4.5, "WARNING"
                d7_det = f"Elevated SPY put hedging (P/C {pcr:.2f})" if pcr else f"Elevated SPY IV Rank ({iv_rank:.0f}%)"
            else:
                d7_score, d7_st = 1.5, "PASS"
                d7_det = f"Calm SPY options hedging (P/C {pcr:.2f})" if pcr else f"Calm SPY IV Rank ({iv_rank:.0f}%)"
            pillars.append({"id": "D7", "name": "D7. SPY Options Hedging", "score": d7_score, "max": 8.0, "status": d7_st, "detail": d7_det})
        else:
            pillars.append({"id": "D7", "name": "D7. SPY Options Hedging", "score": None, "max": 8.0, "status": "NA", "detail": "Live SPY options chain not attached (normalized out)"})

        # Normalize cleanly across available live pillars so missing feeds never distort score
        scored_pillars = [p for p in pillars if p["score"] is not None]
        sum_score = sum(float(p["score"]) for p in scored_pillars)
        sum_max = sum(float(p["max"]) for p in scored_pillars)
        drop_risk_pct = round(_clamp((sum_score / sum_max) * 100.0, 0.0, 100.0), 1) if sum_max > 0 else 50.0

        # Data trust based on live coverage of the 100 total weight points
        cov_pct = round(sum_max, 0)
        if cov_pct >= 84:
            trust_tier, trust_label = "HIGH", f"HIGH ({len(scored_pillars)}/7 live pillars · {cov_pct:.0f}% wt)"
        elif cov_pct >= 55:
            trust_tier, trust_label = "MEDIUM", f"MEDIUM ({len(scored_pillars)}/7 live pillars · {cov_pct:.0f}% wt)"
        else:
            trust_tier, trust_label = "LOW", f"LOW ({len(scored_pillars)}/7 live pillars · {cov_pct:.0f}% wt)"

        # Band classification & automatic action
        if drop_risk_pct >= 75.0:
            band_code = "SEVERE"
            band_label = "🔴 SEVERE DROP RISK (Storm Active)"
            band_color = "rose"
            action_summary = "$0.00 new tech buys; keep SGOV shield & hold quality through peak panic (VIX>30) — trim only on relief bounces."
        elif drop_risk_pct >= 55.0:
            band_code = "HIGH"
            band_label = "🟠 HIGH DROP RISK (Pre-Storm Defense)"
            band_color = "orange"
            action_summary = "$0.00 new tech/AI buys; run Phase 1 proactive 20%–33% trims on extended swings into SGOV/XLP."
        elif drop_risk_pct >= 30.0:
            band_code = "ELEVATED"
            band_label = "🟡 ELEVATED CAUTION (Watch Closely)"
            band_color = "amber"
            action_summary = "No chasing mid-air; stage deep S2 limits only after Tier-1 catalysts clear & keep 15%–25% SGOV shield."
        else:
            band_code = "LOW"
            band_label = "🟢 LOW DROP RISK (Sunny Tape)"
            band_color = "emerald"
            action_summary = "Calm tailwind; normal confirmed 9:45–10:30 AM ET setups allowed with 1% risk sizing."

        # Identify Top Risk Driver (highest % of max weight) and Top Safety Buffer (lowest % of max weight)
        if scored_pillars:
            worst = max(scored_pillars, key=lambda p: float(p["score"]) / max(float(p["max"]), 1.0))
            best = min(scored_pillars, key=lambda p: float(p["score"]) / max(float(p["max"]), 1.0))
            top_risk_driver = f"{worst['id']}: {worst['detail']}"
            top_safety_buffer = f"{best['id']}: {best['detail']}"
        else:
            top_risk_driver = "Live macro feeds missing"
            top_safety_buffer = "N/A"

        weather_box_line = (
            f"🌧️ Market Drop Risk: **{drop_risk_pct:.0f}% — {band_label}** "
            f"(Top Threat: {top_risk_driver} · Top Buffer: {top_safety_buffer})"
        )

        return {
            "drop_risk_pct": drop_risk_pct,
            "band_code": band_code,
            "band_label": band_label,
            "band_color": band_color,
            "action_summary": action_summary,
            "top_risk_driver": top_risk_driver,
            "top_safety_buffer": top_safety_buffer,
            "pillars": pillars,
            "scored_weight": round(sum_max, 1),
            "data_trust": {"tier": trust_tier, "label": trust_label, "coverage_pct": cov_pct},
            "weather_box_line": weather_box_line,
            "as_of": as_of,
        }
