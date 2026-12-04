"""Lightweight Pinned Chart Index Artifact & 1-Line Quick Chart Links Bar (MVVMC Module).

Maintains a single per-workspace/conversation `chart_library_index.md` artifact and generates
a 1-line clickable Markdown link bar so the user never has to scroll up to find older charts.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote


def _file_uri(path: str | Path) -> str:
    resolved = str(Path(path).resolve())
    return "file://" + quote(resolved, safe="/:")


def _fmt_px(val: Any) -> str:
    if val is None or val == "":
        return "—"
    try:
        return f"`${float(val):.2f}`"
    except (TypeError, ValueError):
        return "—"


def _fmt_pct(val: Any, signed: bool = False) -> str:
    if val is None or val == "":
        return "—"
    try:
        num = float(val)
        return f"`{num:+.2f}%`" if signed else f"`{num:.0f}%`"
    except (TypeError, ValueError):
        return "—"


class JsonlChartIndexStore:
    """Implements ChartIndexStoreProtocol using JSONL storage + Markdown artifact rendering."""

    def __init__(
        self,
        artifact_dir: str | Path,
        *,
        index_filename: str = "chart_library_index.md",
        ledger_relpath: str = "scratch/chart_index.jsonl",
    ) -> None:
        self._artifact_dir = Path(artifact_dir)
        self._index_path = self._artifact_dir / index_filename
        self._ledger_path = self._artifact_dir / ledger_relpath

    @property
    def index_path(self) -> Path:
        return self._index_path

    @property
    def ledger_path(self) -> Path:
        return self._ledger_path

    def _read_all(self) -> list[dict[str, Any]]:
        if not self._ledger_path.exists():
            return []
        out: list[dict[str, Any]] = []
        try:
            for line in self._ledger_path.read_text(encoding="utf-8").splitlines():
                s = line.strip()
                if not s:
                    continue
                try:
                    item = json.loads(s)
                    if isinstance(item, dict) and item.get("symbol") and item.get("html_path"):
                        out.append(item)
                except json.JSONDecodeError:
                    continue
        except OSError:
            return []
        return out

    def _write_all(self, rows: list[dict[str, Any]]) -> None:
        self._ledger_path.parent.mkdir(parents=True, exist_ok=True)
        body = "\n".join(json.dumps(r, sort_keys=True) for r in rows) + ("\n" if rows else "")
        self._ledger_path.write_text(body, encoding="utf-8")

    def record_chart(
        self,
        *,
        symbol: str,
        html_path: str | Path,
        as_of: str = "",
        spot: float | None = None,
        change_pct: float | None = None,
        s1: float | None = None,
        s2: float | None = None,
        r1: float | None = None,
        r2: float | None = None,
        r1_prob: float | None = None,
        long_term_pct: float | None = None,
        is_market: bool = False,
        note: str = "",
    ) -> dict[str, Any]:
        sym = str(symbol or "UNKNOWN").strip().upper()
        abs_html = str(Path(html_path).resolve())
        recorded_at = datetime.now(timezone.utc).isoformat()
        entry: dict[str, Any] = {
            "symbol": sym,
            "html_path": abs_html,
            "filename": Path(abs_html).name,
            "as_of": str(as_of or recorded_at[:16]),
            "recorded_at": recorded_at,
            "spot": round(float(spot), 4) if spot is not None else None,
            "change_pct": round(float(change_pct), 2) if change_pct is not None else None,
            "s1": round(float(s1), 2) if s1 is not None else None,
            "s2": round(float(s2), 2) if s2 is not None else None,
            "r1": round(float(r1), 2) if r1 is not None else None,
            "r2": round(float(r2), 2) if r2 is not None else None,
            "r1_prob": round(float(r1_prob), 1) if r1_prob is not None else None,
            "long_term_pct": round(float(long_term_pct), 1) if long_term_pct is not None else None,
            "is_market": bool(is_market),
            "note": str(note or "").strip(),
        }
        rows = [r for r in self._read_all() if str(r.get("html_path", "")) != abs_html]
        rows.append(entry)
        self._write_all(rows)
        return entry

    def latest_per_ticker(self) -> list[dict[str, Any]]:
        """Returns the single most recent chart per ticker, ordered newest-first."""
        rows = self._read_all()
        by_sym: dict[str, dict[str, Any]] = {}
        for idx, r in enumerate(rows):
            sym = str(r.get("symbol", "")).upper()
            r_copy = dict(r)
            r_copy["_ord"] = idx
            prev = by_sym.get(sym)
            if prev is None or (str(r.get("recorded_at", "")), idx) >= (
                str(prev.get("recorded_at", "")),
                int(prev.get("_ord", -1)),
            ):
                by_sym[sym] = r_copy
        ranked = sorted(
            by_sym.values(),
            key=lambda x: (str(x.get("recorded_at", "")), int(x.get("_ord", 0))),
            reverse=True,
        )
        for item in ranked:
            item.pop("_ord", None)
        return ranked

    def render_index_markdown(self) -> str:
        latest = self.latest_per_ticker()
        all_rows = list(reversed(self._read_all()))
        updated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

        lines = [
            "# 📚 Pinned Chart Library Index",
            "",
            f"*Last Updated:* `{updated}` · *Active Tickers:* `{len(latest)}` · *Total Saved Charts:* `{len(all_rows)}`",
            "",
            "Click any ticker below to jump straight to its latest interactive chart without scrolling through chat.",
            "",
            "## ⚡ Latest Chart Per Ticker",
            "",
            "| Ticker | Type | Live Price (at Render) | Key Levels (`S2 / S1 / R1 / R2`) | Surge Odds (`1–5D R1` · `1–6M Biz`) | Timestamp | Open Chart |",
            "| :---: | :---: | :---: | :--- | :---: | :--- | :--- |",
        ]
        if not latest:
            lines.append("| — | — | — | No charts indexed yet | — | — | — |")
        else:
            for item in latest:
                sym = item["symbol"]
                kind = "🌐 Market" if item.get("is_market") else "📈 Stock"
                px = _fmt_px(item.get("spot"))
                chg = f" ({_fmt_pct(item.get('change_pct'), signed=True)})" if item.get("change_pct") is not None else ""
                lvls = (
                    f"S2 {_fmt_px(item.get('s2'))} · S1 {_fmt_px(item.get('s1'))} · "
                    f"R1 {_fmt_px(item.get('r1'))} · R2 {_fmt_px(item.get('r2'))}"
                )
                surge_s = (
                    f"{_fmt_pct(item.get('r1_prob'))} · {_fmt_pct(item.get('long_term_pct'))}"
                    if (item.get("r1_prob") is not None or item.get("long_term_pct") is not None)
                    else "—"
                )
                link = f"[{item['filename']}]({_file_uri(item['html_path'])})"
                lines.append(
                    f"| **`{sym}`** | {kind} | {px}{chg} | {lvls} | {surge_s} | `{item.get('as_of', '')}` | {link} |"
                )

        if len(all_rows) > len(latest):
            lines.extend(
                [
                    "",
                    "## 🗂️ Full Recent Chart History",
                    "",
                    "| Timestamp | Ticker | Price | Note | File |",
                    "| :--- | :---: | :---: | :--- | :--- |",
                ]
            )
            for item in all_rows[:25]:
                link = f"[{item['filename']}]({_file_uri(item['html_path'])})"
                note = item.get("note") or "—"
                lines.append(
                    f"| `{item.get('as_of', '')}` | **`{item['symbol']}`** | {_fmt_px(item.get('spot'))} | {note} | {link} |"
                )

        return "\n".join(lines) + "\n"

    def write_index_markdown(self) -> Path:
        self._artifact_dir.mkdir(parents=True, exist_ok=True)
        self._index_path.write_text(self.render_index_markdown(), encoding="utf-8")
        return self._index_path

    def format_quick_links_bar(self, max_tickers: int = 8) -> str:
        """Formats the 1-line Quick Chart Links strip appended to every chart response with freshness timestamps."""
        latest = self.latest_per_ticker()[:max_tickers]
        if not latest:
            return f"📂 **Quick Charts:** [📚 Chart Library Index]({_file_uri(self._index_path)})"
        chips: list[str] = []
        for item in latest:
            sym = item["symbol"]
            px = f" `${float(item['spot']):.2f}`" if item.get("spot") is not None else ""
            raw_ts = str(item.get("as_of") or "").strip()
            short_ts = raw_ts.replace(" · ", " ").replace(" ET (Pre)", "").replace(" ET (AH)", "").replace(" ET", "")
            ts_part = f" `{short_ts}`" if short_ts else ""
            chips.append(f"[**{sym}**{px}]({_file_uri(item['html_path'])}){ts_part}")
        chips.append(f"[📚 Full Chart Index]({_file_uri(self._index_path)})")
        return "📂 **Quick Charts:** " + " · ".join(chips)
