"""Unit tests for View B Live L2 Buyers/Sellers Waiting counts (MVVMC Domain + Renderer)."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
import sys

ENGINE_ROOT = Path(__file__).resolve().parents[2]
if str(ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(ENGINE_ROOT))

from trading_chart_engine.coordinator import TradingChartCoordinator
from trading_chart_engine.models import L2OrderBookSnapshot, L2Wall
from trading_chart_engine.support_levels import aggregate_l2_zone_depth


def _sample_daily_bars(n: int = 40, base: float = 150.0) -> list[dict]:
    bars = []
    p = base
    for i in range(n):
        o = p
        c = round(p + ((i % 5) - 2) * 0.9, 2)
        h = round(max(o, c) + 1.4, 2)
        lo = round(min(o, c) - 1.5, 2)
        bars.append({
            "begins_at": f"2026-10-{(i % 28) + 1:02d}T00:00:00Z",
            "open_price": f"{o:.2f}",
            "high_price": f"{h:.2f}",
            "low_price": f"{lo:.2f}",
            "close_price": f"{c:.2f}",
            "volume": 20000000 + i * 500000,
        })
        p = c
    return bars


class TestViewBL2BuyerCounts(unittest.TestCase):
    def test_aggregate_l2_zone_depth_counts_bids_and_asks(self) -> None:
        bids = (
            L2Wall(price=145.00, shares=10575, notional_usd=145.00 * 10575, side="bid"),
            L2Wall(price=145.04, shares=602, notional_usd=145.04 * 602, side="bid"),
            L2Wall(price=144.50, shares=324, notional_usd=144.50 * 324, side="bid"),
            L2Wall(price=135.00, shares=1745, notional_usd=135.00 * 1745, side="bid"),
        )
        asks = (
            L2Wall(price=151.48, shares=10000, notional_usd=151.48 * 10000, side="ask"),
            L2Wall(price=151.90, shares=7220, notional_usd=151.90 * 7220, side="ask"),
            L2Wall(price=152.00, shares=4650, notional_usd=152.00 * 4650, side="ask"),
        )
        book = L2OrderBookSnapshot(
            spot=148.09,
            all_bids=bids,
            all_asks=asks,
            total_bid_levels=len(bids),
            total_ask_levels=len(asks),
            total_bid_shares=sum(w.shares for w in bids),
            total_ask_shares=sum(w.shares for w in asks),
        )
        s1_d = aggregate_l2_zone_depth(book, 145.00, side="bid", band_pct=0.01)
        self.assertEqual(s1_d["queues"], 3)
        self.assertEqual(s1_d["shares"], 10575 + 602 + 324)
        self.assertEqual(s1_d["peak_price"], 145.00)
        self.assertEqual(s1_d["peak_shares"], 10575)

        r1_d = aggregate_l2_zone_depth(book, 151.48, side="ask", band_pct=0.01)
        self.assertEqual(r1_d["queues"], 3)
        self.assertEqual(r1_d["shares"], 10000 + 7220 + 4650)

    def test_aggregate_l2_zone_depth_closed_book_zeroes(self) -> None:
        d = aggregate_l2_zone_depth(None, 145.00, side="bid")
        self.assertEqual(d["queues"], 0)
        self.assertEqual(d["shares"], 0)
        self.assertEqual(d["usd"], 0.0)

    def test_viewb_html_renders_live_buyer_seller_counts_and_zero_truncate(self) -> None:
        daily = _sample_daily_bars(45, 148.0)
        payload = {
            "symbol": "TESTNV",
            "as_of": "2026-12-03T06:22:00-05:00",
            "as_of_short": "Dec 3 · 6:22 AM ET",
            "live_price": 148.09,
            "reg_close": 151.83,
            "change_pct": -2.39,
            "market_value": 151.83,
            "daily": daily,
            "weekly": daily[-12:],
            "monthly": daily[-6:],
            "l2_book": {
                "symbol": "TESTNV",
                "updated_at": "2026-12-03T06:22:26-05:00",
                "bids": [
                    {"price": "145.00", "quantity": 10575},
                    {"price": "145.04", "quantity": 602},
                    {"price": "144.80", "quantity": 500},
                    {"price": "135.00", "quantity": 1745},
                    {"price": "135.20", "quantity": 400},
                    {"price": "125.00", "quantity": 1385},
                ],
                "asks": [
                    {"price": "151.48", "quantity": 10000},
                    {"price": "151.90", "quantity": 7220},
                    {"price": "156.97", "quantity": 4000},
                ],
            },
            "is_market": False,
        }
        coord = TradingChartCoordinator()
        report, ctx = coord.run_scan_with_context(payload)
        html = coord.render_html(report, ctx)

        self.assertNotIn("truncate", html)
        self.assertIn("S1 SUPPORT (BUYERS)", html)
        self.assertIn("R1 RESISTANCE (SELLERS)", html)
        m = re.search(r"var STORY_SUPPORT_HOLD = (\{.*?\});", html)
        self.assertIsNotNone(m)
        sh = json.loads(m.group(1))
        self.assertIn("l2_counts", sh)
        l2c = sh["l2_counts"]
        self.assertEqual(l2c["mode"], "LIVE")
        self.assertEqual(l2c["book_bid_queues"], 6)
        self.assertEqual(l2c["book_ask_queues"], 3)
        self.assertGreater(l2c["s1"]["queues"], 0)
        self.assertGreater(l2c["s1"]["shares"], 0)
        self.assertIn("buy", l2c["s1"]["short_tag"])
        self.assertIn("sell", l2c["r1"]["short_tag"])
        self.assertIn("LIVE BUYERS WAITING:", l2c["book_hud_line"])

    def test_viewb_closed_book_honesty(self) -> None:
        daily = _sample_daily_bars(45, 148.0)
        payload = {
            "symbol": "TESTCL",
            "as_of": "2026-12-03T21:00:00-05:00",
            "as_of_short": "Dec 3 · 9:00 PM ET",
            "live_price": 148.09,
            "reg_close": 151.83,
            "change_pct": -2.39,
            "market_value": 151.83,
            "daily": daily,
            "weekly": daily[-12:],
            "monthly": daily[-6:],
            "l2_book": {"symbol": "TESTCL", "bids": [], "asks": []},
            "is_market": False,
        }
        coord = TradingChartCoordinator()
        report, ctx = coord.run_scan_with_context(payload)
        html = coord.render_html(report, ctx)
        m = re.search(r"var STORY_SUPPORT_HOLD = (\{.*?\});", html)
        self.assertIsNotNone(m)
        sh = json.loads(m.group(1))
        self.assertEqual(sh["l2_counts"]["mode"], "CLOSED")
        self.assertIn("L2 Closed", sh["l2_counts"]["s1"]["short_tag"])

    def test_rr_box_not_blocked_on_intraday_today_view(self) -> None:
        daily = _sample_daily_bars(45, 148.0)
        payload = {
            "symbol": "TESTRR",
            "as_of": "2026-12-03T11:06:00-05:00",
            "as_of_short": "Dec 3 · 11:06 AM ET",
            "live_price": 151.90,
            "reg_close": 151.72,
            "change_pct": 0.12,
            "market_value": 151.90,
            "daily": daily,
            "weekly": daily[-12:],
            "monthly": daily[-6:],
            "default_tf": "TODAY",
            "is_market": False,
        }
        coord = TradingChartCoordinator()
        report, ctx = coord.run_scan_with_context(payload)
        html = coord.render_html(report, ctx)
        self.assertNotIn("&& !isIntradayView", html)
        self.assertIn("tgtOffScale", html)
        self.assertIn("stpOffScale", html)


if __name__ == "__main__":
    unittest.main()
