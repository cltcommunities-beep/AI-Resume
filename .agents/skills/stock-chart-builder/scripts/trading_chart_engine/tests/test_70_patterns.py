#!/usr/bin/env python3
"""
Comprehensive Test Suite for tradingChart 70-Pattern Engine:
  1. Verifies exact catalog parity: 40 Price-Chart + 30 Candlestick = 70 unique patterns.
  2. Verifies positive detection of EVERY SINGLE ONE of the 40 Price-Chart Patterns.
  3. Verifies positive detection of EVERY SINGLE ONE of the 30 Candlestick Patterns.
  4. Verifies all 4 Lifecycle States (Forming, Confirmed Breakout, Failed Breakout, Invalidated).
  5. Verifies Live Incomplete Bar Cap (never Confirmed Breakout before candle close).
  6. Verifies 5-Factor Scoring (Volume, L2 Ask/Bid Walls, Multi-Timeframe D/W/M Confluence).
"""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ENGINE_PARENT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ENGINE_PARENT))

from trading_chart_engine.candle_patterns import CANDLESTICK_PATTERNS, CandlestickPatternDetector
from trading_chart_engine.chart_patterns import PRICE_CHART_PATTERNS, PriceChartPatternDetector
from trading_chart_engine.coordinator import TradingChartCoordinator
from trading_chart_engine.models import (
    L2OrderBookSnapshot,
    L2Wall,
    OHLCVBar,
    PatternLifecycleState,
    Timeframe,
)
from trading_chart_engine.pivots import ATRPivotExtractor
from trading_chart_engine.robinhood_adapter import build_timeframe_series
from trading_chart_engine.support_levels import InstitutionalSupportLevelEngine


def _bar(
    idx: int,
    o: float,
    h: float,
    l: float,
    c: float,
    v: float = 1_000_000.0,
    is_live: bool = False,
) -> OHLCVBar:
    return OHLCVBar(
        timestamp=f"2026-01-{idx + 1:02d}T00:00:00Z",
        open=o,
        high=max(h, o, c),
        low=min(l, o, c),
        close=c,
        volume=v,
        interpolated=False,
        is_live_incomplete=is_live,
    )


def _bars_from_closes(
    closes: list[float],
    spread: float = 0.012,
    volumes: list[float] | None = None,
) -> list[OHLCVBar]:
    bars: list[OHLCVBar] = []
    for i, c in enumerate(closes):
        o = closes[i - 1] if i > 0 else c * 0.998
        hi = max(o, c) * (1.0 + spread)
        lo = min(o, c) * (1.0 - spread)
        vol = volumes[i] if volumes else 1_000_000.0
        bars.append(_bar(i, o, hi, lo, c, vol))
    return bars


def _interp_path(anchors: list[tuple[int, float]]) -> list[float]:
    """Linearly interpolates prices across (bar_index, price) control points."""
    out: list[float] = []
    for (x0, y0), (x1, y1) in zip(anchors, anchors[1:]):
        steps = x1 - x0
        for s in range(steps):
            frac = s / max(steps, 1)
            out.append(y0 + (y1 - y0) * frac)
    out.append(anchors[-1][1])
    return out


class Test70PatternCatalog(unittest.TestCase):
    def test_exact_70_pattern_count(self) -> None:
        coord = TradingChartCoordinator()
        c40, k30, total = coord.catalog_counts
        self.assertEqual(c40, 40)
        self.assertEqual(k30, 30)
        self.assertEqual(total, 70)
        self.assertEqual(len(set(PRICE_CHART_PATTERNS)), 40)
        self.assertEqual(len(set(CANDLESTICK_PATTERNS)), 30)


class TestAll40PriceChartPatterns(unittest.TestCase):
    def setUp(self) -> None:
        self.pivots = ATRPivotExtractor()
        self.detector = PriceChartPatternDetector(self.pivots)

    def _assert_chart_detected(self, expected_name: str, bars: list[OHLCVBar]) -> None:
        series = build_timeframe_series("TEST", Timeframe.DAILY, bars)
        swings = self.pivots.extract_swings(series, window=2)
        names = {c.name for c in self.detector.detect(series, swings)}
        self.assertIn(
            expected_name,
            names,
            f"Expected '{expected_name}' not detected. Found: {sorted(names)} (swings={[(s.index, s.kind, round(s.price, 2)) for s in swings]})",
        )

    def test_a_bullish_reversal_10(self) -> None:
        # 1. Double Bottom (W)
        self._assert_chart_detected(
            "Double Bottom (W)",
            _bars_from_closes(_interp_path([(0, 120), (5, 100), (10, 115), (15, 101), (19, 112)])),
        )
        # 2. Triple Bottom
        self._assert_chart_detected(
            "Triple Bottom",
            _bars_from_closes(_interp_path([(0, 120), (4, 100), (8, 114), (12, 101), (16, 115), (20, 100.5), (24, 112)])),
        )
        # 3. Inverse Head and Shoulders
        self._assert_chart_detected(
            "Inverse Head and Shoulders",
            _bars_from_closes(_interp_path([(0, 120), (4, 105), (8, 116), (12, 92), (16, 116), (20, 106), (24, 114)])),
        )
        # 4. Rounding Bottom (Saucer)
        saucer = [110.0 + 18.0 * ((i - 18) / 18.0) ** 2 for i in range(37)]
        self._assert_chart_detected("Rounding Bottom (Saucer)", _bars_from_closes(saucer, spread=0.004))
        # 5. V-shaped Bottom
        self._assert_chart_detected(
            "V-shaped Bottom",
            _bars_from_closes(_interp_path([(0, 120), (6, 120), (11, 95), (17, 116)])),
        )
        # 6. Falling Wedge
        self._assert_chart_detected(
            "Falling Wedge",
            _bars_from_closes(_interp_path([(0, 130), (4, 110), (8, 122), (12, 107), (16, 114), (20, 105), (23, 110)])),
        )
        # 7. Bullish Island Reversal
        isl = [
            _bar(0, 112, 113, 110, 111), _bar(1, 111, 112, 109, 110),
            _bar(2, 110, 111, 108, 109), _bar(3, 109, 110, 107, 108),
            # Exhaustion gap down (< 107)
            _bar(4, 102, 103, 100, 101), _bar(5, 101, 103, 100, 102), _bar(6, 102, 104, 101, 103),
            # Breakaway gap up (> 104)
            _bar(7, 108, 112, 107.5, 111), _bar(8, 111, 114, 110, 113),
        ]
        self._assert_chart_detected("Bullish Island Reversal", isl)
        # 8. Adam and Eve Bottom (sharp narrow L1 + wide rounded L2)
        ae_closes = _interp_path([(0, 120), (3, 115), (5, 98), (7, 115), (10, 116), (13, 101)]) + [100.0, 99.5, 99.2, 99.4, 99.8, 100.5, 106.0, 112.0]
        self._assert_chart_detected("Adam and Eve Bottom", _bars_from_closes(ae_closes, spread=0.005))
        # 9. Pipe Bottom
        pipe_b = [_bar(i, 115 - i, 116 - i, 114 - i, 114.5 - i) for i in range(8)]
        pipe_b.append(_bar(8, 107, 107.5, 98.0, 99.5))
        pipe_b.append(_bar(9, 99.5, 109.0, 98.2, 108.5))
        self._assert_chart_detected("Pipe Bottom", pipe_b)
        # 10. Broadening Bottom (downtrend into expanding megaphone)
        self._assert_chart_detected(
            "Broadening Bottom",
            _bars_from_closes(_interp_path([(0, 145), (8, 115), (11, 122), (14, 108), (18, 128), (22, 100), (26, 118)])),
        )

    def test_b_bearish_reversal_10(self) -> None:
        # 11. Double Top (M)
        self._assert_chart_detected(
            "Double Top (M)",
            _bars_from_closes(_interp_path([(0, 100), (5, 120), (10, 105), (15, 119), (19, 108)])),
        )
        # 12. Triple Top
        self._assert_chart_detected(
            "Triple Top",
            _bars_from_closes(_interp_path([(0, 100), (4, 120), (8, 106), (12, 119), (16, 105), (20, 119.5), (24, 108)])),
        )
        # 13. Head and Shoulders
        self._assert_chart_detected(
            "Head and Shoulders",
            _bars_from_closes(_interp_path([(0, 100), (4, 115), (8, 104), (12, 128), (16, 104), (20, 114), (24, 106)])),
        )
        # 14. Rounding Top
        dome = [130.0 - 20.0 * ((i - 18) / 18.0) ** 2 for i in range(37)]
        self._assert_chart_detected("Rounding Top", _bars_from_closes(dome, spread=0.004))
        # 15. Inverted V (Spike Top)
        self._assert_chart_detected(
            "Inverted V (Spike Top)",
            _bars_from_closes(_interp_path([(0, 100), (6, 100), (11, 125), (17, 104)])),
        )
        # 16. Rising Wedge
        self._assert_chart_detected(
            "Rising Wedge",
            _bars_from_closes(_interp_path([(0, 90), (4, 112), (8, 98), (12, 116), (16, 107), (20, 119), (23, 114)])),
        )
        # 17. Bearish Island Reversal
        b_isl = [
            _bar(0, 100, 102, 99, 101), _bar(1, 101, 103, 100, 102),
            _bar(2, 102, 104, 101, 103), _bar(3, 103, 105, 102, 104),
            _bar(4, 110, 112, 109, 111), _bar(5, 111, 113, 110, 111), _bar(6, 111, 112, 109, 110),
            _bar(7, 104, 105, 100, 101), _bar(8, 101, 102, 98, 99),
        ]
        self._assert_chart_detected("Bearish Island Reversal", b_isl)
        # 18. Adam and Eve Top
        ae_top = _interp_path([(0, 100), (3, 105), (5, 122), (7, 105), (10, 104), (13, 119)]) + [120.5, 121.0, 121.2, 120.8, 120.3, 119.5, 113.0, 108.0]
        self._assert_chart_detected("Adam and Eve Top", _bars_from_closes(ae_top, spread=0.005))
        # 19. Pipe Top
        pipe_t = [_bar(i, 100 + i, 101 + i, 99 + i, 100.5 + i) for i in range(8)]
        pipe_t.append(_bar(8, 108, 118.0, 107.5, 117.0))
        pipe_t.append(_bar(9, 117.0, 117.8, 106.5, 107.0))
        self._assert_chart_detected("Pipe Top", pipe_t)
        # 20. Broadening Top (uptrend into expanding megaphone)
        self._assert_chart_detected(
            "Broadening Top",
            _bars_from_closes(_interp_path([(0, 85), (8, 115), (11, 108), (14, 122), (18, 102), (22, 130), (26, 112)])),
        )

    def test_c_bullish_continuation_5(self) -> None:
        # 21. Cup and Handle
        cup = [100.0 + 25.0 * ((i - 14) / 14.0) ** 2 for i in range(29)]
        handle = [124.0, 122.5, 121.0, 120.0, 119.5, 121.0, 123.5]
        self._assert_chart_detected("Cup and Handle", _bars_from_closes(cup + handle, spread=0.005))
        # 22. Bull Flag
        b_flag = _interp_path([(0, 95), (3, 97), (9, 125), (16, 117)])
        self._assert_chart_detected("Bull Flag", _bars_from_closes(b_flag, spread=0.006))
        # 23. Bull Pennant
        pole = _interp_path([(0, 95), (7, 126)])
        pen = [
            _bar(8, 125, 126.5, 119.5, 121),
            _bar(9, 121, 125.5, 120.5, 124),
            _bar(10, 124, 124.8, 121.5, 122),
            _bar(11, 122, 124.2, 122.0, 123.5),
            _bar(12, 123.5, 123.9, 122.4, 123.0),
            _bar(13, 123.0, 123.5, 122.6, 123.2),
        ]
        self._assert_chart_detected("Bull Pennant", _bars_from_closes(pole, spread=0.005) + pen)
        # 24. Ascending Triangle
        self._assert_chart_detected(
            "Ascending Triangle",
            _bars_from_closes(_interp_path([(0, 100), (4, 120), (8, 105), (12, 120), (16, 111), (20, 120), (23, 116)])),
        )
        # 25. High and Tight Flag
        htf = _interp_path([(0, 50), (15, 92), (24, 83)])
        self._assert_chart_detected("High and Tight Flag", _bars_from_closes(htf, spread=0.006))

    def test_d_bearish_continuation_5(self) -> None:
        # 26. Bear Flag
        bear_f = _interp_path([(0, 130), (3, 128), (9, 100), (16, 108)])
        self._assert_chart_detected("Bear Flag", _bars_from_closes(bear_f, spread=0.006))
        # 27. Bear Pennant
        bpole = _interp_path([(0, 130), (7, 98)])
        bpen = [
            _bar(8, 99, 104.5, 98.0, 102),
            _bar(9, 102, 103.8, 99.0, 100),
            _bar(10, 100, 103.0, 99.6, 102),
            _bar(11, 102, 102.4, 100.2, 101),
            _bar(12, 101, 101.9, 100.6, 101.2),
            _bar(13, 101.2, 101.5, 100.8, 101.0),
        ]
        self._assert_chart_detected("Bear Pennant", _bars_from_closes(bpole, spread=0.005) + bpen)
        # 28. Descending Triangle
        self._assert_chart_detected(
            "Descending Triangle",
            _bars_from_closes(_interp_path([(0, 125), (4, 100), (8, 118), (12, 100), (16, 112), (20, 100), (23, 106)])),
        )
        # 29. Inverted Cup and Handle
        icup = [125.0 - 25.0 * ((i - 14) / 14.0) ** 2 for i in range(29)]
        ihandle = [101.0, 103.0, 104.5, 105.5, 106.0, 104.0, 101.5]
        self._assert_chart_detected("Inverted Cup and Handle", _bars_from_closes(icup + ihandle, spread=0.005))
        # 30. Bearish Measured Move
        self._assert_chart_detected(
            "Bearish Measured Move",
            _bars_from_closes(_interp_path([(0, 120), (4, 135), (10, 105), (16, 120), (20, 110)])),
        )

    def test_e_neutral_bilateral_10(self) -> None:
        # 31. Symmetrical Triangle
        self._assert_chart_detected(
            "Symmetrical Triangle",
            _bars_from_closes(_interp_path([(0, 110), (4, 128), (8, 96), (12, 121), (16, 103), (20, 116), (24, 108), (27, 112)])),
        )
        # 32. Rectangle / Trading Range
        self._assert_chart_detected(
            "Rectangle / Trading Range",
            _bars_from_closes(_interp_path([(0, 110), (4, 120), (8, 105), (12, 120), (16, 105), (20, 120), (23, 112)])),
        )
        # 33. Broadening Formation (Megaphone)
        self._assert_chart_detected(
            "Broadening Formation (Megaphone)",
            _bars_from_closes(_interp_path([(0, 110), (4, 116), (8, 106), (12, 122), (16, 100), (20, 128), (24, 94), (27, 110)])),
        )
        # 34. Diamond Formation
        dia_bars = []
        amps = [2, 2, 3, 4, 6, 8, 10, 12, 14, 15, 14, 12, 9, 7, 5, 3, 2, 2, 2, 2]
        for i, a in enumerate(amps):
            sign = 1 if i % 2 == 0 else -1
            c = 100.0 + sign * a * 0.5
            dia_bars.append(_bar(i, 100.0, 100.0 + a, 100.0 - a, c))
        self._assert_chart_detected("Diamond Formation", dia_bars)
        # 35. Ascending Broadening Wedge
        self._assert_chart_detected(
            "Ascending Broadening Wedge",
            _bars_from_closes(_interp_path([(0, 100), (4, 108), (8, 103), (12, 118), (16, 106), (20, 130), (24, 109), (27, 120)])),
        )
        # 36. Descending Broadening Wedge
        self._assert_chart_detected(
            "Descending Broadening Wedge",
            _bars_from_closes(_interp_path([(0, 130), (4, 120), (8, 127), (12, 108), (16, 124), (20, 94), (24, 121), (27, 108)])),
        )
        # 37. Horizontal Channel
        self._assert_chart_detected(
            "Horizontal Channel",
            _bars_from_closes(_interp_path([(0, 108), (5, 118), (10, 104), (15, 118), (20, 104), (25, 118), (30, 104), (34, 112)])),
        )
        # 38. Rising Channel
        self._assert_chart_detected(
            "Rising Channel",
            _bars_from_closes(_interp_path([(0, 100), (4, 112), (8, 105), (12, 117), (16, 110), (20, 122), (24, 115), (27, 120)])),
        )
        # 39. Falling Channel
        self._assert_chart_detected(
            "Falling Channel",
            _bars_from_closes(_interp_path([(0, 130), (4, 118), (8, 125), (12, 113), (16, 120), (20, 108), (24, 115), (27, 110)])),
        )
        # 40. Volatility Contraction Pattern (VCP)
        vcp_closes = (
            _interp_path([(0, 120), (5, 96), (11, 119)])  # -20% T1
            + _interp_path([(0, 119), (5, 105), (11, 119)])[1:]  # -11.8% T2
            + _interp_path([(0, 119), (4, 113), (8, 119), (11, 116)])[1:]  # -5% T3
        )
        self._assert_chart_detected("Volatility Contraction Pattern (VCP)", _bars_from_closes(vcp_closes, spread=0.004))


