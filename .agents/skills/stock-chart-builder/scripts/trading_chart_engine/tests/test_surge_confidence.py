"""Unit & integration tests for the 3-Layer Surge Confidence Engine & Calibration Store."""

from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

from trading_chart_engine.coordinator import TradingChartCoordinator
from trading_chart_engine.models import L2OrderBookSnapshot, L2Wall, OHLCVBar, Timeframe
from trading_chart_engine.robinhood_adapter import build_timeframe_series
from trading_chart_engine.surge_confidence import (
    JsonlSurgeCalibrationStore,
    ThreeLayerSurgeConfidenceEngine,
)


def _make_daily_series(symbol: str = "TEST", base: float = 100.0, n: int = 80, step: float = 0.25):
    bars: list[OHLCVBar] = []
    px = base
    for i in range(n):
        o = px
        c = px + step + (0.4 * math.sin(i * 0.4))
        h = max(o, c) + 1.1
        l = min(o, c) - 1.0
        bars.append(
            OHLCVBar(
                timestamp=f"2026-09-{(i % 28) + 1:02d}T00:00:00Z",
                open=round(o, 2),
                high=round(h, 2),
                low=round(l, 2),
                close=round(c, 2),
                volume=1_500_000.0 + (i * 5_000.0),
            )
        )
        px = c
    return build_timeframe_series(symbol, Timeframe.DAILY, bars)


def _make_l2(spot: float = 110.0, ratio_bull: bool = True) -> L2OrderBookSnapshot:
    b_shs = 12_000.0 if ratio_bull else 2_000.0
    a_shs = 4_000.0 if ratio_bull else 14_000.0
    return L2OrderBookSnapshot(
        spot=spot,
        bid_walls=(L2Wall(side="bid", price=round(spot * 0.97, 2), shares=b_shs, notional_usd=b_shs * spot * 0.97),),
        ask_walls=(
            L2Wall(side="ask", price=round(spot * 1.04, 2), shares=a_shs, notional_usd=a_shs * spot * 1.04),
            L2Wall(side="ask", price=round(spot * 1.09, 2), shares=a_shs, notional_usd=a_shs * spot * 1.09),
        ),
        near_bid_usd=b_shs * spot * 0.97,
        near_ask_usd=a_shs * spot * 1.04,
        total_bid_levels=20,
        total_ask_levels=18,
        total_bid_shares=b_shs,
        total_ask_shares=a_shs,
        total_bid_usd=b_shs * spot * 0.97,
        total_ask_usd=a_shs * spot * 1.04,
        captured_at="2026-12-02T15:00:00Z",
    )


