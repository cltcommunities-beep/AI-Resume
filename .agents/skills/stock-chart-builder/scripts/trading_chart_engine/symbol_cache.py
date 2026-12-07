"""Per-symbol, per-trading-date isolated static cache (6-Layer Zero Data Leak compliant).

Stores ONLY slow/unchanging same-day historical & metadata fields (1D/1W/1M bars,
earnings history, analyst ratings, option contract UUID maps, SPY daily history).
Strictly blocks ALL live tape fields (quotes, L2 order book, 5m intraday bars,
fundamentals, VIX, portfolio, positions) and verifies symbol + date envelopes on
both write and read so cross-stock or stale-day leakage is impossible.
"""

from __future__ import annotations

import copy
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "symbol_isolated_static_cache_v1"

ALLOWED_STATIC_KEYS: frozenset[str] = frozenset(
    {
        "daily_history",
        "weekly_history",
        "monthly_history",
        "earnings_results",
        "financials",
        "analyst_ratings",
        "option_id_meta",
        "spy_daily_history",
    }
)

FORBIDDEN_LIVE_KEYS: frozenset[str] = frozenset(
    {
        "live_price",
        "reg_close",
        "change_pct",
        "quotes",
        "macro_quotes",
        "l2_book",
        "l2_history",
        "today_bars",
        "two_day_bars",
        "bars_5m",
        "fundamentals",
        "vix",
        "account",
        "portfolio",
        "positions",
        "inside_bid",
        "inside_ask",
        "options_flow",
        "option_horizons",
    }
)

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SYM_CLEAN_RE = re.compile(r"[^A-Z0-9._-]")


def normalize_symbol(symbol: str) -> str:
    sym = _SYM_CLEAN_RE.sub("", (symbol or "").strip().upper())
    if not sym or sym == "UNKNOWN":
        raise ValueError(f"Invalid cache symbol: {symbol!r}")
    return sym


def normalize_trading_date(trading_date: str) -> str:
    td = (trading_date or "").strip()[:10]
    if not _DATE_RE.match(td):
        raise ValueError(f"Invalid trading_date (expected YYYY-MM-DD): {trading_date!r}")
    return td


def _clean_static_bars(bars: Any, expected_symbol: str, field_name: str) -> list[dict[str, Any]]:
    if not isinstance(bars, list):
        raise ValueError(f"{field_name} must be a list of OHLCV bar dicts")
    cleaned: list[dict[str, Any]] = []
    exp_up = expected_symbol.upper()
    for row in bars:
        if not isinstance(row, dict):
            continue
        row_sym = str(row.get("symbol", "")).strip().upper()
        if row_sym and row_sym != exp_up:
            raise ValueError(
                f"Cross-stock bar leak blocked in {field_name}: expected {exp_up}, got {row_sym}"
            )
        # Never cache interpolated placeholder bars or live incomplete intraday-synthesized bars
        if row.get("interpolated") or row.get("is_live_incomplete"):
            continue
        cleaned.append(dict(row))
    return cleaned