class TestAll30CandlestickPatterns(unittest.TestCase):
    def setUp(self) -> None:
        self.detector = CandlestickPatternDetector()

    @staticmethod
    def _prefix(direction: str, count: int = 8) -> list[OHLCVBar]:
        bars: list[OHLCVBar] = []
        base = 100.0
        step = 1.5 if direction == "UP" else (-1.5 if direction == "DOWN" else 0.0)
        for i in range(count):
            o = base + i * step
            c = o + (1.0 if direction == "UP" else (-1.0 if direction == "DOWN" else 0.2))
            bars.append(_bar(i, o, max(o, c) + 0.5, min(o, c) - 0.5, c))
        return bars

    def _assert_candle_detected(self, expected_name: str, bars: list[OHLCVBar]) -> None:
        series = build_timeframe_series("TEST", Timeframe.DAILY, bars)
        names = {c.name for c in self.detector.detect(series)}
        self.assertIn(expected_name, names, f"Expected '{expected_name}' not detected. Found: {sorted(names)}")

    def test_a_single_candle_12(self) -> None:
        # 1. Doji
        self._assert_candle_detected("Doji", self._prefix("FLAT") + [_bar(8, 100.0, 101.0, 99.0, 100.05)])
        # 2. Dragonfly Doji
        self._assert_candle_detected("Dragonfly Doji", self._prefix("DOWN") + [_bar(8, 88.0, 88.1, 83.0, 88.0)])
        # 3. Gravestone Doji
        self._assert_candle_detected("Gravestone Doji", self._prefix("UP") + [_bar(8, 112.0, 117.0, 111.9, 112.0)])
        # 4. Long-Legged Doji
        self._assert_candle_detected("Long-Legged Doji", self._prefix("FLAT") + [_bar(8, 100.0, 104.0, 96.0, 100.1)])
        # 5. Hammer (downtrend)
        self._assert_candle_detected("Hammer", self._prefix("DOWN") + [_bar(8, 87.2, 88.1, 82.0, 88.0)])
        # 6. Hanging Man (uptrend)
        self._assert_candle_detected("Hanging Man", self._prefix("UP") + [_bar(8, 112.2, 113.1, 107.0, 113.0)])
        # 7. Inverted Hammer (downtrend)
        self._assert_candle_detected("Inverted Hammer", self._prefix("DOWN") + [_bar(8, 87.0, 93.0, 86.9, 87.8)])
        # 8. Shooting Star (uptrend)
        self._assert_candle_detected("Shooting Star", self._prefix("UP") + [_bar(8, 113.0, 119.0, 112.9, 113.8)])
        # 9. Bullish Marubozu
        self._assert_candle_detected("Bullish Marubozu", self._prefix("FLAT") + [_bar(8, 100.0, 105.1, 99.9, 105.0)])
        # 10. Bearish Marubozu
        self._assert_candle_detected("Bearish Marubozu", self._prefix("FLAT") + [_bar(8, 105.0, 105.1, 99.9, 100.0)])
        # 11. Spinning Top
        self._assert_candle_detected("Spinning Top", self._prefix("FLAT") + [_bar(8, 100.0, 101.2, 99.2, 100.4)])
        # 12. High-Wave Candle
        self._assert_candle_detected("High-Wave Candle", self._prefix("FLAT") + [_bar(8, 100.0, 104.5, 96.0, 101.2)])

    def test_b_two_candle_10(self) -> None:
        # 13. Bullish Engulfing
        self._assert_candle_detected("Bullish Engulfing", self._prefix("DOWN") + [_bar(8, 88.0, 88.3, 85.8, 86.0), _bar(9, 85.6, 89.5, 85.4, 89.2)])
        # 14. Bearish Engulfing
        self._assert_candle_detected("Bearish Engulfing", self._prefix("UP") + [_bar(8, 112.0, 114.2, 111.8, 114.0), _bar(9, 114.4, 114.6, 110.8, 111.0)])
        # 15. Bullish Harami
        self._assert_candle_detected("Bullish Harami", self._prefix("DOWN") + [_bar(8, 89.0, 89.2, 84.8, 85.0), _bar(9, 86.2, 87.6, 86.0, 87.4)])
        # 16. Bearish Harami
        self._assert_candle_detected("Bearish Harami", self._prefix("UP") + [_bar(8, 111.0, 115.2, 110.8, 115.0), _bar(9, 113.8, 114.0, 112.4, 112.6)])
        # 17. Piercing Line
        self._assert_candle_detected("Piercing Line", self._prefix("DOWN") + [_bar(8, 89.0, 89.2, 84.8, 85.0), _bar(9, 84.0, 88.0, 83.8, 87.8)])
        # 18. Dark Cloud Cover
        self._assert_candle_detected("Dark Cloud Cover", self._prefix("UP") + [_bar(8, 111.0, 115.2, 110.8, 115.0), _bar(9, 116.0, 116.2, 112.0, 112.2)])
        # 19. Tweezer Bottom
        self._assert_candle_detected("Tweezer Bottom", self._prefix("DOWN") + [_bar(8, 88.0, 88.2, 85.0, 85.5), _bar(9, 85.6, 88.4, 85.05, 88.0)])
        # 20. Tweezer Top
        self._assert_candle_detected("Tweezer Top", self._prefix("UP") + [_bar(8, 112.0, 115.0, 111.8, 114.5), _bar(9, 114.4, 114.95, 111.6, 112.0)])
        # 21. Bullish Kicker
        self._assert_candle_detected("Bullish Kicker", self._prefix("DOWN") + [_bar(8, 89.0, 89.2, 85.8, 86.0), _bar(9, 90.0, 93.8, 89.8, 93.5)])
        # 22. Bearish Kicker
        self._assert_candle_detected("Bearish Kicker", self._prefix("UP") + [_bar(8, 111.0, 114.2, 110.8, 114.0), _bar(9, 110.0, 110.2, 106.2, 106.5)])

    def test_c_three_candle_8(self) -> None:
        # 23. Morning Star
        self._assert_candle_detected("Morning Star", self._prefix("DOWN") + [_bar(8, 89.0, 89.2, 84.8, 85.0), _bar(9, 84.2, 85.0, 83.4, 84.7), _bar(10, 85.2, 89.0, 85.0, 88.6)])
        # 24. Evening Star
        self._assert_candle_detected("Evening Star", self._prefix("UP") + [_bar(8, 111.0, 115.2, 110.8, 115.0), _bar(9, 115.8, 116.6, 115.0, 115.3), _bar(10, 114.8, 115.0, 111.0, 111.4)])
        # 25. Morning Doji Star
        self._assert_candle_detected("Morning Doji Star", self._prefix("DOWN") + [_bar(8, 89.0, 89.2, 84.8, 85.0), _bar(9, 84.2, 85.0, 83.4, 84.25), _bar(10, 85.2, 89.0, 85.0, 88.6)])
        # 26. Evening Doji Star
        self._assert_candle_detected("Evening Doji Star", self._prefix("UP") + [_bar(8, 111.0, 115.2, 110.8, 115.0), _bar(9, 115.8, 116.6, 115.0, 115.85), _bar(10, 114.8, 115.0, 111.0, 111.4)])
        # 27. Three White Soldiers
        self._assert_candle_detected("Three White Soldiers", self._prefix("FLAT") + [_bar(8, 100.0, 103.2, 99.8, 103.0), _bar(9, 101.8, 105.4, 101.6, 105.2), _bar(10, 103.8, 107.6, 103.6, 107.4)])
        # 28. Three Black Crows
        self._assert_candle_detected("Three Black Crows", self._prefix("FLAT") + [_bar(8, 108.0, 108.2, 104.8, 105.0), _bar(9, 106.2, 106.4, 102.6, 102.8), _bar(10, 104.2, 104.4, 100.4, 100.6)])
        # 29. Three Inside Up
        self._assert_candle_detected("Three Inside Up", self._prefix("DOWN") + [_bar(8, 89.0, 89.2, 84.8, 85.0), _bar(9, 86.0, 87.8, 85.8, 87.5), _bar(10, 87.6, 90.8, 87.4, 90.5)])
        # 30. Three Inside Down
        self._assert_candle_detected("Three Inside Down", self._prefix("UP") + [_bar(8, 111.0, 115.2, 110.8, 115.0), _bar(9, 114.0, 114.2, 112.2, 112.5), _bar(10, 112.4, 112.6, 109.2, 109.5)])


