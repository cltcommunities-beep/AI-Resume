"""Unit & integration tests for SymbolIsolatedStaticCache and fast 1-command render_chart_from_steps --verify."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from render_chart_from_steps import run_fast_pipeline, verify_rendered_chart
from trading_chart_engine.symbol_cache import (
    ALLOWED_STATIC_KEYS,
    FORBIDDEN_LIVE_KEYS,
    SymbolIsolatedStaticCache,
)


def _make_daily_bars(symbol: str, n: int = 80, start_price: float = 100.0) -> list[dict]:
    base = datetime(2026, 8, 1)
    out = []
    px = start_price
    for i in range(n):
        d = base + timedelta(days=i)
        o = px
        c = px + (0.6 if i % 3 != 0 else -0.4)
        h = max(o, c) + 1.2
        l = min(o, c) - 1.1
        out.append(
            {
                "begins_at": d.strftime("%Y-%m-%dT00:00:00Z"),
                "open_price": f"{o:.4f}",
                "high_price": f"{h:.4f}",
                "low_price": f"{l:.4f}",
                "close_price": f"{c:.4f}",
                "volume": 20_000_000 + i * 100_000,
                "interpolated": False,
            }
        )
        px = c
    return out


def _make_5m_bars(trading_date: str, spot: float = 118.0) -> list[dict]:
    out = []
    px = spot - 2.0
    for i in range(24):
        hh = 9 + (30 + i * 5) // 60
        mm = (30 + i * 5) % 60
        o = px
        c = px + (0.12 if i % 4 != 0 else -0.06)
        out.append(
            {
                "begins_at": f"{trading_date}T{hh:02d}:{mm:02d}:00Z",
                "open_price": f"{o:.4f}",
                "high_price": f"{max(o, c) + 0.35:.4f}",
                "low_price": f"{min(o, c) - 0.30:.4f}",
                "close_price": f"{c:.4f}",
                "volume": 1_200_000 + i * 25_000,
                "interpolated": False,
            }
        )
        px = c
    return out


class TestSymbolIsolatedStaticCache(unittest.TestCase):
    def test_roundtrip_and_interpolated_stripping(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache = SymbolIsolatedStaticCache(td)
            bars = _make_daily_bars("NVDA", n=10)
            bars.append({**bars[-1], "begins_at": "2026-12-03T00:00:00Z", "interpolated": True})
            bars.append({**bars[-1], "begins_at": "2026-12-03T00:00:00Z", "interpolated": False, "is_live_incomplete": True})

            path = cache.save(
                "NVDA",
                "2026-12-03",
                {
                    "daily_history": bars,
                    "earnings_results": [{"symbol": "NVDA", "year": 2026, "quarter": 3}],
                    "analyst_ratings": {"symbol": "NVDA", "analyst_buy": 57, "analyst_hold": 14, "analyst_sell": 2},
                },
            )
            self.assertEqual(path.name, "NVDA_2026-12-03.json")
            loaded = cache.load("NVDA", "2026-12-03")
            self.assertIsNotNone(loaded)
            # Interpolated and live-incomplete bars MUST be stripped before save!
            self.assertEqual(len(loaded["daily_history"]), 10)
            self.assertEqual(loaded["earnings_results"][0]["symbol"], "NVDA")

    def test_blocks_all_forbidden_live_keys(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache = SymbolIsolatedStaticCache(td)
            for live_key in ("live_price", "l2_book", "quotes", "today_bars", "fundamentals", "vix", "portfolio", "positions"):
                self.assertIn(live_key, FORBIDDEN_LIVE_KEYS)
                with self.assertRaises(ValueError):
                    cache.save("NVDA", "2026-12-03", {live_key: {"bad": 1}})

    def test_blocks_cross_stock_leak_on_write_and_disk_tamper(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache = SymbolIsolatedStaticCache(td)
            # 1. Cross-stock earnings row blocked at write time
            with self.assertRaises(ValueError):
                cache.save(
                    "NVDA",
                    "2026-12-03",
                    {"earnings_results": [{"symbol": "BE", "year": 2026, "quarter": 3}]},
                )

            # 2. Cross-stock daily bar blocked at write time
            with self.assertRaises(ValueError):
                cache.save(
                    "NVDA",
                    "2026-12-03",
                    {"daily_history": [{"symbol": "AMKR", "begins_at": "2026-11-01T00:00:00Z", "close_price": "40"}]},
                )

            # 3. Disk-tampered envelope (_symbol mismatch) returns None
            p = cache.save("NVDA", "2026-12-03", {"daily_history": _make_daily_bars("NVDA", n=5)})
            env = json.loads(p.read_text(encoding="utf-8"))
            env["_symbol"] = "BE"
            p.write_text(json.dumps(env), encoding="utf-8")
            self.assertIsNone(cache.load("NVDA", "2026-12-03"))

            # 4. Disk-tampered nested live key returns None
            p = cache.save("NVDA", "2026-12-03", {"daily_history": _make_daily_bars("NVDA", n=5)})
            env = json.loads(p.read_text(encoding="utf-8"))
            env["data"]["l2_book"] = {"bids": []}
            p.write_text(json.dumps(env), encoding="utf-8")
            self.assertIsNone(cache.load("NVDA", "2026-12-03"))

    def test_stale_date_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache = SymbolIsolatedStaticCache(td)
            cache.save("NVDA", "2026-12-02", {"daily_history": _make_daily_bars("NVDA", n=5)})
            self.assertIsNone(cache.load("NVDA", "2026-12-03"))
            self.assertIsNotNone(cache.load("NVDA", "2026-12-02"))
            self.assertTrue(ALLOWED_STATIC_KEYS.isdisjoint(FORBIDDEN_LIVE_KEYS))


class TestFastPipelineEndToEnd(unittest.TestCase):
    def test_fast_cli_renders_verifies_rr_box_and_reuses_static_cache(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            steps = root / ".system_generated/steps"
            art = root / "artifacts"
            art.mkdir(parents=True)

            def write_step(step_id: str, obj: dict) -> None:
                d = steps / step_id
                d.mkdir(parents=True, exist_ok=True)
                (d / "output.txt").write_text(
                    "Created At: 2026-12-03T11:00:00-05:00\nCompleted At: 2026-12-03T11:00:01-05:00\n"
                    + json.dumps(obj),
                    encoding="utf-8",
                )

            sym = "TESTX"
            tdate = "2026-12-03"
            spot = 120.00
            write_step(
                "1001",
                {
                    "data": {
                        "results": [
                            {
                                "quote": {
                                    "symbol": sym,
                                    "last_trade_price": f"{spot:.4f}",
                                    "adjusted_previous_close": "118.5000",
                                    "bid_price": "119.9800",
                                    "ask_price": "120.0200",
                                    "venue_last_trade_time": f"{tdate}T16:05:00Z",
                                }
                            },
                            {"quote": {"symbol": "SPY", "last_trade_price": "739.30", "adjusted_previous_close": "738.86"}},
                            {"quote": {"symbol": "QQQ", "last_trade_price": "620.10", "adjusted_previous_close": "615.00"}},
                            {"quote": {"symbol": "XLK", "last_trade_price": "245.00", "adjusted_previous_close": "240.00"}},
                            {"quote": {"symbol": "XLP", "last_trade_price": "81.00", "adjusted_previous_close": "81.20"}},
                            {"quote": {"symbol": "TLT", "last_trade_price": "88.00", "adjusted_previous_close": "88.20"}},
                            {"quote": {"symbol": "HYG", "last_trade_price": "79.50", "adjusted_previous_close": "79.30"}},
                            {"quote": {"symbol": "SGOV", "last_trade_price": "100.40", "adjusted_previous_close": "100.39"}},
                        ]
                    }
                },
            )
            write_step("1002", {"data": {"quotes": [{"symbol": "VIX", "value": "18.50"}]}})
            # Deep L2 with tight S1 (~$116) and strong overhead R1 (~$136) so R:R > 2.5x and eligible=True!
            write_step(
                "1003",
                {
                    "data": {
                        "books": [
                            {
                                "symbol": sym,
                                "bids": [
                                    {"price": "116.00", "quantity": 12000},
                                    {"price": "115.95", "quantity": 9500},
                                    {"price": "112.00", "quantity": 18000},
                                    {"price": "106.00", "quantity": 22000},
                                ],
                                "asks": [
                                    {"price": "136.00", "quantity": 14000},
                                    {"price": "142.00", "quantity": 16000},
                                ],
                            }
                        ]
                    }
                },
            )
            write_step(
                "1004",
                {
                    "data": {
                        "results": [
                            {
                                "symbol": sym,
                                "open": "118.20",
                                "high": "120.40",
                                "low": "117.60",
                                "volume": "32000000",
                                "average_volume_30_days": "25000000",
                                "market_cap": "240000000000",
                                "shares_outstanding": "2000000000",
                                "pe_ratio": "18.5",
                                "market_date": tdate,
                            }
                        ]
                    }
                },
            )
            write_step("1005", {"data": {"results": [{"symbol": sym, "historicals": _make_5m_bars(tdate, spot)}]}})
            write_step("1006", {"data": {"results": [{"symbol": sym, "historicals": _make_daily_bars(sym, n=90, start_price=95.0)}]}})
            write_step("1007", {"data": {"results": [{"symbol": "SPY", "historicals": _make_daily_bars("SPY", n=90, start_price=700.0)}]}})
            write_step("1008", {"data": {"equity": "18500.00", "market_value": "18490.00"}})
            write_step("1009", {"data": {"positions": [{"symbol": sym, "quantity": "20.0", "average_buy_price": "115.00"}]}})

            out1 = art / "testx_run1.html"
            rc1 = run_fast_pipeline(
                [
                    "--symbol", sym,
                    "--steps-dir", str(steps),
                    "--artifacts-dir", str(art),
                    "--out", str(out1),
                    "--quotes-step", "1001",
                    "--index-step", "1002",
                    "--l2-step", "1003",
                    "--fund-step", "1004",
                    "--bars-5m-step", "1005",
                    "--bars-d-step", "1006",
                    "--spy-d-step", "1007",
                    "--portfolio-step", "1008",
                    "--positions-step", "1009",
                    "--default-tf", "TODAY",
                    "--verify",
                ]
            )
            self.assertEqual(rc1, 0)
            self.assertTrue(out1.exists())
            vres = verify_rendered_chart(out1, sym)
            self.assertTrue(vres["passed"])
            self.assertTrue(vres["zero_truncate"])
            self.assertEqual(len(vres["leaks_found"]), 0)
            if not vres["jsc"].get("skipped"):
                self.assertEqual(vres["jsc"]["viewB"]["totalOverlaps"], 0)
                self.assertEqual(vres["jsc"]["viewB"]["totalAxisOverflows"], 0)
                self.assertTrue(vres["jsc"]["rrBox"]["eligible"])
                self.assertTrue(vres["jsc"]["rrBox"]["today920"]["rendered"])
                self.assertTrue(vres["jsc"]["rrBox"]["today680"]["rendered"])
                self.assertTrue(vres["jsc"]["rrBox"]["tf3m920"]["rendered"])

            # Run 2: OMIT --bars-d-step and --spy-d-step -> proves same-day SymbolIsolatedStaticCache HIT works cleanly!
            out2 = art / "testx_run2_cached.html"
            rc2 = run_fast_pipeline(
                [
                    "--symbol", sym,
                    "--steps-dir", str(steps),
                    "--artifacts-dir", str(art),
                    "--out", str(out2),
                    "--quotes-step", "1001",
                    "--index-step", "1002",
                    "--l2-step", "1003",
                    "--fund-step", "1004",
                    "--bars-5m-step", "1005",
                    "--portfolio-step", "1008",
                    "--positions-step", "1009",
                    "--default-tf", "TODAY",
                    "--verify",
                ]
            )
            self.assertEqual(rc2, 0)
            self.assertTrue(out2.exists())

    def test_single_candle_does_not_override_structural_w_neckline_and_rr_box(self) -> None:
        from trading_chart_engine.coordinator import _compute_active_neckline
        from trading_chart_engine.models import (
            OHLCVBar,
            PatternBias,
            PatternKind,
            PatternLifecycleState,
            RawPatternCandidate,
            Timeframe,
            TimeframeSeries,
            TradingChartReport,
            ValidatedPattern,
            ValidationBreakdown,
        )
        from datetime import datetime, timezone

        bars = []
        for i in range(25):
            # Rebound middle peak at $171.50 on day 18, current bars pulling back around $150 below 20SMA (~$162)
            c = 168.0 if i == 18 else (166.0 if i < 18 else 150.20)
            h = 171.50 if i == 18 else c + 2.0
            bars.append(
                OHLCVBar(
                    timestamp=datetime(2026, 11, 1 + (i % 28), tzinfo=timezone.utc),
                    open=c - 0.5,
                    high=h,
                    low=c - 1.5,
                    close=c,
                    volume=100_000_000,
                )
            )
        from trading_chart_engine.robinhood_adapter import build_timeframe_series

        daily = build_timeframe_series("NVDA", Timeframe.DAILY, bars)
        cand = RawPatternCandidate(
            pattern_id="CDL_INVERTED_HAMMER",
            name="Inverted Hammer",
            category="Single Candle",
            kind=PatternKind.CANDLESTICK,
            timeframe=Timeframe.DAILY,
            bias=PatternBias.BULLISH,
            start_idx=24,
            end_idx=24,
            breakout_level=159.98,
            invalidation_level=146.00,
            target_price=164.00,
            geometry_score=14.0,
            geometry_points=(),
        )
        val = ValidationBreakdown(
            geometry_score=14.0,
            volume_score=14.0,
            breakout_score=10.0,
            sr_l2_score=14.0,
            mtf_trend_score=12.0,
            total_score=64.0,
            volume_ratio=1.2,
            breakout_buffer_atr=0.5,
            l2_alignment_note="Balanced",
            mtf_note="Downtrend",
        )
        det = ValidatedPattern(
            candidate=cand,
            lifecycle_state=PatternLifecycleState.FORMING,
            resolved_bias=PatternBias.BULLISH,
            validation=val,
            is_live_incomplete_capped=False,
            action_summary="Wait",
        )
        rep = TradingChartReport(
            symbol="NVDA",
            as_of="2026-12-03T11:38:00Z",
            live_price=150.21,
            market_value=150.16,
            macro_gate_note="",
            timeframe_summaries={},
            detections=(det,),
        )
        nl = _compute_active_neckline(150.21, daily, rep, None, ())
        self.assertIsNotNone(nl)
        self.assertGreaterEqual(nl["price"], 170.0)


if __name__ == "__main__":
    unittest.main()
