"""Unit & subprocess JSON contract tests for all Antigravity Lifecycle Hooks (.agents/hooks.json)."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from datetime import datetime
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore[assignment]

HOOKS_DIR = Path(__file__).resolve().parents[1]
AGENTS_DIR = HOOKS_DIR.parent
if str(HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(HOOKS_DIR))

from post_edit_auto_validator import evaluate_post_edit, should_validate_path
from pre_git_and_shell_guard import GitAndShellSafetyGuard
from pre_order_safety_guard import BrokerOrderSafetyGuard
from pre_privacy_leak_guard import PrivacyAndSecretGuard

_ET = ZoneInfo("America/New_York") if ZoneInfo else None


def _run_hook_subprocess(script_name: str, payload: dict) -> dict:
    proc = subprocess.run(
        [sys.executable, str(HOOKS_DIR / script_name)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=str(AGENTS_DIR),
        timeout=10,
        check=True,
    )
    return json.loads(proc.stdout.strip())


class TestAntigravityLifecycleHooks(unittest.TestCase):
    def test_hooks_json_schema_and_script_paths_exist(self) -> None:
        cfg_path = AGENTS_DIR / "hooks.json"
        self.assertTrue(cfg_path.exists())
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(cfg), 4)
        for hook_name, spec in cfg.items():
            self.assertTrue(spec.get("enabled", True), f"Hook {hook_name} unexpectedly disabled")
            for ev in ("PreToolUse", "PostToolUse"):
                for grp in spec.get(ev, []):
                    self.assertIn("matcher", grp)
                    for h in grp.get("hooks", []):
                        cmd = h["command"]
                        parts = cmd.split()
                        rel_script = next((p for p in parts if p.endswith(".py")), "")
                        self.assertTrue(rel_script, f"Missing script in {hook_name}: {cmd}")
                        self.assertTrue((AGENTS_DIR / rel_script).exists(), f"Missing file {rel_script}")

    def test_git_and_shell_guard_force_ask_deny_and_allow(self) -> None:
        guard = GitAndShellSafetyGuard()
        # Safe read-only commands allowed
        self.assertEqual(
            guard.evaluate({"toolCall": {"name": "run_command", "args": {"CommandLine": "git status -s"}}}).decision,
            "allow",
        )
        # git commit / push MUST force_ask (Global Rule 0)
        self.assertEqual(
            guard.evaluate({"toolCall": {"name": "run_command", "args": {"CommandLine": "git commit -m 'test'"}}}).decision,
            "force_ask",
        )
        self.assertEqual(
            guard.evaluate({"toolCall": {"name": "run_command", "args": {"CommandLine": "git push origin main"}}}).decision,
            "force_ask",
        )
        # Force push to main & rm -rf / MUST hard deny
        self.assertEqual(
            guard.evaluate({"toolCall": {"name": "run_command", "args": {"CommandLine": "git push --force origin main"}}}).decision,
            "deny",
        )
        self.assertEqual(
            guard.evaluate({"toolCall": {"name": "run_command", "args": {"CommandLine": "rm -rf /"}}}).decision,
            "deny",
        )
        # Subprocess JSON check
        out = _run_hook_subprocess(
            "pre_git_and_shell_guard.py",
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "git push origin main"}}},
        )
        self.assertEqual(out["decision"], "force_ask")

    def test_broker_order_safety_guard(self) -> None:
        # Inside 9:30-9:45 AM ET weekday opening trap (Mon Dec 7, 2026 9:37 AM ET)
        trap_dt = datetime(2026, 12, 7, 9, 37, tzinfo=_ET)
        guard_trap = BrokerOrderSafetyGuard(now_et=trap_dt)
        # Market order -> hard deny
        d_mkt = guard_trap.evaluate(
            {
                "toolCall": {
                    "name": "call_mcp_tool",
                    "args": {"ToolName": "place_equity_order", "Arguments": {"symbol": "SPY", "side": "buy", "type": "market"}},
                }
            }
        )
        self.assertEqual(d_mkt.decision, "deny")
        # Limit buy during 9:30-9:45 AM -> hard deny
        d_open = guard_trap.evaluate(
            {
                "toolCall": {
                    "name": "call_mcp_tool",
                    "args": {"ToolName": "place_equity_order", "Arguments": {"symbol": "SPY", "side": "buy", "type": "limit", "price": "720"}},
                }
            }
        )
        self.assertEqual(d_open.decision, "deny")
        # Limit buy AFTER 9:45 AM -> force_ask
        safe_dt = datetime(2026, 12, 7, 10, 5, tzinfo=_ET)
        guard_safe = BrokerOrderSafetyGuard(now_et=safe_dt)
        d_lim = guard_safe.evaluate(
            {
                "toolCall": {
                    "name": "call_mcp_tool",
                    "args": {"ToolName": "place_equity_order", "Arguments": {"symbol": "SPY", "side": "buy", "type": "limit", "price": "720"}},
                }
            }
        )
        self.assertEqual(d_lim.decision, "force_ask")
        # Cancel order -> force_ask
        d_cxl = guard_safe.evaluate(
            {
                "toolCall": {
                    "name": "call_mcp_tool",
                    "args": {"ToolName": "cancel_equity_order", "Arguments": {"order_id": "abc"}},
                }
            }
        )
        self.assertEqual(d_cxl.decision, "force_ask")
        # Read-only MCP calls -> allow
        d_read = guard_trap.evaluate(
            {
                "toolCall": {
                    "name": "call_mcp_tool",
                    "args": {"ToolName": "get_equity_quotes", "Arguments": {"symbols": ["SPY"]}},
                }
            }
        )
        self.assertEqual(d_read.decision, "allow")

    def test_privacy_and_secret_guard(self) -> None:
        guard = PrivacyAndSecretGuard()
        # Masked account -> allow
        self.assertEqual(
            guard.evaluate({"toolCall": {"name": "write_file", "args": {"Path": "/tmp/chart.html", "Content": "Account ••••3782"}}}).decision,
            "allow",
        )
        # Unmasked account in chart HTML -> hard deny
        self.assertEqual(
            guard.evaluate({"toolCall": {"name": "write_file", "args": {"Path": "/tmp/chart.html", "Content": "Account 868333782"}}}).decision,
            "deny",
        )
        # Allowlisted AGENTS.md -> allow
        self.assertEqual(
            guard.evaluate({"toolCall": {"name": "edit_file", "args": {"Path": "/repo/AGENTS.md", "Replacement": "pass 868333782 to MCP"}}}).decision,
            "allow",
        )
        # Bearer token anywhere -> hard deny
        self.assertEqual(
            guard.evaluate({"toolCall": {"name": "write_file", "args": {"Path": "/repo/AGENTS.md", "Content": "Authorization: Bearer abcdef1234567890xyz"}}}).decision,
            "deny",
        )

    def test_post_edit_auto_validator(self) -> None:
        self.assertTrue(should_validate_path("/Users/karthik/Desktop/AI Resume/AGENTS.md"))
        self.assertTrue(should_validate_path("/Users/karthik/Desktop/AI Resume/.agents/rules/foo.md"))
        self.assertFalse(should_validate_path("/Users/karthik/Desktop/AI Resume/notes.py"))
        # Running against clean repo should return empty {}
        res = evaluate_post_edit(
            {"toolCall": {"name": "edit_file", "args": {"Path": "/Users/karthik/Desktop/AI Resume/AGENTS.md"}}}
        )
        self.assertEqual(res, {})


if __name__ == "__main__":
    unittest.main()
