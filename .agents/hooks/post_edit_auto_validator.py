#!/usr/bin/env python3
"""PostToolUse Hook: Auto-runs verify_task_wise_rules.py whenever rules, skills, or AGENTS.md are modified.

Silent (`{}`) when all gates pass so normal edits stay fast & noise-free; alerts immediately if a violation occurs.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

HOOKS_DIR = Path(__file__).resolve().parent
REPO_ROOT = HOOKS_DIR.parent.parent
VALIDATOR_SCRIPT = (
    REPO_ROOT / ".agents/skills/post-mortem-rule-codifier/scripts/verify_task_wise_rules.py"
)

if str(HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(HOOKS_DIR))

from hook_contracts import emit_json, extract_tool_args, read_hook_stdin


def should_validate_path(path_str: str) -> bool:
    norm = (path_str or "").replace("\\", "/")
    if not norm.endswith(".md"):
        return False
    return (
        norm.endswith("/AGENTS.md")
        or "/.agents/rules/" in norm
        or "/.agents/skills/" in norm
    )


def evaluate_post_edit(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("error"):
        return {}
    _, args = extract_tool_args(payload)
    path_str = str(args.get("Path") or args.get("path") or "")
    if not should_validate_path(path_str) or not VALIDATOR_SCRIPT.exists():
        return {}

    proc = subprocess.run(
        [sys.executable, str(VALIDATOR_SCRIPT)],
        capture_output=True,
        text=True,
        timeout=12,
        check=False,
    )
    if proc.returncode == 0:
        return {}
    summary = (proc.stdout or proc.stderr or "Rule validation failed").strip()[-800:]
    return {
        "overwriteResult": (
            f"Edit applied to {path_str}, BUT automated PostToolUse rule guard FAILED "
            f"(verify_task_wise_rules.py exit {proc.returncode}):\n{summary}"
        )
    }


def main() -> int:
    emit_json(evaluate_post_edit(read_hook_stdin()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
