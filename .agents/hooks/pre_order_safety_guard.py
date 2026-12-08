#!/usr/bin/env python3
"""PreToolUse Hook: Enforces Trading Capital Shields on Robinhood MCP Order Tools.

1. Hard-DENY market orders (limit-only discipline).
2. Hard-DENY new buy orders inside the 9:30 AM - 9:45 AM ET Opening Trap Ban (weekdays).
3. Force explicit manual confirmation (`force_ask`) on ALL order placements, cancellations, and option exercises.
4. Always allow read-only Robinhood MCP queries (`get_*`, `search`, etc.).
"""

from __future__ import annotations

import sys
from datetime import datetime, time
from pathlib import Path
from typing import Any

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore[assignment]

HOOKS_DIR = Path(__file__).resolve().parent
if str(HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(HOOKS_DIR))

from hook_contracts import HookDecision, emit_json, extract_tool_args, read_hook_stdin

_ET = ZoneInfo("America/New_York") if ZoneInfo else None
_OPEN_TRAP_START = time(9, 30)
_OPEN_TRAP_END = time(9, 45)

_PLACE_ORDER_TOOLS: frozenset[str] = frozenset(
    {
        "place_equity_order",
        "place_option_order",
        "place_crypto_order",
        "place_advanced_order",
        "exercise_option",
    }
)

_CANCEL_ORDER_TOOLS: frozenset[str] = frozenset(
    {
        "cancel_equity_order",
        "cancel_option_order",
        "cancel_crypto_order",
        "cancel_advanced_order",
        "cancel_option_exercise",
    }
)


class BrokerOrderSafetyGuard:
    """Implements PreToolGuardProtocol for Robinhood MCP order execution tools."""

    def __init__(self, now_et: datetime | None = None) -> None:
        self._now_et = now_et

    def _current_et(self) -> datetime:
        if self._now_et is not None:
            return self._now_et
        return datetime.now(_ET) if _ET else datetime.now()

    def evaluate(self, payload: dict[str, Any]) -> HookDecision:
        _, args = extract_tool_args(payload)
        mcp_tool = str(args.get("ToolName") or args.get("tool_name") or "").strip().lower()
        mcp_args = args.get("Arguments") if isinstance(args.get("Arguments"), dict) else {}

        if mcp_tool in _PLACE_ORDER_TOOLS:
            order_type = str(mcp_args.get("type") or mcp_args.get("order_type") or "").strip().lower()
            side = str(mcp_args.get("side") or "").strip().lower()

            # 1. Limit-Only Discipline: Market orders are strictly prohibited
            if order_type == "market":
                return HookDecision(
                    "deny",
                    "4-Point Pre-Buy Discipline: Market orders are strictly prohibited — use limit orders only.",
                )

            # 2. Strict 9:30 AM - 9:45 AM ET Opening Trap Ban on new buys
            now_et = self._current_et()
            if (
                side == "buy"
                and now_et.weekday() < 5
                and _OPEN_TRAP_START <= now_et.time() < _OPEN_TRAP_END
            ):
                return HookDecision(
                    "deny",
                    "Clock Discipline Violation: New buy orders are strictly banned during the 9:30–9:45 AM ET Opening Trap window.",
                )

            sym = str(mcp_args.get("symbol") or "").upper()
            px = mcp_args.get("price") or mcp_args.get("limit_price") or "specified price"
            return HookDecision(
                "force_ask",
                f"Live brokerage order ({mcp_tool} {side.upper()} {sym} @ {px}) requires Swami's explicit confirmation.",
            )

        if mcp_tool in _CANCEL_ORDER_TOOLS:
            return HookDecision(
                "force_ask",
                f"Live brokerage cancellation ({mcp_tool}) requires Swami's explicit confirmation.",
            )

        return HookDecision("allow")


def main() -> int:
    decision = BrokerOrderSafetyGuard().evaluate(read_hook_stdin())
    emit_json(decision.to_json_dict())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
