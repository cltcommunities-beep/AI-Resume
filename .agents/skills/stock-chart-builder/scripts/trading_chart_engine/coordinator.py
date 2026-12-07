#!/usr/bin/env python3
"""MVVMC Coordinator & Fast 1-Command CLI for the tradingChart 70-Pattern Engine."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from trading_chart_engine.annotations import TradingViewAnnotationBuilder
from trading_chart_engine.business_health import (
    GOVERNANCE_FREEZE_KEYWORDS,
    BusinessHealthXRayEngine,
    extract_symbol_financials,
)
from trading_chart_engine.candle_patterns import CandlestickPatternDetector
from trading_chart_engine.catalyst_predictor import MicroMacroCatalystPredictor
from trading_chart_engine.chart_index import JsonlChartIndexStore
from trading_chart_engine.chart_patterns import PriceChartPatternDetector
from trading_chart_engine.contracts import (
    BusinessHealthXRayProtocol,
    CandlePatternDetectorProtocol,
    CatalystPredictionProtocol,
    ChartAnnotationBuilderProtocol,
    ChartHtmlRendererProtocol,
    ChartIndexStoreProtocol,
    ChartPatternDetectorProtocol,
    EntrySignalEvaluatorProtocol,
    InvestmentChecklistEvaluatorProtocol,
    MarketDataProviderProtocol,
    MarketDropRiskEvaluatorProtocol,
    OpenGapScannerProtocol,
    OptionsTelemetryProtocol,
    PatternValidatorProtocol,
    SupportLevelScorerProtocol,
    SurgeConfidenceEvaluatorProtocol,
    SwingPivotExtractorProtocol,
    TradingChartViewModelProtocol,
    TwelveFactorValidatorProtocol,
)
from trading_chart_engine.entry_signal import EntryExitSignalEngine, rvol_direction_fields
from trading_chart_engine.html_renderer import ReusableHtmlChartRenderer, _select_resistance_levels
from trading_chart_engine.investment_checklist import FiveStageInvestmentChecklistEvaluator
from trading_chart_engine.market_drop_risk import SevenPillarMarketDropRiskEngine
from trading_chart_engine.market_validation import TwelveFactorMarketValidator
from trading_chart_engine.models import (
    OHLCVBar,
    PatternLifecycleState,
    Timeframe,
    TradingChartReport,
    ValidatedPattern,
)
from trading_chart_engine.open_gap_scanner import TwelveMonthOpenGapScanner
from trading_chart_engine.options_telemetry import LiveOptionsTelemetryAnalyzer
from trading_chart_engine.pivots import ATRPivotExtractor
from trading_chart_engine.robinhood_adapter import RobinhoodMarketDataAdapter, build_timeframe_series
from trading_chart_engine.support_levels import InstitutionalSupportLevelEngine
from trading_chart_engine.surge_confidence import ThreeLayerSurgeConfidenceEngine
from trading_chart_engine.validator import InstitutionalPatternValidator
from trading_chart_engine.viewmodel import TradingChartViewModel

_STATE_ICON = {
    PatternLifecycleState.CONFIRMED_BREAKOUT: "🟢",
    PatternLifecycleState.FORMING: "🟡",
    PatternLifecycleState.FAILED_BREAKOUT: "🟠",
    PatternLifecycleState.INVALIDATED: "🔴",
}

_VALIDATOR_SCRIPT = Path(__file__).resolve().parent.parent / "validate_chart_contract.py"


def _load_json_opt(path: str | None) -> Any:
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        return None
    txt = p.read_text(encoding="utf-8").strip()
    if not txt:
        return None
    if txt[0] not in ("{", "["):
        idx_obj = txt.find("{")
        idx_arr = txt.find("[")
        starts = [i for i in (idx_obj, idx_arr) if i >= 0]
        if starts:
            txt = txt[min(starts):]
    return json.loads(txt)


def _to_f(val: Any, default: float = 0.0) -> float:
    try:
        return float(val) if val not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _extract_quote_map(raw_quotes: Any) -> dict[str, dict[str, Any]]:
    """Extracts symbol -> normalized quote dict from raw Robinhood get_equity_quotes output."""
    out: dict[str, dict[str, Any]] = {}
    if not isinstance(raw_quotes, dict):
        return out
    data = raw_quotes.get("data", raw_quotes)
    rows = data.get("results", []) if isinstance(data, dict) else []
    for row in rows:
        if not isinstance(row, dict):
            continue
        q = row.get("quote", row)
        if not isinstance(q, dict) or not q.get("symbol"):
            continue
        sym = str(q["symbol"]).upper()
        reg = _to_f(q.get("last_trade_price"))
        ext = _to_f(q.get("last_non_reg_trade_price", q.get("last_extended_hours_trade_price")))
        reg_t = str(q.get("venue_last_trade_time") or "")
        ext_t = str(q.get("venue_last_non_reg_trade_time") or "")
        cur = ext if (ext > 0 and (not reg_t or ext_t > reg_t)) else (reg if reg > 0 else ext)
        prev = _to_f(q.get("adjusted_previous_close", q.get("previous_close")), cur)
        pct = ((cur - prev) / prev * 100.0) if prev > 0 else 0.0
        out[sym] = {
            "symbol": sym,
            "cur": cur,
            "reg": reg if reg > 0 else cur,
            "prev": prev,
            "pct": pct,
            "ts": ext_t if cur == ext else reg_t,
            "bid_price": _to_f(q.get("bid_price")),
            "ask_price": _to_f(q.get("ask_price")),
            "bid_time": str(q.get("venue_bid_time") or ""),
            "ask_time": str(q.get("venue_ask_time") or ""),
            "raw": q,
        }
    return out


def _symbol_matches_dict(item: dict[str, Any], symbol: str) -> bool:
    t_sym = (symbol or "").strip().upper()
    if not t_sym or t_sym == "UNKNOWN":
        return True
    i_sym = str(item.get("symbol", "")).strip().upper()
    return not i_sym or i_sym == t_sym


def _sync_symbol_l2_cache(
    symbol: str, live_l2_raw: dict[str, Any] | None, cache_dir: str | None
) -> dict[str, Any] | None:
    """Per-symbol open-L2 auto-cache (6-Layer Zero Data Leak compliant)."""
    if not cache_dir:
        return None
    sym_up = (symbol or "").strip().upper()
    if not sym_up or sym_up == "UNKNOWN":
        return None
    cdir = Path(cache_dir)
    cpath = cdir / f"{sym_up}_last_open_l2.json"
    if isinstance(live_l2_raw, dict) and _symbol_matches_dict(live_l2_raw, sym_up):
        bids = live_l2_raw.get("bids", live_l2_raw.get("bid_walls", []))
        asks = live_l2_raw.get("asks", live_l2_raw.get("ask_walls", []))
        if (isinstance(bids, list) and len(bids) > 0) or (isinstance(asks, list) and len(asks) > 0):
            try:
                cdir.mkdir(parents=True, exist_ok=True)
                to_save = dict(live_l2_raw)
                to_save["symbol"] = sym_up
                cpath.write_text(json.dumps(to_save), encoding="utf-8")
            except OSError:
                pass
            return None
    if cpath.exists():
        try:
            cached = json.loads(cpath.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and _symbol_matches_dict(cached, sym_up):
                bids = cached.get("bids", cached.get("bid_walls", []))
                asks = cached.get("asks", cached.get("ask_walls", []))
                if (isinstance(bids, list) and len(bids) > 0) or (isinstance(asks, list) and len(asks) > 0):
                    return cached
        except (OSError, json.JSONDecodeError):
            return None
    return None


def _compute_rvol_info(daily: Any, norm_fund: dict[str, Any]) -> dict[str, Any]:
    """Computes Relative Volume (RVOL) vs 20d/30d average volume."""
    today_vol = 0.0
    avg_vol_20d = 0.0
    if daily and getattr(daily, "bars", None):
        vols = [float(b.volume) for b in daily.bars if float(b.volume) > 0]
        if vols:
            today_vol = vols[-1]
            window = vols[-21:-1] if len(vols) >= 6 else vols
            avg_vol_20d = sum(window) / max(len(window), 1)
    if today_vol <= 0:
        today_vol = _to_f(norm_fund.get("volume"))
    avg_vol_30d = _to_f(norm_fund.get("average_volume_30_days", norm_fund.get("average_volume")), avg_vol_20d)
    if avg_vol_30d <= 0:
        avg_vol_30d = avg_vol_20d
    rvol = (today_vol / avg_vol_30d) if avg_vol_30d > 0 else 1.0
    # Direction-aware RVOL: high volume on a red candle is a SELL surge, not a green signal.
    last_open = last_close = 0.0
    if daily and getattr(daily, "bars", None):
        last_b = daily.bars[-1]
        last_open, last_close = float(last_b.open), float(last_b.close)
    else:
        last_open = _to_f(norm_fund.get("open"))
        last_close = _to_f(norm_fund.get("close"), last_open)
    dir_fields = rvol_direction_fields(rvol, last_open, last_close)

    # 5-Day RVOL Institutional Footprint (never summed across days; each bar is its own daily speed ratio)
    base_avg = avg_vol_30d if avg_vol_30d > 0 else avg_vol_20d
    last_5d: list[dict[str, Any]] = []
    if daily and getattr(daily, "bars", None) and base_avg > 0:
        for b in daily.bars[-5:]:
            bv = float(b.volume)
            if bv <= 0:
                continue
            bo, bc = float(b.open), float(b.close)
            is_grn = bc >= bo
            br = round(bv / base_avg, 2)
            last_5d.append(
                {
                    "date": str(b.timestamp)[5:10],
                    "rvol": br,
                    "is_green": is_grn,
                    "icon": "🟢" if is_grn else "🔴",
                }
            )
    avg_5d = round(sum(x["rvol"] for x in last_5d) / len(last_5d), 2) if last_5d else round(rvol, 2)
    grn_hi = sum(1 for x in last_5d if x["is_green"] and x["rvol"] >= 1.3)
    red_hi = sum(1 for x in last_5d if (not x["is_green"]) and x["rvol"] >= 1.3)
    if (
        len(last_5d) >= 2
        and last_5d[-2]["is_green"]
        and last_5d[-2]["rvol"] >= 1.3
        and last_5d[-1]["is_green"]
        and last_5d[-1]["rvol"] < 0.85
    ):
        fp_code = "DAY1_SURGE_DAY2_FLOAT"
        fp_label = "🟡 Day-1 Surge → Day-2 Float"
        fp_note = "Yesterday had >=1.3x green accumulation; today is thin-book drift (Seller Strike) — trail winners, do NOT chase fresh buys."
    elif grn_hi >= 1 and red_hi == 0:
        fp_code = "ACCUMULATION"
        fp_label = "🟢 5D Accumulation"
        fp_note = "High RVOL (>=1.3x) on green days + quiet red dips — institutions are accumulating."
    elif red_hi >= 1 and red_hi >= grn_hi:
        fp_code = "DISTRIBUTION"
        fp_label = "🔴 5D Distribution"
        fp_note = "Heavy RVOL (>=1.3x) on red drop days — treat quiet green bounces as traps."
    else:
        fp_code = "QUIET_MIXED"
        fp_label = f"⚪ 5D Mixed ({avg_5d:.2f}x avg)"
        fp_note = "No decisive 5-day institutional accumulation or distribution surge yet."

    return {
        "rvol": round(rvol, 2),
        "today_vol": today_vol,
        "fund_today_vol": _to_f(norm_fund.get("volume"), 0.0),
        "market_date": str(norm_fund.get("market_date", ""))[:10],
        "avg_vol_20d": avg_vol_20d,
        "avg_vol_30d": avg_vol_30d,
        "last_5d": last_5d,
        "avg_5d_rvol": avg_5d,
        "footprint_code": fp_code,
        "footprint_label": fp_label,
        "footprint_note": fp_note,
        **dir_fields,
    }


_BULLISH_CONTINUATION_FLAG_TERMS: tuple[str, ...] = (
    "flag",
    "pennant",
    "ascending triangle",
    "flat base",
    "cup and handle",
)


def _compute_active_neckline(
    spot: float,
    daily: Any,
    report: TradingChartReport,
    twelve_factor: Any,
    support_levels: tuple[Any, ...],
) -> dict[str, Any] | None:
    """Identifies the 1 primary active Gold Neckline closest to live price."""
    if spot <= 0:
        return None
    sma20_v = daily.sma20[-1] if (daily and daily.sma20 and daily.sma20[-1] is not None) else None
    sma200_v = daily.sma200[-1] if (daily and daily.sma200 and daily.sma200[-1] is not None) else None
    below_key_sma = bool(
        (sma20_v is not None and spot < float(sma20_v))
        or (sma200_v is not None and spot < float(sma200_v))
    )

    # 1. Forming bullish structural Price Chart pattern breakout level right above spot
    # Guard: Never label a distant 52W peak as a "High and Tight Flag Break" while price is BELOW 20-SMA or 200-SMA!
    for d in report.detections:
        c = d.candidate
        if (
            d.lifecycle_state == PatternLifecycleState.FORMING
            and d.resolved_bias.value == "Bullish"
            and c.kind.value == "Price Chart"
        ):
            name_lo = str(c.name or "").lower()
            if below_key_sma and any(t in name_lo for t in _BULLISH_CONTINUATION_FLAG_TERMS):
                continue
            lv = float(c.breakout_level)
            if spot * 1.01 <= lv <= spot * 1.25:
                return {
                    "price": round(lv, 2),
                    "kind": "W / Bullish Breakout Neckline",
                    "short_tag": f"{c.name} Break",
                    "pill": f"${lv:.2f} NECKLINE",
                    "label": f"NECKLINE ${lv:.2f} (Break Above = GO!)",
                    "actionHeader": f"🟡 Active Gold Neckline (${lv:.2f} · {c.name})",
                    "actionTake": f"Boss-level breakout ceiling at ${lv:.2f}. Break ABOVE on RVOL >=1.5x confirms bullish rally; rejection below keeps stock range-bound.",
                }
    # 2. Recovery base (below 20-SMA or 200-SMA): use Volume Profile VAL, recent rebound high, or 20/200-SMA trend reclaim
    vp = getattr(twelve_factor, "volume_profile", None)
    val_p = float(vp.val) if (vp and getattr(vp, "val", None)) else 0.0
    if below_key_sma:
        cand_p = 0.0
        src_note = ""
        short_tag = "W Breakout"
        if spot * 1.02 <= val_p <= spot * 1.20:
            cand_p = val_p
            src_note = "Volume Value Area Low & rebound neckline"
        elif daily and len(daily.bars) >= 12:
            rec_hi = max(b.high for b in daily.bars[-12:])
            if spot * 1.015 <= rec_hi <= spot * 1.22:
                cand_p = rec_hi
                src_note = "recent rebound middle peak"
        if cand_p <= 0 and sma200_v is not None and spot * 1.005 <= float(sma200_v) <= spot * 1.22:
            cand_p = float(sma200_v)
            src_note = "200-Day SMA major trend reclaim neckline"
            short_tag = "200-SMA Reclaim"
        if cand_p <= 0 and sma20_v is not None and spot * 1.005 <= float(sma20_v) <= spot * 1.22:
            cand_p = float(sma20_v)
            src_note = "20-Day SMA trend reclaim neckline"
            short_tag = "20-SMA Reclaim"
        if cand_p > 0:
            return {
                "price": round(cand_p, 2),
                "kind": "Trend Reclaim / W Breakout Neckline",
                "short_tag": short_tag,
                "pill": f"${cand_p:.2f} NECKLINE",
                "label": f"NECKLINE ${cand_p:.2f} (Reclaim Above = GO!)",
                "actionHeader": f"🟡 Active Gold Neckline (${cand_p:.2f} · {short_tag})",
                "actionTake": f"Key {src_note} at ${cand_p:.2f}. A strong close ABOVE ${cand_p:.2f} with RVOL >=1.5x confirms recovery breakout; rejection below means stay patient.",
            }
    # 3. Forming bearish pattern breakdown neckline below spot
    for d in report.detections:
        c = d.candidate
        if d.lifecycle_state == PatternLifecycleState.FORMING and d.resolved_bias.value == "Bearish":
            lv = float(c.breakout_level)
            if spot * 0.80 <= lv <= spot * 0.99:
                return {
                    "price": round(lv, 2),
                    "kind": "M / H&S Breakdown Neckline",
                    "short_tag": "Danger Floor",
                    "pill": f"${lv:.2f} NECKLINE",
                    "label": f"NECKLINE ${lv:.2f} (Must Hold!)",
                    "actionHeader": f"🟡 Active Gold Neckline (${lv:.2f} · Must Hold)",
                    "actionTake": f"Danger neckline floor at ${lv:.2f} ({c.name}). Holding above keeps buyers safe; breaking BELOW on red RVOL >=1.5x confirms breakdown.",
                }
    # 3b. If no structural Price Chart / W Breakout Neckline exists, check forming bullish Candlestick trigger
    for d in report.detections:
        c = d.candidate
        if (
            d.lifecycle_state == PatternLifecycleState.FORMING
            and d.resolved_bias.value == "Bullish"
            and c.kind.value == "Candlestick"
        ):
            lv = float(c.breakout_level)
            if spot * 1.01 <= lv <= spot * 1.25:
                return {
                    "price": round(lv, 2),
                    "kind": "Bullish Candle Trigger Neckline",
                    "short_tag": f"{c.name} Break",
                    "pill": f"${lv:.2f} NECKLINE",
                    "label": f"NECKLINE ${lv:.2f} (Break Above = GO!)",
                    "actionHeader": f"🟡 Active Gold Neckline (${lv:.2f} · {c.name})",
                    "actionTake": f"Near-term candle breakout ceiling at ${lv:.2f}. Break ABOVE on RVOL >=1.5x confirms bullish follow-through.",
                }
    # 4. Fallback to 20-SMA or S1
    fb_p = sma20_v if (sma20_v and abs(sma20_v - spot) / spot <= 0.18) else (
        float(support_levels[0].price) if support_levels else round(spot * 1.05, 2)
    )
    above = fb_p >= spot
    return {
        "price": round(fb_p, 2),
        "kind": "Inflection Neckline",
        "short_tag": "Break Above" if above else "Hold Floor",
        "pill": f"${fb_p:.2f} NECKLINE",
        "label": f"NECKLINE ${fb_p:.2f} ({'Break Above = GO' if above else 'Hold Above = Safe'})",
        "actionHeader": f"🟡 Active Gold Neckline (${fb_p:.2f})",
        "actionTake": (
            f"Primary inflection ceiling at ${fb_p:.2f} — reclaim on >=1.5x RVOL to confirm upside."
            if above
            else f"Primary inflection floor at ${fb_p:.2f} — defend above this line; red RVOL >=1.5x break warns of deeper drop."
        ),
    }


def _compute_big_formula(
    payload: dict[str, Any],
    daily: Any,
    report: TradingChartReport,
    rvol_info: dict[str, Any],
    macro_note: str,
    catalyst_prediction: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluates the 4-Pillar Big Formula: Macro/Micro + Rates/Yields + Market (SPY) + Chart & RVOL."""
    # 1. Macro & Micro Catalyst Pillar
    m_state = str(payload.get("macro_gate_state", "")).upper()
    m_next = str(payload.get("macro_next_event", "")).strip()
    events = payload.get("corporate_events") or []
    cat_pred = catalyst_prediction or {}
    cat_evs = cat_pred.get("events") or []
    if not m_next and cat_evs:
        first_c = cat_evs[0]
        m_next = f"{first_c.get('icon', '')} {first_c.get('title', 'Catalyst')} ({first_c.get('when', '')})"[:36].strip()
    if not m_next and events:
        first_ev = events[0]
        if isinstance(first_ev, dict):
            m_next = f"{first_ev.get('title', 'Event')} ({first_ev.get('date', '')})"[:34]
    if m_state in ("PRE-EVENT", "DAY-OF", "RED", "FAIL") or cat_pred.get("has_72h_tier1"):
        p1_st, p1_lbl = "FAIL", m_next or "72h Tier-1 Event"
        if cat_pred.get("has_72h_micro_tier1"):
            p1_tip = f"72h Tier-1 Micro/Macro catalyst active ({m_next}) — {cat_pred.get('if_bad_text', 'wait for catalyst digestion')}."
        else:
            p1_tip = "Tier-1 macro release within 72h — $0.00 buy freeze until print digests."
    elif m_state in ("CLEAR", "GREEN", "PASS") and not cat_pred.get("has_72h_tier1"):
        p1_st, p1_lbl = "PASS", m_next or "Calendar Clear"
        p1_tip = "No Tier-1 CPI/NFP/FOMC or binary micro catalyst within 72h."
    else:
        p1_st, p1_lbl = "WARNING", m_next or "Tier-1 Inside 14d"
        p1_tip = f"Upcoming macro/micro catalysts ahead ({macro_note[:90]}) — stage patiently at S2 floors."

    # 2. Rates & Yields Pillar
    y10 = payload.get("ten_year_yield")
    m_quotes = payload.get("macro_quotes") or {}
    tlt_pct = _to_f((m_quotes.get("TLT") or {}).get("pct"), 0.0)
    if y10 is not None:
        yv = float(y10)
        if yv < 4.55:
            p2_st, p2_lbl = "PASS", f"10Y {yv:.2f}% Cool"
            p2_tip = f"10-Year Treasury Yield at {yv:.2f}% (<4.55%) — favorable gravity for growth stocks."
        elif yv < 4.98:
            p2_st, p2_lbl = "WARNING", f"10Y {yv:.2f}% High"
            p2_tip = f"10-Year Treasury Yield elevated at {yv:.2f}% (near 5.0% ceiling) — watch multiple pressure."
        else:
            p2_st, p2_lbl = "FAIL", f"10Y {yv:.2f}% Spike!"
            p2_tip = f"10-Year Treasury Yield >=5.0% ({yv:.2f}%) — heavy valuation gravity on tech/AI stocks."
    else:
        if tlt_pct >= 0.4:
            p2_st, p2_lbl = "PASS", f"TLT {tlt_pct:+.2f}% (Yields Cool)"
            p2_tip = "Long bonds green — cooling yields ease valuation pressure."
        elif tlt_pct <= -1.5:
            p2_st, p2_lbl = "FAIL", f"TLT {tlt_pct:+.2f}% (Yield Spike)"
            p2_tip = "Long bonds dropping sharply — rising yields pressure stock multiples."
        else:
            p2_st, p2_lbl = "WARNING", f"TLT {tlt_pct:+.2f}% (Watch 10Y)"
            p2_tip = "Bond yields elevated/mixed — keep SGOV barbell shield active."

    # 3. Market (SPY) Weather Pillar
    vix_v = payload.get("vix")
    w_tag = str(payload.get("weather_tag", ""))
    spy_pct = _to_f((m_quotes.get("SPY") or {}).get("pct"), 0.0)
    if vix_v is not None:
        vv = float(vix_v)
        if vv < 20.0 and "STORM" not in w_tag.upper():
            p3_st, p3_lbl = "PASS", f"Sunny · VIX {vv:.1f}"
            p3_tip = f"Broad market SPY ({spy_pct:+.2f}%) is calm with VIX {vv:.2f} (<20) — green weather."
        elif vv <= 25.0:
            p3_st, p3_lbl = "WARNING", f"Storm Clouds · VIX {vv:.1f}"
            p3_tip = f"VIX elevated at {vv:.2f} (20–25 Caution zone); SPY {spy_pct:+.2f}% stabilizing — avoid chases."
        else:
            p3_st, p3_lbl = "FAIL", f"Storm Active · VIX {vv:.1f}"
            p3_tip = f"High fear (VIX {vv:.2f} > 25) — Flight-to-Safety active; protect cash in SGOV."
    else:
        p3_st, p3_lbl = ("PASS" if spy_pct > 0.3 else "WARNING"), f"SPY {spy_pct:+.2f}%"
        p3_tip = "Check live VIX & SPY weather light before entering."

    # 4. Chart & RVOL Pillar (direction-aware: never mark a red SELL SURGE as bullish)
    rvol = float(rvol_info.get("rvol", 1.0))
    rvol_dir = str(rvol_info.get("direction", "BUY")).upper()
    d_trend = daily.trend_direction if daily else "SIDEWAYS"
    has_conf_bull = any(
        d.lifecycle_state == PatternLifecycleState.CONFIRMED_BREAKOUT and d.resolved_bias.value == "Bullish"
        for d in report.detections
    )
    if rvol >= 1.5 and rvol_dir == "SELL":
        p4_st, p4_lbl = "FAIL", f"Sell Surge · RVOL {rvol:.2f}x"
        p4_tip = f"Heavy institutional selling (RED SELL SURGE at RVOL {rvol:.2f}x) — sellers are in control; do not chase."
    elif (has_conf_bull or d_trend == "UPTREND") and rvol >= 1.2 and rvol_dir != "SELL":
        p4_st, p4_lbl = "PASS", f"Confirmed · RVOL {rvol:.2f}x"
        p4_tip = f"Bullish trend/breakout confirmed on strong institutional buying volume (RVOL {rvol:.2f}x)."
    elif d_trend == "DOWNTREND" or rvol < 0.8:
        p4_st, p4_lbl = "FAIL", f"{d_trend[:4]} · RVOL {rvol:.2f}x"
        p4_tip = f"Unconfirmed setup: Daily {d_trend} with RVOL {rvol:.2f}x — wait for >=1.5x green volume hold at S1/S2 or Gold Neckline break."
    else:
        p4_st, p4_lbl = "WARNING", f"Forming · RVOL {rvol:.2f}x"
        p4_tip = f"Setup still forming ({d_trend}, RVOL {rvol:.2f}x) — wait for confirmation candle."

    pillars = [
        {"id": 1, "name": "1. Macro", "status": p1_st, "label": p1_lbl, "tip": p1_tip},
        {"id": 2, "name": "2. Rates/Yields", "status": p2_st, "label": p2_lbl, "tip": p2_tip},
        {"id": 3, "name": "3. Market (SPY)", "status": p3_st, "label": p3_lbl, "tip": p3_tip},
        {"id": 4, "name": "4. Chart & RVOL", "status": p4_st, "label": p4_lbl, "tip": p4_tip},
    ]
    greens = sum(1 for p in pillars if p["status"] == "PASS")
    fails = sum(1 for p in pillars if p["status"] == "FAIL")
    if greens == 4:
        verdict, v_st = "🚀 HIGH-PROBABILITY TRADE (4/4 Green!)", "PASS"
    elif greens >= 2 and fails == 0:
        verdict, v_st = f"🟡 STAGED CAUTION ({greens}/4 Green — Wait for S2/Confirm)", "WARNING"
    else:
        verdict, v_st = f"🔴 WAIT / $0.00 CHASE ({greens}/4 Green)", "FAIL"
    return {
        "pillars": pillars,
        "green_count": greens,
        "verdict": verdict,
        "verdict_status": v_st,
    }