class TestThreeLayerSurgeConfidence(unittest.TestCase):
    def test_strong_compounder_with_all_pillars_and_buyback_tailwind(self) -> None:
        daily = _make_daily_series("NVDA", base=120.0, n=70, step=0.2)
        spot = daily.bars[-1].close
        engine = ThreeLayerSurgeConfidenceEngine()
        res = engine.evaluate(
            symbol="NVDA",
            spot=spot,
            r1=round(spot * 1.04, 2),
            r2=round(spot * 1.09, 2),
            s1=round(spot * 0.97, 2),
            s2=round(spot * 0.93, 2),
            daily=daily,
            weekly=daily,
            monthly=daily,
            rvol_info={"rvol": 1.65, "is_green": True, "footprint_code": "ACCUMULATION", "footprint_label": "🟢 5D Accumulation"},
            l2_book=_make_l2(spot, ratio_bull=True),
            has_live_l2=True,
            options_telemetry={"has_live_data": True, "put_call_ratio": 0.62, "inverted_term_structure": False},
            earnings_results=[
                {"eps": {"actual": 1.2, "estimate": 1.0}},
                {"eps": {"actual": 1.3, "estimate": 1.1}},
                {"eps": {"actual": 1.4, "estimate": 1.2}},
                {"eps": {"actual": 1.5, "estimate": 1.3}},
            ],
            vix=15.4,
            macro_quotes={"XLK": {"pct": 1.4}, "XLP": {"pct": -0.2}, "TLT": {"pct": -0.1}},
            peers=[{"symbol": "AVGO", "pct": 2.1}, {"symbol": "AMD", "pct": 1.8}],
            entry_signal={"session_state": "OPEN"},
            surge_context={
                "earnings": {"gaap_profitable": True, "fcf_positive": True, "gross_margin_trend": "expanding"},
                "growth": {"rev_yoy_pct": 62.0, "guidance_direction": "raised", "pt_revision_trend": "up"},
                "future_need": {"secular_tier": "mission_critical", "moat_strength": "wide", "net_cash_strong": True},
                "contracts": {"contract_status": "binding_prepaid", "top_customer_pct": 18.0},
                "valuation": {"forward_pe": 27.0, "peg_ratio": 0.95, "wall_st_avg_pt": round(spot * 1.35, 2)},
                "supply": {"active_buyback": True, "insider_buying": True},
                "spark": {"status": "bullish_catalyst", "title": "Flagship Product Keynote in 10d"},
                "short_interest_pct": 3.5,
            },
        )
        self.assertGreaterEqual(res["r1_prob"], 65.0)
        self.assertLess(res["r2_prob"], res["r1_prob"])
        self.assertGreaterEqual(res["long_term_pct"], 75.0)
        self.assertEqual(res["data_trust"]["tier"], "HIGH")
        self.assertEqual(res["contract_badge"], "✅ Binding Pre-Paid")
        self.assertFalse(res["squeeze_warning"])
        self.assertTrue(any(b["code"] == "SUPPLY_BUYBACK" for b in res["brakes"]))

    def test_unconfirmed_permit_and_overstretched_vertical_run_capped(self) -> None:
        daily = _make_daily_series("BE", base=100.0, n=70, step=0.1)
        # Simulate +38% vertical spike over 50-SMA & 5D
        spot = round(daily.bars[-1].close * 1.38, 2)
        engine = ThreeLayerSurgeConfidenceEngine()
        res = engine.evaluate(
            symbol="BE",
            spot=spot,
            r1=round(spot * 1.05, 2),
            r2=round(spot * 1.12, 2),
            s1=round(spot * 0.98, 2),
            s2=round(spot * 0.88, 2),
            daily=daily,
            rvol_info={"rvol": 1.8, "is_green": True, "footprint_code": "ACCUMULATION"},
            l2_book=_make_l2(spot, ratio_bull=True),
            has_live_l2=True,
            vix=19.0,
            entry_signal={"session_state": "OPEN"},
            surge_context={
                "contracts": {"contract_status": "unconfirmed_permit", "summary": "Texas permit filed; no signed purchase contract"},
                "valuation": {"forward_pe": 120.0, "wall_st_avg_pt": round(spot * 0.80, 2)},
            },
        )
        c1 = next(p for p in res["business_pillars"] if p["code"] == "C1")
        v1 = next(p for p in res["business_pillars"] if p["code"] == "V1")
        self.assertLessEqual(c1["score"], 9.0)
        self.assertEqual(res["contract_badge"], "⚠️ Unconfirmed Permit/LOI")
        self.assertLessEqual(v1["score"], 6.0)
        self.assertLessEqual(res["r1_prob"], 58.0)
        brake_codes = {b["code"] for b in res["brakes"]}
        self.assertIn("OVERSTRETCHED", brake_codes)
        self.assertIn("UNCONFIRMED_PERMIT", brake_codes)

    def test_concentration_shrinking_margin_dilution_and_gov_scandal_brakes(self) -> None:
        daily = _make_daily_series("CRDO", base=100.0, n=70, step=0.05)
        spot = daily.bars[-1].close
        engine = ThreeLayerSurgeConfidenceEngine()

        # Concentration + shrinking margin + bank PT cuts + high short interest squeeze flag
        res_conc = engine.evaluate(
            symbol="CRDO",
            spot=spot,
            r1=round(spot * 1.03, 2),
            r2=round(spot * 1.08, 2),
            s1=round(spot * 0.96, 2),
            s2=round(spot * 0.90, 2),
            daily=daily,
            rvol_info={"rvol": 1.9, "is_green": False, "footprint_code": "DISTRIBUTION"},
            vix=19.5,
            entry_signal={"session_state": "PREMARKET"},
            surge_context={
                "earnings": {"beats_last_4": 4, "gaap_profitable": True, "gross_margin_trend": "shrinking"},
                "growth": {"rev_yoy_pct": 101.0, "guidance_direction": "inline", "pt_revision_trend": "down"},
                "contracts": {"contract_status": "signed_backlog", "top_customer_pct": 50.0},
                "short_interest_pct": 18.5,
                "days_to_cover": 4.2,
                "supply": {"active_atm_dilution": True, "yoy_dilution_pct": 7.5, "heavy_insider_selling": True},
                "overhang": {"gov_probe_or_hearing": True, "competitor_threat": True},
            },
        )
        self.assertTrue(res_conc["squeeze_warning"])
        self.assertLessEqual(res_conc["r1_prob"], 58.0)
        brake_codes = {b["code"] for b in res_conc["brakes"]}
        self.assertIn("CUSTOMER_CONCENTRATION", brake_codes)
        self.assertIn("SUPPLY_DILUTION", brake_codes)
        self.assertIn("SUPPLY_INSIDER", brake_codes)
        self.assertIn("GOV_POLICY", brake_codes)
        self.assertIn("COMPETITOR", brake_codes)

        # Severe CEO/Accounting scandal hard freeze cap <= 30%
        res_scandal = engine.evaluate(
            symbol="BADCO",
            spot=spot,
            r1=round(spot * 1.02, 2),
            r2=round(spot * 1.06, 2),
            s1=round(spot * 0.97, 2),
            s2=round(spot * 0.92, 2),
            daily=daily,
            vix=16.0,
            surge_context={"overhang": {"ceo_or_accounting_scandal": True}},
        )
        self.assertLessEqual(res_scandal["r1_prob"], 30.0)
        self.assertLessEqual(res_scandal["long_term_pct"], 45.0)

    def test_full_storm_and_low_data_trust_caps(self) -> None:
        daily = _make_daily_series("STORM", base=50.0, n=65, step=0.0)
        spot = daily.bars[-1].close
        engine = ThreeLayerSurgeConfidenceEngine()
        res = engine.evaluate(
            symbol="STORM",
            spot=spot,
            r1=round(spot * 1.02, 2),
            r2=round(spot * 1.06, 2),
            s1=round(spot * 0.97, 2),
            s2=round(spot * 0.92, 2),
            daily=daily,
            vix=31.5,
            entry_signal={"session_state": "PREMARKET"},
        )
        self.assertLessEqual(res["r1_prob"], 40.0)
        self.assertLessEqual(res["r2_prob"], 25.0)
        self.assertEqual(res["data_trust"]["tier"], "LOW")
        self.assertEqual(res["uncertainty_band"], 8)

    def test_calibration_store_tracks_hit_rates_brier_and_isolates_symbols(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = JsonlSurgeCalibrationStore(Path(tmp) / "surge_cal.jsonl")
            store.record_prediction({"prediction_id": "CRDO_1", "symbol": "CRDO", "r1_prob": 72.0, "r2_prob": 45.0})
            store.record_prediction({"prediction_id": "CRDO_2", "symbol": "CRDO", "r1_prob": 40.0, "r2_prob": 20.0})
            store.record_prediction({"prediction_id": "NVDA_1", "symbol": "NVDA", "r1_prob": 75.0, "r2_prob": 50.0})

            self.assertTrue(store.record_outcome("CRDO_1", hit_r1=True, hit_r2=False, broke_s2=False, realized_high=110.5))
            self.assertTrue(store.record_outcome("CRDO_2", hit_r1=False, hit_r2=False, broke_s2=True, realized_low=94.0))
            self.assertTrue(store.record_outcome("NVDA_1", hit_r1=True, hit_r2=True, broke_s2=False))

            crdo_sum = store.summarize_calibration(symbol="CRDO")
            self.assertEqual(crdo_sum["symbol"], "CRDO")
            self.assertEqual(crdo_sum["total_logged"], 2)
            self.assertEqual(crdo_sum["resolved_count"], 2)
            self.assertEqual(crdo_sum["r1_hit_rate_pct"], 50.0)
            self.assertIsNotNone(crdo_sum["brier_score"])
            self.assertEqual(crdo_sum["buckets"]["70%+"]["hit_rate_pct"], 100.0)
            self.assertEqual(crdo_sum["buckets"]["35-55%"]["hit_rate_pct"], 0.0)

            nvda_sum = store.summarize_calibration(symbol="NVDA")
            self.assertEqual(nvda_sum["total_logged"], 1)
            self.assertEqual(nvda_sum["r1_hit_rate_pct"], 100.0)

    def test_coordinator_di_and_html_renderer_embed_surge_confidence(self) -> None:
        daily_bars = [
            {
                "begins_at": f"2026-09-{(i % 28) + 1:02d}T00:00:00Z",
                "open_price": f"{100 + i * 0.2:.2f}",
                "high_price": f"{102 + i * 0.2:.2f}",
                "low_price": f"{99 + i * 0.2:.2f}",
                "close_price": f"{101 + i * 0.2:.2f}",
                "volume": 2_000_000,
            }
            for i in range(60)
        ]
        spot = 113.0
        payload = {
            "symbol": "CRDO",
            "as_of": "2026-12-02T14:00:00Z",
            "live_price": spot,
            "reg_close": spot,
            "change_pct": 1.2,
            "daily": daily_bars,
            "weekly": daily_bars[::5],
            "monthly": daily_bars[::20],
            "vix": 19.3,
            "surge_context": {
                "earnings": {"beats_last_4": 4, "gaap_profitable": True, "gross_margin_trend": "shrinking"},
                "growth": {"rev_yoy_pct": 101.0, "guidance_direction": "inline", "pt_revision_trend": "down"},
                "future_need": {"secular_tier": "high_need", "moat_strength": "wide", "net_cash_strong": True},
                "contracts": {"contract_status": "signed_backlog", "top_customer_pct": 50.0},
                "valuation": {"forward_pe": 32.0, "wall_st_avg_pt": 170.0},
                "short_interest_pct": 11.2,
            },
        }
        coord = TradingChartCoordinator()
        report, ctx = coord.run_scan_with_context(payload)
        self.assertIn("surge_confidence", ctx)
        sc = ctx["surge_confidence"]
        self.assertLess(sc["r2_prob"], sc["r1_prob"])
        html = coord.render_html(report, ctx)
        self.assertIn('id="surgeConfidenceStrip"', html)
        self.assertIn('id="storySurgeConfidenceStrip"', html)
        self.assertIn('id="surgeConfidenceCard"', html)
        self.assertNotIn("__SURGE_CONFIDENCE_STRIP__", html)
        self.assertNotIn("__STORY_SURGE_STRIP__", html)
        self.assertNotIn("__SURGE_VIEWC_CARD__", html)

    def test_live_crdo_regression_red_rvol_direction_7of7_beats_pcr_and_iv_clamp(self) -> None:
        daily = _make_daily_series("CRDO", base=110.0, n=70, step=0.05)
        spot = 108.10
        engine = ThreeLayerSurgeConfidenceEngine()
        res = engine.evaluate(
            symbol="CRDO",
            spot=spot,
            r1=115.13,
            r2=118.17,
            s1=102.92,
            s2=99.00,
            daily=daily,
            rvol_info={"rvol": 2.06, "direction": "SELL", "footprint_code": "DISTRIBUTION", "footprint_label": "🔴 5D Distribution"},
            options_telemetry={
                "has_live_data": True,
                "put_call_vol_ratio": 3.38,
                "inverted_term_structure": True,
                "primary_cone": {"dte": 2, "move": 22.0},
            },
            earnings_results=[
                {"eps": {"actual": 0.35 + i * 0.15, "estimate": 0.25 + i * 0.14}} for i in range(7)
            ],
            vix=19.47,
            macro_quotes={"XLK": {"pct": -0.94}, "XLP": {"pct": 0.65}},
            peers=[{"symbol": "MRVL", "pct": -6.71}, {"symbol": "ALAB", "pct": -8.94}],
            entry_signal={"session_state": "PREMARKET"},
            surge_context={
                "live_change_pct": -7.62,
                "earnings": {"beats_last_4": 4, "gaap_profitable": True, "fcf_positive": True, "gross_margin_trend": "shrinking"},
            },
        )
        v_p = next(p for p in res["tape_pillars"] if p["code"] == "V")
        o_p = next(p for p in res["tape_pillars"] if p["code"] == "O")
        w_p = next(p for p in res["tape_pillars"] if p["code"] == "W")
        e_p = next(p for p in res["business_pillars"] if p["code"] == "E1")
        self.assertIn("Red SELL", v_p["metric"])
        self.assertLessEqual(v_p["score"], 2.0)
        self.assertIn("3.38", o_p["metric"])
        self.assertIn("Mixed / Tech Lag", w_p["metric"])
        self.assertIn("7/7 Beats", e_p["metric"])
        self.assertLess(res["em_5d"], 18.0)
        self.assertLessEqual(res["data_trust"]["score"], 68.0)


if __name__ == "__main__":
    unittest.main()
