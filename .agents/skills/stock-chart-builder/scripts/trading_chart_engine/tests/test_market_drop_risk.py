"""Unit & DI integration tests for SevenPillarMarketDropRiskEngine (0-100% Market Drop Risk %)."""

from __future__ import annotations

import unittest

from trading_chart_engine.coordinator import TradingChartCoordinator
from trading_chart_engine.market_drop_risk import SevenPillarMarketDropRiskEngine
from trading_chart_engine.models import OHLCVBar, Timeframe
from trading_chart_engine.robinhood_adapter import build_timeframe_series


def _make_daily_series(closes: list[float]) -> object:
    bars = [
        OHLCVBar(
            timestamp=f"2026-10-{(i % 28) + 1:02d}T00:00:00Z",
            open=c - 0.5,
            high=c + 1.0,
            low=c - 1.0,
            close=c,
            volume=50_000_000.0,
        )
        for i, c in enumerate(closes)
    ]
    return build_timeframe_series("SPY", Timeframe.DAILY, bars)


class TestMarketDropRiskEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = SevenPillarMarketDropRiskEngine()

    def test_sunny_risk_on_tape_low_drop_risk(self) -> None:
        daily = _make_daily_series([700.0 + i * 0.8 for i in range(60)])
        res = self.engine.evaluate(
            macro_quotes={
                "SPY": {"cur": 748.0, "pct": 0.95},
                "QQQ": {"cur": 680.0, "pct": 1.35},
                "IWM": {"cur": 245.0, "pct": 1.10},
                "XLK": {"cur": 170.0, "pct": 1.45},
                "XLP": {"cur": 89.0, "pct": -0.20},
                "TLT": {"cur": 82.0, "pct": 0.10},
                "SHY": {"cur": 81.5, "pct": 0.02},
                "HYG": {"cur": 80.5, "pct": 0.40},
            },
            vix=13.8,
            ten_year_yield=4.15,
            fed_hike_odds_pct=5.0,
            spy_daily=daily,
            spy_rvol_info={"rvol": 1.35, "direction": "BUY", "footprint_code": "ACCUMULATION"},
            macro_gate_state="CLEAR",
            spy_options_telemetry={"put_call_vol_ratio": 0.85, "front_iv_pct": 12.0, "back_iv_pct": 14.0},
        )
        self.assertLess(res["drop_risk_pct"], 25.0)
        self.assertEqual(res["band_code"], "LOW")
        self.assertEqual(res["band_color"], "emerald")
        self.assertEqual(res["data_trust"]["tier"], "HIGH")
        self.assertEqual(res["scored_weight"], 100.0)

    def test_nov13_day1_flight_to_safety_triggers_high_drop_risk(self) -> None:
        # Downtrend breaking below 20-SMA & 50-SMA
        closes = [760.0] * 45 + [755.0, 748.0, 742.0, 735.0, 728.0]
        daily = _make_daily_series(closes)
        res = self.engine.evaluate(
            macro_quotes={
                "SPY": {"cur": 728.0, "pct": -1.20},
                "QQQ": {"cur": 650.0, "pct": -1.65},
                "IWM": {"cur": 225.0, "pct": -2.10},
                "XLK": {"cur": 162.0, "pct": -2.01},
                "XLP": {"cur": 91.5, "pct": 1.42},
                "TLT": {"cur": 80.8, "pct": 0.45},
                "SHY": {"cur": 81.3, "pct": 0.04},
                "HYG": {"cur": 78.2, "pct": -0.45},
            },
            vix=21.5,
            ten_year_yield=4.92,
            fed_hike_odds_pct=94.0,
            spy_daily=daily,
            spy_rvol_info={"rvol": 1.55, "direction": "SELL", "footprint_code": "DISTRIBUTION", "footprint_label": "🔴 5D Distribution"},
            macro_gate_state="PRE-EVENT",
            catalyst_prediction={"has_72h_tier1": True},
        )
        self.assertGreaterEqual(res["drop_risk_pct"], 70.0)
        self.assertIn(res["band_code"], ("HIGH", "SEVERE"))
        self.assertIn("D1", res["top_risk_driver"])

    def test_severe_panic_storm_above_80_pct(self) -> None:
        closes = [760.0] * 45 + [730.0, 715.0, 700.0, 692.0, 686.0]
        daily = _make_daily_series(closes)
        res = self.engine.evaluate(
            macro_quotes={
                "SPY": {"cur": 686.0, "pct": -3.10},
                "QQQ": {"cur": 606.0, "pct": -3.80},
                "IWM": {"cur": 210.0, "pct": -3.40},
                "XLK": {"cur": 150.0, "pct": -3.90},
                "XLP": {"cur": 93.0, "pct": 0.60},
                "TLT": {"cur": 82.5, "pct": 1.25},
                "SHY": {"cur": 81.9, "pct": 0.25},
                "HYG": {"cur": 75.0, "pct": -1.40},
            },
            vix=32.4,
            ten_year_yield=5.05,
            fed_hike_odds_pct=96.0,
            spy_daily=daily,
            spy_rvol_info={"rvol": 2.1, "direction": "SELL", "footprint_code": "DISTRIBUTION"},
            macro_gate_state="DAY-OF",
            liquidity_drain_active=True,
            spy_options_telemetry={"put_call_vol_ratio": 1.85, "front_iv_pct": 34.0, "back_iv_pct": 25.0},
        )
        self.assertGreaterEqual(res["drop_risk_pct"], 85.0)
        self.assertEqual(res["band_code"], "SEVERE")
        self.assertEqual(res["band_color"], "rose")

    def test_missing_options_and_10y_normalized_honestly(self) -> None:
        res = self.engine.evaluate(
            macro_quotes={
                "SPY": {"cur": 740.0, "pct": 0.20},
                "QQQ": {"cur": 668.0, "pct": -0.20},
                "XLK": {"cur": 164.7, "pct": -0.51},
                "XLP": {"cur": 91.8, "pct": 1.44},
                "TLT": {"cur": 79.9, "pct": -0.03},
                "HYG": {"cur": 79.5, "pct": 0.18},
            },
            vix=18.36,
            macro_gate_state="PRE-EVENT",
        )
        d7 = next(p for p in res["pillars"] if p["id"] == "D7")
        self.assertEqual(d7["status"], "NA")
        self.assertIsNone(d7["score"])
        self.assertEqual(res["scored_weight"], 92.0)
        self.assertEqual(res["data_trust"]["tier"], "HIGH")
        self.assertGreaterEqual(res["drop_risk_pct"], 30.0)
        self.assertLess(res["drop_risk_pct"], 65.0)

    def test_coordinator_di_and_html_render_contains_drop_risk_widgets(self) -> None:
        coord = TradingChartCoordinator()
        daily_bars = [
            {
                "begins_at": f"2026-09-{(i % 28) + 1:02d}T00:00:00Z",
                "open_price": f"{710 + i * 0.6:.2f}",
                "high_price": f"{713 + i * 0.6:.2f}",
                "low_price": f"{708 + i * 0.6:.2f}",
                "close_price": f"{711 + i * 0.6:.2f}",
                "volume": 65_000_000,
            }
            for i in range(45)
        ]
        payload = {
            "symbol": "SPY",
            "as_of": "2026-12-02T18:35:00Z",
            "as_of_short": "Dec 2 · 1:35 PM ET",
            "live_price": 740.80,
            "reg_close": 740.80,
            "change_pct": 0.24,
            "is_market": True,
            "daily": daily_bars,
            "weekly": daily_bars[::5],
            "monthly": daily_bars[::20],
            "vix": 18.36,
            "ten_year_yield": 4.88,
            "fed_hike_odds_pct": 99.0,
            "macro_gate_state": "PRE-EVENT",
            "macro_quotes": {
                "SPY": {"cur": 740.80, "pct": 0.24},
                "QQQ": {"cur": 668.68, "pct": -0.20},
                "IWM": {"cur": 244.10, "pct": 0.15},
                "XLK": {"cur": 164.70, "pct": -0.51},
                "XLP": {"cur": 91.83, "pct": 1.44},
                "TLT": {"cur": 79.86, "pct": -0.03},
                "SHY": {"cur": 81.12, "pct": -0.01},
                "HYG": {"cur": 79.95, "pct": 0.20},
            },
        }
        report, ctx = coord.run_scan_with_context(payload)
        mdr = ctx.get("market_drop_risk")
        self.assertIsInstance(mdr, dict)
        self.assertGreaterEqual(mdr["drop_risk_pct"], 30.0)
        self.assertLessEqual(mdr["drop_risk_pct"], 70.0)
        html = coord.render_html(report, ctx)
        self.assertIn('id="marketDropRiskPill"', html)
        self.assertIn('id="storyMarketDropRiskStrip"', html)
        self.assertIn('id="marketDropRiskCard"', html)
        self.assertIn("7-Pillar Market Drop Risk Audit", html)
        self.assertNotIn("truncate", html)


if __name__ == "__main__":
    unittest.main()