def _compute_risk_reward_box(
    spot: float,
    active_neckline: dict[str, Any] | None,
    support_levels: tuple[Any, ...],
    account_info: dict[str, Any],
    tv_annotations: dict[str, Any],
    fundamentals: dict[str, Any] | None = None,
    inside_bid: float = 0.0,
    inside_ask: float = 0.0,
    macro_note: str = "",
    rvol_info: dict[str, Any] | None = None,
    rr_disqualified_reason: str = "",
    market_drop_risk: dict[str, Any] | None = None,
    macro_gate_state: str = "",
) -> dict[str, Any] | None:
    """Computes TradingView-style Long Risk/Reward box AND enforces strict R:R Eligibility Gate.

    When ineligible (R:R < 2.0x, penny/microcap, low liquidity, wide spread, or accounting/forensic red flag),
    sets eligible=False so the renderer hides the Green/Red Risk/Reward box on the chart canvas.
    """
    if spot <= 0:
        return None
    entry = round(float(spot), 2)
    fund = fundamentals or {}
    rvol_meta = rvol_info or {}

    # Stop: nearest support level cleanly below entry (S1 preferred, else S2, else -5%)
    stop = 0.0
    stop_tier = "S1"
    sorted_sls = sorted(support_levels, key=lambda x: -x.price)
    for sl in sorted_sls:
        if 0 < sl.price <= entry * 0.992:
            stop = round(float(sl.price), 2)
            stop_tier = str(sl.tier)
            break
    # Guard against low-volatility index ETFs skipping a tight S1 (<0.8%) and jumping >8% down to a deep crash S2
    if (
        stop > 0
        and stop < entry * 0.92
        and sorted_sls
        and entry * 0.992 < float(sorted_sls[0].price) < entry
    ):
        d_sup_rays = [
            float(r["price"])
            for r in ((tv_annotations.get("Daily") or {}).get("rays") or [])
            if entry * 0.93 <= float(r.get("price", 0.0)) <= entry * 0.992
        ]
        if d_sup_rays:
            stop = round(max(d_sup_rays), 2)
            stop_tier = "Support Floor"
        else:
            stop = round(min(float(sorted_sls[0].price) * 0.992, entry * 0.985), 2)
            stop_tier = "S1 Buffer"
    if stop <= 0:
        stop = round(entry * 0.95, 2)
        stop_tier = "5% Stop"

    # Target: active Gold Neckline when above entry, else nearest overhead resistance ray, else +2R
    target = 0.0
    target_lbl = "Gold Neckline"
    if active_neckline and float(active_neckline.get("price", 0.0)) >= entry * 1.015:
        target = round(float(active_neckline["price"]), 2)
        target_lbl = "Gold Neckline"
    else:
        d_rays = (tv_annotations.get("Daily") or {}).get("rays") or []
        above_rays = sorted(
            [r for r in d_rays if float(r.get("price", 0.0)) >= entry * 1.02],
            key=lambda r: float(r["price"]),
        )
        if above_rays:
            target = round(float(above_rays[0]["price"]), 2)
            target_lbl = str(above_rays[0].get("kind", "Resistance")).title()
        else:
            target = round(entry + 2.0 * max(entry - stop, entry * 0.03), 2)
            target_lbl = "+2R Target"

    risk_sh = max(round(entry - stop, 2), 0.01)
    reward_sh = max(round(target - entry, 2), 0.01)
    risk_pct = round((risk_sh / entry) * 100.0, 1)
    reward_pct = round((reward_sh / entry) * 100.0, 1)
    rr_ratio = round(reward_sh / risk_sh, 2)

    if rr_ratio >= 2.0:
        status, emoji, verdict = "PASS", "🟢", "PASS (>=2.0x)"
    elif rr_ratio >= 1.5:
        status, emoji, verdict = "WARNING", "🟡", "CAUTION (1.5–1.99x)"
    else:
        status, emoji, verdict = "FAIL", "🔴", "POOR (<1.5x · Skip Mid-Air)"

    # Strict R:R Eligibility Gate (hides canvas R:R box whenever stock fails math or stop-safety)
    ineligible_reasons: list[str] = []
    if rr_ratio < 2.0:
        ineligible_reasons.append(f"R:R {rr_ratio:.2f}x < 2.0x minimum")
    if entry < 3.0:
        ineligible_reasons.append(f"Penny stock (< $3.00: ${entry:.2f})")
    mkt_cap = _to_f(fund.get("market_cap"), 0.0)
    if 0 < mkt_cap < 300_000_000.0:
        ineligible_reasons.append(f"Microcap (< $300M cap: ${mkt_cap / 1e6:.0f}M)")
    avg_vol = _to_f(
        fund.get("average_volume_30_days", fund.get("average_volume")),
        _to_f(rvol_meta.get("avg_vol_30d", rvol_meta.get("avg_vol_20d")), 0.0),
    )
    if 0 < avg_vol < 500_000.0:
        ineligible_reasons.append(f"Thin liquidity ({avg_vol / 1e3:.0f}k avg vol < 500k)")
    if inside_bid > 0 and inside_ask > inside_bid:
        mid_px = (inside_bid + inside_ask) / 2.0
        spread_pct = ((inside_ask - inside_bid) / mid_px) * 100.0 if mid_px > 0 else 0.0
        if spread_pct > 1.2:
            ineligible_reasons.append(f"Wide bid/ask spread ({spread_pct:.1f}% > 1.2%)")
    pe_val = _to_f(fund.get("pe_ratio"), 0.0)
    if pe_val < 0 and 0 < mkt_cap < 500_000_000.0:
        ineligible_reasons.append(f"Unprofitable microcap (P/E {pe_val:.2f}x · gap/dilution risk)")
    forensic_blob = f"{macro_note} {fund.get('description', '')} {rr_disqualified_reason}".lower()
    if rr_disqualified_reason:
        ineligible_reasons.append(str(rr_disqualified_reason))
    elif any(k in forensic_blob for k in GOVERNANCE_FREEZE_KEYWORDS):
        ineligible_reasons.append("Governance / filing delay / forensic red flag ($0.00 Freeze)")

    drop_risk_pct = _to_f((market_drop_risk or {}).get("drop_risk_pct"), 0.0)
    if drop_risk_pct >= 55.0:
        ineligible_reasons.append(f"Market Drop Risk {drop_risk_pct:.0f}% >= 55% ($0.00 Buy Freeze)")

    mg_up = (macro_gate_state or "").strip().upper()
    if any(k in mg_up for k in ("PRE-EVENT", "DAY-OF", "DAY-1", "FREEZE", "STORM")):
        ineligible_reasons.append(f"Macro Gate {mg_up} ($0.00 New Buy Freeze)")

    eligible = len(ineligible_reasons) == 0
    if not eligible:
        status, emoji, verdict = "INELIGIBLE", "🚫", "NOT ELIGIBLE (Box Hidden)"

    acct_tot = _to_f(account_info.get("total_value"), 10000.0)
    if acct_tot <= 0:
        acct_tot = 10000.0
    max_risk_usd = round(acct_tot * 0.01, 2)
    raw_shs = max_risk_usd / risk_sh
    cap_shs = (acct_tot * 0.15) / entry
    sized_shs = round(min(raw_shs, cap_shs), 2) if eligible else 0.0
    capped_note = " (15% cap)" if (eligible and raw_shs > cap_shs) else ""

    return {
        "entry": entry,
        "stop": stop,
        "stop_tier": stop_tier,
        "target": target,
        "target_label": target_lbl,
        "risk_per_share": risk_sh,
        "reward_per_share": reward_sh,
        "risk_pct": risk_pct,
        "reward_pct": reward_pct,
        "rr_ratio": rr_ratio,
        "status": status,
        "emoji": emoji,
        "verdict": verdict,
        "eligible": eligible,
        "ineligible_reasons": ineligible_reasons,
        "max_risk_usd": max_risk_usd,
        "sized_shares": sized_shs,
        "capped_note": capped_note,
    }


