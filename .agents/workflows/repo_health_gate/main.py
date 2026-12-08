"""Dynamic Workflow: Parallel Repo Health Gate (Chart Tests + Hook Tests + Rule/Static Guard)."""

import json
import subprocess
import sys
from pathlib import Path

root = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()
verbose = bool(args.get("verbose", False))

checks = [
    (
        "chart_engine_tests",
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            str(root / ".agents/skills/stock-chart-builder/scripts/trading_chart_engine/tests"),
        ],
    ),
    (
        "lifecycle_hook_tests",
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            str(root / ".agents/hooks/tests"),
        ],
    ),
    (
        "task_wise_rules_guard",
        [
            sys.executable,
            str(root / ".agents/skills/post-mortem-rule-codifier/scripts/verify_task_wise_rules.py"),
        ],
    ),
]


async def run_check(item):
    name, cmd = item
    proc = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True, check=False)
    ok = proc.returncode == 0
    combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    tail = "\n".join(combined.splitlines()[-8:]) if combined else ""
    log(f"[{ 'PASS' if ok else 'FAIL' }] {name} (exit {proc.returncode})")
    return {
        "name": name,
        "passed": ok,
        "returncode": proc.returncode,
        "tail": tail if (verbose or not ok) else (tail.splitlines()[-1] if tail else "OK"),
    }


phase("Parallel Engineering Gates")
results = await parallel(checks, run_check)
all_ok = all(r["passed"] for r in results)

summary = {
    "all_passed": all_ok,
    "passed_count": sum(1 for r in results if r["passed"]),
    "total_count": len(results),
    "checks": results,
}
print(json.dumps(summary, indent=2))
if not all_ok:
    raise RuntimeError("One or more repo health gates failed!")
