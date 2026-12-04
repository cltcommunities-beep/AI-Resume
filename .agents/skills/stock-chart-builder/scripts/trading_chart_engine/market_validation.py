"""12-Factor Market Validation Rule Engine (MVVMC Domain Service — Rule 5).

Consolidates 12 independent, pluggable sub-rules under one organized architecture:
  1. Volume Profile (POC / VAH / VAL)
  2. Relative Volume (RVOL)
  3. Multi-Timeframe Analysis (Daily / Weekly / Monthly + RSI)
  4. Relative Strength (vs. SPY & Peers)
  5. Sector Rotation (XLK vs. XLP / TLT / VIX)
  6. Earnings Analysis (Trailing Beat Streak & 72h Proximity)
  7. Fundamental Analysis (Profitability, P/E, Market Value)
  8. Options Flow (Put/Call, Call/Put Walls — gracefully NOT AVAILABLE when absent)
  9. Institutional & Insider Activity (Ratings / Form 4 — gracefully NOT AVAILABLE when absent)
 10. Backtesting (Empirical Historical 10-Bar Forward Expectancy on This Ticker)
 11. Risk Management (Asymmetric R:R to S1/S2 Floors & Overhead Resistance)
 12. Market Breadth (IWM Small Caps, HYG Credit, VIX, Broad Sectors)

Each check returns strictly PASS, WARNING, FAIL, or NOT AVAILABLE.
NOT AVAILABLE factors are excluded from the denominator so stocks without options or
insider feeds are never unfairly penalized.
"""

from __future__ import annotations

from datetime import datetime
from statistics import median
from typing import Any

from .contracts import MarketValidationCheckProtocol
from .models import (
    FactorCheckResult,
    FactorStatus,
    SupportLevelAssessment,
    Timeframe,
    TimeframeSeries,
    TwelveFactorValidationReport,
)


def _to_f(val: Any) -> float | None:
    if val in (None, ""):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _na(factor_id: int, name: str, weight: float, reason: str) -> FactorCheckResult:
    return FactorCheckResult(
        factor_id=factor_id,
        name=name,
        status=FactorStatus.NOT_AVAILABLE,
        score=None,
        weight=weight,
        metric="N/A",
        detail=reason,
        stance="UNAVAILABLE",
    )


def _compute_rsi_series(closes: list[float], period: int = 14) -> list[float | None]:
    n = len(closes)
    out: list[float | None] = [None] * n
    if n <= period:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        d = closes[i] - closes[i - 1]
        if d >= 0:
            gains += d
        else:
            losses += -d
    avg_g = gains / period
    avg_l = losses / period
    out[period] = 100.0 if avg_l == 0 else (100.0 - 100.0 / (1.0 + avg_g / avg_l))
    for i in range(period + 1, n):
        d = closes[i] - closes[i - 1]
        g = d if d > 0 else 0.0
        l = -d if d < 0 else 0.0
        avg_g = (avg_g * (period - 1) + g) / period
        avg_l = (avg_l * (period - 1) + l) / period
        out[i] = 100.0 if avg_l == 0 else (100.0 - 100.0 / (1.0 + avg_g / avg_l))
    return out