def _extract_symbol_bars(raw_hist: Any, symbol: str) -> list[dict[str, Any]]:
    if not raw_hist:
        return []
    if isinstance(raw_hist, list):
        return raw_hist
    if isinstance(raw_hist, dict):
        data = raw_hist.get("data", raw_hist)
        results = data.get("results", []) if isinstance(data, dict) else []
        if isinstance(results, list) and results:
            for item in results:
                if isinstance(item, dict) and str(item.get("symbol", "")).strip().upper() == symbol.strip().upper():
                    return list(item.get("bars", item.get("historicals", [])))
            first = results[0]
            if isinstance(first, dict) and _symbol_matches_dict(first, symbol):
                return list(first.get("bars", first.get("historicals", [])))
            return []
        if isinstance(data, dict):
            if not _symbol_matches_dict(data, symbol):
                return []
            for key in ("bars", "historicals"):
                if isinstance(data.get(key), list):
                    return list(data[key])
    return []


def _extract_symbol_fundamentals(raw_fund: Any, symbol: str) -> dict[str, Any] | None:
    if not isinstance(raw_fund, dict):
        return None
    data = raw_fund.get("data", raw_fund)
    results = data.get("results", []) if isinstance(data, dict) else []
    if isinstance(results, list) and results:
        for item in results:
            if isinstance(item, dict) and str(item.get("symbol", "")).strip().upper() == symbol.strip().upper():
                return item
        if isinstance(results[0], dict) and _symbol_matches_dict(results[0], symbol):
            return results[0]
        return None
    if isinstance(data, dict) and _symbol_matches_dict(data, symbol):
        return data
    return None


