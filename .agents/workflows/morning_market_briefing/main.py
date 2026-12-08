"""Dynamic Workflow: Parallel Daily SPY Morning Briefing Pipeline."""

import json
from pathlib import Path

root = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()
focus = [str(t).upper() for t in (args.get("focus_tickers") or [])]
focus_note = f"Priority tickers to highlight: {', '.join(focus)}." if focus else "Focus on top live holdings."

portfolio_spec = (root / ".agents/agents/portfolio_risk_auditor.md").read_text(encoding="utf-8")
news_spec = (root / ".agents/agents/news_crisis_auditor.md").read_text(encoding="utf-8")

tasks = [
    (
        "Macro Weather & Calendar",
        f"""Fetch live US market macro weather right now:
1. Pull live Robinhood MCP quotes for SPY, QQQ, XLK, XLP, TLT, SHY, SGOV, HYG, GLD, USO and live VIX via get_index_quotes.
2. Run live web searches for today's 10Y Treasury yield, BOTH Kalshi (Robinhood Prediction Markets) AND CME FedWatch meeting-by-meeting FOMC odds (next meeting + forward 2-3 meetings, checking agreement vs. divergence and priced-in baseline vs. surprise risk), and the 72h / 14d US economic calendar (FOMC, CPI, PPI, NFP, Retail Sales).
3. Return structured JSON summarizing Weather Light, Drop Risk %, active Bond/Fed regime, Kalshi vs. CME FedWatch odds, and next 3 macro events.""",
        {
            "type": "object",
            "properties": {
                "weather_light": {"type": "string"},
                "drop_risk_pct": {"type": "number"},
                "ten_year_yield": {"type": "string"},
                "vix": {"type": "number"},
                "xlp_minus_xlk_pct": {"type": "number"},
                "kalshi_fomc_odds": {"type": "string"},
                "cme_fedwatch_odds": {"type": "string"},
                "rate_odds_agreement_or_divergence": {"type": "string"},
                "next_events": {"type": "array", "items": {"type": "object"}},
                "summary": {"type": "string"},
            },
            "required": ["weather_light", "kalshi_fomc_odds", "cme_fedwatch_odds", "summary"],
        },
    ),
    (
        "Portfolio Risk Auditor",
        f"{portfolio_spec}\n\nExecute this read-only audit right now for Account ••••3782. {focus_note}",
        {
            "type": "object",
            "properties": {
                "account_masked": {"type": "string"},
                "total_value": {"type": "number"},
                "cash": {"type": "number"},
                "buying_power": {"type": "number"},
                "safe_shield_pct": {"type": "number"},
                "cap_breaches_over_15pct": {"type": "array", "items": {"type": "object"}},
                "open_order_risks": {"type": "array", "items": {"type": "object"}},
                "top_priority_action": {"type": "string"},
            },
            "required": ["account_masked", "top_priority_action"],
        },
    ),
    (
        "Breaking Market News",
        f"{news_spec}\n\nRun a broad US market & tech/semiconductor breaking-news scan for today. {focus_note}",
        {
            "type": "object",
            "properties": {
                "symbol": {"type": "string"},
                "primary_catalyst": {"type": "string"},
                "severity": {"type": "string"},
                "scandal_freeze_active": {"type": "boolean"},
                "peer_contagion": {"type": "array", "items": {"type": "string"}},
                "upcoming_micro_catalysts": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["primary_catalyst", "severity"],
        },
    ),
]

phase("Parallel Morning Intelligence Fan-Out")
results = await parallel(
    tasks,
    lambda item: agent(prompt=item[1], schema=item[2], role=item[0], type_name="self"),
)

briefing = {
    "macro_weather": results[0],
    "portfolio_risk": results[1],
    "breaking_news": results[2],
}
log("Morning briefing parallel fan-out complete.")
print(json.dumps(briefing, indent=2))