# =============================================================================
# 1. VOLUME PROFILE
# =============================================================================
class VolumeProfileCheck:
    factor_id = 1
    name = "Volume Profile"
    weight = 1.0

    def evaluate(self, context: dict[str, Any]) -> FactorCheckResult:
        all_series: dict[Timeframe, TimeframeSeries] = context.get("all_series") or {}
        daily = all_series.get(Timeframe.DAILY)
        spot = float(context.get("live_price") or 0.0)
        if not daily or len(daily.bars) < 20 or spot <= 0:
            return _na(self.factor_id, self.name, self.weight, "Fewer than 20 daily bars available for Volume Profile.")

        bars = daily.bars[-90:]
        total_v = sum(max(b.volume, 0.0) for b in bars)
        if total_v <= 0:
            return _na(self.factor_id, self.name, self.weight, "Daily bars lack valid volume data.")

        lo = min(b.low for b in bars)
        hi = max(b.high for b in bars)
        span = hi - lo
        if span <= 1e-6:
            return _na(self.factor_id, self.name, self.weight, "Flat price range cannot build a Volume Profile.")

        bins = 24
        step = span / bins
        vol_bins = [0.0] * bins
        for b in bars:
            tp = (b.high + b.low + b.close) / 3.0
            idx = min(bins - 1, max(0, int((tp - lo) / step)))
            vol_bins[idx] += max(b.volume, 0.0)

        poc_i = max(range(bins), key=lambda i: vol_bins[i])
        poc = lo + (poc_i + 0.5) * step

        # Expand outward from POC until 70% of total volume is captured (Value Area)
        target_v = total_v * 0.70
        acc_v = vol_bins[poc_i]
        left_i = poc_i
        right_i = poc_i
        while acc_v < target_v and (left_i > 0 or right_i < bins - 1):
            v_l = vol_bins[left_i - 1] if left_i > 0 else -1.0
            v_r = vol_bins[right_i + 1] if right_i < bins - 1 else -1.0
            if v_r >= v_l and right_i < bins - 1:
                right_i += 1
                acc_v += vol_bins[right_i]
            elif left_i > 0:
                left_i -= 1
                acc_v += vol_bins[left_i]
            else:
                break

        val = lo + left_i * step
        vah = lo + (right_i + 1) * step
        meta = {"poc": round(poc, 2), "vah": round(vah, 2), "val": round(val, 2)}
        metric = f"POC ${poc:.2f} · VA ${val:.2f}–${vah:.2f}"

        if spot >= poc * 0.995 and spot >= val:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.PASS, 88.0, self.weight, metric,
                f"Spot ${spot:.2f} holds above Point of Control (${poc:.2f}) with high-volume demand underneath.",
                "SUPPORTS", meta,
            )
        if abs(spot - val) / max(spot, 1e-6) <= 0.025:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.PASS, 82.0, self.weight, metric,
                f"Spot ${spot:.2f} is testing Value Area Low (${val:.2f}) demand edge (POC overhead at ${poc:.2f}).",
                "SUPPORTS", meta,
            )
        if spot >= val * 0.99:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.WARNING, 58.0, self.weight, metric,
                f"Spot ${spot:.2f} sits inside lower Value Area below POC (${poc:.2f}) supply magnet.",
                "CAUTION", meta,
            )
        return FactorCheckResult(
            self.factor_id, self.name, FactorStatus.FAIL, 22.0, self.weight, metric,
            f"Spot ${spot:.2f} broke below Value Area Low (${val:.2f}) with heavy POC supply overhead at ${poc:.2f}.",
            "CONTRADICTS", meta,
        )


# =============================================================================
# 2. RELATIVE VOLUME (RVOL)
# =============================================================================
class RelativeVolumeCheck:
    factor_id = 2
    name = "Relative Volume (RVOL)"
    weight = 1.0

    def evaluate(self, context: dict[str, Any]) -> FactorCheckResult:
        all_series: dict[Timeframe, TimeframeSeries] = context.get("all_series") or {}
        daily = all_series.get(Timeframe.DAILY)
        fund = context.get("fundamentals") or {}
        if not daily or not daily.bars:
            return _na(self.factor_id, self.name, self.weight, "Daily volume series unavailable.")

        latest = daily.bars[-1]
        cur_vol = latest.volume if latest.volume > 0 else (_to_f(fund.get("volume")) or 0.0)
        avg_vol = daily.vol_sma20[-1] if (daily.vol_sma20 and daily.vol_sma20[-1] > 0) else (_to_f(fund.get("average_volume_2_weeks")) or 0.0)
        if cur_vol <= 0 or avg_vol <= 0:
            return _na(self.factor_id, self.name, self.weight, "Missing latest or 20-day average volume.")

        rvol = cur_vol / avg_vol
        chg = float(context.get("change_pct") or 0.0)
        is_up = chg >= 0.0 or latest.close >= latest.open
        metric = f"RVOL {rvol:.2f}x ({cur_vol/1e6:.1f}M vs {avg_vol/1e6:.1f}M avg)" if avg_vol >= 1e6 else f"RVOL {rvol:.2f}x"

        if rvol >= 1.20 and is_up:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.PASS, 90.0, self.weight, metric,
                f"Expanding bullish participation ({rvol:.2f}x normal volume) confirms institutional demand.",
                "SUPPORTS",
            )
        if rvol >= 1.25 and not is_up and (chg <= -1.0 or latest.close < latest.open * 0.99):
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.FAIL, 20.0, self.weight, metric,
                f"Heavy distribution volume ({rvol:.2f}x normal) on a red session signals active selling pressure.",
                "CONTRADICTS",
            )
        if rvol < 0.75:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.WARNING, 52.0, self.weight, metric,
                f"Thin/quiet volume ({rvol:.2f}x avg — holiday or low conviction); wait for full institutional volume.",
                "CAUTION",
            )
        return FactorCheckResult(
            self.factor_id, self.name, FactorStatus.WARNING, 62.0, self.weight, metric,
            f"Normal participation ({rvol:.2f}x avg); constructive but not yet a high-volume institutional surge.",
            "CAUTION",
        )