def _extract_symbol_l2(raw_l2: Any, symbol: str) -> dict[str, Any] | None:
    if not isinstance(raw_l2, dict):
        return None
    data = raw_l2.get("data", raw_l2)
    books = data.get("books", []) if isinstance(data, dict) else []
    if isinstance(books, list) and books:
        for b in books:
            if isinstance(b, dict) and str(b.get("symbol", "")).strip().upper() == symbol.strip().upper():
                return b
        if isinstance(books[0], dict) and _symbol_matches_dict(books[0], symbol):
            return books[0]
        return None
    if isinstance(data, dict) and _symbol_matches_dict(data, symbol):
        return data
    return None


def _extract_symbol_earnings(raw_earnings: Any, symbol: str) -> list[dict[str, Any]]:
    """Extracts symbol-isolated earnings records from raw Robinhood get_earnings_results output."""
    if not raw_earnings:
        return []
    rows: list[Any] = []
    if isinstance(raw_earnings, list):
        rows = raw_earnings
    elif isinstance(raw_earnings, dict):
        data = raw_earnings.get("data", raw_earnings)
        if isinstance(data, dict) and isinstance(data.get("results"), list):
            rows = data["results"]
    sym_up = (symbol or "").upper()
    filtered: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        r_sym = str(row.get("symbol", "")).upper()
        if r_sym and sym_up and r_sym != sym_up:
            continue
        filtered.append(row)
    return filtered


def _extract_account_info(raw_pos: Any, raw_port: Any, symbol: str) -> dict[str, float]:
    info = {"quantity": 0.0, "average_buy_price": 0.0, "buying_power": 0.0, "total_value": 0.0}
    if isinstance(raw_pos, dict):
        data = raw_pos.get("data", raw_pos)
        rows = data.get("positions", data.get("results", [])) if isinstance(data, dict) else []
        for p in rows:
            if isinstance(p, dict) and str(p.get("symbol", "")).upper() == symbol.upper():
                info["quantity"] = _to_f(p.get("quantity"))
                info["average_buy_price"] = _to_f(p.get("average_buy_price"))
                break
    if isinstance(raw_port, dict):
        data = raw_port.get("data", raw_port)
        if isinstance(data, dict):
            info["total_value"] = _to_f(data.get("total_value"))
            bp = data.get("buying_power")
            if isinstance(bp, dict):
                info["buying_power"] = _to_f(bp.get("buying_power"), _to_f(data.get("cash")))
            else:
                info["buying_power"] = _to_f(bp, _to_f(data.get("cash")))
    return info


def _extract_vix_and_weather(raw_idx: Any, qmap: dict[str, dict[str, Any]]) -> tuple[float | None, str]:
    vix = None
    if isinstance(raw_idx, dict):
        data = raw_idx.get("data", raw_idx)
        for q in data.get("quotes", []) if isinstance(data, dict) else []:
            if isinstance(q, dict) and str(q.get("symbol", "")).upper() == "VIX":
                vix = _to_f(q.get("value"), 0.0) or None
    xlk = qmap.get("XLK", {}).get("pct", 0.0)
    xlp = qmap.get("XLP", {}).get("pct", 0.0)
    tlt = qmap.get("TLT", {}).get("pct", 0.0)
    if vix is not None and vix > 25.0:
        return vix, "🔴 STORM ACTIVE (Flight-to-Safety)"
    if (xlp - xlk) >= 2.5 or (tlt > 0.25 and xlk < -0.5):
        return vix, "🟡 STORM CLOUDS (Early Rotation)"
    return vix, "🟢 SUNNY (Risk-On Tape)"


