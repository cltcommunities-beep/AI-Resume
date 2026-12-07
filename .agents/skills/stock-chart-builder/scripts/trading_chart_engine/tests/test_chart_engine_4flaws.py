"""Regression unit tests covering all 4 chart engine fixes (MVVMC Task 1).

1. Flaw 1: Storm (>=55% Drop Risk), PRE-EVENT Macro Gate, and Scandal / NT 10-Q Freezes
   disqualify the Risk/Reward Box (eligible=False) and switch Hold Badge from green to amber/rose ($0 NEW BUYS).
2. Flaw 2: _select_resistance_levels picks nearby institutional L2 ask walls (>= +0.1%) and
   key technical SMAs (20/200/50-SMA), filtering out far-away retail dust asks.
3. Flaw 3: _compute_active_neckline suppresses bullish continuation flag labels ("High and Tight Flag Break")
   when price is below 20-SMA or 200-SMA, falling back to the honest near-term recovery/reclaim neckline.
4. Flaw 4: BusinessHealthXRayEngine + Row 2 Business Engine Tag + View C Health X-Ray & Profit-vs-Debt Tug-of-War
   across Cash Fortress, Governance Override, Debt-Fighting-Profit (N/A Net Loss P/E & PEG), and Broad Market ETFs.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from trading_chart_engine.business_health import BusinessHealthXRayEngine
from trading_chart_engine.coordinator import (
    TradingChartCoordinator,
    _compute_active_neckline,
    _compute_risk_reward_box,
)
from trading_chart_engine.html_renderer import _select_resistance_levels
from trading_chart_engine.models import (
    L2OrderBookSnapshot,
    L2Wall,
    OHLCVBar,
    PatternBias,
    PatternKind,
    PatternLifecycleState,
    RawPatternCandidate,
    SupportFactorBreakdown,
    SupportLevelAssessment,
    Timeframe,
    TradingChartReport,
    ValidatedPattern,
    ValidationBreakdown,
)
from trading_chart_engine.robinhood_adapter import build_timeframe_series
from trading_chart_engine.symbol_cache import SymbolIsolatedStaticCache


def _make_support(tier: str, price: float) -> SupportLevelAssessment:
    return SupportLevelAssessment(
        tier=tier,
        price=price,
        cluster_low=price * 0.995,
        cluster_high=price * 1.005,
        cluster_bid_shares=10000.0,
        cluster_bid_usd=price * 10000.0,
        cluster_tick_count=5,
        competing_ask_shares=2000.0,
        competing_ask_usd=price * 2000.0,
        local_imbalance_ratio=5.0,
        book_imbalance_ratio=2.0,
        concentration_hhi=0.25,
        concentration_share_pct=35.0,
        concentration_label="CONCENTRATED",
        delta_status="BUILDING",
        delta_pct=15.0,
        delta_snapshots_used=2,
        reaction_touches=2,
        reaction_holds=2,
        reaction_slices=0,
        reaction_hold_rate_pct=100.0,
        reaction_avg_bounce_pct=3.0,
        reaction_label="PROVEN BOUNCE",
        factors=SupportFactorBreakdown(
            bid_qty_score=18.0,
            competing_ask_score=14.0,
            imbalance_score=14.0,
            concentration_score=10.0,
            liquidity_delta_score=10.0,
            price_reaction_score=15.0,
            total_score=81.0,
        ),
        summary_note="Institutional bid support",
    )


def _make_pullback_series(symbol: str = "SPY", n: int = 220) -> object:
    """Builds 220 daily bars with 200-SMA ~$734.65, 20-SMA ~$734.08, 50-SMA ~$753.89, spot ~$727.77."""
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    bars: list[OHLCVBar] = []
    for i in range(n):
        if i < 140:
            c = 715.0 + (i / 140.0) * 55.0  # climbs to 770
        elif i < 195:
            c = 770.0 - ((i - 140) / 55.0) * 20.0  # pulls back 770 -> 750
        else:
            c = 738.0 - ((i - 195) / 25.0) * 10.23  # slides below 20-SMA & 200-SMA to 727.77
        bars.append(
            OHLCVBar(
                timestamp=base + timedelta(days=i),
                open=c + 1.0,
                high=c + 3.0,
                low=c - 3.0,
                close=c,
                volume=55_000_000,
            )
        )
    return build_timeframe_series(symbol, Timeframe.DAILY, bars)


class TestFourChartEngineFlaws(unittest.TestCase):
    def test_flaw1_storm_macro_and_scandal_freeze_disqualify_rr_and_hold_badge(self) -> None:
        sls = (_make_support("S1", 133.28), _make_support("S2", 126.50), _make_support("S3", 118.00))
        nk = {"price": 155.00}
        fund = {"market_cap": 3_000_000_000_000, "average_volume_30_days": 120_000_000, "pe_ratio": 25.0}

        # 1a. Sunny risk-on -> R:R Box eligible
        rr_ok = _compute_risk_reward_box(
            133.63, nk, sls, {"total_value": 18000}, {}, fundamentals=fund,
            macro_note="Sunny bull market", market_drop_risk={"drop_risk_pct": 18.0}, macro_gate_state="CLEAR",
        )
        self.assertTrue(rr_ok["eligible"])

        # 1b. High Drop Risk (>= 55%) -> INELIGIBLE
        rr_storm = _compute_risk_reward_box(
            133.63, nk, sls, {"total_value": 18000}, {}, fundamentals=fund,
            macro_note="Storm active", market_drop_risk={"drop_risk_pct": 80.4}, macro_gate_state="CLEAR",
        )
        self.assertFalse(rr_storm["eligible"])
        self.assertTrue(any("Drop Risk" in r for r in rr_storm["ineligible_reasons"]))

        # 1c. PRE-EVENT Macro Gate -> INELIGIBLE
        rr_pre = _compute_risk_reward_box(
            133.63, nk, sls, {"total_value": 18000}, {}, fundamentals=fund,
            macro_note="FOMC ahead", market_drop_risk={"drop_risk_pct": 20.0}, macro_gate_state="PRE-EVENT",
        )
        self.assertFalse(rr_pre["eligible"])
        self.assertTrue(any("PRE-EVENT" in r for r in rr_pre["ineligible_reasons"]))

        # 1d. NT 10-Q Scandal Freeze -> INELIGIBLE
        rr_scandal = _compute_risk_reward_box(
            133.63, nk, sls, {"total_value": 18000}, {}, fundamentals=fund,
            macro_note="NT 10-Q Scandal Freeze + Material Weakness",
            market_drop_risk={"drop_risk_pct": 20.0}, macro_gate_state="CLEAR",
        )
        self.assertFalse(rr_scandal["eligible"])
        self.assertTrue(any("Governance" in r for r in rr_scandal["ineligible_reasons"]))

        # 1e. End-to-end HTML render must NEVER display green "🟢 HOLDING ABOVE S1" during freeze
        series = _make_pullback_series("TESTF", n=60)
        bars_raw = [
            {
                "begins_at": b.timestamp.strftime("%Y-%m-%dT00:00:00Z"),
                "open_price": f"{b.open:.2f}",
                "high_price": f"{b.high:.2f}",
                "low_price": f"{b.low:.2f}",
                "close_price": f"{b.close:.2f}",
                "volume": b.volume,
            }
            for b in series.bars
        ]
        coord = TradingChartCoordinator()
        rep, ctx = coord.run_scan_with_context(
            {
                "symbol": "TESTF",
                "as_of": "2026-12-07T07:05:00Z",
                "live_price": 727.77,
                "daily": bars_raw,
                "macro_gate_state": "PRE-EVENT",
                "macro_gate_note": "NT 10-Q Scandal Freeze · FOMC ahead",
                "vix": 29.0,
                "fundamentals": {"market_cap": 500_000_000_000, "average_volume_30_days": 50_000_000, "pe_ratio": 25.0},
            }
        )
        self.assertFalse(ctx["risk_reward_box"]["eligible"])
        html = coord.render_html(rep, ctx)
        self.assertNotIn("🟢 HOLDING ABOVE S1", html)
        self.assertIn("$0 NEW BUYS", html)
        self.assertIn("R:R NOT ELIGIBLE", html)

    def test_flaw2_resistance_levels_pick_real_l2_walls_and_smas_ignoring_far_dust(self) -> None:
        daily = _make_pullback_series("SPY", n=220)
        spot = 727.77
        # Mirror exact SPY pre-market L2 book: huge 4,000-sh walls at $728.80/$729.20/$729.60 + tiny 40-sh dust at $775.75/$793.75
        l2 = L2OrderBookSnapshot(
            spot=spot,
            captured_at="2026-12-07T07:04:00Z",
            bid_walls=(L2Wall(726.80, 4000.0, 726.80 * 4000.0, "bid"),),
            ask_walls=(
                L2Wall(728.80, 4000.0, 728.80 * 4000.0, "ask"),
                L2Wall(729.20, 4000.0, 729.20 * 4000.0, "ask"),
                L2Wall(729.60, 4000.0, 729.60 * 4000.0, "ask"),
                L2Wall(775.75, 40.0, 775.75 * 40.0, "ask"),
                L2Wall(793.75, 40.0, 793.75 * 40.0, "ask"),
            ),
            total_bid_usd=8_700_000.0,
            total_ask_usd=8_800_000.0,
        )
        res = _select_resistance_levels(spot, l2, daily, is_market=True)
        self.assertEqual(len(res), 2)
        # R1 must land on the real institutional L2 wall ($729.60), NOT $775.75!
        self.assertAlmostEqual(res[0]["price"], 729.60, delta=0.85)
        self.assertEqual(res[0]["source"], "L2")
        # R2 must land on a realistic overhead SMA ceiling (< $760), NOT $775.75 or $793.75 retail dust!
        self.assertLess(res[1]["price"], 765.0)
        self.assertGreater(res[1]["price"], res[0]["price"])
        self.assertNotIn(775.75, [r["price"] for r in res])
        self.assertNotIn(793.75, [r["price"] for r in res])

    def test_flaw3_below_sma_suppresses_high_and_tight_flag_break_label(self) -> None:
        daily = _make_pullback_series("SPY", n=220)
        spot = 727.77
        # Inject a forming "High and Tight Flag" at distant 52W peak ($781.62)
        cand = RawPatternCandidate(
            pattern_id="PAT_HTF",
            name="High and Tight Flag",
            category="Bullish Continuation",
            kind=PatternKind.PRICE_CHART,
            timeframe=Timeframe.DAILY,
            bias=PatternBias.BULLISH,
            start_idx=150,
            end_idx=219,
            breakout_level=781.62,
            invalidation_level=720.00,
            target_price=820.00,
            geometry_score=16.0,
            geometry_points=(),
        )
        val = ValidationBreakdown(16.0, 14.0, 12.0, 14.0, 12.0, 68.0, 1.1, 0.5, "Balanced", "Downtrend")
        det = ValidatedPattern(cand, PatternLifecycleState.FORMING, PatternBias.BULLISH, val, False, "Wait")
        rep = TradingChartReport(
            symbol="SPY", as_of="2026-12-07T07:04:00Z", live_price=spot, market_value=spot,
            macro_gate_note="", timeframe_summaries={}, detections=(det,),
        )
        nl = _compute_active_neckline(spot, daily, rep, None, ())
        self.assertIsNotNone(nl)
        self.assertNotIn("Flag", nl["short_tag"])
        self.assertLess(nl["price"], 765.0)

    def test_flaw4_business_health_xray_all_three_engines_etf_and_cache(self) -> None:
        eng = BusinessHealthXRayEngine()

        # 4a. Cash Fortress + Governance Override (e.g. massive profit + NT 10-Q freeze)
        res_gov = eng.evaluate(
            symbol="TESTA",
            spot=133.63,
            fundamentals={"market_cap": 3_250_000_000_000, "pe_ratio": 24.5},
            financials=[
                {"fiscal_year": 2027, "fiscal_quarter": 2, "revenue": 96_221_000_000, "gross_profit": 72_142_000_000, "net_income": 59_688_000_000, "net_margin": 62.03},
                {"fiscal_year": 2027, "fiscal_quarter": 1, "revenue": 81_615_000_000, "gross_profit": 61_157_000_000, "net_income": 58_321_000_000, "net_margin": 71.46},
                {"fiscal_year": 2026, "fiscal_quarter": 4, "revenue": 68_127_000_000, "gross_profit": 51_093_000_000, "net_income": 42_960_000_000, "net_margin": 63.06},
                {"fiscal_year": 2026, "fiscal_quarter": 3, "revenue": 57_006_000_000, "gross_profit": 41_849_000_000, "net_income": 31_910_000_000, "net_margin": 55.98},
            ],
            health_context={
                "operating_income": 63_734_000_000,
                "interest_expense": 227_000_000,
                "cash_and_securities": 56_600_000_000,
                "total_debt": 32_370_000_000,
                "revenue_yoy_pct": 103.0,
                "buybacks_or_dilution": "$26.0B Q2 Buybacks/Div",
            },
            macro_note="Form NT 10-Q Filing Delay & Material Weakness",
        )
        self.assertEqual(res_gov["engine_code"], "GOVERNANCE_OVERRIDE")
        self.assertIn("Cash Fortress", res_gov["underlying_engine"])
        self.assertEqual(len(res_gov["tug_of_war"]), 4)
        self.assertIn("280.8x", res_gov["tug_of_war"][1]["metric"])
        self.assertNotEqual(res_gov["valuation"]["ev_sales_str"], "N/A")

        # 4b. Debt Fighting Profit (unprofitable high-growth -> P/E & PEG must be N/A (Net Loss))
        res_debt = eng.evaluate(
            symbol="TESTB",
            spot=85.00,
            fundamentals={"market_cap": 40_000_000_000, "pe_ratio": -18.5},
            financials=[
                {"fiscal_year": 2026, "fiscal_quarter": 3, "revenue": 1_850_000_000, "gross_profit": 1_350_000_000, "net_income": -110_000_000, "net_margin": -5.9},
            ],
            health_context={
                "operating_income": 252_000_000,
                "interest_expense": 440_000_000,
                "cash_and_securities": 2_100_000_000,
                "total_debt": 14_500_000_000,
                "revenue_yoy_pct": 134.0,
            },
        )
        self.assertEqual(res_debt["engine_code"], "DEBT_FIGHTING_PROFIT")
        self.assertEqual(res_debt["engine_color"], "amber")
        self.assertEqual(res_debt["valuation"]["pe_str"], "N/A (Net Loss)")
        self.assertEqual(res_debt["valuation"]["peg_str"], "N/A (Net Loss)")

        # 4c. Broad Market ETF mode (SPY)
        res_etf = eng.evaluate(symbol="SPY", spot=727.77, fundamentals={"pe_ratio": 25.4, "dividend_yield": 1.18}, is_market=True)
        self.assertEqual(res_etf["engine_code"], "BROAD_MARKET_ETF")
        self.assertIn("Broad Market ETF", res_etf["short_pill"])

        # 4d. SymbolIsolatedStaticCache allows financials for matching symbol and blocks foreign financials
        with tempfile.TemporaryDirectory() as td:
            cache = SymbolIsolatedStaticCache(td)
            cache.save("TESTA", "2026-12-07", {"financials": [{"symbol": "TESTA", "fiscal_year": 2027, "fiscal_quarter": 2}]})
            loaded = cache.load("TESTA", "2026-12-07")
            self.assertEqual(len(loaded["financials"]), 1)
            with self.assertRaises(ValueError):
                cache.save("TESTA", "2026-12-07", {"financials": [{"symbol": "OTHER", "fiscal_year": 2027}]})


if __name__ == "__main__":
    unittest.main()
