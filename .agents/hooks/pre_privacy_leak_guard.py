#!/usr/bin/env python3
"""PreToolUse Hook: Blocks unmasked Robinhood account numbers (868333782) & secret leaks on write_file / edit_file."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

HOOKS_DIR = Path(__file__).resolve().parent
if str(HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(HOOKS_DIR))

from hook_contracts import HookDecision, emit_json, extract_tool_args, read_hook_stdin

# Files that legitimately reference the unmasked account pattern as an API routing doc, validator regex, or test fixture
_ACCOUNT_MASK_ALLOWLIST_SUFFIXES: tuple[str, ...] = (
    "/AGENTS.md",
    "/validate_chart_contract.py",
    "/verify_task_wise_rules.py",
    "/pre_privacy_leak_guard.py",
    "/test_70_patterns.py",
    "/test_hooks.py",
    "/mandatory_zero_data_leak_and_privacy_isolation_rule.md",
    "/mandatory_fair_decision_always_needed_rule.md",
)

_UNMASKED_ACCOUNT_RE = re.compile(r"\b868333782\b")
_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Unmasked Bearer token detected", re.compile(r"Bearer\s+[A-Za-z0-9_\-\.]{16,}", re.IGNORECASE)),
    (
        "Hardcoded private API/secret key detected",
        re.compile(r"(?:api_key|secret_key|access_token|private_key)\s*[:=]\s*['\"][A-Za-z0-9_\-]{16,}['\"]", re.IGNORECASE),
    ),
)


def _extract_written_text(args: dict[str, Any]) -> str:
    chunks: list[str] = []
    for key in ("Content", "Replacement", "content", "replacement"):
        v = args.get(key)
        if isinstance(v, str) and v:
            chunks.append(v)
    edits = args.get("Edits") or args.get("edits")
    if isinstance(edits, list):
        for item in edits:
            if isinstance(item, dict):
                rep = item.get("Replacement") or item.get("replacement")
                if isinstance(rep, str) and rep:
                    chunks.append(rep)
    return "\n".join(chunks)


class PrivacyAndSecretGuard:
    """Implements PreToolGuardProtocol for `write_file` and `edit_file`."""

    def evaluate(self, payload: dict[str, Any]) -> HookDecision:
        _, args = extract_tool_args(payload)
        path_str = str(args.get("Path") or args.get("path") or "").replace("\\", "/")
        text = _extract_written_text(args)
        if not text:
            return HookDecision("allow")

        for label, pat in _SECRET_PATTERNS:
            if pat.search(text):
                return HookDecision("deny", f"Privacy Guard Blocked Write: {label} in {path_str or 'target file'}.")

        is_allowlisted = any(path_str.endswith(suf) for suf in _ACCOUNT_MASK_ALLOWLIST_SUFFIXES)
        if not is_allowlisted and _UNMASKED_ACCOUNT_RE.search(text):
            return HookDecision(
                "deny",
                f"Privacy Guard Blocked Write: Unmasked account number detected in {path_str or 'file'} — ALWAYS mask as ••••3782!",
            )

        return HookDecision("allow")


def main() -> int:
    decision = PrivacyAndSecretGuard().evaluate(read_hook_stdin())
    emit_json(decision.to_json_dict())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
