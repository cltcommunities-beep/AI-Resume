"""Protocol-oriented shared contracts & I/O helpers for Antigravity Lifecycle Hooks (MVVMC Rule 4)."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class HookDecision:
    """Normalized PreToolUse decision payload conforming to Antigravity hooks.json spec."""

    decision: str  # "allow" | "deny" | "ask" | "force_ask"
    reason: str = ""

    def to_json_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"decision": self.decision}
        if self.reason:
            out["reason"] = self.reason
        return out


class PreToolGuardProtocol(Protocol):
    """Protocol implemented by every deterministic PreToolUse safety hook."""

    def evaluate(self, payload: dict[str, Any]) -> HookDecision:
        ...


def read_hook_stdin() -> dict[str, Any]:
    """Safely reads camelCase protojson hook input from stdin."""
    raw = sys.stdin.read().strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def emit_json(data: dict[str, Any]) -> None:
    """Writes strictly valid JSON response to stdout for Antigravity hook runner."""
    sys.stdout.write(json.dumps(data) + "\n")
    sys.stdout.flush()


def extract_tool_args(payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Extracts (tool_name, args_dict) from PreToolUse / PostToolUse hook payload."""
    tc = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    name = str(tc.get("name", "") or "").strip()
    args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
    return name, args
