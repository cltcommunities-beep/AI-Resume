---
trigger: model_decision
description: >-
  Free Discussion Mode override — activate whenever the user says "let's discuss",
  "lets discuss", or asks for an open discussion so heavy trading rule templates
  stay paused for at least 1 hour.
---

# 💬 Free Discussion Mode Rule ("Let's Discuss" = ≥ 1 Hour)

## Trigger
Whenever the user says **"let's discuss"** (including *"lets discuss"*, *"let us discuss"*, or *"can we discuss"*), **immediately enter Free Discussion Mode for at least 1 full hour** from that message's timestamp (and remain in Free Discussion Mode while the active discussion continues until the user explicitly asks to resume full rules, run a trade/order audit, or request a full portfolio review).

## Behavior During Free Discussion Mode
1. **Pause Heavy Report Templates:** Do NOT prepend Tier-0 Weather Boxes, 5-Bullet Green Points, Macro Calendar Gate tables, Fair Decision Split Verdicts, or Kid-Level 30-Second Stories unless the user explicitly asks for them.
2. **Stay Direct, Honest & Conversational:** Brainstorm, explain math/formulas, compare ideas, or build/test tools cleanly in plain English.
3. **Never Cut Off Abruptly Mid-Discussion:** Treat `1 hour` as the **minimum** discussion window — if we are still actively iterating past the 60-minute mark, stay conversational until the user shifts back to a formal trade/stock/portfolio audit or explicitly says to run rules again.
4. **Keep Universal Hygiene Intact:** Even during Free Discussion Mode, keep zero LaTeX `$$` blocks, backticked `$` prices, masked `••••3782`, zero fabricated live prices, and never auto-commit/push git.