# =============================================================================
# 3. MULTI-TIMEFRAME ANALYSIS
# =============================================================================
class MultiTimeframeCheck:
    factor_id = 3
    name = "Multi-Timeframe Analysis"
    weight = 1.2

    def evaluate(self, context: dict[str, Any]) -> FactorCheckResult:
        all_series: dict[Timeframe, TimeframeSeries] = context.get("all_series") or {}
        tfs = [
            ("D", all_series.get(Timeframe.DAILY)),
            ("W", all_series.get(Timeframe.WEEKLY)),
            ("M", all_series.get(Timeframe.MONTHLY)),
        ]
        avail = [(lbl, s) for lbl, s in tfs if s and s.bars]
        if len(avail) < 2:
            return _na(self.factor_id, self.name, self.weight, "Fewer than 2 timeframe series (D/W/M) available.")

        ups = sum(1 for _, s in avail if s.trend_direction == "UPTREND")
        downs = sum(1 for _, s in avail if s.trend_direction == "DOWNTREND")
        d_s = all_series.get(Timeframe.DAILY)
        rsi = d_s.rsi14 if (d_s and d_s.rsi14 is not None) else 50.0
        trend_tag = " / ".join(f"{lbl}:{s.trend_direction[:2]}" for lbl, s in avail)
        metric = f"{trend_tag} · D-RSI {rsi:.1f}"

        if ups >= 2 and 35.0 <= rsi <= 68.0:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.PASS, 90.0 if ups == 3 else 82.0, self.weight, metric,
                f"Bullish multi-timeframe alignment ({ups}/{len(avail)} UPTREND) with healthy Daily RSI {rsi:.1f}.",
                "SUPPORTS",
            )
        if downs == len(avail):
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.FAIL, 18.0, self.weight, metric,
                f"All {len(avail)} timeframes ({trend_tag}) are in DOWNTREND — trend momentum contradicts long entries.",
                "CONTRADICTS",
            )
        if rsi > 70.0:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.WARNING, 54.0, self.weight, metric,
                f"Higher timeframe constructive ({trend_tag}) but Daily RSI {rsi:.1f} is stretched/overbought.",
                "CAUTION",
            )
        return FactorCheckResult(
            self.factor_id, self.name, FactorStatus.WARNING, 56.0, self.weight, metric,
            f"Mixed multi-timeframe alignment ({trend_tag}, Daily RSI {rsi:.1f}); wait for trend convergence.",
            "CAUTION",
        )


# =============================================================================
# 4. RELATIVE STRENGTH
# =============================================================================
class RelativeStrengthCheck:
    factor_id = 4
    name = "Relative Strength"
    weight = 1.0

    def evaluate(self, context: dict[str, Any]) -> FactorCheckResult:
        sym = str(context.get("symbol", "")).upper()
        chg = _to_f(context.get("change_pct"))
        macro_quotes: dict[str, dict[str, Any]] = context.get("macro_quotes") or {}
        peers: list[dict[str, Any]] = context.get("peers") or []

        if chg is None:
            return _na(self.factor_id, self.name, self.weight, "Live session change unavailable.")

        bench_name = "SPY"
        bench_pct: float | None = None
        if sym != "SPY" and "SPY" in macro_quotes:
            bench_pct = _to_f(macro_quotes["SPY"].get("pct"))
        elif sym == "SPY" and "IWM" in macro_quotes:
            bench_name = "IWM"
            bench_pct = _to_f(macro_quotes["IWM"].get("pct"))

        peer_pcts = [_to_f(p.get("pct")) for p in peers if _to_f(p.get("pct")) is not None]
        peer_med = median(peer_pcts) if peer_pcts else None

        if bench_pct is None and peer_med is None:
            return _na(self.factor_id, self.name, self.weight, "No SPY or peer quotes supplied for Relative Strength.")

        ref = bench_pct if bench_pct is not None else peer_med
        ref_lbl = bench_name if bench_pct is not None else "Peer Med"
        spread = chg - float(ref)
        peer_note = f" · vs Peers {chg - peer_med:+.2f}%" if peer_med is not None else ""
        metric = f"vs {ref_lbl}: {spread:+.2f}%{peer_note}"

        if spread >= 0.50 and (peer_med is None or (chg - peer_med) >= -0.50):
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.PASS, 88.0, self.weight, metric,
                f"{sym} ({chg:+.2f}%) is outperforming {ref_lbl} ({float(ref):+.2f}%) — positive institutional leadership.",
                "SUPPORTS",
            )
        if spread <= -1.50 or (peer_med is not None and (chg - peer_med) <= -2.0):
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.FAIL, 18.0, self.weight, metric,
                f"Relative Divergence Alarm: {sym} ({chg:+.2f}%) lags {ref_lbl} ({float(ref):+.2f}%) by {spread:+.2f}%.",
                "CONTRADICTS",
            )
        return FactorCheckResult(
            self.factor_id, self.name, FactorStatus.WARNING, 58.0, self.weight, metric,
            f"{sym} ({chg:+.2f}%) is trading roughly inline with {ref_lbl} ({float(ref):+.2f}%).",
            "CAUTION",
        )


