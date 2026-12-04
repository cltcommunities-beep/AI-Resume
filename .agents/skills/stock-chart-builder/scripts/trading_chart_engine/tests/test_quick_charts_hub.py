"""Unit tests for QuickChartsHubRenderer (Multi-Ticker Latest Interactive Chart Switcher)."""

from __future__ import annotations

import base64
import json
import re
import tempfile
import time
import unittest
from pathlib import Path
import sys

ENGINE_ROOT = Path(__file__).resolve().parents[2]
if str(ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(ENGINE_ROOT))

from trading_chart_engine.chart_index import JsonlChartIndexStore
from trading_chart_engine.quick_charts_hub import QuickChartsHubRenderer


class TestQuickChartsHub(unittest.TestCase):
    def test_hub_embeds_only_latest_chart_per_ticker_safely(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = JsonlChartIndexStore(root)

            f_nvda_old = root / "nvda_v1.html"
            f_nvda_new = root / "nvda_v2.html"
            f_spy = root / "spy_v1.html"

            f_nvda_old.write_text("<html><body>OLD_NVDA_V1</body></html>", encoding="utf-8")
            f_nvda_new.write_text("<html><body><script>var x='LATEST_NVDA_V2';</script></body></html>", encoding="utf-8")
            f_spy.write_text("<html><body>LATEST_SPY_V1</body></html>", encoding="utf-8")

            store.record_chart(symbol="NVDA", html_path=f_nvda_old, as_of="Dec 3 · 6:00 AM ET", spot=148.00)
            time.sleep(0.005)
            store.record_chart(symbol="SPY", html_path=f_spy, as_of="Dec 3 · 6:54 AM ET", spot=732.76, is_market=True)
            time.sleep(0.005)
            store.record_chart(symbol="NVDA", html_path=f_nvda_new, as_of="Dec 3 · 7:07 AM ET", spot=147.20)

            hub_html, items = QuickChartsHubRenderer().render_from_store(store, default_symbol="NVDA")
            self.assertEqual([it["symbol"] for it in items], ["NVDA", "SPY"])
            self.assertEqual(items[0]["filename"], "nvda_v2.html")
            self.assertNotIn("truncate", hub_html)

            m = re.search(r"var HUB_CHARTS_B64 = (\{.*?\});", hub_html)
            self.assertIsNotNone(m)
            b64_map = json.loads(m.group(1))
            decoded_nvda = base64.b64decode(b64_map["NVDA"]).decode("utf-8")
            self.assertIn("LATEST_NVDA_V2", decoded_nvda)
            self.assertNotIn("OLD_NVDA_V1", decoded_nvda)


if __name__ == "__main__":
    unittest.main()