def _synthesize_period_tail(
    daily_bars: list[dict[str, Any]],
    period_bars: list[dict[str, Any]],
    live_price: float,
    period: str,
) -> list[dict[str, Any]]:
    """Appends accurate live in-progress Weekly or Monthly bar from completed Daily bars + live tick."""
    clean_d = [b for b in daily_bars if not b.get("interpolated")]
    clean_p = [b for b in period_bars if not b.get("interpolated")]
    if not clean_d or not clean_p:
        return clean_p
    last_p_date = str(clean_p[-1].get("begins_at", clean_p[-1].get("timestamp", "")))[:10]
    last_d_date = str(clean_d[-1].get("begins_at", clean_d[-1].get("timestamp", "")))[:10]
    if last_d_date <= last_p_date:
        return clean_p

    if period == "week":
        # Anchor Monday of the latest daily bar's week
        try:
            dt = datetime.fromisoformat(last_d_date)
            monday = dt.fromordinal(dt.toordinal() - dt.weekday()).strftime("%Y-%m-%d")
        except ValueError:
            monday = last_d_date
        if monday <= last_p_date:
            return clean_p
        tail = [b for b in clean_d if str(b.get("begins_at", b.get("timestamp", "")))[:10] >= monday]
        anchor = f"{monday}T00:00:00Z"
    else:
        month_start = f"{last_d_date[:7]}-01"
        if month_start <= last_p_date:
            return clean_p
        tail = [b for b in clean_d if str(b.get("begins_at", b.get("timestamp", "")))[:10] >= month_start]
        anchor = f"{month_start}T00:00:00Z"

    if not tail:
        return clean_p
    o_val = _to_f(tail[0].get("open_price", tail[0].get("open_value", tail[0].get("open"))))
    h_val = max(max(_to_f(x.get("high_price", x.get("high_value", x.get("high")))) for x in tail), live_price or o_val)
    l_val = min(min(_to_f(x.get("low_price", x.get("low_value", x.get("low")))) for x in tail), live_price or o_val)
    c_val = live_price if live_price > 0 else _to_f(tail[-1].get("close_price", tail[-1].get("close_value", tail[-1].get("close"))))
    v_val = sum(_to_f(x.get("volume")) for x in tail)
    return [
        *clean_p,
        {
            "begins_at": anchor,
            "open_price": f"{o_val:.6f}",
            "high_price": f"{h_val:.6f}",
            "low_price": f"{l_val:.6f}",
            "close_price": f"{c_val:.6f}",
            "volume": v_val,
            "is_live_incomplete": True,
        },
    ]


