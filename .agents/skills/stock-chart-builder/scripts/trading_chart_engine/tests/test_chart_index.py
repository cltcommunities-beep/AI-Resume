"""Unit & DI integration tests for JsonlChartIndexStore (Pinned Index + 1-Line Quick Bar)."""

from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from trading_chart_engine.chart_index import JsonlChartIndexStore
from trading_chart_engine.coordinator import TradingChartCoordinator


class TestChartIndexStore(unittest.TestCase):
    def test_record_dedup_newest_first_markdown_and_quick_bar(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "dir with spaces"
            store = JsonlChartIndexStore(root)

            f_be = root / "be_v1.html"
            f_crdo1 = root / "crdo_v1.html"
            f_crdo2 = root / "crdo_v2.html"
            f_spy = root / "spy_v1.html"

            store.record_chart(symbol="BE", html_path=f_be, as_of="Dec 2 06:06", spot=211.61, change_pct=-6.87, s1=210.03, s2=190.0)
            time.sleep(0.005)
            store.record_chart(symbol="CRDO", html_path=f_crdo1, as_of="Dec 2 08:32", spot=107.0, change_pct=-8.56, s1=102.98, s2=95.01, r1=109.0, r2=114.16)
            time.sleep(0.005)
            store.record_chart(symbol="CRDO", html_path=f_crdo2, as_of="Dec 2 09:30", spot=111.61, change_pct=-4.62, s1=104.95, s2=100.0, r1=113.4, r2=128.94, r1_prob=62.0, long_term_pct=57.8)
            time.sleep(0.005)
            store.record_chart(symbol="SPY", html_path=f_spy, as_of="Dec 2 11:48", spot=738.59, change_pct=-0.06, s1=737.29, s2=650.0, r1=770.0, r2=797.46, r1_prob=53.1, long_term_pct=75.3, is_market=True)

            latest = store.latest_per_ticker()
            self.assertEqual([x["symbol"] for x in latest], ["SPY", "CRDO", "BE"])
            self.assertEqual(latest[1]["filename"], "crdo_v2.html")

            idx_path = store.write_index_markdown()
            self.assertTrue(idx_path.exists())
            md = idx_path.read_text(encoding="utf-8")
            self.assertIn("# 📚 Pinned Chart Library Index", md)
            self.assertIn("`SPY`", md)
            self.assertIn("`CRDO`", md)
            self.assertIn("Full Recent Chart History", md)
            self.assertIn("%20with%20spaces", md)

            bar = store.format_quick_links_bar()
            self.assertTrue(bar.startswith("📂 **Quick Charts:**"))
            self.assertIn("[**SPY** `$738.59`]", bar)
            self.assertIn("[**CRDO** `$111.61`]", bar)
            self.assertIn("[**BE** `$211.61`]", bar)
            self.assertIn("Full Chart Index", bar)
            self.assertNotIn("crdo_v1.html", bar)

    def test_coordinator_di_records_rendered_chart_into_index(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = JsonlChartIndexStore(tmp)
            coord = TradingChartCoordinator(chart_index_store=store)
            daily_bars = [
                {
                    "begins_at": f"2026-09-{(i % 28) + 1:02d}T00:00:00Z",
                    "open_price": f"{50 + i * 0.1:.2f}",
                    "high_price": f"{51 + i * 0.1:.2f}",
                    "low_price": f"{49 + i * 0.1:.2f}",
                    "close_price": f"{50.5 + i * 0.1:.2f}",
                    "volume": 1_000_000,
                }
                for i in range(40)
            ]
            payload = {
                "symbol": "TESTZ",
                "as_of": "2026-12-02T17:30:00Z",
                "as_of_short": "Dec 2 · 12:30 PM ET",
                "live_price": 54.4,
                "reg_close": 54.4,
                "change_pct": 1.8,
                "daily": daily_bars,
                "weekly": daily_bars[::5],
                "monthly": daily_bars[::20],
            }
            report, ctx = coord.run_scan_with_context(payload)
            out_html = Path(tmp) / "testz_chart.html"
            out_html.write_text(coord.render_html(report, ctx), encoding="utf-8")
            bar = coord.record_rendered_chart(report, ctx, out_html, note="Unit test render")
            self.assertIsNotNone(bar)
            self.assertIn("[**TESTZ** `$54.40`]", bar or "")
            self.assertTrue(store.index_path.exists())


if __name__ == "__main__":
    unittest.main()
