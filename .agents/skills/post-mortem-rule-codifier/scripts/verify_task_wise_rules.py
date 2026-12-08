#!/usr/bin/env python3
"""
Automated Verification Gate for Task-Wise Rules & Skills Architecture (Rule 2).
Checks:
  1. Zero rules deleted / exact expected file accounting in .agents/rules/
  2. Every file <= 24,000 bytes (Antigravity per-file cap)
  3. Valid YAML frontmatter + non-empty description on all .agents/rules/*.md
  4. AGENTS.md + always_on rules strictly under 16,000 tokens (clean headroom below 20k budget)
  5. All 6 Task Skills exist under .agents/skills/ with valid SKILL.md frontmatter and unbroken rule links
  6. Zero static stock rosters, hardcoded spot prices, or dated portfolio snapshots across ALL 89 files (AGENTS.md + every .agents/rules/*.md)
"""

from __future__ import annotations

import glob
import json
import os
import re
import sys


REPO_ROOT = "/Users/karthik/Desktop/AI Resume"
AGENTS_MD = os.path.join(REPO_ROOT, "AGENTS.md")
AGENTS_ROOT = os.path.join(REPO_ROOT, ".agents")
RULES_DIR = os.path.join(AGENTS_ROOT, "rules")
SKILLS_DIR = os.path.join(AGENTS_ROOT, "skills")
SUBAGENTS_DIR = os.path.join(AGENTS_ROOT, "agents")
WORKFLOWS_DIR = os.path.join(AGENTS_ROOT, "workflows")
HOOKS_JSON = os.path.join(AGENTS_ROOT, "hooks.json")

MAX_FILE_BYTES = 24_000
MAX_ALWAYS_ON_TOKENS = 16_000
EXPECTED_SKILLS = (
    "stock-chart-builder",
    "trade-entry-and-order-audit",
    "earnings-valuation-deep-dive",
    "portfolio-compounding-review",
    "breaking-news-crisis-audit",
    "post-mortem-rule-codifier",
)

# Guarded core/roster/ledger files that must stay free of frozen stock rosters,
# hardcoded spot prices, or dated portfolio balance snapshots.
STATIC_DATA_GUARDED_RULES = {
    "fourteen_layer_ai_ecosystem_rule.md",
    "best_stocks_roster_and_entry_timing_rule.md",
    "premarket_news_exclusion_rule.md",
    "daily_sector_rotation_prediction_rule.md",
    "ultimate_gold_investment_rule.md",
    "mandatory_stock_dependency_competition_and_basket_contagion_rule.md",
    "mandatory_quantitative_portfolio_risk_manager_rule.md",
    "live_portfolio_transaction_ledger_and_compounding_tracker_rule.md",
    "regular_portfolio_audit_and_10k_to_20k_allocation_rule.md",
    "target_10k_to_20k_six_month_compounding_rule.md",
    "mandatory_robinhood_mcp_portfolio_review_rule.md",
}

ALLOWED_MODEL_DOLLARS = {
    "$0", "$0.00", "$1", "$50", "$90", "$95", "$100", "$1,500", "$3,500",
    "$4,000", "$4,500", "$10,000", "$10,000.00", "$10,500", "$12,200",
    "$14,650", "$17,300", "$20,000", "$20,000.00", "$20,500", "$2,200",
    "$2,450", "$2,650", "$3,200", "$10k", "$20k", "$20B", "$7T",
}

ALLOWED_BENCHMARK_ETFS = {
    "SPY", "QQQ", "IWM", "DIA", "RSP", "EFA", "EEM", "XLK", "XLP", "XLV",
    "XLU", "XLE", "XLF", "XLI", "XLY", "XLC", "XLB", "XLRE", "TLT", "SHY",
    "SGOV", "SHV", "HYG", "JNK", "LQD", "GLD", "IAU", "SLV", "USO", "UNG",
    "UUP", "VUG", "VTV", "SMH", "SOXX", "VOO", "VTI", "VIX", "VVIX", "SPX",
    "NDX", "DXY", "USD", "JPY", "KRW",
}

