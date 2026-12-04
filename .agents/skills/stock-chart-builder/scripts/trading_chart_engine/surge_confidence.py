"""3-Layer Surge Confidence Engine & Self-Calibrating Prediction Ledger.

Combines:
  Layer 1 — Tape & Timing Fuel (0–100):
    V (RVOL & 5D Footprint), L (L2 Bid/Ask Runway), O (Options Flow/IV),
    S (Support Hold & 12M Gaps), W (Market Weather & Peers),
    K (Near-Term "Why NOW?" Spark / Catalyst), Q (Short Interest & Squeeze Fuel).

  Layer 2 — Business Power (0–100):
    E1 (Earnings Quality & Margins), G1 (Business Growth & Guidance),
    F1 (Future Requirement / Secular Need), C1 (Signed Contracts & Backlog vs. Unconfirmed Permits),
    V1 (Valuation Headroom & "Already Priced In" Stretch).

  Layer 3 — Reality Brakes, Honest Caps & Data Trust:
    Hidden Share Supply (ATM Dilution / Debt / Insiders vs. Buybacks),
    Gov / Legal / Scandal / Competitor Overhang, Overstretched Price Exhaustion,
    72h Tier-1 Event & Flight-to-Safety Storm Caps,
    Data Trust / Session Freshness Audit + Self-Calibrating Hit-Rate Ledger.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import L2OrderBookSnapshot, SupportLevelAssessment, TimeframeSeries


def _to_f(val: Any, default: float | None = None) -> float | None:
    if val in (None, "", "N/A"):
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _status_from_ratio(score: float, max_pts: float) -> str:
    if max_pts <= 0:
        return "NA"
    ratio = score / max_pts
    if ratio >= 0.70:
        return "PASS"
    if ratio >= 0.45:
        return "WARNING"
    return "FAIL"


class JsonlSurgeCalibrationStore:
    """Implements SurgeCalibrationStoreProtocol with append/update JSONL hit-rate tracking."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    def _read_all(self) -> list[dict[str, Any]]:
        if not self._path.exists():
            return []
        rows: list[dict[str, Any]] = []
        try:
            for line in self._path.read_text(encoding="utf-8").splitlines():
                s = line.strip()
                if not s:
                    continue
                try:
                    item = json.loads(s)
                    if isinstance(item, dict):
                        rows.append(item)
                except json.JSONDecodeError:
                    continue
        except OSError:
            return []
        return rows

    def _write_all(self, rows: list[dict[str, Any]]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = "\n".join(json.dumps(r, sort_keys=True) for r in rows) + ("\n" if rows else "")
        self._path.write_text(payload, encoding="utf-8")

    def record_prediction(self, prediction: dict[str, Any]) -> None:
        rows = self._read_all()
        rec = dict(prediction)
        rec["symbol"] = str(rec.get("symbol", "")).strip().upper()
        if not rec.get("prediction_id"):
            ts = str(rec.get("as_of") or datetime.now(timezone.utc).isoformat())
            rec["prediction_id"] = f"{rec['symbol']}_{ts}"
        rec.setdefault("resolved", False)
        # Avoid duplicate IDs
        rows = [r for r in rows if r.get("prediction_id") != rec["prediction_id"]]
        rows.append(rec)
        self._write_all(rows)

    def record_outcome(
        self,
        prediction_id: str,
        *,
        hit_r1: bool,
        hit_r2: bool,
        broke_s2: bool,
        realized_high: float | None = None,
        realized_low: float | None = None,
        evaluated_at: str = "",
    ) -> bool:
        rows = self._read_all()
        updated = False
        for row in rows:
            if row.get("prediction_id") == prediction_id:
                row["resolved"] = True
                row["hit_r1"] = bool(hit_r1)
                row["hit_r2"] = bool(hit_r2)
                row["broke_s2"] = bool(broke_s2)
                if realized_high is not None:
                    row["realized_high"] = round(float(realized_high), 4)
                if realized_low is not None:
                    row["realized_low"] = round(float(realized_low), 4)
                row["evaluated_at"] = evaluated_at or datetime.now(timezone.utc).isoformat()
                updated = True
                break
        if updated:
            self._write_all(rows)
        return updated

    def summarize_calibration(self, symbol: str | None = None) -> dict[str, Any]:
        rows = self._read_all()
        sym_up = str(symbol or "").strip().upper()
        if sym_up:
            rows = [r for r in rows if str(r.get("symbol", "")).strip().upper() == sym_up]

        resolved = [r for r in rows if r.get("resolved")]
        buckets = {
            "0-35%": {"count": 0, "hits": 0, "avg_pred": 0.0, "_sum_p": 0.0},
            "35-55%": {"count": 0, "hits": 0, "avg_pred": 0.0, "_sum_p": 0.0},
            "55-70%": {"count": 0, "hits": 0, "avg_pred": 0.0, "_sum_p": 0.0},
            "70%+": {"count": 0, "hits": 0, "avg_pred": 0.0, "_sum_p": 0.0},
        }
        brier_sum = 0.0
        r1_hits = 0
        for r in resolved:
            p_r1 = float(_to_f(r.get("r1_prob"), 50.0) or 50.0)
            y_r1 = 1.0 if r.get("hit_r1") else 0.0
            r1_hits += int(y_r1)
            brier_sum += ((p_r1 / 100.0) - y_r1) ** 2
            if p_r1 < 35.0:
                bk = "0-35%"
            elif p_r1 < 55.0:
                bk = "35-55%"
            elif p_r1 < 70.0:
                bk = "55-70%"
            else:
                bk = "70%+"
            buckets[bk]["count"] += 1
            buckets[bk]["hits"] += int(y_r1)
            buckets[bk]["_sum_p"] += p_r1

        clean_buckets: dict[str, dict[str, Any]] = {}
        for k, v in buckets.items():
            cnt = v["count"]
            clean_buckets[k] = {
                "count": cnt,
                "hit_rate_pct": round((v["hits"] / cnt) * 100.0, 1) if cnt > 0 else None,
                "avg_predicted_pct": round(v["_sum_p"] / cnt, 1) if cnt > 0 else None,
            }

        n_res = len(resolved)
        brier = round(brier_sum / n_res, 4) if n_res > 0 else None
        hit_rate = round((r1_hits / n_res) * 100.0, 1) if n_res > 0 else None
        if n_res == 0:
            label = "Unverified (0 closed calls — start logging)"
        elif brier is not None and brier <= 0.18:
            label = f"Well-Calibrated ({n_res} calls · {hit_rate:.0f}% R1 hit · Brier {brier:.3f})"
        elif brier is not None and brier <= 0.25:
            label = f"Fair Calibration ({n_res} calls · {hit_rate:.0f}% R1 hit · Brier {brier:.3f})"
        else:
            label = f"Needs Tuning ({n_res} calls · {hit_rate:.0f}% R1 hit · Brier {brier:.3f})"

        return {
            "symbol": sym_up or "ALL",
            "total_logged": len(rows),
            "resolved_count": n_res,
            "r1_hit_rate_pct": hit_rate,
            "brier_score": brier,
            "buckets": clean_buckets,
            "summary_label": label,
        }


class ThreeLayerSurgeConfidenceEngine:
    """Implements SurgeConfidenceEvaluatorProtocol with complete 3-layer transparency."""

    def __init__(self, calibration_store: Any | None = None) -> None:
        self._calibration_store = calibration_store

    def evaluate(
        self,
        *,
        symbol: str,
        spot: float,
        r1: float,
        r2: float,
        s1: float,
        s2: float,
        daily: TimeframeSeries | None = None,
        weekly: TimeframeSeries | None = None,
        monthly: TimeframeSeries | None = None,
        rvol_info: dict[str, Any] | None = None,
        l2_book: L2OrderBookSnapshot | None = None,
        has_live_l2: bool = False,
        support_levels: tuple[SupportLevelAssessment, ...] = (),
        open_gaps: dict[str, Any] | None = None,
        options_telemetry: dict[str, Any] | None = None,
        catalyst_prediction: dict[str, Any] | None = None,
        earnings_results: list[dict[str, Any]] | None = None,
        fundamentals: dict[str, Any] | None = None,
        vix: float | None = None,
        macro_quotes: dict[str, Any] | None = None,
        peers: list[dict[str, Any]] | None = None,
        entry_signal: dict[str, Any] | None = None,
        surge_context: dict[str, Any] | None = None,
        as_of: str = "",
    ) -> dict[str, Any]:
        sym = str(symbol or "UNKNOWN").strip().upper()
        spot_v = max(float(spot or 0.0), 0.01)
        r1_v = float(r1) if r1 and r1 > spot_v else round(spot_v * 1.04, 2)
        r2_v = float(r2) if r2 and r2 > r1_v else round(r1_v * 1.05, 2)
        s1_v = float(s1) if s1 and s1 > 0 else round(spot_v * 0.96, 2)
        s2_v = float(s2) if s2 and s2 > 0 else round(s1_v * 0.95, 2)

        sc = dict(surge_context or {})
        rvol_d = dict(rvol_info or {})
        gaps_d = dict(open_gaps or {})
        opt_d = dict(options_telemetry or {})
        cat_d = dict(catalyst_prediction or {})
        fund_d = dict(fundamentals or {})
        mq_d = dict(macro_quotes or {})
        es_d = dict(entry_signal or {})
        earn_list = list(earnings_results or [])
        peers_list = list(peers or [])

        live_inputs = 0
        total_inputs = 12  # 7 Tape + 5 Business pillars

        # =====================================================================
        # LAYER 1: TAPE & TIMING FUEL (0–100, normalized over available pillars)
        # =====================================================================
        tape_pillars: list[dict[str, Any]] = []

        # 1. V — RVOL & 5D Institutional Footprint (0–22)
        rvol_val = _to_f(rvol_d.get("rvol"))
        if rvol_val is not None:
            live_inputs += 1
            if "is_green" in rvol_d:
                is_grn = bool(rvol_d.get("is_green"))
            else:
                dir_str = str(rvol_d.get("direction", "")).strip().upper()
                if dir_str == "SELL":
                    is_grn = False
                elif dir_str == "BUY":
                    is_grn = True
                else:
                    l5 = rvol_d.get("last_5d") or []
                    is_grn = bool(l5[-1].get("is_green", True)) if l5 and isinstance(l5[-1], dict) else True
            fp_code = str(rvol_d.get("footprint_code", "QUIET_MIXED"))
            if is_grn:
                if rvol_val >= 1.50:
                    v_pts = 20.0
                elif rvol_val >= 1.10:
                    v_pts = 16.0
                elif rvol_val >= 0.85:
                    v_pts = 13.0
                else:
                    v_pts = 11.0
            else:
                if rvol_val >= 1.50:
                    v_pts = 2.0
                elif rvol_val >= 1.05:
                    v_pts = 5.0
                else:
                    v_pts = 8.0
            if fp_code == "ACCUMULATION":
                v_pts += 2.0
            elif fp_code == "DISTRIBUTION":
                v_pts -= 2.0
            elif fp_code == "DAY1_SURGE_DAY2_FLOAT":
                v_pts += 0.5
            # Penalize live gap-down stress if pre-market/live session is down >= 3%
            live_chg = _to_f(sc.get("live_change_pct"))
            if live_chg is not None and live_chg <= -3.0:
                v_pts -= 2.0
            v_pts = _clamp(v_pts, 0.0, 22.0)
            v_dir = "Green" if is_grn else "Red SELL"
            tape_pillars.append(
                {
                    "code": "V",
                    "name": "RVOL & 5D Footprint",
                    "score": round(v_pts, 1),
                    "max": 22.0,
                    "available": True,
                    "status": _status_from_ratio(v_pts, 22.0),
                    "metric": f"{rvol_val:.2f}x ({v_dir})",
                    "detail": f"{v_dir} {rvol_val:.2f}x RVOL · {rvol_d.get('footprint_label', fp_code)}",
                }
            )
        else:
            tape_pillars.append(
                {
                    "code": "V",
                    "name": "RVOL & 5D Footprint",
                    "score": None,
                    "max": 22.0,
                    "available": False,
                    "status": "NA",
                    "metric": "N/A",
                    "detail": "No daily RVOL feed available.",
                }
            )

        # 2. L — L2 Bid Floor vs. Overhead Ask Wall Runway (0–18)
        has_any_l2 = bool(
            l2_book and (l2_book.effective_bid_levels > 0 or l2_book.effective_ask_levels > 0)
        )
        if has_any_l2 and l2_book is not None:
            if has_live_l2:
                live_inputs += 1
            ratio = float(l2_book.bid_ask_ratio)
            if ratio >= 1.50:
                l_pts = 17.0
            elif ratio >= 1.15:
                l_pts = 14.0
            elif ratio >= 0.85:
                l_pts = 10.0
            elif ratio >= 0.60:
                l_pts = 6.0
            else:
                l_pts = 2.5
            # Open runway bonus if R1 is at least 4% away without immediate ask wall choke
            r1_room_pct = ((r1_v - spot_v) / spot_v) * 100.0
            if r1_room_pct >= 4.0 and ratio >= 1.0:
                l_pts += 1.0
            if not has_live_l2:
                # Dampen stale last-open L2 toward neutral
                l_pts = (l_pts * 0.65) + (9.0 * 0.35)
            l_pts = _clamp(l_pts, 0.0, 18.0)
            l_src = "Live L2" if has_live_l2 else "Last-Open L2"
            tape_pillars.append(
                {
                    "code": "L",
                    "name": "L2 Book & Runway",
                    "score": round(l_pts, 1),
                    "max": 18.0,
                    "available": True,
                    "status": _status_from_ratio(l_pts, 18.0),
                    "metric": f"{ratio:.2f}x ({l_src})",
                    "detail": f"{l_src} ±15% Bid/Ask {ratio:.2f}x · R1 ${r1_v:.2f} (+{r1_room_pct:.1f}%)",
                }
            )
        else:
            tape_pillars.append(
                {
                    "code": "L",
                    "name": "L2 Book & Runway",
                    "score": None,
                    "max": 18.0,
                    "available": False,
                    "status": "NA",
                    "metric": "Closed/N/A",
                    "detail": "Order book closed or unavailable; excluded from numerator.",
                }
            )

        # 3. O — Options Flow & IV Structure (0–14)
        mv_flow = opt_d.get("market_validation_flow") if isinstance(opt_d.get("market_validation_flow"), dict) else {}
        pcr = _to_f(
            opt_d.get("put_call_ratio")
            if opt_d.get("put_call_ratio") is not None
            else (
                opt_d.get("put_call_vol_ratio")
                if opt_d.get("put_call_vol_ratio") is not None
                else (
                    opt_d.get("put_call_oi_ratio")
                    if opt_d.get("put_call_oi_ratio") is not None
                    else mv_flow.get("put_call_ratio")
                )
            )
        )
        inv_iv = bool(opt_d.get("inverted_term_structure", False))
        if opt_d.get("has_live_data") or pcr is not None:
            live_inputs += 1
            if pcr is not None:
                if pcr <= 0.70:
                    o_pts = 13.0
                elif pcr <= 0.95:
                    o_pts = 10.5
                elif pcr <= 1.20:
                    o_pts = 7.0
                else:
                    o_pts = 3.5
            else:
                o_pts = 8.0
            if inv_iv:
                o_pts -= 3.0
            o_pts = _clamp(o_pts, 0.0, 14.0)
            pcr_s = f"P/C {pcr:.2f}" if pcr is not None else "Live IV"
            inv_s = " · Inverted IV ⚠️" if inv_iv else " · Contango ✅"
            tape_pillars.append(
                {
                    "code": "O",
                    "name": "Options Flow & IV",
                    "score": round(o_pts, 1),
                    "max": 14.0,
                    "available": True,
                    "status": _status_from_ratio(o_pts, 14.0),
                    "metric": f"{pcr_s}{' (Inv)' if inv_iv else ''}",
                    "detail": f"{pcr_s}{inv_s}",
                }
            )
        else:
            tape_pillars.append(
                {
                    "code": "O",
                    "name": "Options Flow & IV",
                    "score": None,
                    "max": 14.0,
                    "available": False,
                    "status": "NA",
                    "metric": "N/A",
                    "detail": "Live options telemetry not provided.",
                }
            )

        # 4. S — Support Hold & 12M Open Gap Magnets (0–14)
        live_inputs += 1
        sup_by_tier = {s.tier.upper(): s for s in support_levels}
        s1_obj = sup_by_tier.get("S1")
        s1_comp = float(s1_obj.to_dict().get("composite_score", 60.0)) if s1_obj else 60.0
        if spot_v >= s1_v:
            s_pts = 11.5 + (1.5 if s1_comp >= 65.0 else 0.0)
            hold_txt = f"Above S1 ${s1_v:.2f}"
        elif spot_v >= s2_v:
            s_pts = 7.5
            hold_txt = f"Inside Hold Zone (${s2_v:.2f}–${s1_v:.2f})"
        else:
            s_pts = 2.0
            hold_txt = f"Below S2 ${s2_v:.2f}"

        lower_gaps = list(gaps_d.get("lower_gaps") or [])
        upper_gaps = list(gaps_d.get("upper_gaps") or [])
        near_lower_gap = any(
            0.0 < ((spot_v - float(g.get("high", 0.0))) / spot_v) <= 0.14 for g in lower_gaps if isinstance(g, dict)
        )
        near_upper_gap = any(
            0.0 < ((float(g.get("low", 0.0)) - spot_v) / spot_v) <= 0.14 for g in upper_gaps if isinstance(g, dict)
        )
        gap_note = ""
        if near_lower_gap:
            s_pts -= 3.0
            gap_note = " · Lower Gap Magnet ⚠️"
        if near_upper_gap:
            s_pts += 1.5
            gap_note += " · Upper Gap Magnet 🧲"
        s_pts = _clamp(s_pts, 0.0, 14.0)
        tape_pillars.append(
            {
                "code": "S",
                "name": "Support Hold & Gaps",
                "score": round(s_pts, 1),
                "max": 14.0,
                "available": True,
                "status": _status_from_ratio(s_pts, 14.0),
                "metric": hold_txt,
                "detail": f"{hold_txt} (S1 score {s1_comp:.0f}/100){gap_note}",
            }
        )

        # 5. W — Market Weather & Peer Sympathy (0–14)
        xlk_pct = _to_f((mq_d.get("XLK") or {}).get("pct"), None)
        xlp_pct = _to_f((mq_d.get("XLP") or {}).get("pct"), None)
        tlt_pct = _to_f((mq_d.get("TLT") or {}).get("pct"), None)
        vix_val = _to_f(vix, None)
        is_full_storm = bool(vix_val is not None and vix_val > 25.0)
        is_storm_clouds = bool(
            (xlp_pct is not None and xlk_pct is not None and (xlp_pct - xlk_pct) >= 2.5)
            or (tlt_pct is not None and xlk_pct is not None and tlt_pct > 0.25 and xlk_pct < -0.5)
            or (vix_val is not None and 20.0 <= vix_val <= 25.0)
        )
        is_tech_lag = bool(
            (vix_val is not None and 18.0 <= vix_val < 20.0)
            or (xlk_pct is not None and xlp_pct is not None and xlk_pct <= -0.5 and xlp_pct >= 0.3)
        )
        if vix_val is not None or xlk_pct is not None or peers_list:
            live_inputs += 1
            peer_pcts = [float(_to_f(p.get("pct"), 0.0) or 0.0) for p in peers_list if isinstance(p, dict)]
            avg_peer = (sum(peer_pcts) / len(peer_pcts)) if peer_pcts else 0.0
            if is_full_storm:
                w_pts = 1.5
                w_lbl = f"Storm Active (VIX {vix_val:.1f})"
            elif is_storm_clouds:
                w_pts = 5.5
                w_lbl = f"Storm Clouds (VIX {vix_val:.1f})" if vix_val is not None else "Storm Clouds"
            elif is_tech_lag or (peer_pcts and avg_peer <= -2.0):
                w_pts = 8.0
                w_lbl = f"Mixed / Tech Lag (VIX {vix_val:.1f})" if vix_val is not None else "Mixed / Tech Lag"
            else:
                w_pts = 11.5
                w_lbl = f"Sunny/Calm (VIX {vix_val:.1f})" if vix_val is not None else "Risk-On Tape"
            if peer_pcts:
                if avg_peer >= 1.5:
                    w_pts += 2.5
                elif avg_peer <= -3.0:
                    w_pts -= 3.5
                elif avg_peer <= -1.5:
                    w_pts -= 2.0
            w_pts = _clamp(w_pts, 0.0, 14.0)
            peer_note = f"avg peers {avg_peer:+.1f}%" if peer_pcts else "0 peers"
            tape_pillars.append(
                {
                    "code": "W",
                    "name": "Weather & Peers",
                    "score": round(w_pts, 1),
                    "max": 14.0,
                    "available": True,
                    "status": _status_from_ratio(w_pts, 14.0),
                    "metric": w_lbl,
                    "detail": f"{w_lbl} · {len(peers_list)} peer(s) ({peer_note})",
                }
            )
        else:
            tape_pillars.append(
                {
                    "code": "W",
                    "name": "Weather & Peers",
                    "score": None,
                    "max": 14.0,
                    "available": False,
                    "status": "NA",
                    "metric": "N/A",
                    "detail": "Live VIX/macro quotes unavailable.",
                }
            )

        # 6. K — Near-Term "Why NOW?" Spark / Catalyst (0–10) [Missing Point #4]
        spark_cfg = dict(sc.get("spark") or {})
        cat_events = list(cat_d.get("events") or [])
        tier1_72h = False
        for ev in cat_events:
            if not isinstance(ev, dict):
                continue
            d_away = ev.get("days_away")
            tier = int(ev.get("tier", 2) or 2)
            if tier == 1 and isinstance(d_away, int) and -1 <= d_away <= 3:
                tier1_72h = True
        if sc.get("tier1_event_within_72h"):
            tier1_72h = True

        spark_kind = str(spark_cfg.get("status", "")).strip().lower()
        spark_title = str(spark_cfg.get("title", "")).strip()
        if spark_kind in ("bullish_catalyst", "strong_spark", "runup"):
            live_inputs += 1
            k_pts = 9.0
            k_lbl = spark_title or "Bullish Near-Term Spark"
            k_avail = True
        elif spark_kind in ("mixed", "two_sided", "watch"):
            live_inputs += 1
            k_pts = 5.5
            k_lbl = spark_title or "Two-Sided Near-Term Catalyst"
            k_avail = True
        elif spark_kind in ("none", "dead_money"):
            live_inputs += 1
            k_pts = 4.0
            k_lbl = spark_title or "No Near-Term Spark (Drift Risk)"
            k_avail = True
        elif spark_kind in ("negative_overhang", "hostile"):
            live_inputs += 1
            k_pts = 1.5
            k_lbl = spark_title or "Hostile Near-Term Overhang"
            k_avail = True
        elif cat_events:
            live_inputs += 1
            risk_lvl = str(cat_d.get("risk_level", "NORMAL")).upper()
            bias_col = str(cat_d.get("bias_color", "amber")).lower()
            if bias_col == "emerald":
                k_pts = 8.0
                k_lbl = "Bullish Catalyst Active"
            elif risk_lvl == "HIGH" or bias_col == "rose":
                k_pts = 2.5
                k_lbl = "High-Risk Binary Event Window"
            else:
                k_pts = 5.5
                k_lbl = f"{len(cat_events)} Event(s) in Pipeline"
            k_avail = True
        else:
            k_pts = 5.0
            k_lbl = "No Scheduled Spark Logged"
            k_avail = False

        tape_pillars.append(
            {
                "code": "K",
                "name": "Near-Term Spark (Why NOW?)",
                "score": round(k_pts, 1) if k_avail else None,
                "max": 10.0,
                "available": k_avail,
                "status": _status_from_ratio(k_pts, 10.0) if k_avail else "NA",
                "metric": k_lbl[:28],
                "detail": k_lbl + (" · Tier-1 <=72h Cap Active" if tier1_72h else ""),
            }
        )

        # 7. Q — Short Interest & Float Squeeze Fuel (0–8) [Missing Point #5]
        si_pct = _to_f(sc.get("short_interest_pct"))
        dtc = _to_f(sc.get("days_to_cover"))
        squeeze_warning = False
        if si_pct is not None:
            live_inputs += 1
            is_grn_now = bool(rvol_d.get("is_green", True))
            rvol_now = float(rvol_val or 1.0)
            if si_pct >= 15.0:
                squeeze_warning = True
                if is_grn_now and rvol_now >= 1.15:
                    q_pts = 8.0
                    q_det = f"High SI {si_pct:.1f}% + Green RVOL -> Active Squeeze Fuel (fade risk after cover!)"
                else:
                    q_pts = 5.5
                    q_det = f"High SI {si_pct:.1f}% (coiled spring; needs green volume spark to squeeze)"
            elif si_pct >= 8.0:
                q_pts = 6.0 if is_grn_now else 4.5
                q_det = f"Moderate SI {si_pct:.1f}%" + (f" · {dtc:.1f}d to cover" if dtc else "")
            else:
                q_pts = 4.0
                q_det = f"Low SI {si_pct:.1f}% (normal institutional float; organic buyers required)"
            tape_pillars.append(
                {
                    "code": "Q",
                    "name": "Short Squeeze Fuel",
                    "score": round(q_pts, 1),
                    "max": 8.0,
                    "available": True,
                    "status": _status_from_ratio(q_pts, 8.0),
                    "metric": f"SI {si_pct:.1f}%{' 🔥' if squeeze_warning else ''}",
                    "detail": q_det,
                }
            )
        else:
            tape_pillars.append(
                {
                    "code": "Q",
                    "name": "Short Squeeze Fuel",
                    "score": None,
                    "max": 8.0,
                    "available": False,
                    "status": "NA",
                    "metric": "N/A",
                    "detail": "Short interest % not supplied (excluded cleanly).",
                }
            )

        tape_num = sum(p["score"] for p in tape_pillars if p["available"] and p["score"] is not None)
        tape_den = sum(p["max"] for p in tape_pillars if p["available"])
        tape_fuel = round((tape_num / tape_den) * 100.0, 1) if tape_den > 0 else 50.0

        # =====================================================================
        # LAYER 2: BUSINESS POWER (0–100 across 5 × 20-pt pillars)
        # =====================================================================
        biz_pillars: list[dict[str, Any]] = []
        earn_cfg = dict(sc.get("earnings") or {})
        growth_cfg = dict(sc.get("growth") or {})
        need_cfg = dict(sc.get("future_need") or {})
        contract_cfg = dict(sc.get("contracts") or {})
        val_cfg = dict(sc.get("valuation") or {})

        # 1. E1 — Earnings Quality & Margins (0–20)
        beats = 0
        total_q = 0
        for row in earn_list:
            if not isinstance(row, dict):
                continue
            eps_d = row.get("eps") if isinstance(row.get("eps"), dict) else {}
            act = _to_f(eps_d.get("actual", row.get("eps_actual")))
            est = _to_f(eps_d.get("estimate", row.get("eps_estimate")))
            if act is not None and est is not None:
                total_q += 1
                if act >= est:
                    beats += 1
        if total_q == 0 and earn_cfg.get("beats_last_4") is not None:
            beats = int(earn_cfg["beats_last_4"])
            total_q = 4

        if total_q > 0 or earn_cfg:
            live_inputs += 1
            beat_ratio = (beats / total_q) if total_q > 0 else 0.5
            e_pts = 6.0 + (beat_ratio * 8.0)  # up to 14 from beat streak
            if earn_cfg.get("gaap_profitable") is True:
                e_pts += 3.0
            elif earn_cfg.get("gaap_profitable") is False:
                e_pts -= 2.5
            if earn_cfg.get("fcf_positive") is True:
                e_pts += 3.0
            elif earn_cfg.get("fcf_positive") is False:
                e_pts -= 5.0
            gm_trend = str(earn_cfg.get("gross_margin_trend", "")).strip().lower()
            if gm_trend == "expanding":
                e_pts += 2.0
            elif gm_trend == "shrinking":
                e_pts -= 4.0
            e_pts = _clamp(e_pts, 0.0, 20.0)
            gm_note = f" · GM {gm_trend}" if gm_trend else ""
            fcf_note = (
                " · FCF+" if earn_cfg.get("fcf_positive") is True
                else (" · Cash Burn ⚠️" if earn_cfg.get("fcf_positive") is False else "")
            )
            beat_txt = f"{beats}/{total_q} Beats" if total_q > 0 else "Audit Loaded"
            biz_pillars.append(
                {
                    "code": "E1",
                    "name": "Earnings Quality",
                    "score": round(e_pts, 1),
                    "max": 20.0,
                    "available": True,
                    "status": _status_from_ratio(e_pts, 20.0),
                    "metric": f"{beat_txt}{gm_note}",
                    "detail": f"{beat_txt}{gm_note}{fcf_note}",
                }
            )
        else:
            biz_pillars.append(
                {
                    "code": "E1",
                    "name": "Earnings Quality",
                    "score": None,
                    "max": 20.0,
                    "available": False,
                    "status": "NA",
                    "metric": "N/A",
                    "detail": "No earnings results or margin context supplied.",
                }
            )

        # 2. G1 — Business Growth & Guidance (0–20)
        rev_yoy = _to_f(growth_cfg.get("rev_yoy_pct"))
        eps_yoy = _to_f(growth_cfg.get("eps_yoy_pct"))
        guid_dir = str(growth_cfg.get("guidance_direction", "")).strip().lower()
        pt_trend = str(growth_cfg.get("pt_revision_trend", "")).strip().lower()
        if rev_yoy is not None or eps_yoy is not None or guid_dir:
            live_inputs += 1
            if rev_yoy is not None:
                if rev_yoy >= 45.0:
                    g_pts = 16.0
                elif rev_yoy >= 20.0:
                    g_pts = 13.0
                elif rev_yoy >= 8.0:
                    g_pts = 9.5
                elif rev_yoy >= 0.0:
                    g_pts = 6.0
                else:
                    g_pts = 2.5
            else:
                g_pts = 10.0
            if guid_dir == "raised":
                g_pts += 4.0
            elif guid_dir == "inline":
                g_pts += 1.0
            elif guid_dir == "cut":
                g_pts -= 5.0
            if pt_trend == "up":
                g_pts += 1.5
            elif pt_trend == "down":
                g_pts -= 3.0
            g_pts = _clamp(g_pts, 0.0, 20.0)
            rev_s = f"Rev {rev_yoy:+.0f}% YoY" if rev_yoy is not None else "Growth"
            guid_s = f" · Guide {guid_dir.upper()}" if guid_dir else ""
            pt_s = " · Banks Cutting PT ⚠️" if pt_trend == "down" else (" · Banks Raising PT" if pt_trend == "up" else "")
            biz_pillars.append(
                {
                    "code": "G1",
                    "name": "Business Growth",
                    "score": round(g_pts, 1),
                    "max": 20.0,
                    "available": True,
                    "status": _status_from_ratio(g_pts, 20.0),
                    "metric": f"{rev_s}{guid_s}",
                    "detail": f"{rev_s}{guid_s}{pt_s}",
                }
            )
        else:
            biz_pillars.append(
                {
                    "code": "G1",
                    "name": "Business Growth",
                    "score": None,
                    "max": 20.0,
                    "available": False,
                    "status": "NA",
                    "metric": "N/A",
                    "detail": "YoY revenue growth & guidance context not supplied.",
                }
            )

        # 3. F1 — Future Requirement / Secular Need (0–20)
        sec_tier = str(need_cfg.get("secular_tier", "")).strip().lower()
        moat = str(need_cfg.get("moat_strength", "")).strip().lower()
        if sec_tier or moat or ("net_cash_strong" in need_cfg):
            live_inputs += 1
            f_pts = {
                "mission_critical": 15.0,
                "high_need": 12.5,
                "moderate": 9.0,
                "cyclical": 6.5,
                "commodity": 4.0,
            }.get(sec_tier, 10.0)
            f_pts += {"wide": 3.5, "narrow": 1.5, "weak": -2.5}.get(moat, 0.0)
            if need_cfg.get("net_cash_strong") is True:
                f_pts += 2.0
            elif need_cfg.get("net_cash_strong") is False:
                f_pts -= 2.0
            f_pts = _clamp(f_pts, 0.0, 20.0)
            tier_lbl = sec_tier.replace("_", " ").title() if sec_tier else "Secular Audit"
            biz_pillars.append(
                {
                    "code": "F1",
                    "name": "Future Requirement",
                    "score": round(f_pts, 1),
                    "max": 20.0,
                    "available": True,
                    "status": _status_from_ratio(f_pts, 20.0),
                    "metric": tier_lbl,
                    "detail": str(need_cfg.get("summary") or f"{tier_lbl} · Moat: {moat or 'N/A'}"),
                }
            )
        else:
            biz_pillars.append(
                {
                    "code": "F1",
                    "name": "Future Requirement",
                    "score": None,
                    "max": 20.0,
                    "available": False,
                    "status": "NA",
                    "metric": "N/A",
                    "detail": "Future secular demand & moat context not supplied.",
                }
            )

        # 4. C1 — Signed Contracts & Backlog Quality (0–20)
        c_status = str(contract_cfg.get("contract_status", "")).strip().lower()
        top_cust_pct = _to_f(contract_cfg.get("top_customer_pct"))
        contract_badge = "⚪ Backlog N/A"
        concentration_penalty = 0.0
        if c_status or top_cust_pct is not None:
            live_inputs += 1
            if c_status == "binding_prepaid":
                c_pts = 19.0
                contract_badge = "✅ Binding Pre-Paid"
            elif c_status == "signed_backlog":
                c_pts = 15.5
                contract_badge = "🟢 Signed Backlog"
            elif c_status == "unconfirmed_permit":
                # Strict anti-hype cap: permits/LOIs are NOT signed revenue contracts!
                c_pts = 9.0
                contract_badge = "⚠️ Unconfirmed Permit/LOI"
            elif c_status == "none":
                c_pts = 4.0
                contract_badge = "🔴 No Major Backlog"
            else:
                c_pts = 10.0
                contract_badge = "🟡 Partial Visibility"

            conc_note = ""
            if top_cust_pct is not None:
                if top_cust_pct >= 45.0:
                    concentration_penalty = 7.0
                    conc_note = f" · ⚠️ 1-Customer Risk ({top_cust_pct:.0f}% -> -7)"
                elif top_cust_pct >= 35.0:
                    concentration_penalty = 5.0
                    conc_note = f" · ⚠️ Concentration ({top_cust_pct:.0f}% -> -5)"
                elif top_cust_pct >= 25.0:
                    concentration_penalty = 2.0
                    conc_note = f" · Top Buyer {top_cust_pct:.0f}% (-2)"
                c_pts -= concentration_penalty
            if c_status == "unconfirmed_permit":
                c_pts = min(c_pts, 9.0)
            c_pts = _clamp(c_pts, 0.0, 20.0)
            biz_pillars.append(
                {
                    "code": "C1",
                    "name": "Contracts & Backlog",
                    "score": round(c_pts, 1),
                    "max": 20.0,
                    "available": True,
                    "status": _status_from_ratio(c_pts, 20.0),
                    "metric": contract_badge,
                    "detail": str(contract_cfg.get("summary") or contract_badge) + conc_note,
                }
            )
        else:
            biz_pillars.append(
                {
                    "code": "C1",
                    "name": "Contracts & Backlog",
                    "score": None,
                    "max": 20.0,
                    "available": False,
                    "status": "NA",
                    "metric": "N/A",
                    "detail": "Signed contracts / RPO vs. unconfirmed permit audit not supplied.",
                }
            )

        # 5. V1 — Valuation Headroom & "Already Priced In" Stretch (0–20) [Missing Point #1]
        sma50 = daily.sma50[-1] if (daily and daily.sma50 and daily.sma50[-1] is not None) else None
        ext_vs_sma50_pct = ((spot_v - float(sma50)) / float(sma50) * 100.0) if (sma50 and sma50 > 0) else None
        fwd_pe = _to_f(val_cfg.get("forward_pe"), _to_f(fund_d.get("pe_ratio")))
        peg = _to_f(val_cfg.get("peg_ratio"))
        ws_pt = _to_f(val_cfg.get("wall_st_avg_pt"))
        pt_upside_pct = ((ws_pt - spot_v) / spot_v * 100.0) if (ws_pt and ws_pt > 0) else None

        if ext_vs_sma50_pct is not None or fwd_pe is not None or pt_upside_pct is not None or peg is not None:
            live_inputs += 1
            v1_pts = 11.0
            if pt_upside_pct is not None:
                if pt_upside_pct >= 25.0:
                    v1_pts += 5.0
                elif pt_upside_pct >= 10.0:
                    v1_pts += 2.5
                elif pt_upside_pct < 0.0:
                    v1_pts -= 5.0
            if peg is not None:
                if peg <= 1.25:
                    v1_pts += 3.0
                elif peg <= 1.80:
                    v1_pts += 1.0
                elif peg > 2.50:
                    v1_pts -= 3.5
            elif fwd_pe is not None and fwd_pe > 0:
                if fwd_pe <= 28.0:
                    v1_pts += 2.5
                elif fwd_pe >= 75.0:
                    v1_pts -= 4.5
                elif fwd_pe >= 50.0:
                    v1_pts -= 2.0
            if ext_vs_sma50_pct is not None:
                if ext_vs_sma50_pct >= 25.0:
                    v1_pts -= 5.0
                elif ext_vs_sma50_pct >= 15.0:
                    v1_pts -= 2.5
                elif -15.0 <= ext_vs_sma50_pct <= 5.0:
                    v1_pts += 1.5
            v1_pts = _clamp(v1_pts, 0.0, 20.0)
            parts = []
            if pt_upside_pct is not None:
                parts.append(f"PT {pt_upside_pct:+.0f}%")
            if fwd_pe is not None and fwd_pe > 0:
                parts.append(f"P/E {fwd_pe:.0f}x")
            if ext_vs_sma50_pct is not None:
                parts.append(f"{ext_vs_sma50_pct:+.0f}% vs 50SMA")
            biz_pillars.append(
                {
                    "code": "V1",
                    "name": "Valuation Room",
                    "score": round(v1_pts, 1),
                    "max": 20.0,
                    "available": True,
                    "status": _status_from_ratio(v1_pts, 20.0),
                    "metric": " · ".join(parts[:2]) or "Checked",
                    "detail": " · ".join(parts) or "Valuation headroom assessed.",
                }
            )
        else:
            biz_pillars.append(
                {
                    "code": "V1",
                    "name": "Valuation Room",
                    "score": None,
                    "max": 20.0,
                    "available": False,
                    "status": "NA",
                    "metric": "N/A",
                    "detail": "Valuation / Wall St PT / 50-SMA unavailable.",
                }
            )

        biz_num = sum(p["score"] for p in biz_pillars if p["available"] and p["score"] is not None)
        biz_den = sum(p["max"] for p in biz_pillars if p["available"])
        business_power = round((biz_num / biz_den) * 100.0, 1) if biz_den > 0 else 50.0

        # =====================================================================
        # LAYER 3: REALITY BRAKES, HARD CAPS & DATA TRUST (Missing #1,#2,#3,#6)
        # =====================================================================
        brakes: list[dict[str, Any]] = []
        short_deduct = 0.0
        long_deduct = 0.0
        supply_tailwind = 0.0
        max_r1_cap = 82.0
        max_r2_cap = 68.0
        max_lt_cap = 88.0

        # Brake A — Hidden Share Supply (Dilution / Debt / Insiders vs. Buybacks) [Missing #2]
        sup_cfg = dict(sc.get("supply") or {})
        yoy_dil = _to_f(sup_cfg.get("yoy_dilution_pct"), 0.0) or 0.0
        if sup_cfg.get("active_atm_dilution") or yoy_dil >= 5.0:
            short_deduct += 10.0
            long_deduct += 12.0
            max_r1_cap = min(max_r1_cap, 58.0)
            brakes.append(
                {
                    "code": "SUPPLY_DILUTION",
                    "severity": "HIGH",
                    "label": f"🧱 Share Dilution / ATM ({yoy_dil:.1f}% YoY)" if yoy_dil else "🧱 Active ATM Share Dilution",
                    "penalty": -12.0,
                    "detail": "New share issuance caps rallies; R1 odds capped <=58%.",
                }
            )
        if sup_cfg.get("high_floating_debt"):
            short_deduct += 5.0
            long_deduct += 8.0
            brakes.append(
                {
                    "code": "SUPPLY_DEBT",
                    "severity": "MEDIUM",
                    "label": "🏦 Heavy Floating Debt",
                    "penalty": -8.0,
                    "detail": "Elevated leverage vulnerable to high Treasury yields.",
                }
            )
        if sup_cfg.get("heavy_insider_selling") or sup_cfg.get("lockup_expiry_soon"):
            short_deduct += 6.0
            long_deduct += 5.0
            brakes.append(
                {
                    "code": "SUPPLY_INSIDER",
                    "severity": "MEDIUM",
                    "label": "📤 Insider Selling / Lockup Supply",
                    "penalty": -6.0,
                    "detail": "Executive sales or lockup unlocks create overhead supply.",
                }
            )
        if sup_cfg.get("active_buyback") or sup_cfg.get("insider_buying"):
            supply_tailwind = 4.0
            brakes.append(
                {
                    "code": "SUPPLY_BUYBACK",
                    "severity": "TAILWIND",
                    "label": "💎 Buyback / Insider Buying Tailwind (+4)",
                    "penalty": 4.0,
                    "detail": "Shrinking float or open-market insider purchases support surges.",
                }
            )

        # Brake B — Government, Legal, Scandal & Competitor Overhang [Missing #3]
        ov_cfg = dict(sc.get("overhang") or {})
        if ov_cfg.get("ceo_or_accounting_scandal"):
            short_deduct += 20.0
            long_deduct += 25.0
            max_r1_cap = min(max_r1_cap, 30.0)
            max_r2_cap = min(max_r2_cap, 18.0)
            max_lt_cap = min(max_lt_cap, 45.0)
            brakes.append(
                {
                    "code": "SCANDAL",
                    "severity": "CRITICAL",
                    "label": "🚨 Active Scandal / Probe Freeze",
                    "penalty": -20.0,
                    "detail": "Severe governance/accounting overhang; hard R1 cap <=30%.",
                }
            )
        if ov_cfg.get("gov_probe_or_hearing") or ov_cfg.get("export_ban_risk") or ov_cfg.get("tariff_risk"):
            short_deduct += 9.0
            long_deduct += 8.0
            max_r1_cap = min(max_r1_cap, 58.0)
            ov_lbl = str(ov_cfg.get("headline") or "🏛️ Gov Hearing / Export / Tariff Overhang")
            brakes.append(
                {
                    "code": "GOV_POLICY",
                    "severity": "HIGH",
                    "label": ov_lbl[:46],
                    "penalty": -10.0,
                    "detail": "Policy/regulatory headline risk caps near-term surge <=58%.",
                }
            )
        if ov_cfg.get("competitor_threat"):
            short_deduct += 4.0
            long_deduct += 6.0
            brakes.append(
                {
                    "code": "COMPETITOR",
                    "severity": "MEDIUM",
                    "label": "⚔️ Rival Margin / Share Threat",
                    "penalty": -6.0,
                    "detail": str(ov_cfg.get("competitor_note") or "Major competitor threatening pricing power or share."),
                }
            )

        # Brake C — Overstretched / Vertical Run Exhaustion [Missing #1 reinforcement]
        run_5d_pct = 0.0
        if daily and len(daily.bars) >= 6:
            c_5ago = float(daily.bars[-6].close)
            if c_5ago > 0:
                run_5d_pct = ((spot_v - c_5ago) / c_5ago) * 100.0
        if (ext_vs_sma50_pct is not None and ext_vs_sma50_pct >= 25.0) or run_5d_pct >= 25.0:
            short_deduct += 8.0
            max_r1_cap = min(max_r1_cap, 58.0)
            brakes.append(
                {
                    "code": "OVERSTRETCHED",
                    "severity": "HIGH",
                    "label": f"🏷️ Overstretched ({run_5d_pct:+.0f}% 5D / {(ext_vs_sma50_pct or 0.0):+.0f}% 50SMA)",
                    "penalty": -8.0,
                    "detail": "Vertical run already priced in; pullback/exhaustion risk high.",
                }
            )

        # Brake D — Unconfirmed Permit / Concentration Flag visibility
        if c_status == "unconfirmed_permit":
            max_r1_cap = min(max_r1_cap, 60.0)
            brakes.append(
                {
                    "code": "UNCONFIRMED_PERMIT",
                    "severity": "MEDIUM",
                    "label": "⚠️ Unconfirmed Permit (Not Signed Contract)",
                    "penalty": -5.0,
                    "detail": "Headline permit capped until binding customer purchase contract is signed.",
                }
            )
        if concentration_penalty >= 5.0:
            brakes.append(
                {
                    "code": "CUSTOMER_CONCENTRATION",
                    "severity": "MEDIUM",
                    "label": f"⚠️ Single-Buyer Risk ({top_cust_pct:.0f}%)",
                    "penalty": -concentration_penalty,
                    "detail": "Heavy revenue reliance on one major customer elevates headline sensitivity.",
                }
            )

        # Brake E — 72h Tier-1 Macro/Earnings Event & Full Storm Caps
        if tier1_72h:
            max_r1_cap = min(max_r1_cap, 62.0)
            max_r2_cap = min(max_r2_cap, 45.0)
            brakes.append(
                {
                    "code": "TIER1_72H",
                    "severity": "HIGH",
                    "label": "🗓️ Tier-1 Event <=72h Cap (R1 <=62%)",
                    "penalty": -4.0,
                    "detail": "Binary macro/earnings/hearing catalyst within 72h caps confidence.",
                }
            )
        if is_full_storm:
            max_r1_cap = min(max_r1_cap, 40.0)
            max_r2_cap = min(max_r2_cap, 25.0)
            brakes.append(
                {
                    "code": "STORM_ACTIVE",
                    "severity": "CRITICAL",
                    "label": f"🔴 Flight-to-Safety Storm (VIX {vix_val:.1f})",
                    "penalty": -10.0,
                    "detail": "All growth correlates down in VIX>25 storms; hard R1 cap <=40%.",
                }
            )

        # Brake F — Data Trust & Session Freshness Audit [Missing #6]
        sess_state = str(sc.get("session_state") or es_d.get("session_state") or "UNKNOWN").upper()
        coverage_pct = round((live_inputs / max(total_inputs, 1)) * 100.0, 1)
        is_extended = sess_state in ("CLOSED", "PREMARKET", "AFTERHOURS", "OPENING")
        trust_score = coverage_pct - (25.0 if is_extended else 0.0) - (10.0 if not has_live_l2 else 0.0)
        trust_score = round(_clamp(trust_score, 15.0, 68.0 if is_extended else 100.0), 1)

        if trust_score >= 72.0 and not is_extended:
            trust_tier = "HIGH"
            uncertainty_band = 4
            trust_label = f"HIGH ({live_inputs}/{total_inputs} live · RTH)"
        elif trust_score >= 45.0:
            trust_tier = "MEDIUM"
            uncertainty_band = 6
            trust_label = f"MEDIUM ({live_inputs}/{total_inputs} live · {sess_state})"
            if is_extended:
                max_r1_cap = min(max_r1_cap, 62.0)
                max_r2_cap = min(max_r2_cap, 45.0)
        else:
            trust_tier = "LOW"
            uncertainty_band = 8
            trust_label = f"LOW ({live_inputs}/{total_inputs} live · {sess_state})"
            max_r1_cap = min(max_r1_cap, 60.0)
            max_r2_cap = min(max_r2_cap, 42.0)

        # =====================================================================
        # PROBABILITY SYNTHESIS (Distance + Volatility + Directional Tilt)
        # =====================================================================
        tape_net = round(_clamp(tape_fuel - short_deduct + supply_tailwind, 0.0, 100.0), 1)
        biz_net = round(_clamp(business_power - long_deduct + supply_tailwind, 0.0, 100.0), 1)
        short_composite = round((0.80 * tape_net) + (0.20 * biz_net), 1)

        # 5-Day Expected Move (prefer >=5DTE options cone, clamped to realistic 5D 1-sigma bounds)
        atr_d = float(daily.latest_atr) if (daily and getattr(daily, "latest_atr", None)) else (spot_v * 0.03)
        atr_5d = max(min(atr_d * math.sqrt(5.0) * 1.02, spot_v * 0.16), spot_v * 0.025)
        em_5d = 0.0
        horizons_opt = list(opt_d.get("horizons") or [])
        chosen_cone = next(
            (h for h in horizons_opt if isinstance(h, dict) and (_to_f(h.get("dte"), 0) or 0) >= 5 and _to_f(h.get("move"))),
            None,
        )
        if chosen_cone is None and isinstance(opt_d.get("primary_cone"), dict):
            chosen_cone = opt_d["primary_cone"]
        if chosen_cone and _to_f(chosen_cone.get("move")):
            cone_move = float(chosen_cone["move"])
            cone_dte = max(float(_to_f(chosen_cone.get("dte"), 5.0) or 5.0), 1.0)
            em_5d = cone_move * math.sqrt(5.0 / cone_dte)
        if em_5d <= 0.0:
            em_5d = atr_5d
        else:
            # Guard against stale pre-earnings 200%+ front IV blowing up expected move
            em_5d = min(em_5d, atr_5d * 1.25, spot_v * 0.18)
        em_5d = max(em_5d, spot_v * 0.025)

        d_r1 = max(r1_v - spot_v, 0.0) / em_5d
        d_r2 = max(r2_v - spot_v, 0.0) / em_5d
        d_s2 = max(spot_v - s2_v, 0.0) / em_5d

        tilt = (short_composite - 50.0) / 50.0  # [-1.0, +1.0]
        raw_r1 = (100.0 * math.exp(-0.72 * d_r1)) * (1.0 + 0.55 * tilt)
        r1_prob = round(_clamp(raw_r1, 10.0, max_r1_cap), 1)

        raw_r2 = (100.0 * math.exp(-0.80 * d_r2)) * (1.0 + 0.60 * tilt)
        r2_ceiling = min(max_r2_cap, max(5.0, r1_prob - 8.0))
        r2_prob = round(_clamp(raw_r2, 5.0, r2_ceiling), 1)

        lower_gap_boost = 7.0 if near_lower_gap else 0.0
        s1_shield = 6.0 if (spot_v >= s1_v and s1_comp >= 70.0) else 0.0
        raw_s2_brk = (100.0 * math.exp(-1.05 * d_s2)) * (1.0 - 0.50 * tilt) + lower_gap_boost - s1_shield
        s2_break_prob = round(_clamp(raw_s2_brk, 8.0, 85.0), 1)

        # Long-Term (1–6M) Surge Conviction % = 70% Business Power + 30% Trend/Macro
        def _trend_pts(series: TimeframeSeries | None) -> float:
            if not series:
                return 50.0
            td = str(getattr(series, "trend_direction", "SIDEWAYS")).upper()
            return 80.0 if td == "UPTREND" else (25.0 if td == "DOWNTREND" else 52.0)

        mtf_trend_score = 0.55 * _trend_pts(weekly) + 0.45 * _trend_pts(monthly)
        weather_pct = (
            (tape_pillars[4]["score"] / tape_pillars[4]["max"] * 100.0)
            if tape_pillars[4]["available"] and tape_pillars[4]["score"] is not None
            else 50.0
        )
        trend_macro_score = round((0.60 * mtf_trend_score) + (0.40 * weather_pct), 1)
        long_term_pct = round(_clamp((0.70 * biz_net) + (0.30 * trend_macro_score), 10.0, max_lt_cap), 1)

        # Identify Top Green Driver and Top Red Brake
        avail_all = [p for p in (tape_pillars + biz_pillars) if p["available"] and p["score"] is not None]
        top_driver_p = max(avail_all, key=lambda p: p["score"] / p["max"]) if avail_all else None
        top_green_driver = (
            f"{top_driver_p['name']}: {top_driver_p['metric']}" if top_driver_p else "Balanced Tape"
        )
        neg_brakes = [b for b in brakes if b["penalty"] < 0]
        if neg_brakes:
            worst_b = min(neg_brakes, key=lambda b: b["penalty"])
            top_red_brake = worst_b["label"]
        else:
            weakest_p = min(avail_all, key=lambda p: p["score"] / p["max"]) if avail_all else None
            top_red_brake = (
                f"{weakest_p['name']}: {weakest_p['metric']}"
                if weakest_p and (weakest_p["score"] / weakest_p["max"]) < 0.50
                else "✅ No Major Red Brakes"
            )

        # Short-term verdict label
        if r1_prob >= 65.0:
            short_verdict = "🟢 HIGH SURGE ODDS"
            short_color = "emerald"
        elif r1_prob >= 45.0:
            short_verdict = "🟡 TWO-SIDED / WATCH"
            short_color = "amber"
        else:
            short_verdict = "🔴 LOW SURGE ODDS"
            short_color = "rose"

        if long_term_pct >= 70.0:
            lt_verdict = "🟢 STRONG COMPOUNDER"
            lt_color = "emerald"
        elif long_term_pct >= 50.0:
            lt_verdict = "🟡 SELECTIVE / MIXED"
            lt_color = "amber"
        else:
            lt_verdict = "🔴 WEAK FUNDAMENTALS"
            lt_color = "rose"

        calibration_summary = (
            self._calibration_store.summarize_calibration(symbol=sym)
            if self._calibration_store is not None
            else {
                "symbol": sym,
                "total_logged": 0,
                "resolved_count": 0,
                "r1_hit_rate_pct": None,
                "brier_score": None,
                "buckets": {},
                "summary_label": "Calibration ledger ready (0 closed calls)",
            }
        )

        return {
            "symbol": sym,
            "as_of": as_of,
            "spot": round(spot_v, 2),
            "r1": round(r1_v, 2),
            "r2": round(r2_v, 2),
            "s1": round(s1_v, 2),
            "s2": round(s2_v, 2),
            "em_5d": round(em_5d, 2),
            "r1_prob": r1_prob,
            "r2_prob": r2_prob,
            "s2_break_prob": s2_break_prob,
            "long_term_pct": long_term_pct,
            "uncertainty_band": uncertainty_band,
            "short_verdict": short_verdict,
            "short_color": short_color,
            "long_term_verdict": lt_verdict,
            "long_term_color": lt_color,
            "tape_fuel": tape_fuel,
            "tape_net": tape_net,
            "business_power": business_power,
            "business_net": biz_net,
            "short_composite": short_composite,
            "trend_macro_score": trend_macro_score,
            "contract_badge": contract_badge,
            "squeeze_warning": squeeze_warning,
            "max_r1_cap": round(max_r1_cap, 1),
            "max_r2_cap": round(max_r2_cap, 1),
            "top_green_driver": top_green_driver,
            "top_red_brake": top_red_brake,
            "data_trust": {
                "tier": trust_tier,
                "score": trust_score,
                "label": trust_label,
                "session_state": sess_state,
                "live_inputs": live_inputs,
                "total_inputs": total_inputs,
                "uncertainty_band": uncertainty_band,
            },
            "tape_pillars": tape_pillars,
            "business_pillars": biz_pillars,
            "brakes": brakes,
            "calibration": calibration_summary,
        }