# =============================================================================
# 5. SECTOR ROTATION
# =============================================================================
class SectorRotationCheck:
    factor_id = 5
    name = "Sector Rotation"
    weight = 1.0

    def evaluate(self, context: dict[str, Any]) -> FactorCheckResult:
        vix = _to_f(context.get("vix"))
        mq: dict[str, dict[str, Any]] = context.get("macro_quotes") or {}
        xlk = _to_f(mq.get("XLK", {}).get("pct"))
        xlp = _to_f(mq.get("XLP", {}).get("pct"))
        tlt = _to_f(mq.get("TLT", {}).get("pct"))

        if vix is None and (xlk is None or xlp is None):
            return _na(self.factor_id, self.name, self.weight, "Sector ETF (XLK/XLP) and VIX telemetry not provided.")

        spread = (xlk - xlp) if (xlk is not None and xlp is not None) else None
        parts = []
        if spread is not None:
            parts.append(f"XLK-XLP {spread:+.2f}%")
        if tlt is not None:
            parts.append(f"TLT {tlt:+.2f}%")
        if vix is not None:
            parts.append(f"VIX {vix:.2f}")
        metric = " · ".join(parts)

        # Active Flight-to-Safety or Storm
        if (vix is not None and vix > 25.0) or (spread is not None and spread <= -2.5) or (
            tlt is not None and xlk is not None and tlt > 0.35 and xlk < -0.75
        ):
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.FAIL, 18.0, self.weight, metric,
                "Defensive Flight-to-Safety / elevated Storm regime — capital favors SGOV/staples over growth.",
                "CONTRADICTS",
            )
        if (vix is None or vix < 20.0) and (spread is None or spread >= 0.0):
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.PASS, 90.0, self.weight, metric,
                "Constructive Risk-On rotation with calm volatility supporting cyclical/growth participation.",
                "SUPPORTS",
            )
        return FactorCheckResult(
            self.factor_id, self.name, FactorStatus.WARNING, 56.0, self.weight, metric,
            "Transitional Storm Clouds rotation — offensive sectors rebounding, but VIX/rates still elevated.",
            "CAUTION",
        )


# =============================================================================
# 6. EARNINGS ANALYSIS
# =============================================================================
class EarningsAnalysisCheck:
    factor_id = 6
    name = "Earnings Analysis"
    weight = 1.0

    def evaluate(self, context: dict[str, Any]) -> FactorCheckResult:
        if context.get("is_market"):
            return _na(self.factor_id, self.name, self.weight, "Broad index ETF has no single-company EPS report.")

        rows = context.get("earnings_results") or []
        if not rows:
            return _na(self.factor_id, self.name, self.weight, "No verified earnings results supplied.")

        reported: list[tuple[str, float, float]] = []
        upcoming_dates: list[str] = []
        for r in rows:
            if not isinstance(r, dict):
                continue
            rep = r.get("report") if isinstance(r.get("report"), dict) else {}
            r_date = str(rep.get("date") or r.get("report_date") or "")[:10]
            eps = r.get("eps") if isinstance(r.get("eps"), dict) else {}
            act = _to_f(eps.get("actual"))
            est = _to_f(eps.get("estimate"))
            if act is not None and est is not None:
                reported.append((r_date, act, est))
            elif act is None and r_date:
                upcoming_dates.append(r_date)

        if not reported:
            return _na(self.factor_id, self.name, self.weight, "No completed EPS history found.")

        recent = reported[-4:]
        beats = sum(1 for _, a, e in recent if a > e)
        beat_rate = (beats / len(recent)) * 100.0

        # Check upcoming earnings proximity against as_of
        as_of_s = str(context.get("as_of") or "")[:10]
        days_to_next: int | None = None
        if as_of_s and upcoming_dates:
            try:
                cur_dt = datetime.fromisoformat(as_of_s)
                future_ds = []
                for ud in upcoming_dates:
                    try:
                        diff = (datetime.fromisoformat(ud) - cur_dt).days
                        if diff >= 0:
                            future_ds.append(diff)
                    except ValueError:
                        continue
                if future_ds:
                    days_to_next = min(future_ds)
            except ValueError:
                pass

        next_tag = f" · Next in {days_to_next}d" if days_to_next is not None else ""
        metric = f"{beats}/{len(recent)} EPS Beats ({beat_rate:.0f}%){next_tag}"

        if days_to_next is not None and days_to_next <= 3:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.FAIL, 20.0, self.weight, metric,
                f"Binary 72h Earnings Trap active ({days_to_next}d to report) — freeze fresh entries until digestion.",
                "CONTRADICTS",
            )
        if beat_rate >= 75.0 and (days_to_next is None or days_to_next > 14):
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.PASS, 90.0, self.weight, metric,
                f"Consistent earnings execution ({beats}/{len(recent)} EPS beats) with clear runway to next report.",
                "SUPPORTS",
            )
        if beat_rate >= 50.0:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.WARNING, 60.0, self.weight, metric,
                f"Mixed/pre-catalyst earnings profile ({beats}/{len(recent)} beats{next_tag}).",
                "CAUTION",
            )
        return FactorCheckResult(
            self.factor_id, self.name, FactorStatus.FAIL, 22.0, self.weight, metric,
            f"Weak earnings execution ({beats}/{len(recent)} beats) — operational trend contradicts longs.",
            "CONTRADICTS",
        )