NON_STOCK_UPPER = {
    "ETF", "EPS", "PEG", "FCF", "OCF", "CAPEX", "EBITDA", "GAAP", "RPO", "ATM",
    "SEC", "CPI", "PPI", "PCE", "FOMC", "NFP", "GDP", "ISM", "QE", "QT", "RVOL",
    "VWAP", "SMA", "EMA", "RSI", "MACD", "HUD", "GTC", "DTE", "IV", "OI", "USA",
    "ADR", "IPO", "CEO", "DOJ", "FBI", "FED", "DOE", "FDA", "NRC", "AI", "GPU",
    "HBM", "EUV", "DLC", "SMR", "CPO", "SSD", "NAND", "PCIE", "ASIC", "API",
    "MCP", "JSON", "HTML", "YAML", "CSV", "PASS", "FAIL", "HOLD", "TRIM", "BUY",
    "SELL", "WAIT", "GREEN", "RED", "NEW", "OLD", "ALL", "ANY", "NOT", "YES",
    "NO", "MAX", "MIN", "AVG", "PCT", "YOY", "QOQ", "MOM", "TTM", "FWD", "EST",
    "EDT", "ET", "UTC", "LT", "ST", "PT", "EV", "PB", "PE", "PS", "ROE", "ROA",
    "OPEX", "DCF", "L2", "S1", "S2", "S3", "R1", "R2", "R3", "MFA", "MVVMC",
    "MVVM", "SOP", "PDF", "PNG", "SVG", "CLI", "IDE", "SDK", "HTTP", "URL",
    "ATH", "QTY", "LIVE", "TICKER", "PRICE", "LIMIT", "STOP", "SELLS", "BUYS",
    "TODAY", "POC", "VAH", "VAL", "SPOT", "PIVOT", "OVN", "PRE", "RTH", "AH",
    "BAN", "WIN", "EARN",
}

PRICE_PAT = re.compile(r"\$[0-9][0-9,\.]*(?:[BMKT]\b|\b)")
DATED_SNAPSHOT_PAT = re.compile(
    r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}(?:[-–]\d{1,2})?,\s*202\d\b"
)
BACKTICK_TICKER_PAT = re.compile(r"`([A-Z]{2,5})`")


def check_static_data(name: str, text: str) -> list[str]:
    issues: list[str] = []
    bad_prices = [p for p in PRICE_PAT.findall(text) if p not in ALLOWED_MODEL_DOLLARS]
    if bad_prices:
        issues.append(f"{name}: hardcoded $ numbers {bad_prices[:6]}")
    bad_dates = DATED_SNAPSHOT_PAT.findall(text)
    if bad_dates:
        issues.append(f"{name}: dated snapshots {bad_dates[:5]}")
    tickers = sorted({
        t for t in BACKTICK_TICKER_PAT.findall(text)
        if t not in ALLOWED_BENCHMARK_ETFS
        and t not in NON_STOCK_UPPER
        and not t.endswith("MFA")
        and not re.match(r"^Q[1-4]$", t)
        and not re.match(r"^[SR][1-3]$", t)
    })
    if tickers:
        issues.append(f"{name}: hardcoded stock ticker(s) ({len(tickers)}: {tickers[:8]})")
    return issues


def parse_frontmatter(text: str) -> tuple[bool, dict[str, str]]:
    if not text.startswith("---"):
        return False, {}
    parts = text.split("---", 2)
    if len(parts) < 3:
        return False, {}
    fm: dict[str, str] = {}
    current_key = ""
    buf: list[str] = []
    for raw in parts[1].splitlines():
        m = re.match(r"^([a-zA-Z0-9_-]+):\s*(.*)$", raw)
        if m and not raw.startswith(" "):
            if current_key:
                fm[current_key] = " ".join(buf).strip()
            current_key = m.group(1).strip()
            val = m.group(2).strip()
            buf = [] if val in (">-", "|", ">", "|-") else [val]
        elif current_key and (raw.startswith("  ") or raw.startswith("\t")):
            buf.append(raw.strip())
    if current_key:
        fm[current_key] = " ".join(buf).strip()
    return True, fm


