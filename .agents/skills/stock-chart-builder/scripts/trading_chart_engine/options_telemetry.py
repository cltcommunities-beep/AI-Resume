"""Live Options Telemetry & Multi-Horizon Expected Move Analyzer (MVVMC Domain Service).

Normalizes Robinhood MCP preview_scan volatility/put-call telemetry and live
get_option_quotes multi-expiry straddle data into structured IV Rank, Term-Structure
Inversion, Put/Call ratios, Expected Move Cones, and 12-Factor Options Flow inputs.
"""

from __future__ import annotations

from typing import Any


def _to_f(val: Any) -> float | None:
    if val in (None, "", "N/A", "null"):
        return None
    try:
        if isinstance(val, str):
            s = val.strip().replace("%", "").replace("$", "").replace(",", "")
            return float(s) if s else None
        return float(val)
    except (TypeError, ValueError):
        return None


def _norm_pct(val: float | None) -> float | None:
    """Normalizes decimal ratios like 0.72 -> 72.0, while keeping already-percent 72.0 intact."""
    if val is None:
        return None
    if 0.0 <= val <= 1.5:
        return round(val * 100.0, 1)
    return round(val, 1)


def _extract_scan_row(raw_scan: Any, symbol: str) -> dict[str, Any]:
    """Symbol-isolated extraction from flat dict or raw Robinhood preview_scan response."""
    if not raw_scan:
        return {}
    sym_up = (symbol or "").strip().upper()

    def _flatten_row(row: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        cols = row.get("columns") if isinstance(row.get("columns"), dict) else {}
        merged = {**row, **cols}
        r_sym = str(
            merged.get("symbol")
            or merged.get("Symbol")
            or merged.get("ticker")
            or ""
        ).strip().upper()
        return r_sym, merged

    if isinstance(raw_scan, dict):
        data = raw_scan.get("data", raw_scan)
        # Raw Robinhood preview_scan wraps inside data.result.results[]
        if isinstance(data, dict) and isinstance(data.get("result"), dict):
            data = data["result"]
        rows = data.get("results") if isinstance(data, dict) else None
        if isinstance(rows, list):
            for row in rows:
                if not isinstance(row, dict):
                    continue
                r_sym, merged = _flatten_row(row)
                if r_sym and sym_up and r_sym != sym_up:
                    continue
                if r_sym == sym_up or not r_sym:
                    return merged
            return {}
        r_sym, merged = _flatten_row(raw_scan)
        if r_sym and sym_up and r_sym != sym_up:
            return {}
        return merged
    if isinstance(raw_scan, list):
        for row in raw_scan:
            if isinstance(row, dict):
                r_sym, merged = _flatten_row(row)
                if r_sym == sym_up:
                    return merged
    return {}


class LiveOptionsTelemetryAnalyzer:
    """Implements OptionsTelemetryProtocol with strict symbol isolation & zero fake defaults."""

    def analyze(
        self,
        symbol: str,
        spot: float,
        options_scan: dict[str, Any] | list[dict[str, Any]] | None = None,
        options_flow: dict[str, Any] | None = None,
        option_horizons: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        sym_up = (symbol or "").strip().upper()
        scan_row = _extract_scan_row(options_scan, sym_up)
        flow_row: dict[str, Any] = {}
        if isinstance(options_flow, dict):
            f_sym = str(options_flow.get("symbol", "")).strip().upper()
            if not f_sym or not sym_up or f_sym == sym_up:
                flow_row = options_flow

        # Helper to read case-insensitive / aliased column names from preview_scan or flat dict
        lower_scan = {str(k).strip().lower(): v for k, v in scan_row.items()}

        def _pick(*keys: str) -> float | None:
            for k in keys:
                if k in flow_row and _to_f(flow_row[k]) is not None:
                    return _to_f(flow_row[k])
                kl = k.lower()
                if kl in lower_scan and _to_f(lower_scan[kl]) is not None:
                    return _to_f(lower_scan[kl])
            return None

        iv_rank = _norm_pct(_pick("iv_rank", "ivRank", "iv rank", "implied volatility rank"))
        front_iv = _norm_pct(_pick("front_iv", "frontIV", "front iv", "front month iv"))
        back_iv = _norm_pct(_pick("back_iv", "backIV", "back iv", "back month iv"))

        put_vol = _pick("put_volume", "optionsPutDayVolume", "total put volume", "put day volume")
        call_vol = _pick("call_volume", "optionsCallDayVolume", "total call volume", "call day volume")
        put_oi = _pick("put_oi", "put oi", "optionsPutOpenInterest", "total put open interest", "put open interest")
        call_oi = _pick("call_oi", "call oi", "optionsCallOpenInterest", "total call open interest", "call open interest")

        pc_vol = _pick("put_call_ratio", "put_call_vol_ratio", "put/call volume", "put/call ratio")
        if pc_vol is None and put_vol is not None and call_vol is not None and call_vol > 0:
            pc_vol = round(put_vol / call_vol, 2)
        pc_oi = _pick("put_call_oi_ratio", "put/call oi")
        if pc_oi is None and put_oi is not None and call_oi is not None and call_oi > 0:
            pc_oi = round(put_oi / call_oi, 2)

        call_wall = _pick("call_wall", "call_oi_wall")
        put_wall = _pick("put_wall", "put_oi_wall")

        # Normalize multi-expiry ATM option horizons (0DTE / Weekly / 1M / 4M / 7M / 14M)
        norm_horizons: list[dict[str, Any]] = []
        for h in option_horizons or ():
            if not isinstance(h, dict):
                continue
            h_sym = str(h.get("symbol", "")).strip().upper()
            if h_sym and sym_up and h_sym != sym_up:
                continue
            label = str(h.get("horizon") or h.get("label") or h.get("expiry") or "EXP").strip()
            expiry = str(h.get("expiry") or h.get("expiration_date") or "").strip()[:10]
            call_mid = _to_f(h.get("call_mid", h.get("call_mark")))
            put_mid = _to_f(h.get("put_mid", h.get("put_mark")))
            exp_usd = _to_f(h.get("expected_move_usd"))
            if exp_usd is None and call_mid is not None and put_mid is not None and (call_mid + put_mid) > 0:
                # Standard Wall Street 85% ATM straddle expected move convention
                exp_usd = round((call_mid + put_mid) * 0.85, 2)
            exp_pct = _to_f(h.get("expected_move_pct"))
            if exp_pct is None and exp_usd is not None and spot > 0:
                exp_pct = round((exp_usd / spot) * 100.0, 2)
            if exp_usd is None and exp_pct is not None and spot > 0:
                exp_usd = round(spot * (exp_pct / 100.0), 2)
            if exp_usd is None or exp_usd <= 0:
                continue
            bull_t = _to_f(h.get("bull_target")) or round(spot + exp_usd, 2)
            bear_t = _to_f(h.get("bear_target")) or round(max(0.01, spot - exp_usd), 2)
            iv_h = _norm_pct(_to_f(h.get("iv", h.get("implied_volatility"))))
            norm_horizons.append(
                {
                    "horizon": label,
                    "expiry": expiry,
                    "atm_strike": _to_f(h.get("atm_strike", h.get("strike"))),
                    "expected_move_usd": round(exp_usd, 2),
                    "expected_move_pct": round(exp_pct or 0.0, 1),
                    "bull_target": round(bull_t, 2),
                    "bear_target": round(bear_t, 2),
                    "iv_pct": iv_h,
                }
            )

        # Infer front_iv / back_iv from normalized horizons if scan lacked them
        if front_iv is None and len(norm_horizons) >= 1 and norm_horizons[0].get("iv_pct") is not None:
            front_iv = norm_horizons[0]["iv_pct"]
        if back_iv is None and len(norm_horizons) >= 2 and norm_horizons[-1].get("iv_pct") is not None:
            back_iv = norm_horizons[-1]["iv_pct"]

        inverted = bool(front_iv is not None and back_iv is not None and front_iv > back_iv + 0.5)
        primary_cone = norm_horizons[0] if norm_horizons else None

        has_live = any(
            x is not None
            for x in (iv_rank, front_iv, pc_vol, pc_oi, call_wall, put_wall, primary_cone)
        )

        # Build clean market_validation Factor #8 payload when live data exists
        mv_flow: dict[str, Any] | None = None
        eff_pc = pc_vol if pc_vol is not None else pc_oi
        if eff_pc is not None or call_wall is not None or put_wall is not None:
            mv_flow = {}
            if eff_pc is not None:
                mv_flow["put_call_ratio"] = round(eff_pc, 2)
            if iv_rank is not None:
                mv_flow["iv_rank"] = round(iv_rank, 1)
            if call_wall is not None:
                mv_flow["call_wall"] = round(call_wall, 2)
            if put_wall is not None:
                mv_flow["put_wall"] = round(put_wall, 2)

        parts: list[str] = []
        if iv_rank is not None:
            parts.append(f"IVR {iv_rank:.0f}%")
        if front_iv is not None and back_iv is not None:
            inv_tag = " ⚠️INV" if inverted else ""
            parts.append(f"IV {front_iv:.0f}%/{back_iv:.0f}%{inv_tag}")
        elif front_iv is not None:
            parts.append(f"IV {front_iv:.0f}%")
        if eff_pc is not None:
            parts.append(f"P/C {eff_pc:.2f}")
        if primary_cone:
            parts.append(
                f"{primary_cone['horizon']} ±${primary_cone['expected_move_usd']:.2f} (±{primary_cone['expected_move_pct']:.1f}%)"
            )
        summary_pill = " · ".join(parts)

        return {
            "symbol": sym_up,
            "has_live_data": has_live,
            "iv_rank": iv_rank,
            "front_iv": front_iv,
            "back_iv": back_iv,
            "inverted_term_structure": inverted,
            "put_call_vol_ratio": pc_vol,
            "put_call_oi_ratio": pc_oi,
            "put_volume": int(put_vol) if put_vol is not None else None,
            "call_volume": int(call_vol) if call_vol is not None else None,
            "put_oi": int(put_oi) if put_oi is not None else None,
            "call_oi": int(call_oi) if call_oi is not None else None,
            "call_wall": call_wall,
            "put_wall": put_wall,
            "horizons": norm_horizons,
            "primary_cone": primary_cone,
            "market_validation_flow": mv_flow,
            "summary_pill": summary_pill,
        }