# =============================================================================
# 7. FUNDAMENTAL ANALYSIS
# =============================================================================
class FundamentalAnalysisCheck:
    factor_id = 7
    name = "Fundamental Analysis"
    weight = 1.0

    def evaluate(self, context: dict[str, Any]) -> FactorCheckResult:
        fund = context.get("fundamentals") or {}
        pe = _to_f(fund.get("pe_ratio"))
        mc = _to_f(fund.get("market_cap"))
        div_y = _to_f(fund.get("dividend_yield"))
        if pe is None and mc is None:
            return _na(self.factor_id, self.name, self.weight, "Live fundamentals payload not supplied.")

        mc_tag = f"Cap ${mc/1e9:.1f}B" if (mc and mc >= 1e9) else (f"Cap ${mc/1e6:.0f}M" if mc else "")
        pe_tag = f"P/E {pe:.1f}x" if pe is not None else "P/E N/A"
        div_tag = f" · Div {div_y:.2f}%" if (div_y and div_y > 0) else ""
        metric = f"{pe_tag} · {mc_tag}{div_tag}".strip(" ·")

        if pe is None:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.WARNING, 55.0, self.weight, metric,
                "Trailing P/E unavailable; verify profitability and cash flow before sizing.",
                "CAUTION",
            )
        if pe <= 0:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.FAIL, 22.0, self.weight, metric,
                f"Negative trailing GAAP earnings ({pe:.1f}x P/E) — vulnerable during hawkish/high-yield regimes.",
                "CONTRADICTS",
            )
        if pe <= 35.0:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.PASS, 88.0, self.weight, metric,
                f"Profitable fundamentals at reasonable {pe:.1f}x P/E ({mc_tag}).",
                "SUPPORTS",
            )
        if pe <= 60.0:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.WARNING, 60.0, self.weight, metric,
                f"Profitable growth premium ({pe:.1f}x P/E) — sensitive to 10Y yield spikes.",
                "CAUTION",
            )
        return FactorCheckResult(
            self.factor_id, self.name, FactorStatus.WARNING, 48.0, self.weight, metric,
            f"Rich valuation multiple ({pe:.1f}x P/E) — requires rapid growth execution and calm rates.",
            "CAUTION",
        )


# =============================================================================
# 8. OPTIONS FLOW (GRACEFULLY NOT AVAILABLE WHEN ABSENT)
# =============================================================================
class OptionsFlowCheck:
    factor_id = 8
    name = "Options Flow"
    weight = 0.9

    def evaluate(self, context: dict[str, Any]) -> FactorCheckResult:
        opt = context.get("options_flow")
        if not isinstance(opt, dict) or not opt:
            return _na(self.factor_id, self.name, self.weight, "Live options flow / OI chain not supplied for this scan.")

        pc = _to_f(opt.get("put_call_ratio"))
        call_wall = _to_f(opt.get("call_wall"))
        put_wall = _to_f(opt.get("put_wall"))
        iv_rank = _to_f(opt.get("iv_rank"))
        if pc is None and call_wall is None and put_wall is None:
            return _na(self.factor_id, self.name, self.weight, "Options payload lacks P/C ratio and OI walls.")

        parts = []
        if pc is not None:
            parts.append(f"P/C {pc:.2f}")
        if put_wall is not None:
            parts.append(f"PutWall ${put_wall:.0f}")
        if call_wall is not None:
            parts.append(f"CallWall ${call_wall:.0f}")
        if iv_rank is not None:
            parts.append(f"IVR {iv_rank:.0f}")
        metric = " · ".join(parts)

        if pc is not None:
            if pc <= 0.85:
                return FactorCheckResult(
                    self.factor_id, self.name, FactorStatus.PASS, 86.0, self.weight, metric,
                    f"Constructive call-skewed options flow (P/C {pc:.2f}) supports upside structure.",
                    "SUPPORTS",
                )
            if pc <= 1.15:
                return FactorCheckResult(
                    self.factor_id, self.name, FactorStatus.WARNING, 58.0, self.weight, metric,
                    f"Balanced/hedged options positioning (P/C {pc:.2f}); respect Call/Put OI pin levels.",
                    "CAUTION",
                )
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.FAIL, 22.0, self.weight, metric,
                f"Heavy defensive Put skew (P/C {pc:.2f}) signals institutional downside hedging.",
                "CONTRADICTS",
            )

        return FactorCheckResult(
            self.factor_id, self.name, FactorStatus.WARNING, 58.0, self.weight, metric,
            "Options OI walls mapped; P/C ratio unavailable for directional skew.",
            "CAUTION",
        )