def _validate_and_sanitize_static_data(symbol: str, raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("static_data must be a dict")
    bad_live = sorted(k for k in raw.keys() if k in FORBIDDEN_LIVE_KEYS)
    if bad_live:
        raise ValueError(f"Refusing to cache live field(s) for {symbol}: {', '.join(bad_live)}")
    unknown = sorted(k for k in raw.keys() if k not in ALLOWED_STATIC_KEYS)
    if unknown:
        raise ValueError(f"Refusing to cache non-allowlisted key(s) for {symbol}: {', '.join(unknown)}")

    sym_up = normalize_symbol(symbol)
    out: dict[str, Any] = {}

    for hist_key in ("daily_history", "weekly_history", "monthly_history"):
        if hist_key in raw and raw[hist_key] is not None:
            out[hist_key] = _clean_static_bars(raw[hist_key], sym_up, hist_key)

    if "spy_daily_history" in raw and raw["spy_daily_history"] is not None:
        out["spy_daily_history"] = _clean_static_bars(raw["spy_daily_history"], "SPY", "spy_daily_history")

    if "earnings_results" in raw and raw["earnings_results"] is not None:
        er_list = raw["earnings_results"]
        if not isinstance(er_list, list):
            raise ValueError("earnings_results must be a list")
        clean_er: list[dict[str, Any]] = []
        for item in er_list:
            if not isinstance(item, dict):
                continue
            item_sym = str(item.get("symbol", "")).strip().upper()
            if item_sym and item_sym != sym_up:
                raise ValueError(
                    f"Cross-stock earnings leak blocked: expected {sym_up}, got {item_sym}"
                )
            tagged = dict(item)
            tagged["symbol"] = sym_up
            clean_er.append(tagged)
        out["earnings_results"] = clean_er

    if "financials" in raw and raw["financials"] is not None:
        fin_list = raw["financials"]
        if not isinstance(fin_list, list):
            raise ValueError("financials must be a list")
        clean_fin: list[dict[str, Any]] = []
        for item in fin_list:
            if not isinstance(item, dict):
                continue
            item_sym = str(item.get("symbol", "")).strip().upper()
            if item_sym and item_sym != sym_up:
                raise ValueError(
                    f"Cross-stock financials leak blocked: expected {sym_up}, got {item_sym}"
                )
            tagged = dict(item)
            tagged["symbol"] = sym_up
            clean_fin.append(tagged)
        out["financials"] = clean_fin

    if "analyst_ratings" in raw and raw["analyst_ratings"] is not None:
        ar = raw["analyst_ratings"]
        if not isinstance(ar, dict):
            raise ValueError("analyst_ratings must be a dict")
        ar_sym = str(ar.get("symbol", "")).strip().upper()
        if ar_sym and ar_sym != sym_up:
            raise ValueError(f"Cross-stock analyst_ratings leak blocked: expected {sym_up}, got {ar_sym}")
        tagged_ar = dict(ar)
        tagged_ar["symbol"] = sym_up
        out["analyst_ratings"] = tagged_ar

    if "option_id_meta" in raw and raw["option_id_meta"] is not None:
        om = raw["option_id_meta"]
        if not isinstance(om, dict):
            raise ValueError("option_id_meta must be a dict")
        clean_om: dict[str, Any] = {}
        for oid, meta in om.items():
            if isinstance(meta, dict):
                m_sym = str(meta.get("symbol", "")).strip().upper()
                if m_sym and m_sym != sym_up:
                    raise ValueError(
                        f"Cross-stock option_id_meta leak blocked for {oid}: expected {sym_up}, got {m_sym}"
                    )
                clean_om[str(oid)] = dict(meta)
            elif isinstance(meta, (list, tuple)):
                clean_om[str(oid)] = list(meta)
            else:
                raise ValueError(f"Invalid option_id_meta entry for {oid}")
        out["option_id_meta"] = clean_om

    return out


class SymbolIsolatedStaticCache:
    """Symbol-isolated, date-sealed JSON static cache (`<SYM>_<YYYY-MM-DD>.json`)."""

    def __init__(self, cache_dir: str | Path) -> None:
        self.cache_dir = Path(cache_dir)

    def cache_path(self, symbol: str, trading_date: str) -> Path:
        sym = normalize_symbol(symbol)
        td = normalize_trading_date(trading_date)
        return self.cache_dir / f"{sym}_{td}.json"

    @staticmethod
    def filter_static_fields(raw_data: dict[str, Any]) -> dict[str, Any]:
        """Extracts only allowlisted static keys (dropping None and any live keys)."""
        if not isinstance(raw_data, dict):
            return {}
        return {
            k: v
            for k, v in raw_data.items()
            if k in ALLOWED_STATIC_KEYS and v is not None
        }

    def save(self, symbol: str, trading_date: str, static_data: dict[str, Any]) -> Path:
        sym = normalize_symbol(symbol)
        td = normalize_trading_date(trading_date)
        clean_data = _validate_and_sanitize_static_data(sym, static_data)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        dest = self.cache_path(sym, td)
        envelope = {
            "_schema": SCHEMA_VERSION,
            "_symbol": sym,
            "_date": td,
            "_saved_at": datetime.now(timezone.utc).isoformat(),
            "data": clean_data,
        }
        tmp = dest.with_suffix(f".tmp.{os.getpid()}")
        tmp.write_text(json.dumps(envelope, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, dest)
        return dest

    def merge_save(self, symbol: str, trading_date: str, partial_static_data: dict[str, Any]) -> Path:
        sym = normalize_symbol(symbol)
        td = normalize_trading_date(trading_date)
        new_clean = _validate_and_sanitize_static_data(sym, partial_static_data)
        existing = self.load(sym, td) or {}
        merged = {**existing, **new_clean}
        return self.save(sym, td, merged)

    def load(self, symbol: str, trading_date: str) -> dict[str, Any] | None:
        try:
            sym = normalize_symbol(symbol)
            td = normalize_trading_date(trading_date)
        except ValueError:
            return None
        path = self.cache_path(sym, td)
        if not path.exists():
            return None
        try:
            envelope = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(envelope, dict):
            return None
        if envelope.get("_schema") != SCHEMA_VERSION:
            return None
        if str(envelope.get("_symbol", "")).upper() != sym:
            return None
        if str(envelope.get("_date", "")) != td:
            return None
        raw_data = envelope.get("data")
        if not isinstance(raw_data, dict):
            return None
        try:
            validated = _validate_and_sanitize_static_data(sym, raw_data)
        except ValueError:
            return None
        return copy.deepcopy(validated)

    def invalidate(self, symbol: str, trading_date: str) -> bool:
        try:
            path = self.cache_path(symbol, trading_date)
        except ValueError:
            return False
        if path.exists():
            path.unlink()
            return True
        return False

    def prune_stale_dates(self, keep_date: str) -> int:
        td = normalize_trading_date(keep_date)
        if not self.cache_dir.exists():
            return 0
        removed = 0
        for p in self.cache_dir.glob("*_????-??-??.json"):
            if not p.name.endswith(f"_{td}.json"):
                try:
                    p.unlink()
                    removed += 1
                except OSError:
                    pass
        return removed
