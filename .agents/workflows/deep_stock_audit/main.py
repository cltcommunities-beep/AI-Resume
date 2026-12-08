"""Dynamic Workflow: Parallel 3-Angle Deep Stock Audit (News + SEC Solvency + Live Technicals/L2)."""

import json
from pathlib import Path

root = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()
sym = str(args.get("symbol", "")).strip().upper()
if not sym:
    raise ValueError("Missing required workflow arg: symbol")

news_spec = (root / ".agents/agents/news_crisis_auditor.md").read_text(encoding="utf-8")
sec_spec = (root / ".agents/agents/sec_solvency_auditor.md").read_text(encoding="utf-8")

tasks = [
    (
        f"{sym} News & Crisis Auditor",
        f"{news_spec}\n\nTarget ticker: {sym}. Execute all 3 orthogonal web searches now and return strict JSON.",
        {
            "type": "object",
            "properties": {
                "symbol": {"type": "string"},
                "primary_catalyst": {"type": "string"},
                "severity": {"type": "string"},
                "scandal_freeze_active": {"type": "boolean"},
                "freeze_reason": {"type": "string"},
                "hq_geopolitical_note": {"type": "string"},
                "peer_contagion": {"type": "array", "items": {"type": "string"}},
                "historical_analog": {"type": "string"},
                "upcoming_micro_catalysts": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["symbol", "primary_catalyst", "severity", "scandal_freeze_active"],
        },
    ),
    (
        f"{sym} SEC Solvency Auditor",
        f"{sec_spec}\n\nTarget ticker: {sym}. Pull live Robinhood MCP fundamentals/financials/earnings + latest 10-Q figures and return strict health_context JSON.",
        {
            "type": "object",
            "properties": {
                "symbol": {"type": "string"},
                "period_label": {"type": "string"},
                "operating_income": {"type": ["number", "null"]},
                "interest_expense": {"type": ["number", "null"]},
                "cash_and_securities": {"type": ["number", "null"]},
                "total_debt": {"type": ["number", "null"]},
                "revenue_yoy_pct": {"type": ["number", "null"]},
                "buybacks_or_dilution": {"type": "string"},
                "governance_override": {"type": "boolean"},
                "governance_note": {"type": "string"},
                "engine_verdict": {"type": "string"},
                "plain_english_tug_of_war": {"type": "string"},
            },
            "required": ["symbol", "engine_verdict", "plain_english_tug_of_war"],
        },
    ),
    (
        f"{sym} Live Tape & L2 Auditor",
        f"""Audit live Robinhood MCP market tape for {sym} right now:
1. Pull get_equity_quotes, get_equity_price_book, get_equity_fundamentals, and daily historicals for {sym}.
2. Identify Live Price vs Wall St Market Value (Market Cap / Shares Outstanding), 20/50/200-SMA posture, RVOL pace, and top real L2 Bid floors (S1/S2/S3) and Ask walls (R1/R2).
3. Return strict JSON.""",
        {
            "type": "object",
            "properties": {
                "symbol": {"type": "string"},
                "live_price": {"type": "number"},
                "market_value": {"type": ["number", "null"]},
                "change_pct": {"type": "number"},
                "rvol_note": {"type": "string"},
                "sma_posture": {"type": "string"},
                "key_bid_floors": {"type": "array", "items": {"type": "string"}},
                "key_ask_walls": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["symbol", "live_price", "sma_posture"],
        },
    ),
]

phase(f"Parallel 3-Angle Audit for {sym}")
results = await parallel(
    tasks,
    lambda item: agent(prompt=item[1], schema=item[2], role=item[0], type_name="self"),
)

dossier = {
    "symbol": sym,
    "news_and_crisis": results[0],
    "sec_solvency_health": results[1],
    "live_tape_and_l2": results[2],
}
log(f"Completed 3-angle parallel audit for {sym}.")
print(json.dumps(dossier, indent=2))