# =============================================================================
# 9. INSTITUTIONAL & INSIDER ACTIVITY (GRACEFULLY NOT AVAILABLE WHEN ABSENT)
# =============================================================================
class InstitutionalInsiderCheck:
    factor_id = 9
    name = "Institutional & Insider Activity"
    weight = 0.9

    def evaluate(self, context: dict[str, Any]) -> FactorCheckResult:
        inst = context.get("institutional_activity")
        if not isinstance(inst, dict) or not inst:
            return _na(self.factor_id, self.name, self.weight, "Verified Form 4 insider / 13F / analyst rating feed not supplied.")

        buy_pct = _to_f(inst.get("analyst_buy_pct"))
        net_ins = _to_f(inst.get("net_insider_usd"))
        note = str(inst.get("summary") or "").strip()
        if buy_pct is None and net_ins is None:
            return _na(self.factor_id, self.name, self.weight, "Institutional/insider feed lacks quantitative signal.")

        parts = []
        if buy_pct is not None:
            parts.append(f"Wall St Buy {buy_pct:.0f}%")
        if net_ins is not None:
            sign = "+" if net_ins >= 0 else "-"
            parts.append(f"Insider {sign}${abs(net_ins)/1e6:.1f}M")
        metric = " · ".join(parts)

        if (buy_pct is not None and buy_pct >= 65.0) and (net_ins is None or net_ins >= -5_000_000):
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.PASS, 86.0, self.weight, metric,
                note or f"Strong institutional backing ({metric}).",
                "SUPPORTS",
            )
        if net_ins is not None and net_ins >= 1_000_000 and (buy_pct is None or buy_pct >= 45.0):
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.PASS, 84.0, self.weight, metric,
                note or f"Notable open-market insider conviction ({metric}).",
                "SUPPORTS",
            )
        if (buy_pct is not None and buy_pct < 45.0) or (net_ins is not None and net_ins <= -25_000_000):
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.FAIL, 24.0, self.weight, metric,
                note or f"Weak institutional sponsorship or heavy insider selling ({metric}).",
                "CONTRADICTS",
            )
        return FactorCheckResult(
            self.factor_id, self.name, FactorStatus.WARNING, 58.0, self.weight, metric,
            note or f"Mixed institutional/insider conviction ({metric}).",
            "CAUTION",
        )


# =============================================================================
# 10. BACKTESTING (EMPIRICAL HISTORICAL EXPECTANCY ON THIS TICKER)
# =============================================================================
class BacktestingCheck:
    factor_id = 10
    name = "Backtesting"
    weight = 1.0

    def evaluate(self, context: dict[str, Any]) -> FactorCheckResult:
        all_series: dict[Timeframe, TimeframeSeries] = context.get("all_series") or {}
        daily = all_series.get(Timeframe.DAILY)
        if not daily or len(daily.bars) < 60:
            return _na(self.factor_id, self.name, self.weight, "Need >= 60 daily bars to backtest historical expectancy.")

        closes = [b.close for b in daily.bars]
        rsi_arr = _compute_rsi_series(closes, period=14)
        cur_rsi = rsi_arr[-1]
        if cur_rsi is None:
            return _na(self.factor_id, self.name, self.weight, "RSI history insufficient for regime backtest.")

        if cur_rsi < 40.0:
            bucket, lo_r, hi_r = "Oversold (RSI<40)", 0.0, 40.0
        elif cur_rsi <= 60.0:
            bucket, lo_r, hi_r = "Neutral (RSI 40-60)", 40.0, 60.0
        else:
            bucket, lo_r, hi_r = "Strong (RSI>60)", 60.0, 100.1

        horizon = 10
        fwd_rets: list[float] = []
        last_taken = -999
        for i in range(15, len(closes) - horizon):
            rv = rsi_arr[i]
            if rv is None or (i - last_taken) < 5:
                continue
            if lo_r <= rv < hi_r:
                ret_pct = ((closes[i + horizon] - closes[i]) / max(closes[i], 1e-6)) * 100.0
                fwd_rets.append(ret_pct)
                last_taken = i

        if len(fwd_rets) < 4:
            return _na(self.factor_id, self.name, self.weight, f"Fewer than 4 historical {bucket} samples to backtest.")

        wins = sum(1 for r in fwd_rets if r > 0.0)
        win_rate = (wins / len(fwd_rets)) * 100.0
        avg_ret = sum(fwd_rets) / len(fwd_rets)
        metric = f"{win_rate:.0f}% win · {avg_ret:+.1f}% 10d avg (n={len(fwd_rets)})"

        if win_rate >= 58.0 and avg_ret > 0.0:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.PASS, 86.0, self.weight, metric,
                f"Historical {bucket} setups won {wins}/{len(fwd_rets)} times ({avg_ret:+.1f}% avg 10-day return).",
                "SUPPORTS",
            )
        if win_rate < 45.0 and avg_ret <= 0.0:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.FAIL, 24.0, self.weight, metric,
                f"Historical {bucket} setups showed negative expectancy ({wins}/{len(fwd_rets)} wins, {avg_ret:+.1f}% avg 10d).",
                "CONTRADICTS",
            )
        return FactorCheckResult(
            self.factor_id, self.name, FactorStatus.WARNING, 58.0, self.weight, metric,
            f"Historical {bucket} expectancy is mixed ({wins}/{len(fwd_rets)} wins, {avg_ret:+.1f}% avg 10-day return).",
            "CAUTION",
        )


