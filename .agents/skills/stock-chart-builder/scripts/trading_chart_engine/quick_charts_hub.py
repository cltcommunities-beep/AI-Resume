"""Reusable Interactive Quick Charts Multi-Ticker Switcher Hub (MVVMC UI Layer — Rule 7).

Packages the single latest rendered interactive chart per ticker from `JsonlChartIndexStore`
into one self-contained `<agent-embed>` HTML switcher using UTF-8 Base64 `iframe.srcdoc` isolation,
so tapping `NVDA`, `CRWV`, `SPY`, `AMKR`, `BE`, `CRDO`, or `SECZ` immediately displays that
ticker's newest interactive chart (View A, View B with L2 Buyer/Seller Counts, and View C).
"""

from __future__ import annotations

import base64
import html as html_lib
import json
from pathlib import Path
from typing import Any

from .chart_index import JsonlChartIndexStore


def _esc(val: Any) -> str:
    return html_lib.escape(str(val), quote=True)


class QuickChartsHubRenderer:
    """Renders an interactive multi-ticker switcher embedding each ticker's exact newest HTML chart."""

    def render_from_store(
        self,
        store: JsonlChartIndexStore,
        *,
        default_symbol: str | None = None,
        max_tickers: int = 8,
        title: str = "Quick Charts — Latest Live Interactive Charts",
    ) -> tuple[str, list[dict[str, Any]]]:
        latest = store.latest_per_ticker()[:max_tickers]
        items: list[dict[str, Any]] = []
        b64_map: dict[str, str] = {}

        for row in latest:
            p = Path(str(row.get("html_path", "")))
            if not p.exists():
                continue
            sym = str(row["symbol"]).upper()
            raw_html = p.read_text(encoding="utf-8")
            b64_map[sym] = base64.b64encode(raw_html.encode("utf-8")).decode("ascii")
            items.append({
                "symbol": sym,
                "filename": p.name,
                "as_of": str(row.get("as_of", "")),
                "spot": row.get("spot"),
                "change_pct": row.get("change_pct"),
                "s1": row.get("s1"),
                "s2": row.get("s2"),
                "r1": row.get("r1"),
                "r2": row.get("r2"),
                "r1_prob": row.get("r1_prob"),
                "long_term_pct": row.get("long_term_pct"),
                "is_market": bool(row.get("is_market", False)),
                "note": str(row.get("note", "")),
            })

        if not items:
            raise ValueError("No existing latest chart HTML files found in ChartIndexStore.")

        active_sym = items[0]["symbol"]
        if default_symbol:
            want = str(default_symbol).strip().upper()
            if any(it["symbol"] == want for it in items):
                active_sym = want

        meta_json = json.dumps(items)
        b64_json = json.dumps(b64_map)

        template = r"""<!DOCTYPE html>
<html lang="en" class="dark">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>__TITLE__</title>
<script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>
<style>
  html, body { margin: 0; padding: 0; font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
  .tab-num { font-variant-numeric: tabular-nums; }
  .hub-btn-active { background-color: #7c3aed; color: #ffffff; border-color: #a78bfa; box-shadow: 0 0 0 1px rgba(167,139,250,0.45); }
  .hub-btn-idle { background-color: #1e293b; color: #cbd5e1; border-color: #334155; }
  .hub-btn-idle:hover { background-color: #334155; color: #ffffff; }
</style>
</head>
<body class="bg-slate-950 text-slate-100 antialiased p-0 m-0">
<div class="w-full max-w-[1180px] mx-auto p-1.5 space-y-1.5 text-[11px] leading-tight">
  <!-- TOP QUICK CHARTS SWITCHER BAR -->
  <div class="rounded-lg border border-slate-700/80 bg-slate-900/95 px-2.5 py-2 space-y-1.5">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div class="flex items-center gap-1.5">
        <span class="px-2 py-0.5 rounded bg-violet-600 text-white font-extrabold text-[11px]">📂 QUICK CHARTS HUB</span>
        <span class="text-slate-300 font-semibold">Tap any ticker to display its latest live chart instantly</span>
      </div>
      <span id="hubCountBadge" class="text-[10px] text-cyan-300 font-bold tab-num">__COUNT__ Latest Charts Ready</span>
    </div>
    <div id="hubTabs" class="flex flex-wrap items-center gap-1.5 tab-num"></div>
    <div id="hubMetaStrip" class="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-slate-800 text-[10px] text-slate-300 tab-num"></div>
  </div>

  <!-- ISOLATED LIVE CHART VIEWPORT -->
  <div class="rounded-lg border border-slate-800 bg-slate-950 overflow-hidden">
    <iframe
      id="hubChartFrame"
      title="Latest Interactive Stock Chart"
      class="w-full block border-0 bg-slate-950"
      style="height:880px;"
    ></iframe>
  </div>
</div>

<script>
var HUB_ITEMS = __META_JSON__;
var HUB_CHARTS_B64 = __B64_JSON__;
var activeSymbol = __ACTIVE_SYM_JSON__;

function decodeBase64Utf8(b64) {
  var bin = atob(b64);
  var len = bin.length;
  var bytes = new Uint8Array(len);
  for (var i = 0; i < len; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  if (typeof TextDecoder !== "undefined") {
    return new TextDecoder("utf-8").decode(bytes);
  }
  var out = "";
  for (var j = 0; j < len; j++) out += String.fromCharCode(bytes[j]);
  return out;
}

function fmtPx(v) {
  if (v === null || v === undefined || isNaN(Number(v))) return "—";
  return "$" + Number(v).toFixed(2);
}

function syncFrameHeight() {
  var frame = document.getElementById("hubChartFrame");
  if (!frame) return;
  try {
    var doc = frame.contentDocument || (frame.contentWindow && frame.contentWindow.document);
    if (doc && doc.body) {
      var h = Math.max(doc.body.scrollHeight || 0, doc.documentElement ? (doc.documentElement.scrollHeight || 0) : 0);
      if (h > 300) {
        frame.style.height = Math.min(2600, Math.max(760, h + 28)) + "px";
      }
    }
  } catch (e) {}
}

function renderTabs() {
  var wrap = document.getElementById("hubTabs");
  if (!wrap) return;
  var html = "";
  for (var i = 0; i < HUB_ITEMS.length; i++) {
    var it = HUB_ITEMS[i];
    var isAct = it.symbol === activeSymbol;
    var chg = (it.change_pct !== null && it.change_pct !== undefined) ? Number(it.change_pct) : null;
    var chgTxt = chg === null ? "" : ((chg >= 0 ? "+" : "") + chg.toFixed(2) + "%");
    var chgCls = chg === null ? "text-slate-300" : (chg >= 0 ? "text-emerald-300" : "text-rose-300");
    var shortTs = String(it.as_of || "").replace(" · ", " ").replace(" ET (Pre)", "").replace(" ET (AH)", "").replace(" ET", "");
    html += '<button type="button" data-sym="' + it.symbol + '" class="hub-tab-btn px-2.5 py-1.5 rounded border text-[11px] font-bold cursor-pointer flex items-center gap-1.5 ' + (isAct ? 'hub-btn-active' : 'hub-btn-idle') + '">'
      + '<span>' + (it.is_market ? '🌐 ' : '📈 ') + it.symbol + '</span>'
      + '<span class="opacity-95">' + fmtPx(it.spot) + '</span>'
      + (chgTxt ? '<span class="' + (isAct ? 'text-white/90' : chgCls) + ' text-[10px]">' + chgTxt + '</span>' : '')
      + (shortTs ? '<span class="text-[9.5px] opacity-75">· ' + shortTs + '</span>' : '')
      + '</button>';
  }
  wrap.innerHTML = html;
  var btns = wrap.querySelectorAll(".hub-tab-btn");
  for (var b = 0; b < btns.length; b++) {
    btns[b].addEventListener("click", function(e) {
      var s = e.currentTarget.getAttribute("data-sym");
      if (s) selectSymbol(s);
    });
  }
}

function selectSymbol(sym) {
  var item = null;
  for (var i = 0; i < HUB_ITEMS.length; i++) {
    if (HUB_ITEMS[i].symbol === sym) { item = HUB_ITEMS[i]; break; }
  }
  if (!item || !HUB_CHARTS_B64[sym]) return;
  activeSymbol = sym;
  renderTabs();

  var meta = document.getElementById("hubMetaStrip");
  if (meta) {
    meta.innerHTML = '<div><b>Showing Latest ' + item.symbol + ':</b> <span class="text-cyan-300 font-semibold">' + item.filename + '</span> · <span class="text-emerald-300">' + (item.as_of || '') + '</span></div>'
      + '<div>S2 <b>' + fmtPx(item.s2) + '</b> · S1 <b>' + fmtPx(item.s1) + '</b> · R1 <b>' + fmtPx(item.r1) + '</b> · R2 <b>' + fmtPx(item.r2) + '</b></div>';
  }

  var frame = document.getElementById("hubChartFrame");
  if (frame) {
    frame.srcdoc = decodeBase64Utf8(HUB_CHARTS_B64[sym]);
    frame.onload = function() {
      syncFrameHeight();
      setTimeout(syncFrameHeight, 250);
      try {
        var doc = frame.contentDocument;
        if (doc) {
          doc.addEventListener("click", function() { setTimeout(syncFrameHeight, 80); });
        }
      } catch (e) {}
    };
  }
}

selectSymbol(activeSymbol);
</script>
</body>
</html>
"""
        rendered = (
            template
            .replace("__TITLE__", _esc(title))
            .replace("__COUNT__", str(len(items)))
            .replace("__META_JSON__", meta_json)
            .replace("__B64_JSON__", b64_json)
            .replace("__ACTIVE_SYM_JSON__", json.dumps(active_sym))
        )
        return rendered, items

    def write_hub(
        self,
        store: JsonlChartIndexStore,
        out_path: str | Path,
        *,
        default_symbol: str | None = None,
        max_tickers: int = 8,
    ) -> tuple[Path, list[dict[str, Any]]]:
        html, items = self.render_from_store(store, default_symbol=default_symbol, max_tickers=max_tickers)
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8")
        return target, items