def _build_calendar_markers(
    catalyst_prediction: dict[str, Any] | None,
    as_of_date: str | None = None,
    explicit_markers: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Derives short, collision-safe vertical canvas event markers (FOMC, NFP, CPI, HEARING, EARN)."""
    from datetime import date as _date, timedelta as _td

    try:
        ref_d = _date.fromisoformat(str(as_of_date)[:10]) if as_of_date else _date.today()
    except ValueError:
        ref_d = _date.today()

    def _short_tag(ev_type: str, title: str) -> str:
        up_t = f"{ev_type} {title}".upper()
        for kw, tag in (
            ("FOMC", "FOMC"),
            ("FED", "FED"),
            ("NFP", "NFP"),
            ("PAYROLL", "NFP"),
            ("CORE PCE", "PCE"),
            ("PCE", "PCE"),
            ("CPI", "CPI"),
            ("PPI", "PPI"),
            ("JOLTS", "JOLTS"),
            ("ISM", "ISM"),
            ("OPEX", "OPEX"),
            ("HEARING", "HEARING"),
            ("SENATE", "HEARING"),
            ("HOUSE", "HEARING"),
            ("EX_DIV", "EX-DIV"),
            ("EX-DIV", "EX-DIV"),
            ("PEER_EARNINGS", "PEERS"),
            ("EARNINGS", "EARN"),
            ("CONFERENCE", "CONF"),
            ("PRODUCT", "LAUNCH"),
        ):
            if kw in up_t:
                return tag
        return (ev_type or "EVENT")[:7].upper()

    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    raw_items: list[dict[str, Any]] = []
    if isinstance(catalyst_prediction, dict):
        raw_items.extend(catalyst_prediction.get("events") or ())
    for m in explicit_markers or ():
        if isinstance(m, dict):
            raw_items.append(m)

    for ev in raw_items:
        ev_type = str(ev.get("type", "MACRO")).upper()
        title = str(ev.get("title", "")).strip()
        if not title:
            continue
        days_away = ev.get("days_away")
        date_str = str(ev.get("date") or "").strip()[:10]
        if not date_str:
            when_s = str(ev.get("when") or "").strip()[:10]
            if len(when_s) == 10 and when_s[4] == "-" and when_s[7] == "-":
                date_str = when_s
            elif isinstance(days_away, int):
                date_str = (ref_d + _td(days=days_away)).isoformat()
            else:
                date_str = ref_d.isoformat()
        if not isinstance(days_away, int):
            try:
                days_away = (_date.fromisoformat(date_str) - ref_d).days
            except ValueError:
                days_away = 0
        if days_away < -60 or days_away > 21:
            continue
        tag = str(ev.get("short_label") or _short_tag(ev_type, title))
        key = (date_str, tag)
        if key in seen:
            continue
        seen.add(key)
        tier = int(ev.get("tier", 2) or 2)
        scope = str(ev.get("scope", "MACRO")).upper()
        color = "#f43f5e" if tier == 1 else ("#f59e0b" if scope == "MACRO" else "#38bdf8")
        out.append(
            {
                "date": date_str,
                "days_away": days_away,
                "short_label": tag,
                "title": title,
                "scope": scope,
                "tier": tier,
                "color": color,
            }
        )
    out.sort(key=lambda x: (x["days_away"], x["tier"]))
    return out[:8]


class TradingChartCoordinator:
    """Protocol-driven MVVMC Coordinator with full Dependency Injection."""

    def __init__(
        self,
        data_provider: MarketDataProviderProtocol | None = None,
        pivot_extractor: SwingPivotExtractorProtocol | None = None,
        chart_detector: ChartPatternDetectorProtocol | None = None,
        candle_detector: CandlePatternDetectorProtocol | None = None,
        validator: PatternValidatorProtocol | None = None,
        viewmodel: TradingChartViewModelProtocol | None = None,
        html_renderer: ChartHtmlRendererProtocol | None = None,
        support_scorer: SupportLevelScorerProtocol | None = None,
        annotation_builder: ChartAnnotationBuilderProtocol | None = None,
        market_validator: TwelveFactorValidatorProtocol | None = None,
        checklist_evaluator: InvestmentChecklistEvaluatorProtocol | None = None,
        entry_signal_engine: EntrySignalEvaluatorProtocol | None = None,
        catalyst_predictor: CatalystPredictionProtocol | None = None,
        gap_scanner: OpenGapScannerProtocol | None = None,
        options_analyzer: OptionsTelemetryProtocol | None = None,
        surge_confidence_engine: SurgeConfidenceEvaluatorProtocol | None = None,
        market_drop_risk_engine: MarketDropRiskEvaluatorProtocol | None = None,
        business_health_engine: BusinessHealthXRayProtocol | None = None,
        chart_index_store: ChartIndexStoreProtocol | None = None,
    ) -> None:
        self._data = data_provider or RobinhoodMarketDataAdapter()
        self._pivots = pivot_extractor or ATRPivotExtractor()
        self._chart_detector = chart_detector or PriceChartPatternDetector(self._pivots)
        self._candle_detector = candle_detector or CandlestickPatternDetector()
        self._validator = validator or InstitutionalPatternValidator()
        self._viewmodel = viewmodel or TradingChartViewModel()
        self._html_renderer = html_renderer or ReusableHtmlChartRenderer()
        self._support_scorer = support_scorer or InstitutionalSupportLevelEngine()
        self._annotation_builder = annotation_builder or TradingViewAnnotationBuilder()
        self._market_validator = market_validator or TwelveFactorMarketValidator()
        self._checklist_evaluator = checklist_evaluator or FiveStageInvestmentChecklistEvaluator()
        self._entry_signal = entry_signal_engine or EntryExitSignalEngine()
        self._catalyst_predictor = catalyst_predictor or MicroMacroCatalystPredictor()
        self._gap_scanner = gap_scanner or TwelveMonthOpenGapScanner()
        self._options_analyzer = options_analyzer or LiveOptionsTelemetryAnalyzer()
        self._surge_confidence = surge_confidence_engine or ThreeLayerSurgeConfidenceEngine()
        self._market_drop_risk = market_drop_risk_engine or SevenPillarMarketDropRiskEngine()
        self._business_health = business_health_engine or BusinessHealthXRayEngine()
        self._chart_index = chart_index_store

    @property
    def catalog_counts(self) -> tuple[int, int, int]:
        c40 = len(self._chart_detector.supported_patterns)
        k30 = len(self._candle_detector.supported_patterns)
        return c40, k30, c40 + k30

    def run_scan_with_context(
        self, payload: dict[str, Any]
    ) -> tuple[TradingChartReport, dict[str, Any]]:
        symbol, as_of, live_price, market_value, all_series, l2_book = self._data.build_series_bundle(payload)
        macro_note = str(
            payload.get(
                "macro_gate_note",
                "Verify Tier-0 Weather Light & 72h Macro Calendar Gate before acting on any breakout.",
            )
        )

        validated_all: list[ValidatedPattern] = []
        for tf in (Timeframe.DAILY, Timeframe.WEEKLY, Timeframe.MONTHLY):
            series = all_series.get(tf)
            if not series or len(series.bars) < 4:
                continue
            swings = self._pivots.extract_swings(series, window=2)
            sr_levels = self._pivots.cluster_sr_levels(series, swings)

            candidates = []
            candidates.extend(self._chart_detector.detect(series, swings))
            candidates.extend(self._candle_detector.detect(series))

            for cand in candidates:
                validated_all.append(
                    self._validator.validate(cand, series, all_series, sr_levels, l2_book)
                )

        report = self._viewmodel.build_report(
            symbol=symbol,
            as_of=as_of,
            live_price=live_price,
            market_value=market_value,
            all_series=all_series,
            validated=validated_all,
            macro_gate_note=macro_note,
        )
        l2_history = RobinhoodMarketDataAdapter.parse_l2_history(
            payload.get("l2_history"), live_price, symbol=symbol
        )
        # Per-symbol open-L2 auto-cache fallback when market is closed/overnight
        cached_l2_raw = _sync_symbol_l2_cache(symbol, payload.get("l2_book"), payload.get("l2_cache_dir"))
        if cached_l2_raw is not None:
            cached_snap = RobinhoodMarketDataAdapter._parse_l2_book(cached_l2_raw, live_price, symbol=symbol)
            if cached_snap is not None and not any(
                s.effective_bid_levels > 0 or s.effective_ask_levels > 0 for s in l2_history
            ):
                l2_history = (*l2_history, cached_snap)
        live_l2_active = bool(
            l2_book and (l2_book.effective_bid_levels > 0 or l2_book.effective_ask_levels > 0)
        )
        last_open_l2 = next(
            (s for s in reversed(l2_history) if s.effective_bid_levels > 0 or s.effective_ask_levels > 0),
            None,
        )
        effective_l2 = l2_book if live_l2_active else (last_open_l2 or l2_book)
        effective_l2_history = (
            l2_history
            if live_l2_active
            else (tuple(s for s in l2_history if s is not last_open_l2) if last_open_l2 is not None else ())
        )
        norm_q = RobinhoodMarketDataAdapter._normalize_quote(payload.get("quote"), symbol=symbol) or {}
        norm_fund = RobinhoodMarketDataAdapter._normalize_fundamentals(payload.get("fundamentals"), symbol=symbol) or {}
        inside_bid = _to_f(payload.get("inside_bid"), _to_f(norm_q.get("bid_price")))
        inside_ask = _to_f(payload.get("inside_ask"), _to_f(norm_q.get("ask_price")))
        inside_quote_time = str(
            payload.get("inside_quote_time")
            or norm_q.get("venue_bid_time")
            or norm_q.get("venue_ask_time")
            or ""
        )
        intraday_ohlcv: list[OHLCVBar] = []
        for raw_b in payload.get("today_bars") or ():
            if isinstance(raw_b, OHLCVBar):
                intraday_ohlcv.append(raw_b)
            elif isinstance(raw_b, dict):
                parsed_b = RobinhoodMarketDataAdapter._parse_bar(raw_b)
                if parsed_b is not None:
                    intraday_ohlcv.append(parsed_b)

        support_levels = self._support_scorer.compute_support_levels(
            spot=live_price,
            l2_book=effective_l2,
            l2_history=effective_l2_history,
            daily=all_series.get(Timeframe.DAILY),
            weekly=all_series.get(Timeframe.WEEKLY),
            intraday_bars=tuple(intraday_ohlcv),
        )

        daily_limit = int(payload.get("daily_limit", 126))
        event_windows = payload.get("event_windows") or []
        earnings_results = _extract_symbol_earnings(payload.get("earnings_results"), symbol)
        tv_annotations: dict[str, dict[str, Any]] = {}
        tf_vis_limits = {
            Timeframe.DAILY: daily_limit,
            Timeframe.WEEKLY: 160,
            Timeframe.MONTHLY: 120,
        }
        for tf, v_lim in tf_vis_limits.items():
            s_tf = all_series.get(tf)
            if s_tf and s_tf.bars:
                bundle = self._annotation_builder.build_annotations(
                    series=s_tf,
                    visible_limit=v_lim,
                    spot=live_price,
                    support_levels=support_levels,
                    l2_book=effective_l2,
                    event_windows=event_windows if tf == Timeframe.DAILY else [],
                    earnings_results=earnings_results if tf == Timeframe.DAILY else [],
                )
                tv_annotations[tf.value] = bundle.to_dict()

        # Intraday Today (5m) TradingView annotations & automatic 70-pattern scan
        today_detections = payload.get("today_detections")
        if len(intraday_ohlcv) >= 10:
            today_series = build_timeframe_series(symbol, Timeframe.DAILY, intraday_ohlcv)
            today_bundle = self._annotation_builder.build_annotations(
                series=today_series,
                visible_limit=len(today_series.bars),
                spot=live_price,
                support_levels=support_levels,
                l2_book=l2_book,
                event_windows=[],
                earnings_results=[],
            )
            tv_annotations["Today"] = today_bundle.to_dict()
            if not today_detections:
                t_swings = self._pivots.extract_swings(today_series, window=2)
                t_sr = self._pivots.cluster_sr_levels(today_series, t_swings)
                t_cands = []
                t_cands.extend(self._chart_detector.detect(today_series, t_swings))
                t_cands.extend(self._candle_detector.detect(today_series))
                t_vals = [
                    self._validator.validate(tc, today_series, all_series, t_sr, l2_book)
                    for tc in t_cands
                ]
                t_vals.sort(key=lambda x: -x.validation.total_score)
                auto_today: list[dict[str, Any]] = []
                for tv in t_vals[:6]:
                    d_dict = tv.to_dict()
                    d_dict["timeframe"] = "Today"
                    auto_today.append(d_dict)
                today_detections = auto_today

        default_tf = str(payload.get("default_tf", "3M")).upper()
        if default_tf == "1D":
            default_tf = "3M"
        if default_tf not in ("TODAY", "1M", "3M", "6M", "2D", "1W"):
            default_tf = "3M"

        open_gaps = self._gap_scanner.scan(
            daily=all_series.get(Timeframe.DAILY),
            spot=live_price,
        )
        options_telemetry = self._options_analyzer.analyze(
            symbol=symbol,
            spot=live_price,
            options_scan=payload.get("options_scan"),
            options_flow=payload.get("options_flow"),
            option_horizons=payload.get("option_horizons") or payload.get("horizons"),
        )
        effective_options_flow = payload.get("options_flow")
        if not effective_options_flow and options_telemetry.get("market_validation_flow"):
            effective_options_flow = options_telemetry["market_validation_flow"]

        eval_ctx = {
            "symbol": symbol,
            "as_of": as_of,
            "live_price": live_price,
            "market_value": market_value,
            "change_pct": payload.get("change_pct"),
            "all_series": all_series,
            "l2_book": effective_l2,
            "support_levels": support_levels,
            "tv_annotations": tv_annotations,
            "earnings_results": earnings_results,
            "fundamentals": norm_fund,
            "macro_quotes": payload.get("macro_quotes") or {},
            "peers": payload.get("peers") or [],
            "vix": payload.get("vix"),
            "is_market": bool(payload.get("is_market", False)),
            "options_flow": effective_options_flow,
            "institutional_activity": payload.get("institutional_activity"),
            "corporate_events": payload.get("corporate_events") or [],
            "account": payload.get("account") or {},
            "report": report,
        }
        twelve_factor = self._market_validator.evaluate(eval_ctx)
        include_chk = bool(payload.get("include_investment_checklist", False))
        investment_checklist = self._checklist_evaluator.evaluate(eval_ctx) if include_chk else None
        rvol_info = _compute_rvol_info(all_series.get(Timeframe.DAILY), norm_fund)
        active_neckline = _compute_active_neckline(
            live_price, all_series.get(Timeframe.DAILY), report, twelve_factor, support_levels
        )
        catalyst_prediction = self._catalyst_predictor.evaluate(
            symbol=symbol,
            spot=live_price,
            macro_events=payload.get("macro_events"),
            micro_events=payload.get("micro_events"),
            earnings_results=earnings_results,
            fundamentals=norm_fund,
            l2_book=effective_l2,
            support_levels=support_levels,
            active_neckline=active_neckline,
            vix=payload.get("vix"),
            macro_quotes=payload.get("macro_quotes") or {},
            as_of_date=str(as_of)[:10] if as_of else None,
        )
        calendar_markers = _build_calendar_markers(
            catalyst_prediction,
            as_of_date=str(as_of)[:10] if as_of else None,
            explicit_markers=payload.get("calendar_markers"),
        )
        is_mkt_mode = bool(payload.get("is_market", False))
        is_spy_or_mkt = is_mkt_mode or symbol.upper() == "SPY"
        macro_gate_state_str = str(payload.get("macro_gate_state", "") or "")
        market_drop_risk = self._market_drop_risk.evaluate(
            macro_quotes=payload.get("macro_quotes") or {},
            vix=payload.get("vix"),
            ten_year_yield=payload.get("ten_year_yield"),
            fed_hike_odds_pct=payload.get("fed_hike_odds_pct"),
            spy_daily=all_series.get(Timeframe.DAILY) if is_spy_or_mkt else payload.get("spy_daily"),
            spy_rvol_info=rvol_info if is_spy_or_mkt else payload.get("spy_rvol_info"),
            macro_gate_state=macro_gate_state_str,
            catalyst_prediction=catalyst_prediction,
            spy_options_telemetry=options_telemetry if is_spy_or_mkt else payload.get("spy_options_telemetry"),
            liquidity_drain_active=bool(payload.get("liquidity_drain_active", False)),
            as_of=as_of,
        )

        big_formula = _compute_big_formula(
            payload,
            all_series.get(Timeframe.DAILY),
            report,
            rvol_info,
            macro_note,
            catalyst_prediction=catalyst_prediction,
        )
        risk_reward_box = _compute_risk_reward_box(
            live_price,
            active_neckline,
            support_levels,
            payload.get("account") or {},
            tv_annotations,
            fundamentals=norm_fund,
            inside_bid=inside_bid,
            inside_ask=inside_ask,
            macro_note=macro_note,
            rvol_info=rvol_info,
            rr_disqualified_reason=str(payload.get("rr_disqualified_reason", "") or ""),
            market_drop_risk=market_drop_risk,
            macro_gate_state=macro_gate_state_str,
        )
        now_et_raw = payload.get("now_et")
        now_et = None
        if isinstance(now_et_raw, datetime):
            now_et = now_et_raw
        elif isinstance(now_et_raw, str) and now_et_raw:
            try:
                now_et = datetime.fromisoformat(now_et_raw.replace("Z", "+00:00"))
            except ValueError:
                now_et = None
        entry_signal = self._entry_signal.evaluate(
            live_price=live_price,
            intraday_bars=tuple(intraday_ohlcv),
            rvol_info=rvol_info,
            support_levels=support_levels,
            active_neckline=active_neckline,
            risk_reward_box=risk_reward_box,
            now_et=now_et,
        )

        # Resolve aligned S1/S2/R1/R2 levels for Surge Confidence via shared institutional helper (matches View A & B 100%)
        sup_map = {s.tier.upper(): float(s.price) for s in support_levels}
        sc_s1 = sup_map.get("S1", round(live_price * 0.96, 2))
        sc_s2 = sup_map.get("S2", round(sc_s1 * 0.95, 2))
        sc_res = _select_resistance_levels(
            live_price,
            effective_l2,
            all_series.get(Timeframe.DAILY),
            all_series.get(Timeframe.WEEKLY),
            is_market=is_mkt_mode,
        )
        sc_r1 = round(float(sc_res[0]["price"]), 2) if sc_res else round(live_price * 1.04, 2)
        sc_neck = float((active_neckline or {}).get("price") or (risk_reward_box or {}).get("target") or 0.0)
        if len(sc_res) >= 2 and float(sc_res[1]["price"]) > sc_r1 * 1.004:
            sc_r2 = round(float(sc_res[1]["price"]), 2)
        elif sc_neck > sc_r1 * 1.012:
            sc_r2 = round(sc_neck, 2)
        else:
            sc_r2 = round(sc_r1 * (1.02 if is_mkt_mode else 1.05), 2)

        sc_in = dict(payload.get("surge_context") or {})
        if "live_change_pct" not in sc_in and payload.get("change_pct") is not None:
            sc_in["live_change_pct"] = payload.get("change_pct")

        surge_confidence = self._surge_confidence.evaluate(
            symbol=symbol,
            spot=live_price,
            r1=sc_r1,
            r2=sc_r2,
            s1=sc_s1,
            s2=sc_s2,
            daily=all_series.get(Timeframe.DAILY),
            weekly=all_series.get(Timeframe.WEEKLY),
            monthly=all_series.get(Timeframe.MONTHLY),
            rvol_info=rvol_info,
            l2_book=effective_l2,
            has_live_l2=live_l2_active,
            support_levels=support_levels,
            open_gaps=open_gaps,
            options_telemetry=options_telemetry,
            catalyst_prediction=catalyst_prediction,
            earnings_results=earnings_results,
            fundamentals=norm_fund,
            vix=payload.get("vix"),
            macro_quotes=payload.get("macro_quotes") or {},
            peers=payload.get("peers") or [],
            entry_signal=entry_signal,
            surge_context=sc_in,
            as_of=as_of,
        )

        symbol_financials = extract_symbol_financials(payload.get("financials"), symbol)
        business_health = self._business_health.evaluate(
            symbol=symbol,
            spot=live_price,
            fundamentals=norm_fund,
            financials=symbol_financials,
            earnings_results=earnings_results,
            health_context=payload.get("health_context") or {},
            macro_note=macro_note,
            is_market=is_mkt_mode,
        )

        ctx = {
            "all_series": all_series,
            "l2_book": l2_book,
            "l2_history": l2_history,
            "inside_bid": inside_bid,
            "inside_ask": inside_ask,
            "inside_quote_time": inside_quote_time,
            "support_levels": support_levels,
            "tv_annotations": tv_annotations,
            "twelve_factor": twelve_factor,
            "investment_checklist": investment_checklist,
            "include_investment_checklist": include_chk,
            "rvol_info": rvol_info,
            "active_neckline": active_neckline,
            "catalyst_prediction": catalyst_prediction,
            "open_gaps": open_gaps,
            "options_telemetry": options_telemetry,
            "calendar_markers": calendar_markers,
            "big_formula": big_formula,
            "risk_reward_box": risk_reward_box,
            "entry_signal": entry_signal,
            "surge_confidence": surge_confidence,
            "market_drop_risk": market_drop_risk,
            "business_health": business_health,
            "macro_gate_state": macro_gate_state_str,
            "default_tf": default_tf,
            "is_market": is_mkt_mode,
            "daily_limit": daily_limit,
            "change_pct": payload.get("change_pct", 0.0),
            "reg_close": payload.get("reg_close", live_price),
            "as_of_short": payload.get("as_of_short", as_of[:16]),
            "vix": payload.get("vix"),
            "weather_tag": payload.get("weather_tag", "Check Tier-0 Weather Light"),
            "account": payload.get("account", {}),
            "peers": payload.get("peers", []),
            "corporate_events": payload.get("corporate_events", []),
            "today_bars": payload.get("today_bars"),
            "today_detections": today_detections,
            "two_day_bars": payload.get("two_day_bars"),
            "horizons": payload.get("horizons") or options_telemetry.get("horizons") or None,
        }
        return report, ctx

    def run_scan(self, payload: dict[str, Any]) -> TradingChartReport:
        report, _ = self.run_scan_with_context(payload)
        return report

    def render_html(self, report: TradingChartReport, render_ctx: dict[str, Any]) -> str:
        return self._html_renderer.render(report, render_ctx)

    def record_rendered_chart(
        self,
        report: TradingChartReport,
        render_ctx: dict[str, Any],
        html_path: str | Path,
        note: str = "",
    ) -> str | None:
        """Records a rendered chart into ChartIndexStoreProtocol, updates chart_library_index.md, and returns the 1-line Quick Bar."""
        if self._chart_index is None:
            return None
        sc = render_ctx.get("surge_confidence") or {}
        self._chart_index.record_chart(
            symbol=report.symbol,
            html_path=html_path,
            as_of=str(render_ctx.get("as_of_short") or report.as_of[:16]),
            spot=report.live_price,
            change_pct=render_ctx.get("change_pct"),
            s1=sc.get("s1"),
            s2=sc.get("s2"),
            r1=sc.get("r1"),
            r2=sc.get("r2"),
            r1_prob=sc.get("r1_prob"),
            long_term_pct=sc.get("long_term_pct"),
            is_market=bool(render_ctx.get("is_market", False)),
            note=note,
        )
        self._chart_index.write_index_markdown()
        return self._chart_index.format_quick_links_bar()

    @staticmethod
    def format_markdown(report: TradingChartReport, max_rows: int = 18) -> str:
        mv_str = f"`${report.market_value:.2f}`" if report.market_value is not None else "`N/A`"
        lines = [
            f"### 📈 `tradingChart` 70-Pattern Scan — `{report.symbol}` (`{report.as_of}`)",
            f"* **Live Price:** `${report.live_price:.2f}` · **Wall St Market Value:** {mv_str}",
            f"* **Macro Safety Overlay:** {report.macro_gate_note}",
            "",
            "| Timeframe | Bars | Trend | RSI-14 | Confirmed | Forming | Failed | Invalidated |",
            "| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
        for tf_name, info in report.timeframe_summaries.items():
            cnt = info["counts"]
            rsi_s = f"`{info['rsi14']:.1f}`" if info["rsi14"] is not None else "`N/A`"
            lines.append(
                f"| `{tf_name}` | `{info['bar_count']}` | `{info['trend_direction']}` | {rsi_s} | "
                f"`{cnt['confirmed_breakout']}` | `{cnt['forming']}` | `{cnt['failed_breakout']}` | `{cnt['invalidated']}` |"
            )

        lines.extend(
            [
                "",
                "| Timeframe | Pattern Detected | Type & Bias | Lifecycle Status | Confidence | Trigger / Invalidation / Target | 5-Factor Validation Note |",
                "| :---: | :--- | :--- | :---: | :---: | :--- | :--- |",
            ]
        )
        if not report.detections:
            lines.append("| `All` | No qualifying pattern detected | — | — | `—` | — | Clean tape; no forced signals |")
        else:
            for item in report.detections[:max_rows]:
                c = item.candidate
                v = item.validation
                icon = _STATE_ICON[item.lifecycle_state]
                cap_tag = " *(Live)*" if item.is_live_incomplete_capped else ""
                lines.append(
                    f"| `{c.timeframe.value}` | **{c.name}** | `{c.kind.value}` · `{item.resolved_bias.value}` | "
                    f"{icon} `{item.lifecycle_state.value}`{cap_tag} | **`{v.total_score:.1f}/100`** | "
                    f"Trig `${c.breakout_level:.2f}` · Inv `${c.invalidation_level:.2f}` · Tgt `${c.target_price:.2f}` | "
                    f"Vol `{v.volume_ratio:.2f}x` · {v.l2_alignment_note} · {v.mtf_note} |"
                )
        return "\n".join(lines)


def _assemble_payload_from_cli(args: argparse.Namespace) -> dict[str, Any]:
    if args.input:
        return json.loads(Path(args.input).read_text(encoding="utf-8"))

    sym = (args.symbol or "UNKNOWN").upper()
    quotes_raw = _load_json_opt(args.quotes)
    qmap = _extract_quote_map(quotes_raw)
    sym_q = qmap.get(sym, {})
    fund = _extract_symbol_fundamentals(_load_json_opt(args.fundamentals), sym)
    l2 = _extract_symbol_l2(_load_json_opt(args.l2), sym)
    l2_history_raw: list[dict[str, Any]] = []
    for hp in [p.strip() for p in (getattr(args, "l2_history", "") or "").split(",") if p.strip()]:
        hist_item = _extract_symbol_l2(_load_json_opt(hp), sym)
        if hist_item:
            l2_history_raw.append(hist_item)
    idx_raw = _load_json_opt(args.index_quotes)
    earnings_raw = _extract_symbol_earnings(_load_json_opt(getattr(args, "earnings", None)), sym)
    acct = _extract_account_info(_load_json_opt(args.positions), _load_json_opt(args.portfolio), sym)

    daily_bars = _extract_symbol_bars(_load_json_opt(args.daily), sym)
    weekly_bars = _extract_symbol_bars(_load_json_opt(args.weekly), sym)
    monthly_bars = _extract_symbol_bars(_load_json_opt(args.monthly), sym)

    live_price = sym_q.get("cur", 0.0)
    reg_close = sym_q.get("reg", live_price)
    if live_price <= 0 and isinstance(idx_raw, dict):
        idata = idx_raw.get("data", idx_raw)
        for iq in idata.get("quotes", []) if isinstance(idata, dict) else []:
            if isinstance(iq, dict) and str(iq.get("symbol", "")).upper() == sym:
                live_price = _to_f(iq.get("value"))
                reg_close = live_price
                break

    # Append completed RTH session bar from fundamentals if daily_bars hasn't rolled yet
    if daily_bars and fund and fund.get("market_date"):
        m_date = str(fund["market_date"])[:10]
        last_d = str(daily_bars[-1].get("begins_at", daily_bars[-1].get("timestamp", "")))[:10]
        if m_date > last_d and _to_f(fund.get("open")) > 0 and reg_close > 0:
            daily_bars = [
                *daily_bars,
                {
                    "begins_at": f"{m_date}T00:00:00Z",
                    "open_price": str(fund["open"]),
                    "high_price": str(fund.get("high", max(_to_f(fund["open"]), reg_close))),
                    "low_price": str(fund.get("low", min(_to_f(fund["open"]), reg_close))),
                    "close_price": f"{reg_close:.6f}",
                    "volume": _to_f(fund.get("volume")),
                    "interpolated": False,
                    "is_live_incomplete": False,
                },
            ]

    weekly_bars = _synthesize_period_tail(daily_bars, weekly_bars, live_price, "week")
    monthly_bars = _synthesize_period_tail(daily_bars, monthly_bars, live_price, "month")

    vix_val, weather_tag = _extract_vix_and_weather(idx_raw, qmap)
    peer_syms = [p.strip().upper() for p in (args.peers or "").split(",") if p.strip()]
    peers = [
        {"symbol": ps, "price": qmap[ps]["cur"], "pct": qmap[ps]["pct"]}
        for ps in peer_syms
        if ps in qmap
    ]

    market_value = None
    if fund:
        mc = _to_f(fund.get("market_cap"))
        shs = _to_f(fund.get("shares_outstanding"))
        if mc > 0 and shs > 0:
            market_value = mc / shs

    as_of = sym_q.get("ts") or datetime.now(timezone.utc).isoformat()
    macro_note = args.macro_note or (
        f"{weather_tag}" + (f" (VIX {vix_val:.2f})" if vix_val is not None else "") +
        " · Verify 72h Tier-1 Macro/Earnings Calendar before execution."
    )

    return {
        "symbol": sym,
        "as_of": as_of,
        "as_of_short": str(as_of)[:16].replace("T", " "),
        "live_price": live_price,
        "reg_close": reg_close,
        "change_pct": sym_q.get("pct", 0.0),
        "market_value": market_value,
        "daily": daily_bars,
        "weekly": weekly_bars,
        "monthly": monthly_bars,
        "l2_book": l2,
        "l2_history": l2_history_raw,
        "inside_bid": sym_q.get("bid_price", 0.0),
        "inside_ask": sym_q.get("ask_price", 0.0),
        "inside_quote_time": sym_q.get("bid_time") or sym_q.get("ask_time") or "",
        "earnings_results": earnings_raw,
        "fundamentals": fund or {},
        "macro_quotes": {k: {"cur": v["cur"], "pct": v["pct"]} for k, v in qmap.items()},
        "vix": vix_val,
        "ten_year_yield": getattr(args, "ten_year_yield", None),
        "fed_hike_odds_pct": getattr(args, "fed_hike_odds", None),
        "macro_gate_state": getattr(args, "macro_gate_state", "") or "",
        "weather_tag": weather_tag,
        "macro_gate_note": macro_note,
        "account": acct,
        "peers": peers,
        "is_market": bool(getattr(args, "market", False)),
        "include_investment_checklist": bool(getattr(args, "checklist", False)),
        "daily_limit": int(getattr(args, "daily_limit", 126)),
        "default_tf": str(getattr(args, "default_tf", "3M")).upper(),
        "l2_cache_dir": str(Path(args.l2).parent / "l2_cache") if getattr(args, "l2", None) else None,
        "surge_context": _load_json_opt(getattr(args, "surge_context", None)) or {},
    }


def main(argv: list[str] | None = None) -> int:
    t0 = time.perf_counter()
    parser = argparse.ArgumentParser(description="Fast 1-Command tradingChart 70-Pattern Engine & HTML Renderer.")
    parser.add_argument("--input", help="Pre-assembled JSON bundle path (legacy/direct mode).")
    parser.add_argument("--symbol", help="Target ticker symbol for direct Robinhood MCP file mode.")
    parser.add_argument("--daily", help="Raw Robinhood get_equity_historicals (day) JSON path.")
    parser.add_argument("--weekly", help="Raw Robinhood get_equity_historicals (week) JSON path.")
    parser.add_argument("--monthly", help="Raw Robinhood get_equity_historicals (month) JSON path.")
    parser.add_argument("--daily-limit", type=int, default=126, help="Visible daily candle count cap (default 126 = 6 Months max).")
    parser.add_argument("--default-tf", default="3M", choices=("TODAY", "1M", "3M", "6M", "2D", "1D", "1W"), help="Initial active timeframe tab (default 3M; <=6M trading candle standard).")
    parser.add_argument("--quotes", help="Raw Robinhood get_equity_quotes JSON path.")
    parser.add_argument("--l2", help="Raw Robinhood get_equity_price_book JSON path.")
    parser.add_argument("--l2-history", default="", help="Comma-separated prior L2 JSON snapshot paths for liquidity-over-time scoring.")
    parser.add_argument("--fundamentals", help="Raw Robinhood get_equity_fundamentals JSON path.")
    parser.add_argument("--earnings", help="Raw Robinhood get_earnings_results JSON path for dynamic ticker-only event boxes.")
    parser.add_argument("--positions", help="Raw Robinhood get_equity_positions JSON path.")
    parser.add_argument("--portfolio", help="Raw Robinhood get_portfolio JSON path.")
    parser.add_argument("--index-quotes", help="Raw Robinhood get_index_quotes JSON path.")
    parser.add_argument("--peers", default="", help="Comma-separated peer ticker symbols.")
    parser.add_argument("--macro-note", default="", help="Optional custom Tier-0 macro/calendar banner note.")
    parser.add_argument("--ten-year-yield", type=float, default=None, help="Optional live 10-Year Treasury Yield (%) for Drop Risk & Big Formula.")
    parser.add_argument("--fed-hike-odds", type=float, default=None, help="Optional CME FedWatch hike odds (%) for Drop Risk evaluation.")
    parser.add_argument("--macro-gate-state", default="", help="Optional Macro Calendar Gate state (CLEAR, CAUTION, PRE-EVENT, DAY-OF).")
    parser.add_argument("--surge-context", help="Optional JSON path with Business Power, Contracts, Supply, Overhang, Spark, and Short Interest inputs for Surge Confidence.")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    parser.add_argument("--output", help="Optional path to save Markdown/JSON scan report.")
    parser.add_argument("--html-out", help="Optional path to render reusable 8/8 validated HTML5 chart.")
    parser.add_argument("--chart-index-dir", help="Optional artifact directory to auto-update chart_library_index.md and emit the 1-line Quick Chart Bar.")
    parser.add_argument("--market", action="store_true", help="Enable Broad Market (Breadth/Credit/VIX/Rotation) mode.")
    parser.add_argument("--checklist", action="store_true", help="On-Demand Only: Run and render the 5-Stage Stock Investment & Profit-Taking Checklist.")
    parser.add_argument("--validate", action="store_true", help="Automatically run validate_chart_contract.py on --html-out.")
    args = parser.parse_args(argv)

    if not args.input and not args.symbol:
        parser.error("Provide either --input <bundle.json> or --symbol <TICKER> with MCP JSON files.")

    payload = _assemble_payload_from_cli(args)
    idx_dir = getattr(args, "chart_index_dir", None) or (str(Path(args.html_out).resolve().parent) if args.html_out else None)
    idx_store = JsonlChartIndexStore(idx_dir) if idx_dir else None
    coord = TradingChartCoordinator(chart_index_store=idx_store)
    report, ctx = coord.run_scan_with_context(payload)

    if args.html_out:
        html_str = coord.render_html(report, ctx)
        Path(args.html_out).write_text(html_str, encoding="utf-8")
        quick_bar = coord.record_rendered_chart(report, ctx, args.html_out)
        if quick_bar:
            print(quick_bar, file=sys.stderr)

    out = (
        json.dumps(report.to_dict(), indent=2)
        if args.format == "json"
        else coord.format_markdown(report)
    )
    if args.output:
        Path(args.output).write_text(out, encoding="utf-8")
    else:
        print(out)

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    print(f"\n⚡ Engine + Renderer runtime: {elapsed_ms:.1f} ms", file=sys.stderr)

    if args.html_out and args.validate and _VALIDATOR_SCRIPT.exists():
        cmd = [sys.executable, str(_VALIDATOR_SCRIPT), args.html_out, report.symbol]
        if args.market:
            cmd.append("--market")
        if args.peers:
            cmd.extend(["--peers", args.peers])
        proc = subprocess.run(cmd, check=False)
        return proc.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
