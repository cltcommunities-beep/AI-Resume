"""Programmatic 12-Month Unfilled Open Gap Scanner (MVVMC Domain Service).

Detects unfilled Lower Open Gaps (downside magnets below spot) and Upper Open Gaps
(upside fill magnets / overhead resistance above spot) across up to 252 daily bars.
"""

from __future__ import annotations

from typing import Any

from .models import TimeframeSeries


class TwelveMonthOpenGapScanner:
    """Implements OpenGapScannerProtocol with strict partial-fill trimming."""

    def scan(
        self,
        daily: TimeframeSeries | None,
        spot: float,
        min_gap_pct: float = 0.5,
        lookback_bars: int = 252,
    ) -> dict[str, Any]:
        if not daily or not daily.bars or len(daily.bars) < 2 or spot <= 0:
            return {
                "scanned_bars": 0,
                "lower_gaps": [],
                "upper_gaps": [],
                "lower_count": 0,
                "upper_count": 0,
                "summary_badge": "12M Gaps Below: 0 ✅",
            }

        bars = [b for b in daily.bars if not getattr(b, "interpolated", False)]
        if len(bars) > lookback_bars:
            bars = bars[-lookback_bars:]
        n = len(bars)

        raw_unfilled: list[dict[str, Any]] = []
        for i in range(1, n):
            prev_b = bars[i - 1]
            curr_b = bars[i]
            if prev_b.high <= 0 or prev_b.low <= 0:
                continue

            # Up-gap -> leaves an unfilled void BELOW current price unless filled later
            if curr_b.low > prev_b.high:
                init_pct = ((curr_b.low - prev_b.high) / prev_b.high) * 100.0
                if init_pct >= min_gap_pct:
                    g_lo = prev_b.high
                    g_hi = curr_b.low
                    filled = False
                    for j in range(i + 1, n):
                        if bars[j].low <= g_lo:
                            filled = True
                            break
                        if bars[j].low < g_hi:
                            g_hi = bars[j].low
                    rem_pct = ((g_hi - g_lo) / prev_b.high) * 100.0
                    if not filled and rem_pct >= 0.25 and g_hi > g_lo:
                        raw_unfilled.append(
                            {
                                "date": str(curr_b.timestamp)[:10],
                                "low": round(g_lo, 2),
                                "high": round(g_hi, 2),
                                "gap_pct": round(rem_pct, 2),
                                "origin_dir": "UP_GAP",
                            }
                        )

            # Down-gap -> leaves an unfilled void ABOVE current price unless filled later
            elif curr_b.high < prev_b.low:
                init_pct = ((prev_b.low - curr_b.high) / prev_b.low) * 100.0
                if init_pct >= min_gap_pct:
                    g_lo = curr_b.high
                    g_hi = prev_b.low
                    filled = False
                    for j in range(i + 1, n):
                        if bars[j].high >= g_hi:
                            filled = True
                            break
                        if bars[j].high > g_lo:
                            g_lo = bars[j].high
                    rem_pct = ((g_hi - g_lo) / prev_b.low) * 100.0
                    if not filled and rem_pct >= 0.25 and g_hi > g_lo:
                        raw_unfilled.append(
                            {
                                "date": str(curr_b.timestamp)[:10],
                                "low": round(g_lo, 2),
                                "high": round(g_hi, 2),
                                "gap_pct": round(rem_pct, 2),
                                "origin_dir": "DOWN_GAP",
                            }
                        )

        lower_gaps: list[dict[str, Any]] = []
        upper_gaps: list[dict[str, Any]] = []
        for g in raw_unfilled:
            if g["high"] <= spot * 1.002:
                dist = round(((g["high"] - spot) / spot) * 100.0, 1)
                lower_gaps.append(
                    {
                        **g,
                        "side": "LOWER",
                        "dist_pct": dist,
                        "label": f"⚠️ Gap Magnet ${g['low']:.2f}–${g['high']:.2f}",
                    }
                )
            elif g["low"] >= spot * 0.998:
                dist = round(((g["low"] - spot) / spot) * 100.0, 1)
                upper_gaps.append(
                    {
                        **g,
                        "side": "UPPER",
                        "dist_pct": dist,
                        "label": f"🎯 Upper Gap ${g['low']:.2f}–${g['high']:.2f}",
                    }
                )

        # Nearest to spot first; cap canvas display to top 4 per side so view stays clean
        lower_gaps.sort(key=lambda x: -x["high"])
        upper_gaps.sort(key=lambda x: x["low"])

        lo_cnt = len(lower_gaps)
        up_cnt = len(upper_gaps)
        if lo_cnt == 0:
            badge = f"12M Gaps Below: 0 ✅" + (f" · Above: {up_cnt}" if up_cnt else "")
        else:
            nearest = lower_gaps[0]
            badge = f"⚠️ Gaps Below: {lo_cnt} (${nearest['low']:.2f}–${nearest['high']:.2f})" + (
                f" · Above: {up_cnt}" if up_cnt else ""
            )

        return {
            "scanned_bars": n,
            "lower_gaps": lower_gaps[:4],
            "upper_gaps": upper_gaps[:4],
            "lower_count": lo_cnt,
            "upper_count": up_cnt,
            "summary_badge": badge,
        }