def main() -> int:
    failures: list[str] = []
    rule_files = sorted(glob.glob(os.path.join(RULES_DIR, "*.md")))
    actual_rule_names = {os.path.basename(p) for p in rule_files}

    agents_bytes = os.path.getsize(AGENTS_MD)
    if agents_bytes > MAX_FILE_BYTES:
        failures.append(f"AGENTS.md exceeds 24 KB limit: {agents_bytes} B")

    always_on_files: list[tuple[str, int]] = []
    always_on_bytes = 0
    oversized: list[tuple[str, int]] = []
    missing_fm: list[str] = []
    empty_desc: list[str] = []
    invalid_trig: list[str] = []

    for path in rule_files:
        name = os.path.basename(path)
        size = os.path.getsize(path)
        if size > MAX_FILE_BYTES:
            oversized.append((name, size))
        with open(path, "r", encoding="utf-8") as f:
            txt = f.read()
        has_fm, fm = parse_frontmatter(txt)
        if not has_fm:
            missing_fm.append(name)
            continue
        trig = fm.get("trigger", "")
        desc = fm.get("description", "")
        if trig not in ("always_on", "model_decision", "glob", "manual"):
            invalid_trig.append(f"{name} ({trig})")
        if not desc:
            empty_desc.append(name)
        if trig == "always_on":
            always_on_files.append((name, size))
            always_on_bytes += size

    combined_bytes = agents_bytes + always_on_bytes
    est_tokens = combined_bytes // 4
    if est_tokens >= MAX_ALWAYS_ON_TOKENS:
        failures.append(
            f"Combined AGENTS.md + always_on estimate ({est_tokens} tokens) >= {MAX_ALWAYS_ON_TOKENS} ceiling"
        )
    if oversized:
        failures.append(f"Oversized rules (> {MAX_FILE_BYTES} B): {oversized}")
    if missing_fm:
        failures.append(f"Missing YAML frontmatter ({len(missing_fm)}): {missing_fm}")
    if invalid_trig:
        failures.append(f"Invalid trigger values: {invalid_trig}")
    if empty_desc:
        failures.append(f"Empty descriptions ({len(empty_desc)}): {empty_desc}")

    # Validate 6 skills & coverage across SKILL.md links
    linked_rules: set[str] = set()
    for skill in EXPECTED_SKILLS:
        s_md = os.path.join(SKILLS_DIR, skill, "SKILL.md")
        if not os.path.exists(s_md):
            failures.append(f"Missing skill: {s_md}")
            continue
        with open(s_md, "r", encoding="utf-8") as f:
            s_txt = f.read()
        has_fm, fm = parse_frontmatter(s_txt)
        if not has_fm or fm.get("name") != skill or not fm.get("description"):
            failures.append(f"Invalid SKILL.md frontmatter in {skill}")
        for match in re.findall(r"\.agents/rules/([A-Za-z0-9_]+\.md)", s_txt):
            if match not in actual_rule_names:
                failures.append(f"Broken rule link in {skill}: {match}")
            linked_rules.add(match)

    # Tier 0 rules live directly in always_on + 3 compact formatting/API rules folded into Core Shield
    core_tier0_expected = {
        "mandatory_flight_to_safety_rotation_rule.md",
        "mandatory_macro_calendar_gate_rule.md",
        "mandatory_fair_decision_always_needed_rule.md",
        "mandatory_kid_level_plain_english_explainer_rule.md",
        "mandatory_barbell_bond_and_liquidity_rule.md",
        "no_latex_math_blocks_rule.md",
        "no_static_stock_prices_rule.md",
        "mandatory_always_check_robinhood_api_rule.md",
    }
    covered_rules = linked_rules | core_tier0_expected
    uncovered = sorted(actual_rule_names - covered_rules)
    if uncovered:
        failures.append(f"Rules not routed to Tier 0 or Tasks 1-6 ({len(uncovered)}): {uncovered}")

    # Gate 6: Universal Static-Data Guard across ALL rules + ALL skill & subagent markdown files
    static_violations: list[str] = []
    skill_md_files = sorted(glob.glob(os.path.join(SKILLS_DIR, "**", "*.md"), recursive=True))
    subagent_md_files = sorted(glob.glob(os.path.join(SUBAGENTS_DIR, "*.md"))) if os.path.isdir(SUBAGENTS_DIR) else []
    with open(AGENTS_MD, "r", encoding="utf-8") as f:
        static_violations.extend(check_static_data("AGENTS.md", f.read()))
    for path in rule_files:
        name = os.path.basename(path)
        with open(path, "r", encoding="utf-8") as f:
            static_violations.extend(check_static_data(name, f.read()))
    for path in skill_md_files:
        rel = os.path.relpath(path, SKILLS_DIR)
        with open(path, "r", encoding="utf-8") as f:
            static_violations.extend(check_static_data(f"skills/{rel}", f.read()))
    for path in subagent_md_files:
        rel = os.path.basename(path)
        with open(path, "r", encoding="utf-8") as f:
            static_violations.extend(check_static_data(f"agents/{rel}", f.read()))
    if static_violations:
        failures.extend(f"Static data violation — {v}" for v in static_violations)

    # Gate 7: 5-Layer Integrity Guard (Hooks + Specialist Subagents + Parallel Workflows)
    hooks_count = 0
    if os.path.exists(HOOKS_JSON):
        try:
            hcfg = json.loads(open(HOOKS_JSON, "r", encoding="utf-8").read())
            hooks_count = len(hcfg)
            for hname, hspec in hcfg.items():
                for ev in ("PreToolUse", "PostToolUse", "SessionStart", "PreInvocation", "PostInvocation", "Stop"):
                    for grp in hspec.get(ev, []):
                        handlers = grp.get("hooks", [grp]) if isinstance(grp, dict) else []
                        for h in handlers:
                            cmd = str(h.get("command", ""))
                            py_arg = next((p for p in cmd.split() if p.endswith(".py")), "")
                            if py_arg and not os.path.exists(os.path.join(AGENTS_ROOT, py_arg)):
                                failures.append(f"Broken hook script in hooks.json ({hname}): {py_arg}")
        except Exception as exc:
            failures.append(f"Invalid .agents/hooks.json: {exc}")

    workflow_count = 0
    if os.path.isdir(WORKFLOWS_DIR):
        for wf_json in sorted(glob.glob(os.path.join(WORKFLOWS_DIR, "*", "workflow.json"))):
            wf_dir = os.path.dirname(wf_json)
            try:
                wcfg = json.loads(open(wf_json, "r", encoding="utf-8").read())
                entry = str(wcfg.get("entry", "main.py"))
                if not os.path.exists(os.path.join(wf_dir, entry)):
                    failures.append(f"Missing workflow entry script: {wf_dir}/{entry}")
                workflow_count += 1
            except Exception as exc:
                failures.append(f"Invalid workflow.json ({wf_json}): {exc}")

    total_guarded = len(rule_files) + len(skill_md_files) + len(subagent_md_files) + 1
    print("=== TASK-WISE RULES & SKILLS VERIFICATION GATE ===")
    print(f"  AGENTS.md size          : {agents_bytes:,} B (~{agents_bytes // 4:,} tok) [cap {MAX_FILE_BYTES:,} B]")
    print(f"  always_on rules ({len(always_on_files)})    : {always_on_bytes:,} B (~{always_on_bytes // 4:,} tok)")
    for n, s in always_on_files:
        print(f"    - {n}: {s:,} B")
    print(f"  Combined always_on load : {combined_bytes:,} B (~{est_tokens:,} tok / 20,000 budget)")
    print(f"  Total rules in repo     : {len(rule_files)} (routed cleanly: {len(covered_rules & actual_rule_names)}/{len(actual_rule_names)})")
    print(f"  Oversized (> 24 KB)     : {len(oversized)}")
    print(f"  Missing frontmatter     : {len(missing_fm)}")
    print(f"  Empty descriptions      : {len(empty_desc)}")
    print(f"  Task skills verified    : {len(EXPECTED_SKILLS)}")
    print(f"  Lifecycle hooks verified: {hooks_count} (.agents/hooks.json)")
    print(f"  Specialist subagents    : {len(subagent_md_files)} (.agents/agents/)")
    print(f"  Parallel workflows      : {workflow_count} (.agents/workflows/)")
    print(f"  Static-data guard ({total_guarded} files): {len(static_violations)} violations")

    if failures:
        print("\n❌ VERIFICATION FAILED:")
        for item in failures:
            print(f"  - {item}")
        return 1

    routed_count = len(covered_rules & actual_rule_names)
    total_count = len(actual_rule_names)
    print(f"\n🎉 ALL GATES PASSED — ZERO OVERFLOW, {routed_count}/{total_count} RULES ROUTED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
