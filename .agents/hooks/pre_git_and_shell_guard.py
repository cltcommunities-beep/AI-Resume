#!/usr/bin/env python3
"""PreToolUse Hook: Enforces Global Rule 0 (no automatic git commit/push) & blocks destructive shell commands."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

HOOKS_DIR = Path(__file__).resolve().parent
if str(HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(HOOKS_DIR))

from hook_contracts import HookDecision, emit_json, extract_tool_args, read_hook_stdin

_DESTRUCTIVE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "Force-push to main/master is blocked by workspace safety policy.",
        re.compile(r"\bgit\b[^\n]*\bpush\b[^\n]*(?:--force\b|-f\b)[^\n]*\b(?:main|master)\b", re.IGNORECASE),
    ),
    (
        "Destructive recursive root/home delete (`rm -rf /` or `~`) is strictly blocked.",
        re.compile(r"\brm\s+-[^\s]*r[^\s]*f[^\s]*\s+(?:/\s*$|/\s|~(?:/|\s|$))", re.IGNORECASE),
    ),
    (
        "Hard git reset (`git reset --hard`) requires manual shell execution outside automated agent commands.",
        re.compile(r"\bgit\b[^\n]*\breset\s+--hard\b", re.IGNORECASE),
    ),
)

_GIT_WRITE_RE = re.compile(r"\bgit\b(?:\s+-[A-Za-z]\s+\S+)*\s+(?:commit|push)\b", re.IGNORECASE)


class GitAndShellSafetyGuard:
    """Implements PreToolGuardProtocol for `run_command`."""

    def evaluate(self, payload: dict[str, Any]) -> HookDecision:
        _, args = extract_tool_args(payload)
        cmd = str(args.get("CommandLine") or args.get("command_line") or args.get("command") or "")
        if not cmd:
            return HookDecision("allow")

        for reason, pat in _DESTRUCTIVE_PATTERNS:
            if pat.search(cmd):
                return HookDecision("deny", reason)

        if _GIT_WRITE_RE.search(cmd):
            return HookDecision(
                "force_ask",
                "Global Rule 0: `git commit` and `git push` require Swami's explicit manual Run confirmation.",
            )

        return HookDecision("allow")


def main() -> int:
    decision = GitAndShellSafetyGuard().evaluate(read_hook_stdin())
    emit_json(decision.to_json_dict())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