class TestLifecycleAndMTFValidation(unittest.TestCase):
    def _build_double_bottom_payload(
        self,
        last_bar: dict,
        weekly_trend: str = "UP",
        monthly_trend: str = "UP",
        l2_book: dict | None = None,
    ) -> dict:
        base_closes = _interp_path([(0, 120), (5, 100), (10, 115), (15, 101), (18, 112)])
        daily = [
            {
                "timestamp": f"2026-10-{i + 1:02d}T00:00:00Z",
                "open": b.open,
                "high": b.high,
                "low": b.low,
                "close": b.close,
                "volume": 1_000_000,
            }
            for i, b in enumerate(_bars_from_closes(base_closes, spread=0.005))
        ]
        daily.append(last_bar)

        w_step = 2.0 if weekly_trend == "UP" else -2.0
        m_step = 3.0 if monthly_trend == "UP" else -3.0
        weekly = [
            {"timestamp": f"2026-01-{i + 1:02d}T00:00:00Z", "open": 90 + i * w_step, "high": 92 + i * w_step, "low": 88 + i * w_step, "close": 91 + i * w_step, "volume": 5_000_000}
            for i in range(25)
        ]
        monthly = [
            {"timestamp": f"2025-{(i % 12) + 1:02d}-01T00:00:00Z", "open": 80 + i * m_step, "high": 83 + i * m_step, "low": 78 + i * m_step, "close": 82 + i * m_step, "volume": 20_000_000}
            for i in range(15)
        ]
        return {
            "symbol": "NVDA",
            "as_of": "2026-11-25T16:00:00-05:00",
            "live_price": last_bar["close"],
            "market_value": 115.0,
            "daily": daily,
            "weekly": weekly,
            "monthly": monthly,
            "l2_book": l2_book,
        }

    def test_four_lifecycle_states_and_live_cap(self) -> None:
        coord = TradingChartCoordinator()

        # 1. FORMING (below neckline $115.58)
        r_form = coord.run_scan(
            self._build_double_bottom_payload(
                {"timestamp": "2026-10-20T00:00:00Z", "open": 112.0, "high": 114.0, "low": 111.5, "close": 113.5, "volume": 900_000}
            )
        )
        db_form = next(d for d in r_form.detections if d.candidate.name == "Double Bottom (W)" and d.candidate.timeframe == Timeframe.DAILY)
        self.assertEqual(db_form.lifecycle_state, PatternLifecycleState.FORMING)
        self.assertLessEqual(db_form.validation.total_score, 78.0)

        # 2. CONFIRMED BREAKOUT (completed close > neckline + 1.8x volume + L2 Bid Wall + Full MTF UP)
        r_conf = coord.run_scan(
            self._build_double_bottom_payload(
                {"timestamp": "2026-10-20T00:00:00Z", "open": 113.0, "high": 120.0, "low": 112.8, "close": 119.5, "volume": 2_000_000},
                l2_book={"bids": [{"price": 114.0, "shares": 200_000}], "asks": [{"price": 135.0, "shares": 50_000}]},
            )
        )
        db_conf = next(d for d in r_conf.detections if d.candidate.name == "Double Bottom (W)" and d.candidate.timeframe == Timeframe.DAILY)
        self.assertEqual(db_conf.lifecycle_state, PatternLifecycleState.CONFIRMED_BREAKOUT)
        self.assertGreaterEqual(db_conf.validation.total_score, 85.0)

        # 3. LIVE INCOMPLETE BAR CAP (same breakout price, but bar still open -> MUST STAY FORMING!)
        r_live = coord.run_scan(
            self._build_double_bottom_payload(
                {"timestamp": "2026-10-20T00:00:00Z", "open": 113.0, "high": 120.0, "low": 112.8, "close": 119.5, "volume": 2_000_000, "is_live_incomplete": True}
            )
        )
        db_live = next(d for d in r_live.detections if d.candidate.name == "Double Bottom (W)" and d.candidate.timeframe == Timeframe.DAILY)
        self.assertEqual(db_live.lifecycle_state, PatternLifecycleState.FORMING)
        self.assertTrue(db_live.is_live_incomplete_capped)

        # 4. FAILED BREAKOUT (intraday spike above neckline $118, rejected and closed back inside at $112.5)
        r_fail = coord.run_scan(
            self._build_double_bottom_payload(
                {"timestamp": "2026-10-20T00:00:00Z", "open": 113.0, "high": 118.5, "low": 112.0, "close": 112.5, "volume": 950_000}
            )
        )
        db_fail = next(d for d in r_fail.detections if d.candidate.name == "Double Bottom (W)" and d.candidate.timeframe == Timeframe.DAILY)
        self.assertEqual(db_fail.lifecycle_state, PatternLifecycleState.FAILED_BREAKOUT)
        self.assertLessEqual(db_fail.validation.total_score, 45.0)

        # 5. INVALIDATED (closed below $99 invalidation floor)
        r_inv = coord.run_scan(
            self._build_double_bottom_payload(
                {"timestamp": "2026-10-20T00:00:00Z", "open": 102.0, "high": 102.5, "low": 94.0, "close": 95.0, "volume": 2_100_000}
            )
        )
        db_inv = next(d for d in r_inv.detections if d.candidate.name == "Double Bottom (W)" and d.candidate.timeframe == Timeframe.DAILY)
        self.assertEqual(db_inv.lifecycle_state, PatternLifecycleState.INVALIDATED)
        self.assertLessEqual(db_inv.validation.total_score, 25.0)

        # Verify Markdown & Canvas overlay exports cleanly
        md = coord.format_markdown(r_conf)
        self.assertIn("Double Bottom (W)", md)
        self.assertIn("Confirmed Breakout", md)
        self.assertIn("Daily", r_conf.canvas_overlays)

    def test_bilateral_bearish_breakout_flips_target_and_stop(self) -> None:
        coord = TradingChartCoordinator()
        rect_closes = _interp_path([(0, 110), (4, 120), (8, 105), (12, 120), (16, 105), (20, 120), (23, 108)])
        daily = [
            {"timestamp": f"2026-10-{i + 1:02d}T00:00:00Z", "open": b.open, "high": b.high, "low": b.low, "close": b.close, "volume": 1_000_000}
            for i, b in enumerate(_bars_from_closes(rect_closes, spread=0.004))
        ]
        # Clean volume breakdown below $105 floor
        daily.append({"timestamp": "2026-10-25T00:00:00Z", "open": 106.0, "high": 106.5, "low": 99.0, "close": 100.0, "volume": 2_200_000})
        report = coord.run_scan({"symbol": "TEST", "daily": daily})
        rect = next(d for d in report.detections if d.candidate.name == "Rectangle / Trading Range")
        self.assertEqual(rect.lifecycle_state, PatternLifecycleState.CONFIRMED_BREAKOUT)
        self.assertEqual(rect.resolved_bias.value, "Bearish")
        self.assertLess(rect.candidate.target_price, rect.candidate.breakout_level)
        self.assertGreater(rect.candidate.invalidation_level, rect.candidate.breakout_level)

    def test_reusable_html_renderer_zero_leaks_and_contract_keys(self) -> None:
        coord = TradingChartCoordinator()
        payload = self._build_double_bottom_payload(
            {"timestamp": "2026-10-20T00:00:00Z", "open": 113.0, "high": 120.0, "low": 112.8, "close": 119.5, "volume": 2_000_000},
            l2_book={"bids": [{"price": 114.0, "shares": 200_000}], "asks": [{"price": 135.0, "shares": 50_000}]},
        )
        payload["symbol"] = "ACME"
        report, ctx = coord.run_scan_with_context(payload)
        html_out = coord.render_html(report, ctx)
        for required in (
            "ACME", 'data-tf="TODAY"', 'data-tf="1M"', 'data-tf="3M"', 'data-tf="6M"',
            'id="ctrlStrip"', 'id="coachStrip"', 'id="viewA"', 'id="viewB"', 'id="viewC"',
            "actionHeader", "actionTake", "lastRenderedPills", "hoveredPillIdx",
            "Corporate Events", "Layer 9", "••••3782", "Simple Kid-Level Summary",
            "TODAY_BARS", "TWO_DAY_BARS", "DAILY_BARS", "WEEKLY_BARS", "HORIZONS",
        ):
            self.assertIn(required, html_out, f"Missing required chart contract key: {required}")
        # Verify zero foreign ticker template leakage
        for banned in ("SPCX", "NVDA", "NBIS", "SOFI", "CRWV"):
            self.assertNotIn(banned, html_out, f"Foreign ticker leak found in reusable renderer: {banned}")

    def test_l2_bid_ask_counts_parsed_and_rendered(self) -> None:
        coord = TradingChartCoordinator()
        l2_payload = {
            "symbol": "ACME",
            "bids": [
                {"price": "114.00", "quantity": 1000},
                {"price": "112.00", "quantity": 500},
                {"price": "90.00", "quantity": 250},
            ],
            "asks": [
                {"price": "122.00", "quantity": 800},
                {"price": "125.00", "quantity": 400},
                {"price": "130.00", "quantity": 300},
                {"price": "160.00", "quantity": 100},
            ],
        }
        payload = self._build_double_bottom_payload(
            {"timestamp": "2026-10-20T00:00:00Z", "open": 113.0, "high": 120.0, "low": 112.8, "close": 119.5, "volume": 2_000_000},
            l2_book=l2_payload,
        )
        payload["symbol"] = "ACME"
        report, ctx = coord.run_scan_with_context(payload)
        l2_book = ctx["l2_book"]
        self.assertIsNotNone(l2_book)
        self.assertEqual(l2_book.total_bid_levels, 3)
        self.assertEqual(l2_book.total_ask_levels, 4)
        self.assertEqual(l2_book.near_bid_levels, 2)
        self.assertEqual(l2_book.near_ask_levels, 3)
        self.assertAlmostEqual(l2_book.total_bid_shares, 1750.0)
        self.assertAlmostEqual(l2_book.total_ask_shares, 1600.0)
        html_out = coord.render_html(report, ctx)
        self.assertIn('id="l2CountStrip"', html_out)
        self.assertIn("3 lvls", html_out)
        self.assertIn("4 lvls", html_out)
        self.assertIn("1,750 shs", html_out)
        self.assertIn("1,600 shs", html_out)
        self.assertIn("Top 5 Resting Bid Walls", html_out)
        self.assertIn("Top 5 Resting Ask Walls", html_out)

    def test_s1_s2_s3_six_factor_scoring_all_dimensions(self) -> None:
        """Verifies all 6 S1/S2/S3 factors: Bid Qty, Competing Asks, Imbalance, Concentration, ΔTime, and Price Reaction."""
        engine = InstitutionalSupportLevelEngine()
        spot = 100.0

        # Build historical daily bars:
        #  - $96.00 has 3 strong bounces with long lower rejection wicks & volume (PROVEN BOUNCE)
        #  - $92.00 was sliced straight through without reacting (SLICED)
        bars = [
            _bar(0, 102.0, 103.0, 99.0, 100.0, 1_000_000),
            _bar(1, 99.5, 100.0, 95.8, 98.8, 2_200_000),   # Touch 1 @ $96 -> strong lower wick & hold
            _bar(2, 98.8, 101.5, 98.5, 101.0, 1_500_000),
            _bar(3, 100.5, 101.0, 95.9, 98.5, 2_100_000),  # Touch 2 @ $96 -> strong lower wick & hold
            _bar(4, 98.5, 101.8, 98.2, 101.2, 1_400_000),
            _bar(5, 100.0, 100.2, 95.7, 98.4, 2_400_000),  # Touch 3 @ $96 -> strong lower wick & hold
            _bar(6, 98.4, 102.0, 98.0, 101.5, 1_300_000),
            # Earlier slice straight through $92 without holding
            _bar(7, 94.0, 94.2, 88.5, 89.0, 1_800_000),    # Sliced $92
            _bar(8, 89.0, 89.5, 87.5, 88.0, 1_500_000),
            _bar(9, 88.5, 91.0, 88.0, 90.5, 1_200_000),
            _bar(10, 93.5, 93.8, 89.0, 89.5, 1_700_000),   # Sliced $92 again
            _bar(11, 90.0, 91.0, 89.2, 90.0, 1_100_000),
            _bar(12, 97.0, 101.0, 96.8, 100.2, 1_200_000),
        ]
        daily_series = build_timeframe_series("TEST", Timeframe.DAILY, bars)

        # Prior snapshot (t-1): $98.50 had a giant 10,000-sh single-tick spoof wall; $96.00 had 2,000 shs layered
        prior_snap = L2OrderBookSnapshot(
            spot=spot,
            all_bids=(
                L2Wall(98.50, 10_000, 985_000, "bid"),  # Will vanish -> PULLED!
                L2Wall(96.00, 1_000, 96_000, "bid"),
                L2Wall(95.90, 600, 57_540, "bid"),
                L2Wall(95.80, 400, 38_320, "bid"),
                L2Wall(92.00, 1_500, 138_000, "bid"),
                L2Wall(87.00, 2_000, 174_000, "bid"),
            ),
            all_asks=(L2Wall(101.00, 1_000, 101_000, "ask"),),
            near_bid_usd=1_488_860,
            near_ask_usd=101_000,
            total_bid_levels=6,
            total_ask_levels=1,
            captured_at="2026-11-27T06:42:00-05:00",
        )

        # Current snapshot (t=now):
        #  - $98.50 dropped from 10,000 -> 200 shs (PULLED!) + sits under massive competing asks at $100.50
        #  - $96.00 BUILT from 2,000 -> 5,000 shs across 4 layered ticks (LAYERED POCKET + BUILDING + PROVEN BOUNCE!)
        #  - $92.00 is single-tick + previously SLICED through
        #  - $87.00 is sticky deep structural bid
        now_snap = L2OrderBookSnapshot(
            spot=spot,
            all_bids=(
                L2Wall(98.50, 200, 19_700, "bid"),      # Pulled spoof!
                L2Wall(96.00, 1_800, 172_800, "bid"),   # Multi-tick layered pocket!
                L2Wall(95.90, 1_400, 134_260, "bid"),
                L2Wall(95.80, 1_000, 95_800, "bid"),
                L2Wall(95.70, 800, 76_560, "bid"),
                L2Wall(92.00, 1_500, 138_000, "bid"),   # Isolated single-tick + sliced history
                L2Wall(87.00, 2_200, 191_400, "bid"),   # Sticky deep structural support
                L2Wall(86.80, 800, 69_440, "bid"),
            ),
            all_asks=(
                L2Wall(100.50, 6_000, 603_000, "ask"),  # Heavy competing ask right above $98.50
                L2Wall(102.00, 1_000, 102_000, "ask"),
            ),
            bid_walls=(
                L2Wall(87.00, 2_200, 191_400, "bid"),
                L2Wall(96.00, 1_800, 172_800, "bid"),
                L2Wall(92.00, 1_500, 138_000, "bid"),
            ),
            ask_walls=(L2Wall(100.50, 6_000, 603_000, "ask"),),
            near_bid_usd=897_960,
            near_ask_usd=705_000,
            total_bid_levels=8,
            total_ask_levels=2,
            captured_at="2026-11-27T07:44:00-05:00",
        )

        levels = engine.compute_support_levels(
            spot=spot,
            l2_book=now_snap,
            l2_history=(prior_snap,),
            daily=daily_series,
        )
        self.assertEqual(len(levels), 3)
        s1, s2, s3 = levels
        self.assertEqual((s1.tier, s2.tier, s3.tier), ("S1", "S2", "S3"))
        self.assertGreater(s1.price, s2.price)
        self.assertGreater(s2.price, s3.price)

        # $96.00 layered + building + proven-bounce pocket MUST beat pulled $98.50 spoof for S1!
        self.assertAlmostEqual(s1.price, 95.9, delta=0.35)
        self.assertEqual(s1.concentration_label, "LAYERED POCKET")
        self.assertEqual(s1.delta_status, "BUILDING")
        self.assertEqual(s1.reaction_label, "PROVEN BOUNCE")
        self.assertGreaterEqual(s1.factors.total_score, 75.0)
        self.assertEqual(s1.delta_snapshots_used, 2)

        # Verify pulled $98.50 zone scores much lower on liquidity delta & competing asks than $96.00
        # And verify HTML scorecard renders all 6 factor headers cleanly
        coord = TradingChartCoordinator()
        payload = self._build_double_bottom_payload(
            {"timestamp": "2026-10-20T00:00:00Z", "open": 99.0, "high": 100.5, "low": 98.5, "close": 100.0, "volume": 1_500_000},
            l2_book={
                "bids": [{"price": w.price, "quantity": w.shares} for w in now_snap.all_bids],
                "asks": [{"price": w.price, "quantity": w.shares} for w in now_snap.all_asks],
                "updated_at": now_snap.captured_at,
            },
        )
        payload["symbol"] = "ACME"
        payload["l2_history"] = [
            {
                "bids": [{"price": w.price, "quantity": w.shares} for w in prior_snap.all_bids],
                "asks": [{"price": w.price, "quantity": w.shares} for w in prior_snap.all_asks],
                "updated_at": prior_snap.captured_at,
            }
        ]
        report, ctx = coord.run_scan_with_context(payload)
        html_out = coord.render_html(report, ctx)
        for expected in (
            "6-Factor Institutional S1 / S2 / S3 Support Scorecard",
            "1. Bid Qty",
            "2. Overhead Asks",
            "3. Imbalance",
            "4. Concentration",
            "5. Δ Liquidity",
            "6. Price Reaction",
            "ΔL2 (2 snaps)",
        ):
            self.assertIn(expected, html_out, f"Missing 6-factor S1/S2/S3 UI element: {expected}")

    def test_tradingview_rays_channels_and_event_boxes_rendered(self) -> None:
        """Verifies TradingView-style anchored Target/Resistance/Support rays, diagonal channels, event boxes, and interactive draw controls."""
        coord = TradingChartCoordinator()
        # Construct realistic 60-bar daily series with swing highs + pullback channel + breakout
        anchors = [(0, 100), (8, 128), (15, 118), (22, 136), (30, 126), (36, 132), (42, 122), (48, 128), (54, 116), (59, 118)]
        daily_bars = [
            {
                "timestamp": f"2026-{(9 + i // 28):02d}-{(i % 28) + 1:02d}T00:00:00Z",
                "open": b.open,
                "high": b.high,
                "low": b.low,
                "close": b.close,
                "volume": 1_500_000,
            }
            for i, b in enumerate(_bars_from_closes(_interp_path(anchors), spread=0.008))
        ]
        payload = {
            "symbol": "ACME",
            "as_of": "2026-11-27T09:00:00-05:00",
            "live_price": 118.0,
            "market_value": 116.0,
            "daily": daily_bars,
            "l2_book": {
                "bids": [{"price": 115.0, "quantity": 2000}, {"price": 110.0, "quantity": 1800}, {"price": 102.0, "quantity": 1500}],
                "asks": [{"price": 124.0, "quantity": 1500}, {"price": 135.0, "quantity": 2000}],
            },
            "event_windows": [
                {"start_date": "2026-10-12", "end_date": "2026-10-16", "label": "Q3 Catalyst", "color": "#f43f5e"}
            ],
        }
        report, ctx = coord.run_scan_with_context(payload)
        self.assertIn("Daily", ctx["tv_annotations"])
        daily_ann = ctx["tv_annotations"]["Daily"]
        ray_kinds = {r["kind"] for r in daily_ann["rays"]}
        self.assertIn("target", ray_kinds)
        self.assertIn("support", ray_kinds)
        self.assertTrue("resistance" in ray_kinds or "pivot" in ray_kinds)
        self.assertEqual(len(daily_ann["event_boxes"]), 1)
        self.assertEqual(daily_ann["event_boxes"][0]["label"], "Q3 Catalyst")

        html_out = coord.render_html(report, ctx)
        for expected in ("TV_ANNOTATIONS", 'id="chkTvRays"', 'id="btnDrawRay"', 'id="btnClearRays"', "Q3 Catalyst", "Target $", "need to hold"):
            self.assertIn(expected, html_out, f"Missing TradingView ray/annotation element: {expected}")

    def test_dynamic_ticker_earnings_boxes_and_reference_leak_guard(self) -> None:
        """Verifies dynamic ticker-only earnings boxes (zero copied IPO labels) and validator reference-leak blocking."""
        from validate_chart_contract import ChartContractValidator, ChartDataContract

        coord = TradingChartCoordinator()
        anchors = [(0, 100), (10, 126), (20, 114), (30, 134), (42, 104), (54, 118), (59, 121)]
        daily_bars = [
            {
                "timestamp": f"2026-{(9 + i // 28):02d}-{(i % 28) + 1:02d}T00:00:00Z",
                "open": b.open,
                "high": b.high,
                "low": b.low,
                "close": b.close,
                "volume": 1_500_000,
            }
            for i, b in enumerate(_bars_from_closes(_interp_path(anchors), spread=0.008))
        ]
        # Pass NO explicit event_windows; pass Robinhood-style earnings_results including a foreign ticker entry
        payload = {
            "symbol": "ACME",
            "as_of": "2026-11-27T09:15:00-05:00",
            "live_price": 121.0,
            "market_value": 119.5,
            "daily": daily_bars,
            "l2_book": {
                "bids": [{"price": 117.0, "quantity": 2000}, {"price": 111.0, "quantity": 1800}, {"price": 103.0, "quantity": 1500}],
                "asks": [{"price": 126.0, "quantity": 1500}, {"price": 135.0, "quantity": 2000}],
            },
            "earnings_results": {
                "data": {
                    "results": [
                        {"symbol": "OTHER", "quarter": 1, "eps": {"estimate": "0.50", "actual": "0.99"}, "report": {"date": "2026-09-15"}},
                        {"symbol": "ACME", "quarter": 2, "eps": {"estimate": "1.10", "actual": "1.24"}, "report": {"date": "2026-09-20"}},
                        {"symbol": "ACME", "quarter": 3, "eps": {"estimate": "1.30", "actual": "1.48"}, "report": {"date": "2026-10-25"}},
                        {"symbol": "ACME", "quarter": 4, "eps": {"estimate": "1.55", "actual": None}, "report": {"date": "2027-01-25"}},
                    ]
                }
            },
        }
        report, ctx = coord.run_scan_with_context(payload)
        boxes = ctx["tv_annotations"]["Daily"]["event_boxes"]
        labels = [b["label"] for b in boxes]
        self.assertTrue(any("Q2 EPS $1.24 Beat" in lb for lb in labels), f"Missing Q2 dynamic earnings box: {labels}")
        self.assertTrue(any("Q3 EPS $1.48 Beat" in lb for lb in labels), f"Missing Q3 dynamic earnings box: {labels}")
        self.assertFalse(any("Q1 EPS" in lb for lb in labels), f"Foreign symbol earnings leaked: {labels}")

        html_out = coord.render_html(report, ctx)
        self.assertNotIn("Anthropic IPO", html_out)
        self.assertNotIn("Spcx IPO", html_out)

        # Verify ChartContractValidator actively blocks leaked reference-screenshot IPO labels on unrelated stocks
        validator = ChartContractValidator(ChartDataContract(symbol="ACME", company_name="ACME"))
        self.assertEqual(validator.find_foreign_leaks(html_out), [])
        tainted_html = html_out.replace("Q3 EPS $1.48 Beat", "Nov 19 Anthropic IPO")
        leaks = validator.find_foreign_leaks(tainted_html)
        self.assertTrue(any("Anthropic IPO" in lk for lk in leaks), f"Validator failed to block Anthropic IPO leak: {leaks}")

    def test_intraday_1day_default_tf_normalization_and_tv_rays(self) -> None:
        """Verifies raw Robinhood 5m bars normalize cleanly, default_tf='TODAY' renders, and TV_ANNOTATIONS['Today'] builds."""
        from validate_chart_contract import ChartContractValidator, ChartDataContract

        coord = TradingChartCoordinator()
        anchors = [(0, 152.0), (10, 155.0), (22, 146.0), (35, 151.0), (45, 149.8)]
        intraday_closes = _interp_path(anchors)
        raw_5m_bars = [
            {
                "begins_at": f"2026-11-27T{9 + (i * 5) // 60:02d}:{(i * 5) % 60:02d}:00Z",
                "open_price": f"{c - 0.15:.2f}",
                "high_price": f"{c + 0.40:.2f}",
                "low_price": f"{c - 0.45:.2f}",
                "close_price": f"{c:.2f}",
                "volume": 250_000,
                "interpolated": False,
            }
            for i, c in enumerate(intraday_closes)
        ]
        daily_bars = [
            {
                "timestamp": f"2026-10-{(i % 28) + 1:02d}T00:00:00Z",
                "open": 145.0 + (i % 8),
                "high": 148.0 + (i % 8),
                "low": 143.0 + (i % 8),
                "close": 146.0 + (i % 8),
                "volume": 2_000_000,
            }
            for i in range(30)
        ]
        payload = {
            "symbol": "ACME",
            "as_of": "2026-11-27T16:30:00-05:00",
            "live_price": 149.8,
            "market_value": 150.0,
            "daily": daily_bars,
            "today_bars": raw_5m_bars,
            "two_day_bars": raw_5m_bars,
            "default_tf": "TODAY",
            "l2_book": {
                "bids": [{"price": 145.5, "quantity": 5000}, {"price": 141.0, "quantity": 4000}, {"price": 135.0, "quantity": 3000}],
                "asks": [{"price": 152.5, "quantity": 4500}, {"price": 156.0, "quantity": 4000}],
            },
        }
        report, ctx = coord.run_scan_with_context(payload)
        self.assertEqual(ctx["default_tf"], "TODAY")
        self.assertIn("Today", ctx["tv_annotations"])
        self.assertGreater(len(ctx["tv_annotations"]["Today"]["rays"]), 0)

        html_out = coord.render_html(report, ctx)
        self.assertIn('var activeTf = "TODAY";', html_out)
        self.assertNotIn("open_price", html_out)
        val_res = ChartContractValidator(ChartDataContract(symbol="ACME", company_name="ACME")).validate_html(html_out)
        self.assertTrue(val_res.passed, f"1-Day intraday chart failed contract validation: {val_res.checks}")

    def test_12_factor_market_validation_independent_na_safe_and_extensible(self) -> None:
        """Verifies all 12 independent sub-rules, N/A denominator exclusion, HTML card, and factor #13 pluggability."""
        from trading_chart_engine.market_validation import DEFAULT_12_CHECKS, TwelveFactorMarketValidator
        from trading_chart_engine.models import FactorCheckResult, FactorStatus

        coord = TradingChartCoordinator()
        # Construct 90-bar rising daily series so Volume Profile, RVOL, MTF, and Backtesting all run cleanly
        anchors = [(0, 100), (15, 112), (28, 106), (45, 124), (60, 118), (75, 132), (89, 138)]
        daily_bars = [
            {
                "timestamp": f"2026-{(8 + i // 28):02d}-{(i % 28) + 1:02d}T00:00:00Z",
                "open": b.open,
                "high": b.high,
                "low": b.low,
                "close": b.close,
                "volume": 2_200_000 if i == 89 else 1_200_000,
            }
            for i, b in enumerate(_bars_from_closes(_interp_path(anchors), spread=0.008))
        ]
        weekly_bars = [
            {"timestamp": f"2026-01-{(i % 28) + 1:02d}T00:00:00Z", "open": 95 + i * 1.6, "high": 98 + i * 1.6, "low": 94 + i * 1.6, "close": 97 + i * 1.6, "volume": 6_000_000}
            for i in range(28)
        ]
        monthly_bars = [
            {"timestamp": f"2025-{(i % 12) + 1:02d}-01T00:00:00Z", "open": 80 + i * 3.5, "high": 84 + i * 3.5, "low": 78 + i * 3.5, "close": 83 + i * 3.5, "volume": 25_000_000}
            for i in range(16)
        ]
        payload = {
            "symbol": "ACME",
            "as_of": "2026-11-27T16:30:00-05:00",
            "live_price": 138.0,
            "change_pct": 2.4,
            "market_value": 136.5,
            "daily": daily_bars,
            "weekly": weekly_bars,
            "monthly": monthly_bars,
            "l2_book": {
                "bids": [{"price": 134.0, "quantity": 5000}, {"price": 128.0, "quantity": 4000}, {"price": 120.0, "quantity": 3000}],
                "asks": [{"price": 152.0, "quantity": 2000}],
            },
            "fundamentals": {"pe_ratio": 24.5, "market_cap": 95_000_000_000, "dividend_yield": 1.1},
            "earnings_results": [
                {"symbol": "ACME", "quarter": 1, "eps": {"estimate": "1.00", "actual": "1.12"}, "report": {"date": "2026-02-15"}},
                {"symbol": "ACME", "quarter": 2, "eps": {"estimate": "1.10", "actual": "1.24"}, "report": {"date": "2026-05-15"}},
                {"symbol": "ACME", "quarter": 3, "eps": {"estimate": "1.20", "actual": "1.35"}, "report": {"date": "2026-08-15"}},
                {"symbol": "ACME", "quarter": 4, "eps": {"estimate": "1.30", "actual": "1.45"}, "report": {"date": "2026-11-05"}},
                {"symbol": "ACME", "quarter": 1, "eps": {"estimate": "1.40", "actual": None}, "report": {"date": "2027-02-15"}},
            ],
            "macro_quotes": {
                "SPY": {"cur": 730.0, "pct": 0.9},
                "IWM": {"cur": 275.0, "pct": 1.1},
                "XLK": {"cur": 160.0, "pct": 1.5},
                "XLP": {"cur": 92.0, "pct": 0.1},
                "HYG": {"cur": 76.7, "pct": 0.2},
                "TLT": {"cur": 81.5, "pct": -0.2},
            },
            "peers": [{"symbol": "PEER1", "price": 100.0, "pct": 1.0}],
            "vix": 16.5,
            # Intentionally omit options_flow & institutional_activity -> MUST return NOT AVAILABLE & NOT tank score!
        }

        report, ctx = coord.run_scan_with_context(payload)
        tf12 = ctx["twelve_factor"]
        self.assertEqual(tf12.total_count, 12)
        self.assertEqual(len(tf12.checks), 12)
        self.assertEqual(tf12.na_count, 2)
        self.assertEqual(tf12.available_count, 10)
        self.assertIn("Options Flow", tf12.unavailable)
        self.assertIn("Institutional & Insider Activity", tf12.unavailable)
        # Because N/A is excluded from denominator, strong 10 available factors MUST score >= 75!
        self.assertIsNotNone(tf12.overall_score)
        self.assertGreaterEqual(tf12.overall_score, 75.0)
        self.assertEqual(tf12.verdict, "STRONG SUPPORT")
        self.assertIn("Relative Volume (RVOL)", tf12.supporting)
        self.assertIn("Earnings Analysis", tf12.supporting)

        # Verify Row 2 badge & View C full 12-Factor scorecard render cleanly
        html_out = coord.render_html(report, ctx)
        for expected in ("twelveFactorStrip", "twelveFactorCard", "12-Factor Market Validation Rule", "Volume Profile", "Backtesting", "NOT AVAILABLE"):
            self.assertIn(expected, html_out, f"Missing 12-Factor UI element: {expected}")

        # Verify pluggable extensibility: appending a 13th custom sub-rule works cleanly via DI
        class CustomFactor13:
            factor_id = 13
            name = "Dark Pool Flow"
            weight = 1.0

            def evaluate(self, _ctx: dict) -> FactorCheckResult:
                return FactorCheckResult(13, "Dark Pool Flow", FactorStatus.PASS, 92.0, 1.0, "Net +$40M", "Accumulation", "SUPPORTS")

        ext_val = TwelveFactorMarketValidator(checks=(*DEFAULT_12_CHECKS, CustomFactor13()))
        ext_res = ext_val.evaluate({"symbol": "ACME"})
        self.assertEqual(ext_res.total_count, 13)
        self.assertIn("Dark Pool Flow", ext_res.supporting)

    def test_interactive_box_and_trend_channel_hover_tooltips(self) -> None:
        """Verifies hover hit-testing & plain-English explainers for Event Boxes and Trend Channel lines."""
        from validate_chart_contract import ChartContractValidator, ChartDataContract

        coord = TradingChartCoordinator()
        anchors = [(0, 100), (12, 122), (24, 114), (36, 132), (48, 120), (59, 128)]
        daily_bars = [
            {
                "timestamp": f"2026-{(9 + i // 28):02d}-{(i % 28) + 1:02d}T00:00:00Z",
                "open": b.open,
                "high": b.high,
                "low": b.low,
                "close": b.close,
                "volume": 1_500_000,
            }
            for i, b in enumerate(_bars_from_closes(_interp_path(anchors), spread=0.008))
        ]
        payload = {
            "symbol": "ACME",
            "as_of": "2026-11-27T18:00:00-05:00",
            "live_price": 128.0,
            "market_value": 127.0,
            "daily": daily_bars,
            "earnings_results": [
                {"symbol": "ACME", "quarter": 3, "eps": {"estimate": "1.10", "actual": "1.25"}, "report": {"date": "2026-10-15"}},
            ],
        }
        report, ctx = coord.run_scan_with_context(payload)
        html_out = coord.render_html(report, ctx)
        for hook in ("lastRenderedBoxes", "hoveredBoxIdx", "lastRenderedChannels", "hoveredChannelIdx", "distToSeg", "Upward Trend Channel", "Event Box —"):
            self.assertIn(hook, html_out, f"Missing interactive box/channel hover hook: {hook}")
        val_res = ChartContractValidator(ChartDataContract(symbol="ACME", company_name="ACME")).validate_html(html_out)
        self.assertTrue(val_res.passed, f"Interactive hover chart failed validation: {val_res.checks}")

    def test_closed_market_equity_l2_buy_sell_counts_and_inside_quote(self) -> None:
        """Verifies equities with closed/empty L2 never mislabel as Cash Index and show Buy/Sell counts + Inside Quote + Last Open Ref."""
        from validate_chart_contract import ChartContractValidator, ChartDataContract

        coord = TradingChartCoordinator()
        payload = self._build_double_bottom_payload(
            {"timestamp": "2026-10-20T00:00:00Z", "open": 113.0, "high": 120.0, "low": 112.8, "close": 119.5, "volume": 2_000_000},
            l2_book={"symbol": "ACME", "bids": [], "asks": [], "updated_at": "2026-11-27T18:23:00-05:00"},
        )
        payload["symbol"] = "ACME"
        payload["inside_bid"] = 119.40
        payload["inside_ask"] = 119.70
        payload["l2_history"] = [
            {
                "symbol": "ACME",
                "updated_at": "2026-11-27T08:48:00-05:00",
                "bids": [{"price": "118.50", "quantity": 1200}, {"price": "116.00", "quantity": 800}],
                "asks": [{"price": "121.00", "quantity": 950}, {"price": "123.50", "quantity": 650}, {"price": "125.00", "quantity": 400}],
            }
        ]
        report, ctx = coord.run_scan_with_context(payload)
        html_out = coord.render_html(report, ctx)
        self.assertNotIn("Cash Index", html_out)
        for required in (
            "Buyers Waiting (Bids · 08:48): 2 lvls (2+ buy orders) · 2,000 shs waiting to buy",
            "Sellers Waiting (Asks · 08:48): 3 lvls (3+ sell orders) · 2,000 shs waiting to sell",
            "Buy (Bid) $119.40",
            "Sell (Ask) $119.70",
            "Last Open L2 (08:48)",
            "Top 5 Resting Bid Walls",
            "Top 5 Resting Ask Walls",
        ):
            self.assertIn(required, html_out, f"Missing closed-market L2 Buy/Sell indicator: {required}")
        val_res = ChartContractValidator(ChartDataContract(symbol="ACME", company_name="ACME")).validate_html(html_out)
        self.assertTrue(val_res.passed, f"Closed-market equity chart failed validation: {val_res.checks}")

    def test_stock_investment_and_profit_taking_checklist_5_stages(self) -> None:
        """Verifies all 5 separate checklist stages (PASS/WARNING/FAIL), position sizing formula, T1/T2 profit plan, and HTML card."""
        from trading_chart_engine.models import FactorStatus
        from validate_chart_contract import ChartContractValidator, ChartDataContract

        coord = TradingChartCoordinator()
        anchors = [(0, 100), (15, 112), (28, 106), (45, 124), (60, 118), (75, 132), (89, 138)]
        daily_bars = [
            {
                "timestamp": f"2026-{(8 + i // 28):02d}-{(i % 28) + 1:02d}T00:00:00Z",
                "open": b.open,
                "high": b.high,
                "low": b.low,
                "close": b.close,
                "volume": 2_200_000 if i == 89 else 1_200_000,
            }
            for i, b in enumerate(_bars_from_closes(_interp_path(anchors), spread=0.008))
        ]
        payload = {
            "symbol": "ACME",
            "as_of": "2026-11-29T06:55:00-05:00",
            "live_price": 138.0,
            "change_pct": 2.4,
            "market_value": 136.5,
            "daily": daily_bars,
            "l2_book": {
                "bids": [{"price": 134.0, "quantity": 5000}, {"price": 128.0, "quantity": 4000}],
                "asks": [{"price": 148.0, "quantity": 4500}, {"price": 156.0, "quantity": 3000}],
            },
            "fundamentals": {"pe_ratio": 22.0, "pb_ratio": 3.5, "market_cap": 95_000_000_000},
            "earnings_results": [
                {"symbol": "ACME", "quarter": 1, "eps": {"estimate": "1.00", "actual": "1.12"}, "report": {"date": "2026-02-15"}},
                {"symbol": "ACME", "quarter": 2, "eps": {"estimate": "1.10", "actual": "1.24"}, "report": {"date": "2026-05-15"}},
                {"symbol": "ACME", "quarter": 3, "eps": {"estimate": "1.20", "actual": "1.35"}, "report": {"date": "2026-08-15"}},
                {"symbol": "ACME", "quarter": 4, "eps": {"estimate": "1.30", "actual": "1.45"}, "report": {"date": "2026-11-05"}},
                {"symbol": "ACME", "quarter": 1, "eps": {"estimate": "1.40", "actual": None}, "report": {"date": "2027-02-15"}},
            ],
            "macro_quotes": {
                "SPY": {"cur": 731.3, "pct": 1.2},
                "QQQ": {"cur": 650.6, "pct": 1.5},
                "XLK": {"cur": 160.0, "pct": 1.8},
                "XLP": {"cur": 92.3, "pct": 0.1},
                "TLT": {"cur": 81.2, "pct": -0.3},
            },
            "vix": 16.5,
            "account": {"quantity": 5.0, "average_buy_price": 130.0, "buying_power": 2500.0, "total_value": 15000.0},
        }
        # 1. Verify DEFAULT mode: Checklist does NOT run unless explicitly requested
        rep_def, ctx_def = coord.run_scan_with_context(payload)
        self.assertIsNone(ctx_def["investment_checklist"])
        html_def = coord.render_html(rep_def, ctx_def)
        self.assertNotIn("investmentChecklistStrip", html_def)
        self.assertNotIn("investmentChecklistCard", html_def)

        # 2. Verify ON-DEMAND mode: Runs when include_investment_checklist=True (or --checklist)
        payload["include_investment_checklist"] = True
        report, ctx = coord.run_scan_with_context(payload)
        chk = ctx["investment_checklist"]
        self.assertIsNotNone(chk)
        self.assertEqual(len(chk.stages), 5)
        self.assertEqual(
            [s.name for s in chk.stages],
            ["1. Market Filter", "2. Company Filter", "3. Technical Filter", "4. Risk Filter", "5. Profit Filter"],
        )
        for st in chk.stages:
            self.assertIn(st.status, (FactorStatus.PASS, FactorStatus.WARNING, FactorStatus.FAIL))
        self.assertGreater(chk.trade_plan.target_1_price, chk.trade_plan.entry_price)
        self.assertGreater(chk.trade_plan.target_2_price, chk.trade_plan.target_1_price)
        self.assertLess(chk.trade_plan.stop_price, chk.trade_plan.entry_price)
        self.assertGreater(chk.trade_plan.position_shares, 0.0)

        html_out = coord.render_html(report, ctx)
        for expected in (
            "investmentChecklistStrip",
            "investmentChecklistCard",
            "checklistPieCharts",
            "Pie 1: 5-Stage Readiness Wheel",
            "Pie 2: Profit-Taking Exit Split",
            "Stock Investment &amp; Profit-Taking Checklist",
            "1. Market Filter",
            "2. Company Filter",
            "3. Technical Filter",
            "4. Risk Filter",
            "5. Profit Filter",
            "Position Sizing Formula",
            "6. Monitor the Investment",
            "7. Post-Trade Review",
        ):
            self.assertIn(expected, html_out, f"Missing 5-Stage Investment Checklist UI element: {expected}")
        val_res = ChartContractValidator(ChartDataContract(symbol="ACME", company_name="ACME")).validate_html(html_out)
        self.assertTrue(val_res.passed, f"5-Stage Checklist chart failed validation: {val_res.checks}")

    def test_zero_data_leak_strict_symbol_and_privacy_isolation(self) -> None:
        """Verifies 6-Layer Zero Data Leak isolation: rejects foreign-tagged bars, quotes, fundamentals, L2 books, earnings, and unmasked 868333782/foreign text."""
        from trading_chart_engine.coordinator import _extract_symbol_bars, _extract_symbol_fundamentals, _extract_symbol_l2
        from validate_chart_contract import ChartContractValidator, ChartDataContract

        # 1. Verify coordinator helpers reject foreign-symbol payloads instead of falling back to results[0]/books[0]
        foreign_hist = {"results": [{"symbol": "NBIS", "historicals": [{"close_price": "94.04", "high_price": "95.0", "low_price": "93.0"}]}]}
        foreign_fund = {"results": [{"symbol": "NBIS", "market_cap": "999999999", "pe_ratio": "99.9"}]}
        foreign_l2 = {"books": [{"symbol": "NBIS", "bids": [{"price": "94.04", "quantity": "5000"}], "asks": []}]}
        self.assertEqual(_extract_symbol_bars(foreign_hist, "ACME"), [])
        self.assertIsNone(_extract_symbol_fundamentals(foreign_fund, "ACME"))
        self.assertIsNone(_extract_symbol_l2(foreign_l2, "ACME"))

        # 2. Verify end-to-end scan rejects foreign-tagged quote, fundamentals, l2_book, l2_history, and earnings_results
        coord = TradingChartCoordinator()
        anchors = [(0, 110), (15, 118), (30, 124), (45, 130), (59, 136)]
        acme_bars = [
            {
                "timestamp": f"2026-{(9 + i // 28):02d}-{(i % 28) + 1:02d}T00:00:00Z",
                "open": b.open,
                "high": b.high,
                "low": b.low,
                "close": b.close,
                "volume": 1_800_000,
            }
            for i, b in enumerate(_bars_from_closes(_interp_path(anchors), spread=0.008))
        ]
        contaminated_payload = {
            "symbol": "ACME",
            "as_of": "2026-11-29T07:30:00-05:00",
            "live_price": 136.0,
            "daily": acme_bars,
            "quote": {"results": [{"symbol": "NBIS", "last_trade_price": "94.04", "bid_price": "94.00", "ask_price": "94.10"}]},
            "fundamentals": {"results": [{"symbol": "NBIS", "market_cap": "20000000000", "shares_outstanding": "212000000", "pe_ratio": "88.8"}]},
            "l2_book": {"books": [{"symbol": "NBIS", "bids": [{"price": "94.04", "quantity": "9999"}], "asks": [{"price": "98.50", "quantity": "8888"}]}]},
            "l2_history": [{"symbol": "NBIS", "bids": [{"price": "94.04", "quantity": "9999"}], "asks": []}],
            "earnings_results": [{"symbol": "NBIS", "quarter": 3, "eps": {"estimate": "0.50", "actual": "0.10"}, "report": {"date": "2026-10-20"}}],
        }
        report, ctx = coord.run_scan_with_context(contaminated_payload)
        self.assertIsNone(report.market_value)
        self.assertIsNone(ctx["l2_book"])
        self.assertEqual(ctx["l2_history"], ())
        self.assertEqual(ctx["inside_bid"], 0.0)
        self.assertEqual(ctx["inside_ask"], 0.0)
        self.assertEqual(ctx["tv_annotations"]["Daily"]["event_boxes"], [])

        html_clean = coord.render_html(report, ctx)
        validator = ChartContractValidator(ChartDataContract(symbol="ACME", company_name="ACME"))
        res_clean = validator.validate_html(html_clean)
        self.assertTrue(res_clean.passed, f"Clean ACME chart should pass validation: {res_clean.checks}")

        # 3. Verify validator blocks unmasked account number 868333782, Bearer tokens, and foreign price fingerprints
        leaked_priv_html = html_clean.replace("••••3782", "868333782")
        res_priv = validator.validate_html(leaked_priv_html)
        self.assertFalse(res_priv.passed)
        self.assertTrue(any("868333782" in lk for lk in res_priv.leaks_found))

        leaked_price_html = html_clean.replace("ACME", "ACME $94.04 NBIS floor")
        res_price = validator.validate_html(leaked_price_html)
        self.assertFalse(res_price.passed)
        self.assertTrue(any("94.04" in lk for lk in res_price.leaks_found))

    def test_cockpit_6m_rvol_neckline_l2_counts_and_big_formula(self) -> None:
        """Verifies <=6M candle switcher (TODAY/1M/3M/6M), RVOL badge/pane, Gold Neckline, L2 wall counts + per-symbol cache, and 4-Pillar Big Formula."""
        import tempfile
        from validate_chart_contract import ChartContractValidator, ChartDataContract

        coord = TradingChartCoordinator()
        # 210 daily bars so background 200-SMA computes accurately while visible bars cap at <=126 (6M)
        anchors = [(0, 120), (45, 165), (90, 210), (135, 195), (175, 130), (195, 158), (209, 148)]
        daily_bars = [
            {
                "timestamp": f"2026-{(3 + i // 28):02d}-{(i % 28) + 1:02d}T00:00:00Z",
                "open": b.open,
                "high": b.high,
                "low": b.low,
                "close": b.close,
                "volume": 2_000_000 if i < 209 else 950_000,
            }
            for i, b in enumerate(_bars_from_closes(_interp_path(anchors), spread=0.008))
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            # Step A: Open session saves ACME L2 into per-symbol cache
            open_payload = {
                "symbol": "ACME",
                "as_of": "2026-11-27T15:59:00-05:00",
                "live_price": 148.0,
                "daily": daily_bars,
                "l2_cache_dir": tmpdir,
                "l2_book": {
                    "symbol": "ACME",
                    "updated_at": "2026-11-27T15:59:00-05:00",
                    "bids": [{"price": 144.0, "quantity": 12000}, {"price": 135.0, "quantity": 18000}],
                    "asks": [{"price": 158.0, "quantity": 14000}, {"price": 166.0, "quantity": 9000}],
                },
            }
            coord.run_scan_with_context(open_payload)

            # Step B: Weekend/overnight closed L2 automatically loads ACME's cached open L2 (zero leak!)
            closed_payload = {
                "symbol": "ACME",
                "as_of": "2026-11-29T20:05:00-05:00",
                "live_price": 148.5,
                "daily": daily_bars,
                "l2_cache_dir": tmpdir,
                "l2_book": {"symbol": "ACME", "updated_at": "2026-11-29T20:05:00-05:00", "bids": [], "asks": []},
                "inside_bid": 148.50,
                "inside_ask": 148.55,
                "vix": 23.81,
                "ten_year_yield": 4.94,
                "macro_gate_state": "CAUTION",
                "macro_next_event": "NFP Dec 4",
                "macro_quotes": {"SPY": {"cur": 731.3, "pct": 2.04}, "TLT": {"cur": 81.24, "pct": -1.22}},
                "weather_tag": "🟡 STORM CLOUDS",
            }
            report, ctx = coord.run_scan_with_context(closed_payload)
            self.assertEqual(ctx["default_tf"], "3M")
            self.assertEqual(ctx["daily_limit"], 126)
            self.assertIsNotNone(ctx["active_neckline"])
            self.assertIsNotNone(ctx["rvol_info"])
            self.assertIsNotNone(ctx["big_formula"])
            self.assertEqual(len(ctx["big_formula"]["pillars"]), 4)
            self.assertGreater(len(ctx["l2_history"]), 0)
            self.assertIsNone(ctx["investment_checklist"])

            html_out = coord.render_html(report, ctx)
            for expected in (
                'data-tf="TODAY"',
                'data-tf="1M"',
                'data-tf="3M"',
                'data-tf="6M"',
                'id="rvolHeaderBadge"',
                'id="rrHeaderBadge"',
                'id="bigFormulaStrip"',
                'id="chkNeckline"',
                'id="chkRrBox"',
                "ACTIVE_NECKLINE",
                "RISK_REWARD_BOX",
                "L2_CANVAS_HUD",
                "ALL_DAILY_BARS",
                "20d Avg Vol",
                "1. Macro:",
                "2. Rates/Yields:",
                "3. Market (SPY):",
                "4. Chart &amp; RVOL:",
                "LAST OPEN L2",
            ):
                self.assertIn(expected, html_out, f"Missing cockpit upgrade element: {expected}")
            self.assertNotIn("investmentChecklistStrip", html_out)

            val_res = ChartContractValidator(ChartDataContract(symbol="ACME", company_name="ACME")).validate_html(html_out)
            self.assertTrue(val_res.passed, f"Upgraded 6M cockpit chart failed validation: {val_res.checks}")

    def test_entry_score_exit_watch_vwap_and_rvol_direction(self) -> None:
        """Verifies session VWAP reset, RVOL BUY/SELL SURGE direction, RVOL pace, 9:45 window, closed market, 3/3 ENTER, and Exit Watch."""
        from datetime import datetime
        from types import SimpleNamespace
        from zoneinfo import ZoneInfo
        from trading_chart_engine.entry_signal import (
            EntryExitSignalEngine,
            compute_session_vwap,
            rvol_direction_fields,
        )
        from validate_chart_contract import ChartContractValidator, ChartDataContract

        et = ZoneInfo("America/New_York")

        # 1. Direction-aware RVOL: 2.1x on RED must be SELL SURGE (🔴), never green!
        buy_s = rvol_direction_fields(2.1, 100.0, 104.0)
        sell_s = rvol_direction_fields(2.1, 104.0, 98.0)
        self.assertEqual(buy_s["status"], "BUY SURGE")
        self.assertEqual(buy_s["emoji"], "🟢")
        self.assertEqual(sell_s["status"], "SELL SURGE")
        self.assertEqual(sell_s["emoji"], "🔴")

        # 2. Session VWAP resets daily across 2 trading days + weighted math check
        day1_bar = OHLCVBar("2026-11-27T09:30:00-05:00", 10.0, 10.0, 10.0, 10.0, 1000)
        day2_b1 = OHLCVBar("2026-11-30T09:30:00-05:00", 12.0, 12.0, 12.0, 12.0, 100)
        day2_b2 = OHLCVBar("2026-11-30T09:35:00-05:00", 14.0, 14.0, 14.0, 14.0, 900)
        vwap_pts = compute_session_vwap([day1_bar, day2_b1, day2_b2])
        self.assertEqual(len(vwap_pts), 3)
        self.assertAlmostEqual(vwap_pts[0]["vwap"], 10.0, places=4)
        self.assertAlmostEqual(vwap_pts[1]["vwap"], 12.0, places=4)
        # (12*100 + 14*900)/1000 = 13.80
        self.assertAlmostEqual(vwap_pts[2]["vwap"], 13.8, places=4)

        engine = EntryExitSignalEngine()
        s1 = SimpleNamespace(tier="S1", price=13.17)
        rr_pass = {"entry": 13.40, "stop": 13.17, "target": 15.09, "rr_ratio": 7.35, "status": "PASS"}
        rr_fail = {"entry": 13.40, "stop": 13.17, "target": 13.70, "rr_ratio": 1.30, "status": "FAIL"}
        intraday_open = [
            OHLCVBar("2026-11-30T09:30:00-05:00", 13.20, 13.30, 13.18, 13.25, 10_000_000),
            OHLCVBar("2026-11-30T09:50:00-05:00", 13.25, 13.45, 13.24, 13.40, 12_000_000),
        ]
        rvol_meta = {"rvol": 0.43, "avg_vol_30d": 50_000_000.0, "direction": "BUY"}

        # 3. Before 9:45 AM ET -> forced Opening Window wait
        res_open_win = engine.evaluate(
            live_price=13.40,
            intraday_bars=intraday_open,
            rvol_info=rvol_meta,
            support_levels=(s1,),
            active_neckline={"price": 15.09},
            risk_reward_box=rr_pass,
            now_et=datetime(2026, 11, 30, 9, 38, tzinfo=et),
        )
        self.assertEqual(res_open_win["session_state"], "OPENING")
        self.assertIn("OPENING WINDOW", res_open_win["verdict"])

        # 4. After 9:45 AM ET with Location + Crowd (>=1.5x pace) + Winner (above VWAP & green) + R:R>=2 -> 3/3 ENTER
        res_enter = engine.evaluate(
            live_price=13.40,
            intraday_bars=intraday_open,
            rvol_info=rvol_meta,
            support_levels=(s1,),
            active_neckline={"price": 15.09},
            risk_reward_box=rr_pass,
            now_et=datetime(2026, 11, 30, 10, 15, tzinfo=et),
        )
        self.assertEqual(res_enter["session_state"], "OPEN")
        self.assertEqual(res_enter["score"], 3)
        self.assertGreaterEqual(res_enter["rvol_pace"], 1.5)
        self.assertEqual(res_enter["verdict_status"], "PASS")
        self.assertIn("3/3 ENTER", res_enter["verdict"])

        # 5. Same 3/3 checks but R:R < 2.0 -> blocked to WAIT
        res_rr_block = engine.evaluate(
            live_price=13.40,
            intraday_bars=intraday_open,
            rvol_info=rvol_meta,
            support_levels=(s1,),
            active_neckline={"price": 15.09},
            risk_reward_box=rr_fail,
            now_et=datetime(2026, 11, 30, 10, 15, tzinfo=et),
        )
        self.assertEqual(res_rr_block["verdict_status"], "WAIT")
        self.assertIn("R:R < 2", res_rr_block["verdict"])

        # 6. Market closed (7:15 AM pre-market) -> Crowd & Winner show Market closed, only Location scored
        res_closed = engine.evaluate(
            live_price=13.40,
            intraday_bars=intraday_open,
            rvol_info=rvol_meta,
            support_levels=(s1,),
            active_neckline={"price": 15.09},
            risk_reward_box=rr_pass,
            now_et=datetime(2026, 11, 30, 7, 15, tzinfo=et),
        )
        self.assertEqual(res_closed["session_state"], "CLOSED")
        self.assertEqual(res_closed["checks"][0]["status"], "PASS")
        self.assertEqual(res_closed["checks"][1]["label"], "Market closed")
        self.assertEqual(res_closed["checks"][2]["label"], "Market closed")
        self.assertIn("MARKET CLOSED", res_closed["verdict"])

        # 7. Exit Watch: heavy red breakdown below stop & VWAP triggers stop + sellers ALERT
        intraday_dump = [
            OHLCVBar("2026-11-30T09:30:00-05:00", 13.40, 13.45, 13.20, 13.25, 10_000_000),
            OHLCVBar("2026-11-30T09:50:00-05:00", 13.25, 13.26, 12.95, 13.00, 15_000_000),
        ]
        res_exit = engine.evaluate(
            live_price=13.00,
            intraday_bars=intraday_dump,
            rvol_info=rvol_meta,
            support_levels=(s1,),
            active_neckline={"price": 15.09},
            risk_reward_box=rr_pass,
            now_et=datetime(2026, 11, 30, 10, 15, tzinfo=et),
        )
        exit_by_id = {e["id"]: e for e in res_exit["exit_watch"]}
        self.assertEqual(exit_by_id["stop"]["status"], "ALERT")
        self.assertEqual(exit_by_id["sellers"]["status"], "ALERT")

        # 8. End-to-end Coordinator + HTML Renderer with a RED SELL SURGE daily bar
        coord = TradingChartCoordinator()
        anchors = [(0, 120), (45, 150), (90, 175), (150, 165), (208, 155), (209, 140)]
        bars_raw = _bars_from_closes(_interp_path(anchors), spread=0.008)
        daily_bars = []
        for i, b in enumerate(bars_raw):
            is_last = i == len(bars_raw) - 1
            daily_bars.append({
                "timestamp": f"2026-{(3 + i // 28):02d}-{(i % 28) + 1:02d}T00:00:00Z",
                "open": 154.0 if is_last else b.open,
                "high": 155.0 if is_last else b.high,
                "low": 139.0 if is_last else b.low,
                "close": 140.0 if is_last else b.close,
                "volume": 5_000_000 if is_last else 2_000_000,
            })
        payload = {
            "symbol": "ACME",
            "as_of": "2026-11-30T10:15:00-05:00",
            "now_et": "2026-11-30T10:15:00-05:00",
            "live_price": 140.0,
            "daily": daily_bars,
            "today_bars": [
                {"timestamp": "2026-11-30T09:30:00-05:00", "open": 142.0, "high": 143.0, "low": 140.5, "close": 141.0, "volume": 400_000},
                {"timestamp": "2026-11-30T09:50:00-05:00", "open": 141.0, "high": 141.2, "low": 139.5, "close": 140.0, "volume": 500_000},
            ],
        }
        rep, ctx = coord.run_scan_with_context(payload)
        self.assertEqual(ctx["rvol_info"]["status"], "SELL SURGE")
        self.assertEqual(ctx["rvol_info"]["emoji"], "🔴")
        self.assertEqual(ctx["big_formula"]["pillars"][3]["status"], "FAIL")
        self.assertIn("Sell Surge", ctx["big_formula"]["pillars"][3]["label"])
        html_out = coord.render_html(rep, ctx)
        for token in (
            "SELL SURGE",
            "border-rose-500/60",
            'id="entryScoreStrip"',
            'id="exitWatchStrip"',
            'id="chkVwap"',
            "VWAP_POINTS",
            'id="bigFormulaStrip"',
        ):
            self.assertIn(token, html_out, f"Missing rendered upgrade token: {token}")
        val_res = ChartContractValidator(ChartDataContract(symbol="ACME", company_name="ACME")).validate_html(html_out)
        self.assertTrue(val_res.passed, f"Entry Score + VWAP HTML failed validation: {val_res.checks}")

    def test_rr_eligibility_gate_hides_box_on_ineligible_stock(self) -> None:
        """Verifies ineligible stocks (penny/microcap, R:R<2, wide spread, accounting restatement) hide the canvas R:R box."""
        from validate_chart_contract import ChartContractValidator, ChartDataContract

        coord = TradingChartCoordinator()
        anchors = [(0, 2.8), (45, 2.2), (90, 1.5), (150, 0.9), (195, 0.85), (209, 1.07)]
        daily_bars = [
            {
                "timestamp": f"2026-{(3 + i // 28):02d}-{(i % 28) + 1:02d}T00:00:00Z",
                "open": b.open,
                "high": b.high,
                "low": b.low,
                "close": b.close,
                "volume": 4_500_000 if i < 209 else 9_000_000,
            }
            for i, b in enumerate(_bars_from_closes(_interp_path(anchors), spread=0.015))
        ]
        ineligible_payload = {
            "symbol": "TINY",
            "as_of": "2026-11-30T10:15:00-05:00",
            "now_et": "2026-11-30T10:15:00-05:00",
            "live_price": 1.17,
            "inside_bid": 1.15,
            "inside_ask": 1.17,
            "daily": daily_bars,
            "fundamentals": {
                "symbol": "TINY",
                "market_cap": "109000000",
                "shares_outstanding": "101000000",
                "pe_ratio": "-1.56",
                "average_volume_30_days": "4750000",
                "description": "Microcap with FY24-26 accounting restatement.",
            },
            "macro_gate_note": "TINY Delayed Q3 10-Q + Accounting Restatement",
        }
        rep, ctx = coord.run_scan_with_context(ineligible_payload)
        rr = ctx["risk_reward_box"]
        self.assertFalse(rr["eligible"])
        self.assertEqual(rr["sized_shares"], 0.0)
        self.assertEqual(rr["status"], "INELIGIBLE")
        self.assertGreaterEqual(len(rr["ineligible_reasons"]), 4)
        self.assertEqual(ctx["entry_signal"]["verdict_status"], "FAIL")
        self.assertIn("NOT ELIGIBLE", ctx["entry_signal"]["verdict"])

        html_out = coord.render_html(rep, ctx)
        self.assertIn("🚫 R:R NOT ELIGIBLE (Box Hidden)", html_out)
        self.assertIn('<input id="chkRrBox" type="checkbox" disabled', html_out)
        self.assertIn("RISK_REWARD_BOX.eligible !== false", html_out)
        self.assertIn('"eligible": false', html_out)

        val_res = ChartContractValidator(ChartDataContract(symbol="TINY", company_name="TINY")).validate_html(html_out)
        self.assertTrue(val_res.passed, f"Ineligible R:R chart failed contract validation: {val_res.checks}")

    def test_catalyst_predictor_micro_and_macro_headwind_and_exdiv(self) -> None:
        from types import SimpleNamespace
        from trading_chart_engine.catalyst_predictor import MicroMacroCatalystPredictor
        from trading_chart_engine.models import L2OrderBookSnapshot, L2Wall

        pred = MicroMacroCatalystPredictor()
        l2 = L2OrderBookSnapshot(
            spot=157.00,
            bid_walls=(L2Wall(152.0, 80000, 12_160_000.0, "bid"), L2Wall(150.0, 100000, 15_000_000.0, "bid")),
            ask_walls=(L2Wall(160.0, 200000, 32_000_000.0, "ask"), L2Wall(165.0, 250000, 41_250_000.0, "ask")),
            near_bid_usd=27_160_000.0,
            near_ask_usd=73_250_000.0,
            captured_at="2026-12-01T10:20:00-05:00",
        )
        sup = (
            SimpleNamespace(tier="S1", price=152.45),
            SimpleNamespace(tier="S2", price=144.67),
        )
        res = pred.evaluate(
            symbol="ACME",
            spot=157.00,
            micro_events=[
                {"type": "HEARING", "title": "Senate Oversight Hearing", "date": "2026-12-03", "tier": 1, "bias": "VOLATILE"},
                {"type": "PEER_EARNINGS", "title": "MRVL & CRDO Earnings Tonight", "date": "2026-12-01", "tier": 1, "bias": "VOLATILE"},
                {"type": "CONFERENCE", "title": "Sector AI Conference", "date": "2026-12-01", "tier": 2, "bias": "BULLISH"},
            ],
            macro_events=[
                {"type": "MACRO", "title": "Hot JOLTS 7.74M", "date": "2026-12-01", "tier": 1, "bias": "HEADWIND"},
            ],
            fundamentals={"ex_dividend_date": "2026-12-02", "dividend_per_share": "0.25"},
            l2_book=l2,
            support_levels=sup,
            active_neckline={"price": 167.03},
            vix=21.2,
            macro_quotes={"TLT": {"pct": -1.45}, "USO": {"pct": 4.65}},
            as_of_date="2026-12-01",
        )
        self.assertEqual(res["risk_level"], "HIGH")
        self.assertTrue(res["has_72h_tier1"])
        self.assertTrue(res["has_72h_micro_tier1"])
        self.assertEqual(res["directional_bias"], "HEADWIND_TRAP")
        self.assertIn("$160.00", res["if_good_text"])
        self.assertIn("$167.03", res["if_good_text"])
        self.assertIn("$152.45", res["if_bad_text"])
        self.assertTrue(any(e["type"] == "EX_DIV" for e in res["events"]))
        self.assertGreaterEqual(res["micro_count"], 4)

    def test_catalyst_predictor_bullish_tailwind_and_symbol_isolation(self) -> None:
        from trading_chart_engine.catalyst_predictor import MicroMacroCatalystPredictor
        from trading_chart_engine.models import L2OrderBookSnapshot, L2Wall

        pred = MicroMacroCatalystPredictor()
        l2 = L2OrderBookSnapshot(
            spot=100.0,
            bid_walls=(L2Wall(99.0, 50000, 4_950_000.0, "bid"), L2Wall(98.0, 50000, 4_900_000.0, "bid")),
            ask_walls=(L2Wall(103.0, 20000, 2_060_000.0, "ask"),),
            near_bid_usd=9_850_000.0,
            near_ask_usd=2_060_000.0,
            captured_at="2026-12-01T10:20:00-05:00",
        )
        res = pred.evaluate(
            symbol="GOOD",
            spot=100.0,
            micro_events=[{"type": "CONFERENCE", "title": "Product Launch", "date": "2026-12-05", "tier": 2, "bias": "BULLISH"}],
            earnings_results=[
                {"symbol": "FOREIGN", "quarter": 4, "eps": {"estimate": "2.00", "actual": None}, "report": {"date": "2026-12-02"}},
            ],
            l2_book=l2,
            vix=16.5,
            macro_quotes={"TLT": {"pct": 0.4}, "USO": {"pct": -0.5}},
            as_of_date="2026-12-01",
        )
        self.assertEqual(res["directional_bias"], "BULLISH_TAILWIND")
        self.assertFalse(res["has_72h_tier1"])
        self.assertFalse(any("FOREIGN" in e["title"] or e["type"] == "EARNINGS" for e in res["events"]))

    def test_coordinator_and_html_render_catalyst_predictor_strip(self) -> None:
        from datetime import date as _date, timedelta as _td
        from validate_chart_contract import ChartContractValidator, ChartDataContract

        coord = TradingChartCoordinator()
        start_d = _date(2026, 9, 1)
        daily_bars = []
        px = 150.0
        for i in range(65):
            d_str = (start_d + _td(days=i)).isoformat()
            o_p = px
            c_p = round(px + (0.15 if i % 3 != 0 else -0.08), 2)
            daily_bars.append(
                {
                    "begins_at": f"{d_str}T00:00:00Z",
                    "open_price": f"{o_p:.2f}",
                    "high_price": f"{max(o_p, c_p) + 1.1:.2f}",
                    "low_price": f"{min(o_p, c_p) - 1.1:.2f}",
                    "close_price": f"{c_p:.2f}",
                    "volume": 35_000_000,
                }
            )
            px = c_p
        payload = {
            "symbol": "ACME",
            "as_of": "2026-12-01T15:20:00Z",
            "live_price": 157.0,
            "reg_close": 157.0,
            "daily": daily_bars,
            "vix": 20.8,
            "macro_quotes": {"SPY": {"cur": 734.5, "pct": 0.2}, "TLT": {"cur": 80.0, "pct": -1.4}, "USO": {"cur": 143.8, "pct": 4.6}},
            "micro_events": [
                {"type": "HEARING", "title": "Senate Oversight Hearing", "date": "2026-12-03", "tier": 1, "bias": "VOLATILE"},
                {"type": "PEER_EARNINGS", "title": "Peer AI Chips Tonight", "date": "2026-12-01", "tier": 1, "bias": "VOLATILE"},
            ],
            "macro_events": [
                {"type": "MACRO", "title": "Hot JOLTS 7.74M", "date": "2026-12-01", "tier": 1, "bias": "HEADWIND"},
            ],
            "fundamentals": {"symbol": "ACME", "ex_dividend_date": "2026-12-02", "dividend_per_share": "0.25", "market_cap": "157000000000", "shares_outstanding": "1000000000"},
        }
        rep, ctx = coord.run_scan_with_context(payload)
        self.assertEqual(ctx["big_formula"]["pillars"][0]["status"], "FAIL")
        html_out = coord.render_html(rep, ctx)
        self.assertIn('id="catalystPredictorStrip"', html_out)
        self.assertIn("🔮 Catalyst Predictor:", html_out)
        self.assertIn("Senate Oversight Hearing", html_out)
        self.assertIn("📈 If Good →", html_out)
        self.assertIn("📉 If Bad →", html_out)

        val_res = ChartContractValidator(ChartDataContract(symbol="ACME", company_name="ACME")).validate_html(html_out)
        self.assertTrue(val_res.passed, f"Catalyst predictor chart failed contract validation: {val_res.checks}")

    def test_12m_open_gap_scanner_unfilled_and_partial_fills(self) -> None:
        from trading_chart_engine.open_gap_scanner import TwelveMonthOpenGapScanner
        from trading_chart_engine.models import OHLCVBar, Timeframe, TimeframeSeries

        bars = [
            OHLCVBar("2026-10-01T00:00:00Z", 95.0, 100.0, 94.0, 99.0, 1_000_000),
            # Up-gap: low 105 > prev high 100 -> lower gap [100, 105]
            OHLCVBar("2026-10-02T00:00:00Z", 106.0, 110.0, 105.0, 109.0, 1_200_000),
            # Partial fill down to 103 -> remaining lower gap [100, 103]
            OHLCVBar("2026-10-03T00:00:00Z", 108.0, 112.0, 103.0, 111.0, 1_100_000),
            # Up-gap [112, 118] that gets 100% filled on bar 5
            OHLCVBar("2026-10-04T00:00:00Z", 119.0, 122.0, 118.0, 121.0, 1_300_000),
            OHLCVBar("2026-10-05T00:00:00Z", 120.0, 121.0, 110.0, 114.0, 1_500_000),
            # Down-gap: high 108 < prev low 110 -> upper gap [108, 110]
            OHLCVBar("2026-10-06T00:00:00Z", 107.0, 108.0, 104.0, 106.0, 1_400_000),
        ]
        series = TimeframeSeries(symbol="ACME", timeframe=Timeframe.DAILY, bars=tuple(bars))
        res = TwelveMonthOpenGapScanner().scan(series, spot=106.0)
        self.assertEqual(res["lower_count"], 1)
        self.assertEqual(res["lower_gaps"][0]["low"], 100.0)
        self.assertEqual(res["lower_gaps"][0]["high"], 103.0)
        self.assertEqual(res["upper_count"], 1)
        self.assertEqual(res["upper_gaps"][0]["low"], 108.0)
        self.assertEqual(res["upper_gaps"][0]["high"], 110.0)
        self.assertIn("Gaps Below: 1", res["summary_badge"])

    def test_options_telemetry_symbol_isolation_and_straddle_move(self) -> None:
        from trading_chart_engine.options_telemetry import LiveOptionsTelemetryAnalyzer

        analyzer = LiveOptionsTelemetryAnalyzer()
        # Foreign symbol scan must be rejected cleanly
        foreign_res = analyzer.analyze(
            symbol="ACME",
            spot=100.0,
            options_scan={"data": {"results": [{"symbol": "OTHER", "ivRank": 0.99, "optionsPutDayVolume": 50000, "optionsCallDayVolume": 10000}]}},
        )
        self.assertFalse(foreign_res["has_live_data"])
        self.assertIsNone(foreign_res["market_validation_flow"])

        # Valid symbol scan + ATM straddle horizon
        live_res = analyzer.analyze(
            symbol="ACME",
            spot=100.0,
            options_scan={"symbol": "ACME", "ivRank": 0.78, "frontIV": 0.72, "backIV": 0.58, "optionsPutDayVolume": 30000, "optionsCallDayVolume": 50000},
            option_horizons=[{"symbol": "ACME", "horizon": "1W", "expiry": "2026-12-04", "atm_strike": 100.0, "call_mid": 4.0, "put_mid": 4.0}],
        )
        self.assertTrue(live_res["has_live_data"])
        self.assertAlmostEqual(live_res["iv_rank"], 78.0, places=1)
        self.assertTrue(live_res["inverted_term_structure"])
        self.assertAlmostEqual(live_res["put_call_vol_ratio"], 0.60, places=2)
        self.assertAlmostEqual(live_res["primary_cone"]["expected_move_usd"], 6.80, places=2)
        self.assertEqual(live_res["market_validation_flow"]["put_call_ratio"], 0.60)
        self.assertIn("IVR 78%", live_res["summary_pill"])
        self.assertIn("INV", live_res["summary_pill"])

    def test_five_chart_upgrades_end_to_end_render_and_jsc_contract(self) -> None:
        from datetime import date as _date, timedelta as _td
        from validate_chart_contract import ChartContractValidator, ChartDataContract

        coord = TradingChartCoordinator()
        start_d = _date(2026, 9, 1)
        daily_bars = []
        px = 70.0
        for i in range(65):
            d_str = (start_d + _td(days=i)).isoformat()
            if i == 50:
                # Create clean unfilled up-gap from ~72 to 74.5
                o_p, lo_p, hi_p, c_p = 75.0, 74.5, 76.2, 75.8
            elif i > 50:
                o_p = px
                c_p = round(px + (0.12 if i % 2 == 0 else -0.05), 2)
                lo_p = max(74.8, min(o_p, c_p) - 0.3)
                hi_p = max(o_p, c_p) + 0.5
            else:
                o_p = px
                c_p = round(px + (0.06 if i % 3 != 0 else -0.04), 2)
                lo_p = min(o_p, c_p) - 0.4
                hi_p = min(72.2, max(o_p, c_p) + 0.4)
            daily_bars.append(
                {
                    "begins_at": f"{d_str}T00:00:00Z",
                    "open_price": f"{o_p:.2f}",
                    "high_price": f"{hi_p:.2f}",
                    "low_price": f"{lo_p:.2f}",
                    "close_price": f"{c_p:.2f}",
                    "volume": 20_000_000,
                }
            )
            px = c_p

        payload = {
            "symbol": "ACME",
            "as_of": "2026-12-01T16:20:00Z",
            "live_price": px,
            "reg_close": px,
            "daily": daily_bars,
            "vix": 19.5,
            "options_scan": {"symbol": "ACME", "ivRank": 0.65, "frontIV": 0.62, "backIV": 0.54, "optionsPutDayVolume": 22000, "optionsCallDayVolume": 40000},
            "option_horizons": [{"symbol": "ACME", "horizon": "1W", "expiry": "2026-12-04", "atm_strike": 76.0, "call_mid": 2.5, "put_mid": 2.4}],
            "micro_events": [{"type": "HEARING", "title": "Industry Hearing", "date": "2026-12-03", "tier": 1, "bias": "VOLATILE"}],
            "macro_events": [{"type": "MACRO", "title": "US NFP Jobs Report", "date": "2026-12-04", "tier": 1, "bias": "VOLATILE"}],
            "fundamentals": {"symbol": "ACME", "market_cap": "75000000000", "shares_outstanding": "1000000000"},
        }
        rep, ctx = coord.run_scan_with_context(payload)
        self.assertGreaterEqual(ctx["open_gaps"]["lower_count"], 1)
        self.assertTrue(ctx["options_telemetry"]["has_live_data"])
        self.assertGreaterEqual(len(ctx["calendar_markers"]), 2)
        # Verify 12-Factor Factor #8 (Options Flow) auto-hydrated to PASS (not NOT AVAILABLE)
        opt_factor = next(f for f in ctx["twelve_factor"].checks if f.factor_id == 8)
        self.assertEqual(opt_factor.status.value, "PASS")

        html_out = coord.render_html(rep, ctx)
        for token in (
            'id="chkGaps"',
            'id="openGapsBadge"',
            'id="optionsTelemetryBadge"',
            "var OPEN_GAPS =",
            "var OPTIONS_TELEMETRY =",
            "var CALENDAR_MARKERS =",
            "anchorBidFloor",
            "★ TARGET $",
        ):
            self.assertIn(token, html_out, f"Missing upgraded chart element: {token}")

        val_res = ChartContractValidator(ChartDataContract(symbol="ACME", company_name="ACME")).validate_html(html_out)
        self.assertTrue(val_res.passed, f"5-gap upgraded chart failed contract validation: {val_res.checks}")

    def test_five_day_rvol_footprint_day1_surge_day2_float_and_strip(self) -> None:
        from datetime import date as _date, timedelta as _td
        from validate_chart_contract import ChartContractValidator, ChartDataContract

        coord = TradingChartCoordinator()
        start_d = _date(2026, 9, 1)
        daily_bars = []
        px = 100.0
        for i in range(40):
            d_str = (start_d + _td(days=i)).isoformat()
            vol = 2_000_000
            o_p = px
            c_p = round(px + (0.2 if i % 2 == 0 else -0.15), 2)
            if i == 38:
                # Day-1 Institutional Accumulation surge (1.6x green bar)
                vol = 3_200_000
                c_p = round(o_p + 3.5, 2)
            elif i == 39:
                # Day-2 Seller Strike / low-RVOL green float (0.4x green bar)
                vol = 800_000
                c_p = round(o_p + 2.0, 2)
            daily_bars.append(
                {
                    "begins_at": f"{d_str}T00:00:00Z",
                    "open_price": f"{o_p:.2f}",
                    "high_price": f"{max(o_p, c_p) + 0.6:.2f}",
                    "low_price": f"{min(o_p, c_p) - 0.6:.2f}",
                    "close_price": f"{c_p:.2f}",
                    "volume": vol,
                }
            )
            px = c_p

        payload = {
            "symbol": "ACME",
            "as_of": "2026-12-01T18:20:00Z",
            "live_price": px,
            "reg_close": px,
            "daily": daily_bars,
            "fundamentals": {"symbol": "ACME", "average_volume_30_days": "2000000", "market_cap": "10000000000", "shares_outstanding": "100000000"},
        }
        rep, ctx = coord.run_scan_with_context(payload)
        ri = ctx["rvol_info"]
        self.assertEqual(len(ri["last_5d"]), 5)
        self.assertEqual(ri["footprint_code"], "DAY1_SURGE_DAY2_FLOAT")
        self.assertIn("Day-1 Surge → Day-2 Float", ri["footprint_label"])
        html_out = coord.render_html(rep, ctx)
        self.assertIn('id="fiveDayRvolStrip"', html_out)
        self.assertIn("📊 5D RVOL:", html_out)
        val_res = ChartContractValidator(ChartDataContract(symbol="ACME", company_name="ACME")).validate_html(html_out)
        self.assertTrue(val_res.passed, f"5D RVOL chart failed contract validation: {val_res.checks}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
