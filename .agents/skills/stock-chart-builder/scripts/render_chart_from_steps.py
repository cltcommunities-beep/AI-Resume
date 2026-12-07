#!/usr/bin/env python3
"""Fast 1-Command Zero-Leak Chart Renderer & Built-In Verifier (MVVMC Task 1).

Eliminates per-chart scratch script generation and multi-turn validation overhead:
1. Reads live Robinhood MCP step outputs (quotes, index, L2, fundamentals, 5m bars,
   options, portfolio, positions) directly by step ID or file path.
2. Uses SymbolIsolatedStaticCache (per-symbol, per-date, static-only allowlist) to
   reuse same-day unchanging daily/weekly/monthly/earnings/ratings/option metadata
   with zero cross-stock or stale-live leakage.
3. Renders HTML via TradingChartCoordinator, updates JsonlChartIndexStore &
   JsonlSurgeCalibrationStore (and optional QuickChartsHubRenderer).
4. With --verify, executes ALL 4 mandatory gates in the same single command:
   - Gate 1: validate_chart_contract (8/8 PASS, 0 foreign/privacy leaks, jsc syntax)
   - Gate 2: ZERO_TRUNCATE=PASS
   - Gate 3: macOS jsc View B 0-overlap & 0 right-axis overflow (680/920/1200 x 4 steps)
   - Gate 4: macOS jsc R:R Box visibility proof (TODAY 5m + 3M rendered when eligible)
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ENGINE_ROOT = Path(__file__).resolve().parent
if str(ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(ENGINE_ROOT))

from trading_chart_engine.business_health import extract_symbol_financials
from trading_chart_engine.chart_index import JsonlChartIndexStore
from trading_chart_engine.coordinator import (
    TradingChartCoordinator,
    _extract_account_info,
    _extract_quote_map,
    _extract_symbol_bars,
    _extract_symbol_earnings,
    _extract_symbol_fundamentals,
    _extract_symbol_l2,
    _extract_vix_and_weather,
    _synthesize_period_tail,
    _to_f,
)
from trading_chart_engine.models import Timeframe
from trading_chart_engine.quick_charts_hub import QuickChartsHubRenderer
from trading_chart_engine.robinhood_adapter import RobinhoodMarketDataAdapter, build_timeframe_series
from trading_chart_engine.surge_confidence import JsonlSurgeCalibrationStore
from trading_chart_engine.symbol_cache import SymbolIsolatedStaticCache
from validate_chart_contract import ChartContractValidator, ChartDataContract, JSC_PATH


def resolve_input_path(spec: str | None, steps_dir: Path | None) -> Path | None:
    """Resolves either a direct file path or a short Robinhood MCP step ID (e.g. '6108')."""
    if not spec:
        return None
    raw = spec.strip()
    if not raw:
        return None
    direct = Path(raw)
    if direct.exists() and direct.is_file():
        return direct
    if steps_dir is not None:
        cand = steps_dir / raw / "output.txt"
        if cand.exists():
            return cand
        cand2 = steps_dir / raw
        if cand2.exists() and cand2.is_file():
            return cand2
    raise FileNotFoundError(f"Could not resolve input step/file: {spec!r} (steps_dir={steps_dir})")


def load_step_or_inline(spec: str | None, steps_dir: Path | None) -> Any:
    """Loads JSON from inline JSON text, direct file path, or Robinhood MCP step ID."""
    if not spec:
        return None
    raw = spec.strip()
    if not raw:
        return None
    if raw[0] in ("{", "["):
        return json.loads(raw)
    return load_json_tolerant(resolve_input_path(raw, steps_dir))


def load_json_tolerant(path: Path | None) -> Any:
    """Loads JSON while skipping any leading Created At / Completed At headers in step output.txt."""
    if path is None:
        return None
    txt = path.read_text(encoding="utf-8").strip()
    if not txt:
        return None
    if txt[0] not in ("{", "["):
        idx_obj = txt.find("{")
        idx_arr = txt.find("[")
        starts = [i for i in (idx_obj, idx_arr) if i >= 0]
        if not starts:
            raise ValueError(f"No JSON payload found in {path}")
        txt = txt[min(starts):]
    return json.loads(txt)


def clean_completed_bars(bars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Removes Robinhood interpolated placeholder bars and stale live-incomplete flags."""
    return [
        dict(b)
        for b in (bars or [])
        if isinstance(b, dict) and not b.get("interpolated") and not b.get("is_live_incomplete")
    ]


def rollup_missing_days_from_5m(
    daily_bars: list[dict[str, Any]],
    bars_5m: list[dict[str, Any]],
    today_date: str,
) -> list[dict[str, Any]]:
    """Automatically synthesizes missing completed prior-session daily bars from 5m history."""
    if not daily_bars or not bars_5m or not today_date:
        return list(daily_bars)
    out = list(daily_bars)
    last_d = str(out[-1].get("begins_at", out[-1].get("timestamp", "")))[:10]
    by_day: dict[str, list[dict[str, Any]]] = {}
    for b in bars_5m:
        if not isinstance(b, dict) or b.get("interpolated"):
            continue
        d = str(b.get("begins_at", b.get("timestamp", "")))[:10]
        if last_d < d < today_date:
            by_day.setdefault(d, []).append(b)
    for d in sorted(by_day.keys()):
        grp = by_day[d]
        opens = [_to_f(x.get("open_price", x.get("open"))) for x in grp]
        highs = [_to_f(x.get("high_price", x.get("high"))) for x in grp]
        lows = [_to_f(x.get("low_price", x.get("low"))) for x in grp]
        closes = [_to_f(x.get("close_price", x.get("close"))) for x in grp]
        vols = [_to_f(x.get("volume")) for x in grp]
        if opens and closes and opens[0] > 0 and closes[-1] > 0:
            out.append(
                {
                    "begins_at": f"{d}T00:00:00Z",
                    "open_price": f"{opens[0]:.6f}",
                    "high_price": f"{max(highs):.6f}",
                    "low_price": f"{min(lows):.6f}",
                    "close_price": f"{closes[-1]:.6f}",
                    "volume": float(sum(vols)),
                    "interpolated": False,
                    "is_live_incomplete": False,
                }
            )
    return out