# =============================================================================
# 11. RISK MANAGEMENT
# =============================================================================
class RiskManagementCheck:
    factor_id = 11
    name = "Risk Management"
    weight = 1.1

    def evaluate(self, context: dict[str, Any]) -> FactorCheckResult:
        spot = float(context.get("live_price") or 0.0)
        supports: tuple[SupportLevelAssessment, ...] = tuple(context.get("support_levels") or ())
        tv_ann: dict[str, Any] = context.get("tv_annotations") or {}
        if spot <= 0 or not supports:
            return _na(self.factor_id, self.name, self.weight, "Missing live price or S1/S2 support floors for R:R.")

        s1 = supports[0].price
        risk_pct = ((spot - s1) / max(spot, 1e-6)) * 100.0
        if risk_pct < 0.4 and len(supports) > 1:
            s1 = supports[1].price
            risk_pct = ((spot - s1) / max(spot, 1e-6)) * 100.0

        # Find nearest structural overhead pivot / resistance ray above spot
        d_rays = (tv_ann.get("Daily") or {}).get("rays") or []
        above_prices = sorted(float(r["price"]) for r in d_rays if float(r.get("price", 0)) > spot * 1.015)
        if not above_prices:
            return _na(self.factor_id, self.name, self.weight, "No overhead resistance/target ray available for R:R.")

        # Prefer first meaningful structural target (>= 3% above spot) if available
        target_p = next((p for p in above_prices if p >= spot * 1.03), above_prices[0])
        reward_pct = ((target_p - spot) / max(spot, 1e-6)) * 100.0
        rr = reward_pct / max(risk_pct, 0.5)
        metric = f"R:R {rr:.2f}x (Risk -{risk_pct:.1f}% to ${s1:.2f} · Upside +{reward_pct:.1f}% to ${target_p:.2f})"

        if rr >= 2.0 and risk_pct <= 9.0:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.PASS, 88.0, self.weight, metric,
                f"Asymmetric {rr:.2f}x Reward/Risk with tight -{risk_pct:.1f}% structural stop buffer at ${s1:.2f}.",
                "SUPPORTS",
            )
        if rr < 1.2 or risk_pct > 15.0:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.FAIL, 20.0, self.weight, metric,
                f"Poor Reward/Risk ({rr:.2f}x) or oversized -{risk_pct:.1f}% stop distance — wait for closer floor.",
                "CONTRADICTS",
            )
        return FactorCheckResult(
            self.factor_id, self.name, FactorStatus.WARNING, 56.0, self.weight, metric,
            f"Moderate Reward/Risk ({rr:.2f}x, -{risk_pct:.1f}% to S1 ${s1:.2f}); stage patiently near floor.",
            "CAUTION",
        )


