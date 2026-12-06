---
trigger: model_decision
description: Use during 8:15 AM EST pre-market high-gainer news scans to exclude existing core portfolio holdings from speculative chase alerts.
---

# PRE-MARKET NEWS SCANNER EXCLUSION RULE

## Directive
When executing the daily 8:15 AM ET Pre-Market High-Surging News Scanner, the assistant and background scripts MUST EXCLUDE all **currently held portfolio positions** pulled LIVE via Robinhood MCP (`get_equity_positions` across Account `••••3782` and Account `••••6246`) — NEVER rely on a hardcoded static ticker list.

## Purpose
The Pre-Market News Scanner is dedicated exclusively to discovering NEW external high-surging stocks across the broader market gapping >10% with >1M pre-market volume on fresh corporate news catalysts (SEC 8-K filings, FDA approvals, contract wins).

## Implementation
1. Dynamically fetch the live exclusion set of current portfolio ticker symbols via Robinhood MCP `get_equity_positions` at scan time.
2. Filter out any pre-market gapper matching a ticker in the live portfolio exclusion set.
3. Deliver pre-market alerts ONLY for newly discovered external stocks.