def append_live_today_bar(
    daily_bars: list[dict[str, Any]],
    fund: dict[str, Any] | None,
    spot: float,
    today_date: str,
) -> list[dict[str, Any]]:
    """Appends today's live incomplete RTH daily candle from live fundamentals + spot."""
    if not daily_bars or spot <= 0 or not today_date:
        return list(daily_bars)
    out = list(daily_bars)
    last_d = str(out[-1].get("begins_at", out[-1].get("timestamp", "")))[:10]
    if last_d >= today_date:
        return out
    f = fund or {}
    o_px = _to_f(f.get("open"), spot)
    h_px = max(_to_f(f.get("high"), spot), o_px, spot)
    l_px_raw = _to_f(f.get("low"), spot)
    l_px = min(l_px_raw if l_px_raw > 0 else spot, o_px, spot)
    vol = _to_f(f.get("volume"), 0.0)
    if o_px > 0:
        out.append(
            {
                "begins_at": f"{today_date}T00:00:00Z",
                "open_price": f"{o_px:.6f}",
                "high_price": f"{h_px:.6f}",
                "low_price": f"{l_px:.6f}",
                "close_price": f"{spot:.6f}",
                "volume": vol,
                "interpolated": False,
                "is_live_incomplete": True,
            }
        )
    return out