# =============================================================================
# 12. MARKET BREADTH
# =============================================================================
class MarketBreadthCheck:
    factor_id = 12
    name = "Market Breadth"
    weight = 1.0

    def evaluate(self, context: dict[str, Any]) -> FactorCheckResult:
        vix = _to_f(context.get("vix"))
        mq: dict[str, dict[str, Any]] = context.get("macro_quotes") or {}
        spy = _to_f(mq.get("SPY", {}).get("pct"))
        iwm = _to_f(mq.get("IWM", {}).get("pct"))
        hyg = _to_f(mq.get("HYG", {}).get("pct"))

        if vix is None and iwm is None and hyg is None:
            return _na(self.factor_id, self.name, self.weight, "Broad breadth feeds (IWM, HYG, VIX) not supplied.")

        parts = []
        if iwm is not None:
            parts.append(f"IWM {iwm:+.2f}%")
        if spy is not None:
            parts.append(f"SPY {spy:+.2f}%")
        if hyg is not None:
            parts.append(f"HYG {hyg:+.2f}%")
        if vix is not None:
            parts.append(f"VIX {vix:.2f}")
        metric = " · ".join(parts)

        iwm_lag = (iwm - spy) if (iwm is not None and spy is not None) else 0.0
        credit_stress = hyg is not None and hyg <= -0.75
        storm_vix = vix is not None and vix > 25.0

        if storm_vix or credit_stress or iwm_lag <= -2.5:
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.FAIL, 20.0, self.weight, metric,
                "Narrow/stressed breadth — elevated VIX, small-cap lag, or corporate credit pressure.",
                "CONTRADICTS",
            )
        if (vix is None or vix < 20.0) and iwm_lag >= -0.5 and (hyg is None or hyg >= -0.25):
            return FactorCheckResult(
                self.factor_id, self.name, FactorStatus.PASS, 90.0, self.weight, metric,
                "Healthy broadening participation across small caps (IWM), credit (HYG), and calm VIX.",
                "SUPPORTS",
            )
        return FactorCheckResult(
            self.factor_id, self.name, FactorStatus.WARNING, 58.0, self.weight, metric,
            "Improving breadth (IWM/HYG stable) but VIX remains in elevated 20–25 caution range.",
            "CAUTION",
        )


DEFAULT_12_CHECKS: tuple[MarketValidationCheckProtocol, ...] = (
    VolumeProfileCheck(),
    RelativeVolumeCheck(),
    MultiTimeframeCheck(),
    RelativeStrengthCheck(),
    SectorRotationCheck(),
    EarningsAnalysisCheck(),
    FundamentalAnalysisCheck(),
    OptionsFlowCheck(),
    InstitutionalInsiderCheck(),
    BacktestingCheck(),
    RiskManagementCheck(),
    MarketBreadthCheck(),
)


class TwelveFactorMarketValidator:
    """Implements TwelveFactorValidatorProtocol with pluggable sub-rules & N/A-safe normalization."""

    def __init__(self, checks: tuple[MarketValidationCheckProtocol, ...] | None = None) -> None:
        self._checks: tuple[MarketValidationCheckProtocol, ...] = checks or DEFAULT_12_CHECKS

    @property
    def checks(self) -> tuple[MarketValidationCheckProtocol, ...]:
        return self._checks

    def evaluate(self, context: dict[str, Any]) -> TwelveFactorValidationReport:
        sym = str(context.get("symbol", "UNKNOWN")).upper()
        results: list[FactorCheckResult] = [chk.evaluate(context) for chk in self._checks]

        avail = [r for r in results if r.status != FactorStatus.NOT_AVAILABLE and r.score is not None]
        pass_cnt = sum(1 for r in results if r.status == FactorStatus.PASS)
        warn_cnt = sum(1 for r in results if r.status == FactorStatus.WARNING)
        fail_cnt = sum(1 for r in results if r.status == FactorStatus.FAIL)
        na_cnt = sum(1 for r in results if r.status == FactorStatus.NOT_AVAILABLE)

        if len(avail) >= 3:
            w_sum = sum(r.weight for r in avail)
            overall = sum((r.score or 0.0) * r.weight for r in avail) / max(w_sum, 1e-6)
            if overall >= 75.0:
                verdict = "STRONG SUPPORT"
            elif overall >= 60.0:
                verdict = "MODERATE SUPPORT"
            elif overall >= 45.0:
                verdict = "MIXED / CAUTION"
            else:
                verdict = "WEAK / CONTRADICTED"
        else:
            overall = None
            verdict = "INSUFFICIENT DATA"

        supporting = tuple(r.name for r in results if r.status == FactorStatus.PASS)
        contradicting = tuple(r.name for r in results if r.status == FactorStatus.FAIL)
        caution = tuple(r.name for r in results if r.status == FactorStatus.WARNING)
        unavailable = tuple(r.name for r in results if r.status == FactorStatus.NOT_AVAILABLE)

        vp_poc = vp_vah = vp_val = None
        for r in results:
            if r.factor_id == 1 and r.meta:
                vp_poc = _to_f(r.meta.get("poc"))
                vp_vah = _to_f(r.meta.get("vah"))
                vp_val = _to_f(r.meta.get("val"))
                break

        return TwelveFactorValidationReport(
            symbol=sym,
            overall_score=overall,
            verdict=verdict,
            available_count=len(avail),
            total_count=len(results),
            pass_count=pass_cnt,
            warning_count=warn_cnt,
            fail_count=fail_cnt,
            na_count=na_cnt,
            checks=tuple(results),
            supporting=supporting,
            contradicting=contradicting,
            caution=caution,
            unavailable=unavailable,
            volume_profile_poc=vp_poc,
            volume_profile_vah=vp_vah,
            volume_profile_val=vp_val,
        )