def build_option_horizons(
    opt_quotes_raw: Any,
    option_id_meta: dict[str, Any] | None,
    spot: float,
    iv_rank_pct: float | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Computes live ATM option Expected Move horizons & Put/Call telemetry."""
    if not isinstance(opt_quotes_raw, dict) or not option_id_meta or spot <= 0:
        return [], {}
    data = opt_quotes_raw.get("data", opt_quotes_raw)
    rows = data.get("results", []) if isinstance(data, dict) else []
    by_exp: dict[str, dict[str, Any]] = {}
    c_vol = p_vol = c_oi = p_oi = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        q = row.get("quote", row)
        iid = str(q.get("instrument_id", ""))
        if iid not in option_id_meta:
            continue
        meta = option_id_meta[iid]
        if isinstance(meta, dict):
            lbl = str(meta.get("label", ""))
            exp_d = str(meta.get("expiry", ""))
            dte = int(meta.get("dte", 0))
            side = str(meta.get("side", "")).lower()
            strike = _to_f(meta.get("strike"), round(spot, 0))
        else:
            lbl = str(meta[0])
            exp_d = str(meta[1])
            dte = int(meta[2])
            side = str(meta[3]).lower()
            strike = _to_f(meta[4], round(spot, 0)) if len(meta) >= 5 else round(spot, 0)
        mark = _to_f(q.get("adjusted_mark_price", q.get("mark_price")))
        iv = _to_f(q.get("implied_volatility")) * 100.0
        vol = int(_to_f(q.get("volume")))
        oi = int(_to_f(q.get("open_interest")))
        if side == "call":
            c_vol += vol
            c_oi += oi
        elif side == "put":
            p_vol += vol
            p_oi += oi
        else:
            continue
        by_exp.setdefault(exp_d, {"label": lbl, "dte": dte, "strike": strike})[side] = {
            "mark": mark,
            "iv": iv,
            "vol": vol,
            "oi": oi,
        }

    horizons: list[dict[str, Any]] = []
    ivs_sorted: list[tuple[int, float]] = []
    for exp_d in sorted(by_exp.keys()):
        it = by_exp[exp_d]
        if "call" in it and "put" in it:
            straddle = it["call"]["mark"] + it["put"]["mark"]
            em_d = round(straddle * 0.85, 2)
            em_pct = round(em_d / spot * 100.0, 1)
            avg_iv = round((it["call"]["iv"] + it["put"]["iv"]) / 2.0, 1)
            ivs_sorted.append((it["dte"], avg_iv))
            horizons.append(
                {
                    "label": it["label"],
                    "expiry": exp_d,
                    "dte": it["dte"],
                    "strike": it["strike"],
                    "straddle": round(straddle, 2),
                    "em_dollars": em_d,
                    "em_pct": em_pct,
                    "upper": round(spot + em_d, 2),
                    "lower": round(spot - em_d, 2),
                    "iv_pct": avg_iv,
                    "call_vol": it["call"]["vol"],
                    "put_vol": it["put"]["vol"],
                    "call_oi": it["call"]["oi"],
                    "put_oi": it["put"]["oi"],
                }
            )

    front_iv = back_iv = None
    ivs_sorted.sort(key=lambda x: x[0])
    # Pick ~1W front IV (dte >= 5) and ~1M-2M back IV (dte >= 25) when present, else first/second
    front_cands = [iv for dte, iv in ivs_sorted if dte >= 5]
    back_cands = [iv for dte, iv in ivs_sorted if dte >= 25]
    if front_cands:
        front_iv = front_cands[0]
    elif ivs_sorted:
        front_iv = ivs_sorted[0][1]
    if back_cands:
        back_iv = back_cands[0]
    elif len(ivs_sorted) >= 2:
        back_iv = ivs_sorted[-1][1]

    flow: dict[str, Any] = {}
    if c_vol > 0 or p_vol > 0 or c_oi > 0 or p_oi > 0:
        pcr_vol = round(p_vol / max(c_vol, 1), 2)
        pcr_oi = round(p_oi / max(c_oi, 1), 2)
        flow = {
            "put_call_ratio": pcr_vol,
            "put_call_vol_ratio": pcr_vol,
            "put_call_oi_ratio": pcr_oi,
            "front_iv_pct": front_iv,
            "back_iv_pct": back_iv,
        }
        if iv_rank_pct is not None:
            flow["iv_rank_pct"] = float(iv_rank_pct)
    return horizons, flow


def extract_analyst_ratings(raw_ratings: Any, symbol: str) -> dict[str, Any] | None:
    """Strictly extracts symbol-matched analyst rating summary (Zero Data Leak compliant)."""
    if not isinstance(raw_ratings, dict):
        return None
    sym_up = symbol.strip().upper()
    data = raw_ratings.get("data", raw_ratings)
    results = data.get("results", []) if isinstance(data, dict) else []
    target_row: dict[str, Any] | None = None
    if isinstance(results, list) and results:
        for row in results:
            if not isinstance(row, dict):
                continue
            rsym = str(row.get("symbol", "")).strip().upper()
            if rsym == sym_up:
                target_row = row
                break
    elif isinstance(data, dict) and "summary" in data:
        dsym = str(data.get("symbol", "")).strip().upper()
        if not dsym or dsym == sym_up:
            target_row = data
    if not target_row:
        return None
    summary = target_row.get("summary") if isinstance(target_row.get("summary"), dict) else target_row
    buy = int(_to_f(summary.get("num_buy_ratings", summary.get("buy"))))
    hold = int(_to_f(summary.get("num_hold_ratings", summary.get("hold"))))
    sell = int(_to_f(summary.get("num_sell_ratings", summary.get("sell"))))
    if buy + hold + sell <= 0:
        return None
    return {
        "symbol": sym_up,
        "analyst_buy": buy,
        "analyst_hold": hold,
        "analyst_sell": sell,
    }


def _extract_main_script(html: str) -> str:
    scripts = re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>", html, flags=re.DOTALL | re.IGNORECASE)
    main_js = ""
    for sc in scripts:
        if "function drawMain(" in sc and "function drawStory(" in sc:
            main_js = sc
            break
    if not main_js:
        raise ValueError("Could not locate main chart <script> with drawMain() and drawStory()")
    return main_js


def run_jsc_runtime_verification(html: str) -> dict[str, Any]:
    """Runs 1 fast macOS jsc harness auditing BOTH View B overlaps AND R:R Box rendering."""
    if not Path(JSC_PATH).exists():
        return {"skipped": True, "passed": True, "reason": "jsc not installed on this platform"}

    main_js = _extract_main_script(html)
    # Instrument drawStory's placedBoxes capture non-destructively in temp copy
    m_push = re.search(r"([A-Za-z0-9_]+)\.push\(cand\);", main_js)
    if not m_push:
        raise ValueError("Could not locate placedBoxes.push(cand) in drawStory()")
    box_var = m_push.group(1)
    instrumented = main_js.replace(
        f"{box_var}.push(cand);",
        f"{box_var}.push(cand); globalThis.__lastStoryBoxes = {box_var};",
        1,
    )

    harness = (
        """
var __CUR_W = 920;
var __CUR_H = 440;
var __STORY_H = 340;
var __TEXT_DRAW_X = [];
function __makeCtx() {
  return {
    fillStyle: "", strokeStyle: "", lineWidth: 1, font: "", textAlign: "left",
    scale: function(){}, save: function(){}, restore: function(){},
    fillRect: function(){}, strokeRect: function(){}, rect: function(){}, clip: function(){},
    beginPath: function(){}, moveTo: function(){}, lineTo: function(){},
    closePath: function(){}, stroke: function(){}, fill: function(){},
    arc: function(){}, setLineDash: function(){}, roundRect: function(){},
    measureText: function(t){
      var m = /([0-9.]+)px/.exec(this.font || "");
      var fs = m ? parseFloat(m[1]) : 10.5;
      return { width: String(t || "").length * (fs * 0.56) };
    },
    fillText: function(t, x, y, maxW){
      var rawW = this.measureText(t).width;
      var w = (maxW && maxW > 0) ? Math.min(rawW, maxW) : rawW;
      __TEXT_DRAW_X.push({ text: String(t || ""), x: x, right: x + w, y: y });
    }
  };
}
function __makeEl(id) {
  return {
    id: id,
    checked: true,
    value: "",
    textContent: "",
    innerHTML: "",
    style: {},
    width: __CUR_W,
    height: id === "storyCanvas" ? __STORY_H : __CUR_H,
    clientWidth: __CUR_W,
    clientHeight: id === "storyCanvas" ? __STORY_H : __CUR_H,
    classList: { add: function(){}, remove: function(){}, toggle: function(){}, contains: function(){ return false; } },
    addEventListener: function(){},
    setAttribute: function(){},
    getBoundingClientRect: function(){
      return { left: 0, top: 0, width: __CUR_W, height: (id === "storyCanvas" ? __STORY_H : __CUR_H) };
    },
    getContext: function(){ return __makeCtx(); },
    querySelectorAll: function(){ return []; },
    querySelector: function(){ return null; }
  };
}
var __ELS = {};
var document = {
  body: __makeEl("body"),
  documentElement: { classList: { contains: function(){ return true; }, toggle: function(){}, add: function(){}, remove: function(){} }, setAttribute: function(){} },
  getElementById: function(id){ if (!__ELS[id]) __ELS[id] = __makeEl(id); return __ELS[id]; },
  querySelectorAll: function(){ return []; },
  querySelector: function(){ return null; },
  addEventListener: function(){}
};
var window = {
  devicePixelRatio: 1,
  innerWidth: __CUR_W,
  matchMedia: function(){ return { matches: true, addEventListener: function(){} }; },
  addEventListener: function(){}
};
var localStorage = { getItem: function(){ return null; }, setItem: function(){} };
"""
        + instrumented
        + """
// --- Gate 3: View B 0-overlap & 0 right-axis overflow audit across 680 / 920 / 1200 x steps 1..4 ---
var widths = [680, 920, 1200];
var viewBResults = [];
var totalOverlaps = 0;
var totalAxisOverflows = 0;
var minPills = 999;

for (var wi = 0; wi < widths.length; wi++) {
  __CUR_W = widths[wi];
  window.innerWidth = __CUR_W;
  for (var st = 1; st <= 4; st++) {
    globalThis.__lastStoryBoxes = [];
    __TEXT_DRAW_X = [];
    drawStory(st);
    var boxes = globalThis.__lastStoryBoxes || [];
    if (boxes.length < minPills) minPills = boxes.length;
    var ov = 0;
    for (var i = 0; i < boxes.length; i++) {
      for (var j = i + 1; j < boxes.length; j++) {
        var a = boxes[i], b = boxes[j];
        var hit = !(a.x + a.w <= b.x || b.x + b.w <= a.x || a.y + a.h <= b.y || b.y + b.h <= a.y);
        if (hit) ov++;
      }
    }
    var axisOv = 0;
    for (var ti = 0; ti < __TEXT_DRAW_X.length; ti++) {
      if (__TEXT_DRAW_X[ti].right > __CUR_W + 4) axisOv++;
    }
    totalOverlaps += ov;
    totalAxisOverflows += axisOv;
    viewBResults.push({ w: __CUR_W, step: st, pills: boxes.length, overlaps: ov, axisOverflows: axisOv });
  }
}

// --- Gate 4: View A R:R Box Visibility Proof (TODAY 5m @ 680 & 920 + 3M @ 920) ---
var rrEligible = !!(typeof RISK_REWARD_BOX !== "undefined" && RISK_REWARD_BOX && RISK_REWARD_BOX.eligible !== false);
function __probeRr(tf, widthPx) {
  __CUR_W = widthPx;
  window.innerWidth = widthPx;
  activeTf = tf;
  var series = getSeriesForTf(tf);
  if (!series || !series.length) {
    return { tf: tf, w: widthPx, hasSeries: false, rendered: false, rect: null };
  }
  drawMain();
  var r = lastRenderedRrRect;
  var ok = !!(r && (r.x1 - r.x0) >= 74 && (r.y1 - r.y0) >= 34);
  return {
    tf: tf,
    w: widthPx,
    hasSeries: true,
    rendered: ok,
    rect: r ? { x0: Math.round(r.x0), y0: Math.round(r.y0), w: Math.round(r.x1 - r.x0), h: Math.round(r.y1 - r.y0) } : null
  };
}
var rrToday920 = __probeRr("TODAY", 920);
var rrToday680 = __probeRr("TODAY", 680);
var rr3m920 = __probeRr("3M", 920);

print(JSON.stringify({
  viewB: { minPills: minPills, totalOverlaps: totalOverlaps, totalAxisOverflows: totalAxisOverflows, cases: viewBResults },
  rrBox: { eligible: rrEligible, today920: rrToday920, today680: rrToday680, tf3m920: rr3m920 }
}));
"""
    )

    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
        tf.write(harness)
        tmp_js = Path(tf.name)
    try:
        proc = subprocess.run([JSC_PATH, str(tmp_js)], capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            return {
                "passed": False,
                "error": f"jsc execution failed (exit {proc.returncode}): {(proc.stderr or proc.stdout).strip()[:400]}",
            }
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        if not lines:
            return {"passed": False, "error": "jsc produced empty output"}
        res = json.loads(lines[-1])
    finally:
        tmp_js.unlink(missing_ok=True)

    vb = res["viewB"]
    rr = res["rrBox"]
    failures: list[str] = []

    if vb["minPills"] <= 0:
        failures.append(f"View B rendered 0 pills (minPills={vb['minPills']})")
    if vb["totalOverlaps"] > 0:
        failures.append(f"View B pill overlaps detected: {vb['totalOverlaps']}")
    if vb["totalAxisOverflows"] > 0:
        failures.append(f"View B right-axis text overflow detected: {vb['totalAxisOverflows']}")

    if rr["eligible"]:
        if rr["today920"]["hasSeries"] and not rr["today920"]["rendered"]:
            failures.append(f"R:R Box NOT rendered on TODAY (5m) @ 920px: {rr['today920']}")
        if rr["today680"]["hasSeries"] and not rr["today680"]["rendered"]:
            failures.append(f"R:R Box NOT rendered on TODAY (5m) @ 680px: {rr['today680']}")
        if rr["tf3m920"]["hasSeries"] and not rr["tf3m920"]["rendered"]:
            failures.append(f"R:R Box NOT rendered on 3M @ 920px: {rr['tf3m920']}")
    else:
        if rr["today920"]["rendered"] or rr["tf3m920"]["rendered"]:
            failures.append("Ineligible R:R Box unexpectedly rendered on canvas!")

    res["passed"] = len(failures) == 0
    res["failures"] = failures
    return res


def verify_rendered_chart(
    html_path: Path,
    symbol: str,
    *,
    peers: tuple[str, ...] = (),
    is_market: bool = False,
) -> dict[str, Any]:
    """Executes all 4 mandatory zero-leak, hygiene, overlap, and R:R Box gates."""
    html = html_path.read_text(encoding="utf-8")
    contract = ChartDataContract(
        symbol=symbol.upper(),
        company_name=symbol.upper(),
        is_broad_market=is_market,
        peer_symbols=tuple(p.upper() for p in peers if p),
    )
    validator = ChartContractValidator(contract)
    contract_res = validator.validate_html(html)

    zero_truncate = "truncate" not in html
    jsc_res = run_jsc_runtime_verification(html)

    passed = bool(contract_res.passed and zero_truncate and jsc_res.get("passed"))
    return {
        "passed": passed,
        "contract_passed": contract_res.passed,
        "contract_checks": contract_res.checks,
        "leaks_found": contract_res.leaks_found,
        "zero_truncate": zero_truncate,
        "jsc": jsc_res,
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Fast 1-Command Zero-Leak Chart Renderer & Built-In Verifier."
    )
    p.add_argument("--symbol", required=True, help="Target ticker symbol (e.g. NVDA, BE, SPY).")
    p.add_argument("--out", required=True, help="Output HTML file path.")
    p.add_argument("--steps-dir", help="Directory containing Robinhood MCP step folders (<id>/output.txt).")
    p.add_argument("--artifacts-dir", help="Artifact directory for cache, index, and calibration ledger (defaults to --out parent).")
    p.add_argument("--quotes-step", required=True, help="Live get_equity_quotes step ID or JSON path.")
    p.add_argument("--index-step", help="Live get_index_quotes step ID or JSON path (VIX/SPX/NDX).")
    p.add_argument("--l2-step", help="Live get_equity_price_book step ID or JSON path.")
    p.add_argument("--prev-l2-step", help="Optional earlier same-day L2 snapshot step ID or JSON path.")
    p.add_argument("--fund-step", help="Live get_equity_fundamentals step ID or JSON path.")
    p.add_argument("--bars-5m-step", help="Live 5-minute intraday get_equity_historicals step ID or JSON path.")
    p.add_argument("--bars-d-step", help="Daily get_equity_historicals step ID or JSON path (cached per symbol+date).")
    p.add_argument("--bars-w-step", help="Weekly get_equity_historicals step ID or JSON path (cached per symbol+date).")
    p.add_argument("--bars-m-step", help="Monthly get_equity_historicals step ID or JSON path (cached per symbol+date).")
    p.add_argument("--spy-d-step", help="Optional SPY daily get_equity_historicals step ID or JSON path (cached per date).")
    p.add_argument("--opt-quotes-step", help="Optional live get_option_quotes step ID or JSON path.")
    p.add_argument("--portfolio-step", help="Optional live get_portfolio step ID or JSON path.")
    p.add_argument("--positions-step", help="Optional live get_equity_positions step ID or JSON path.")
    p.add_argument("--earnings-step", help="Optional get_earnings_results step ID or JSON path (cached per symbol+date).")
    p.add_argument("--financials-step", help="Optional get_financials step ID or JSON path (cached per symbol+date).")
    p.add_argument("--ratings-step", help="Optional get_equity_analyst_ratings step ID or JSON path (cached per symbol+date).")
    p.add_argument("--meta-json", help="Optional JSON file path or inline JSON with events, surge_context, option_id_meta, prev_day_bar, etc.")
    p.add_argument("--peers", default="", help="Comma-separated peer ticker symbols (e.g. AMD,AVGO,TSM).")
    p.add_argument("--is-market", action="store_true", help="Enable Broad Market (SPY/QQQ) 5-Layer mode.")
    p.add_argument("--checklist", action="store_true", help="On-Demand Only: Enable 5-Stage Investment Checklist.")
    p.add_argument("--default-tf", default="TODAY", choices=("TODAY", "1M", "3M", "6M", "2D", "1D", "1W"))
    p.add_argument("--daily-limit", type=int, default=126)
    p.add_argument("--as-of-short", default="", help="Short live timestamp badge (e.g. 'Dec 3 · 11:06 AM ET (Live)').")
    p.add_argument("--ten-year-yield", type=float, default=None)
    p.add_argument("--fed-hike-odds", type=float, default=None)
    p.add_argument("--macro-gate-state", default="")
    p.add_argument("--macro-next-event", default="")
    p.add_argument("--weather-tag", default="")
    p.add_argument("--macro-gate-note", default="")
    p.add_argument("--note", default="", help="Short note stored in chart_library_index.md.")
    p.add_argument("--cache-date", default="", help="Override YYYY-MM-DD trading date for SymbolIsolatedStaticCache.")
    p.add_argument("--no-cache", action="store_true", help="Disable reading/writing SymbolIsolatedStaticCache.")
    p.add_argument("--hub-out", help="Optional path to rebuild interactive Quick Charts Hub HTML.")
    p.add_argument("--verify", action="store_true", help="Run all 4 mandatory verification gates (contract 8/8, ZERO_TRUNCATE, View B 0-overlap, R:R Box rendered).")
    return p


def _load_meta(meta_arg: str | None) -> dict[str, Any]:
    if not meta_arg:
        return {}
    s = meta_arg.strip()
    if s.startswith("{"):
        return json.loads(s)
    p = Path(s)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"--meta-json file not found: {meta_arg}")


def run_fast_pipeline(argv: list[str] | None = None) -> int:
    t0 = time.perf_counter()
    args = build_parser().parse_args(argv)
    sym = args.symbol.strip().upper()
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    art_dir = Path(args.artifacts_dir).resolve() if args.artifacts_dir else out_path.parent
    steps_dir = Path(args.steps_dir).resolve() if args.steps_dir else (art_dir / ".system_generated/steps")
    meta = _load_meta(args.meta_json)

    # 1. Load ALWAYS-LIVE Robinhood MCP telemetry (NEVER cached!)
    quotes_raw = load_step_or_inline(args.quotes_step, steps_dir)
    idx_raw = load_step_or_inline(args.index_step, steps_dir)
    l2_raw = load_step_or_inline(args.l2_step, steps_dir)
    prev_l2_raw = load_step_or_inline(args.prev_l2_step, steps_dir)
    fund_raw = load_step_or_inline(args.fund_step, steps_dir)
    bars_5m_raw = load_step_or_inline(args.bars_5m_step, steps_dir)
    opt_quotes_raw = load_step_or_inline(args.opt_quotes_step, steps_dir)
    portfolio_raw = load_step_or_inline(args.portfolio_step, steps_dir)
    pos_raw = load_step_or_inline(args.positions_step, steps_dir)

    qmap = _extract_quote_map(quotes_raw)
    sym_q = qmap.get(sym, {})
    sym_fund = _extract_symbol_fundamentals(fund_raw, sym) or {}
    spy_fund = _extract_symbol_fundamentals(fund_raw, "SPY") or {}
    sym_l2 = _extract_symbol_l2(l2_raw, sym) or {}
    prev_sym_l2 = _extract_symbol_l2(prev_l2_raw, sym)

    spot = _to_f(sym_q.get("cur"))
    reg_close = _to_f(sym_q.get("reg"), spot)
    change_pct = _to_f(sym_q.get("pct"))
    as_of_ts = str(sym_q.get("ts") or datetime.now(timezone.utc).isoformat())

    # Determine canonical YYYY-MM-DD trading date for cache isolation
    trading_date = (
        args.cache_date.strip()[:10]
        or str(sym_fund.get("market_date", ""))[:10]
        or as_of_ts[:10]
        or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    )

    # 2. Load/Update Symbol-Isolated Static Cache (STATIC FIELDS ONLY!)
    cache = SymbolIsolatedStaticCache(art_dir / "scratch/cache")
    cached_static = {} if args.no_cache else (cache.load(sym, trading_date) or {})
    cache_status = "BYPASSED" if args.no_cache else ("HIT" if cached_static else "MISS")
    cache_updates: dict[str, Any] = {}

    if args.bars_d_step:
        daily_hist = clean_completed_bars(_extract_symbol_bars(load_step_or_inline(args.bars_d_step, steps_dir), sym))
        cache_updates["daily_history"] = daily_hist
    else:
        daily_hist = clean_completed_bars(cached_static.get("daily_history") or [])

    if args.bars_w_step:
        weekly_hist = clean_completed_bars(_extract_symbol_bars(load_step_or_inline(args.bars_w_step, steps_dir), sym))
        cache_updates["weekly_history"] = weekly_hist
    else:
        weekly_hist = clean_completed_bars(cached_static.get("weekly_history") or [])

    if args.bars_m_step:
        monthly_hist = clean_completed_bars(_extract_symbol_bars(load_step_or_inline(args.bars_m_step, steps_dir), sym))
        cache_updates["monthly_history"] = monthly_hist
    else:
        monthly_hist = clean_completed_bars(cached_static.get("monthly_history") or [])

    if args.spy_d_step:
        spy_hist = clean_completed_bars(_extract_symbol_bars(load_step_or_inline(args.spy_d_step, steps_dir), "SPY"))
        cache_updates["spy_daily_history"] = spy_hist
    else:
        spy_hist = clean_completed_bars(cached_static.get("spy_daily_history") or [])

    if args.earnings_step:
        earnings_results = _extract_symbol_earnings(load_step_or_inline(args.earnings_step, steps_dir), sym)
        cache_updates["earnings_results"] = earnings_results
    elif "earnings_results" in meta:
        earnings_results = meta["earnings_results"]
        cache_updates["earnings_results"] = earnings_results
    else:
        earnings_results = cached_static.get("earnings_results") or []

    if args.financials_step:
        financials_rows = extract_symbol_financials(load_step_or_inline(args.financials_step, steps_dir), sym)
        if financials_rows:
            cache_updates["financials"] = financials_rows
    elif "financials" in meta:
        financials_rows = extract_symbol_financials(meta["financials"], sym)
        if financials_rows:
            cache_updates["financials"] = financials_rows
    else:
        financials_rows = cached_static.get("financials") or []

    if args.ratings_step:
        analyst_ratings = extract_analyst_ratings(load_step_or_inline(args.ratings_step, steps_dir), sym)
        if analyst_ratings:
            cache_updates["analyst_ratings"] = analyst_ratings
    else:
        analyst_ratings = cached_static.get("analyst_ratings")

    if "option_id_meta" in meta:
        option_id_meta = meta["option_id_meta"]
        cache_updates["option_id_meta"] = option_id_meta
    else:
        option_id_meta = cached_static.get("option_id_meta")

    if not args.no_cache and cache_updates:
        cache.merge_save(sym, trading_date, cache_updates)

    # 3. Synthesize live intraday + completed prior day + live incomplete today bars cleanly
    bars_5m = [b for b in _extract_symbol_bars(bars_5m_raw, sym) if not b.get("interpolated")]
    today_bars = [b for b in bars_5m if str(b.get("begins_at", "")).startswith(trading_date)]

    daily_bars = list(daily_hist)
    for extra_bar in meta.get("extra_daily_bars") or []:
        eb_d = str(extra_bar.get("begins_at", ""))[:10]
        if daily_bars and eb_d > str(daily_bars[-1].get("begins_at", ""))[:10] and eb_d < trading_date:
            daily_bars.append(dict(extra_bar))
    daily_bars = rollup_missing_days_from_5m(daily_bars, bars_5m, trading_date)
    daily_bars = append_live_today_bar(daily_bars, sym_fund, spot, trading_date)

    weekly_bars = _synthesize_period_tail(daily_bars, weekly_hist, spot, "week")
    monthly_bars = _synthesize_period_tail(daily_bars, monthly_hist, spot, "month")

    # SPY daily series for 7-Pillar Market Drop Risk
    spy_daily_series = None
    if spy_hist:
        spy_bars = list(spy_hist)
        for extra_sb in meta.get("extra_spy_daily_bars") or []:
            es_d = str(extra_sb.get("begins_at", ""))[:10]
            if spy_bars and es_d > str(spy_bars[-1].get("begins_at", ""))[:10] and es_d < trading_date:
                spy_bars.append(dict(extra_sb))
        spy_spot = _to_f((qmap.get("SPY") or {}).get("cur"))
        spy_bars = append_live_today_bar(spy_bars, spy_fund, spy_spot, trading_date)
        spy_ohlcv = [b for b in (RobinhoodMarketDataAdapter._parse_bar(x) for x in spy_bars) if b is not None]
        if spy_ohlcv:
            spy_daily_series = build_timeframe_series("SPY", Timeframe.DAILY, spy_ohlcv)

    # 4. Options, Fundamentals, VIX, Weather, Peers, Account
    vix_live, auto_weather = _extract_vix_and_weather(idx_raw, qmap)
    option_horizons, options_flow = build_option_horizons(
        opt_quotes_raw,
        option_id_meta,
        spot,
        iv_rank_pct=meta.get("iv_rank_pct"),
    )
    if meta.get("options_flow"):
        options_flow = {**options_flow, **meta["options_flow"]}

    mc = _to_f(sym_fund.get("market_cap"))
    shs = _to_f(sym_fund.get("shares_outstanding"))
    market_value = (mc / shs) if (mc > 0 and shs > 0) else None

    acct_info = _extract_account_info(pos_raw, portfolio_raw, sym)
    peer_syms = tuple(p.strip().upper() for p in (args.peers or "").split(",") if p.strip())
    peers = [{"symbol": ps, "price": qmap[ps]["cur"], "pct": qmap[ps]["pct"]} for ps in peer_syms if ps in qmap]

    surge_ctx = dict(meta.get("surge_context") or {})
    if analyst_ratings:
        for k in ("analyst_buy", "analyst_hold", "analyst_sell"):
            if k not in surge_ctx and k in analyst_ratings:
                surge_ctx[k] = analyst_ratings[k]
    surge_ctx.setdefault("live_change_pct", change_pct)

    weather_tag = args.weather_tag or meta.get("weather_tag") or auto_weather
    macro_note = (
        args.macro_gate_note
        or meta.get("macro_gate_note")
        or (f"{weather_tag}" + (f" (VIX {vix_live:.2f})" if vix_live is not None else ""))
    )

    payload: dict[str, Any] = {
        "symbol": sym,
        "as_of": as_of_ts,
        "as_of_short": args.as_of_short or meta.get("as_of_short") or as_of_ts[:16].replace("T", " "),
        "live_price": spot,
        "reg_close": reg_close,
        "change_pct": change_pct,
        "market_value": market_value,
        "daily": daily_bars,
        "weekly": weekly_bars,
        "monthly": monthly_bars,
        "today_bars": today_bars,
        "two_day_bars": bars_5m,
        "l2_book": sym_l2,
        "l2_history": [prev_sym_l2] if prev_sym_l2 else [],
        "inside_bid": _to_f(sym_q.get("bid_price")),
        "inside_ask": _to_f(sym_q.get("ask_price")),
        "inside_quote_time": str(sym_q.get("bid_time") or sym_q.get("ask_time") or ""),
        "earnings_results": earnings_results,
        "financials": financials_rows,
        "health_context": meta.get("health_context") or {},
        "fundamentals": sym_fund,
        "macro_quotes": {k: {"cur": v["cur"], "pct": v["pct"]} for k, v in qmap.items()},
        "vix": vix_live,
        "ten_year_yield": args.ten_year_yield if args.ten_year_yield is not None else meta.get("ten_year_yield"),
        "fed_hike_odds_pct": args.fed_hike_odds if args.fed_hike_odds is not None else meta.get("fed_hike_odds_pct"),
        "macro_gate_state": args.macro_gate_state or meta.get("macro_gate_state", ""),
        "macro_next_event": args.macro_next_event or meta.get("macro_next_event", ""),
        "weather_tag": weather_tag,
        "macro_gate_note": macro_note,
        "macro_events": meta.get("macro_events") or meta.get("events") or [],
        "micro_events": meta.get("micro_events") or [],
        "corporate_events": meta.get("corporate_events") or [
            f"{e.get('date', '')}: {e.get('title', '')}" for e in (meta.get("events") or []) if isinstance(e, dict)
        ],
        "options_flow": options_flow,
        "option_horizons": option_horizons,
        "spy_daily": spy_daily_series,
        "spy_rvol_info": meta.get("spy_rvol_info"),
        "spy_options_telemetry": meta.get("spy_options_telemetry"),
        "account": acct_info,
        "peers": peers,
        "is_market": bool(args.is_market),
        "include_investment_checklist": bool(args.checklist),
        "default_tf": args.default_tf,
        "daily_limit": int(args.daily_limit),
        "surge_context": surge_ctx,
        "l2_cache_dir": str(art_dir / "scratch/l2_cache"),
    }

    # 5. Render HTML + Register in Index + Calibration Ledger + Optional Hub
    idx_store = JsonlChartIndexStore(art_dir)
    coord = TradingChartCoordinator(chart_index_store=idx_store)
    report, ctx = coord.run_scan_with_context(payload)
    html = coord.render_html(report, ctx)
    out_path.write_text(html, encoding="utf-8")

    mdr = ctx["market_drop_risk"]
    sc = ctx["surge_confidence"]
    rr_box = ctx.get("risk_reward_box") or {}
    note = args.note or f"Fast Verified Chart · Drop Risk {mdr['drop_risk_pct']:.0f}% · R:R {rr_box.get('rr_ratio', 0):.2f}x"
    quick_bar = coord.record_rendered_chart(report, ctx, out_path, note=note)

    cal_store = JsonlSurgeCalibrationStore(art_dir / "scratch/surge_calibration_ledger.jsonl")
    cal_store.record_prediction(
        {
            "symbol": sym,
            "as_of": as_of_ts,
            "spot": spot,
            "r1": sc["r1"],
            "r2": sc["r2"],
            "s2": sc["s2"],
            "r1_prob": sc["r1_prob"],
            "r2_prob": sc["r2_prob"],
            "s2_break_prob": sc["s2_break_prob"],
            "long_term_pct": sc["long_term_pct"],
            "drop_risk_pct": mdr["drop_risk_pct"],
        }
    )

    if args.hub_out:
        QuickChartsHubRenderer().write_hub(idx_store, Path(args.hub_out), default_symbol=sym, max_tickers=8)

    # 6. Optional Built-In 4-Gate Verification
    verify_rc = 0
    if args.verify:
        vres = verify_rendered_chart(out_path, sym, peers=peer_syms, is_market=bool(args.is_market))
        n_ok = sum(1 for _, ok, _ in vres["contract_checks"] if ok)
        n_tot = len(vres["contract_checks"])
        print(f"GATE1_CONTRACT={n_ok}/{n_tot} ({'PASS' if vres['contract_passed'] else 'FAIL'}) · LEAKS={len(vres['leaks_found'])}")
        if not vres["contract_passed"]:
            for name, ok, msg in vres["contract_checks"]:
                if not ok:
                    print(f"  [FAIL] {name}: {msg}")
        print(f"GATE2_ZERO_TRUNCATE={'PASS' if vres['zero_truncate'] else 'FAIL'}")

        jsc = vres["jsc"]
        if jsc.get("skipped"):
            print(f"GATE3_VIEWB=SKIPPED ({jsc.get('reason')})")
            print(f"GATE4_RR_BOX=SKIPPED ({jsc.get('reason')})")
        elif jsc.get("error"):
            print(f"GATE3_4_JSC=FAIL ({jsc['error']})")
        else:
            vb = jsc["viewB"]
            rr = jsc["rrBox"]
            print(
                f"GATE3_VIEWB={'PASS' if (vb['minPills'] > 0 and vb['totalOverlaps'] == 0 and vb['totalAxisOverflows'] == 0) else 'FAIL'} "
                f"(minPills={vb['minPills']} overlaps={vb['totalOverlaps']} axisOverflows={vb['totalAxisOverflows']})"
            )
            if rr["eligible"]:
                t920 = "RENDERED" if rr["today920"]["rendered"] else ("NO_SERIES" if not rr["today920"]["hasSeries"] else "MISSING")
                t680 = "RENDERED" if rr["today680"]["rendered"] else ("NO_SERIES" if not rr["today680"]["hasSeries"] else "MISSING")
                m920 = "RENDERED" if rr["tf3m920"]["rendered"] else ("NO_SERIES" if not rr["tf3m920"]["hasSeries"] else "MISSING")
                print(
                    f"GATE4_RR_BOX_TODAY_920={t920} ({rr['today920']['rect']}) · "
                    f"RR_BOX_TODAY_680={t680} ({rr['today680']['rect']}) · "
                    f"RR_BOX_3M_920={m920} ({rr['tf3m920']['rect']})"
                )
            else:
                print("GATE4_RR_BOX=HIDDEN_INELIGIBLE (correctly hidden)")
            for fmsg in jsc.get("failures") or []:
                print(f"  [FAIL] {fmsg}")
        if not vres["passed"]:
            verify_rc = 1

    elapsed = time.perf_counter() - t0
    mv_s = f"${market_value:.2f}" if market_value else "N/A"
    print(
        f"CHART_DONE symbol={sym} spot=${spot:.2f} ({change_pct:+.2f}%) mkt_val={mv_s} "
        f"drop_risk={mdr['drop_risk_pct']:.1f}% rr={rr_box.get('rr_ratio', 0):.2f}x(eligible={rr_box.get('eligible')}) "
        f"cache={cache_status}({trading_date}) elapsed_sec={elapsed:.2f} out={out_path}"
    )
    if quick_bar:
        print(f"QUICK_BAR={quick_bar}")
    return verify_rc


if __name__ == "__main__":
    raise SystemExit(run_fast_pipeline())
