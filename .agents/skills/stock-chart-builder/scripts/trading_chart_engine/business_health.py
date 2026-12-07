"""Business Health X-Ray & 3-Color Business Engine Tag Evaluator (MVVMC Module).

Computes dynamically from live Robinhood fundamentals, quarterly financials, earnings
results, and optional 10-Q health_context (zero hardcoded ticker rosters or static data):
  - Valuation Strip: EPS, P/E, PEG (auto N/A on net loss), P/S (TTM & Run-Rate), EV/Sales
  - 3-Color Business Engine Tag (Row 2 pill):
      * Broad Market ETF — Macro & Breadth Driven (when is_market=True)
      * Governance / Filing Override (when active NT 10-Q / accounting / subpoena freeze)
      * Cash Fortress (strong operating profit, high interest coverage, net cash / healthy net income)
      * Debt Fighting Profit — Long-Term Caution (strong demand/op profit dragged down by interest/debt)
      * Burn or Dilution Trap (operating loss + negative net income / dilution)
  - 4-Line Profit-vs-Debt Tug-of-War (View C card)
"""

from __future__ import annotations

from typing import Any

GOVERNANCE_FREEZE_KEYWORDS: tuple[str, ...] = (
    "restatement",
    "non-reliance",
    "delist",
    "bankruptcy",
    "going concern",
    "scandal",
    "nt 10-q",
    "nt-10q",
    "material weakness",
    "filing delay",
    "subpoena",
    "sec probe",
    "doj probe",
)


def _to_f(val: Any, default: float | None = None) -> float | None:
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _fmt_money(val: float | None) -> str:
    if val is None:
        return "N/A"
    sign = "-" if val < 0 else ""
    av = abs(val)
    if av >= 1e12:
        return f"{sign}${av / 1e12:.2f}T"
    if av >= 1e9:
        return f"{sign}${av / 1e9:.2f}B"
    if av >= 1e6:
        return f"{sign}${av / 1e6:.1f}M"
    if av >= 1e3:
        return f"{sign}${av / 1e3:.0f}k"
    return f"{sign}${av:.2f}"


def extract_symbol_financials(raw: Any, symbol: str) -> list[dict[str, Any]]:
    """Extracts quarterly financial rows matching `symbol` strictly (zero foreign fallback)."""
    if not raw:
        return []
    sym_up = symbol.strip().upper()
    if isinstance(raw, list):
        out: list[dict[str, Any]] = []
        for row in raw:
            if not isinstance(row, dict):
                continue
            rs = str(row.get("symbol", "")).strip().upper()
            if rs and rs != sym_up:
                continue
            out.append(dict(row))
        return out
    if isinstance(raw, dict):
        data = raw.get("data", raw)
        results = data.get("results") if isinstance(data, dict) else None
        if isinstance(results, list):
            for entry in results:
                if not isinstance(entry, dict):
                    continue
                if str(entry.get("symbol", "")).strip().upper() == sym_up:
                    fins = entry.get("financials")
                    if isinstance(fins, list):
                        return [dict(f, symbol=sym_up) for f in fins if isinstance(f, dict)]
            return []
        fins = data.get("financials") if isinstance(data, dict) else None
        if isinstance(fins, list):
            entry_sym = str(data.get("symbol", "")).strip().upper()
            if entry_sym and entry_sym != sym_up:
                return []
            return [dict(f, symbol=sym_up) for f in fins if isinstance(f, dict)]
    return []


class BusinessHealthXRayEngine:
    """Implements BusinessHealthXRayProtocol cleanly with zero hardcoded ticker data."""

    def evaluate(
        self,
        *,
        symbol: str,
        spot: float,
        fundamentals: dict[str, Any] | None = None,
        financials: list[dict[str, Any]] | None = None,
        earnings_results: list[dict[str, Any]] | None = None,
        health_context: dict[str, Any] | None = None,
        macro_note: str = "",
        is_market: bool = False,
    ) -> dict[str, Any]:
        sym = (symbol or "").strip().upper()
        fund = fundamentals or {}
        hctx = health_context or {}
        fins = extract_symbol_financials(financials, sym) if financials else []
        # Keep quarterly rows (most-recent-first)
        q_fins = [f for f in fins if f.get("fiscal_quarter") is not None] or fins

        pe_raw = _to_f(hctx.get("pe_ratio"), _to_f(fund.get("pe_ratio")))
        mkt_cap = _to_f(hctx.get("market_cap"), _to_f(fund.get("market_cap")))
        div_yield = _to_f(fund.get("dividend_yield"))

        # Broad Market ETF mode (e.g. SPY/QQQ) — gracefully render macro-driven summary
        if is_market:
            pe_str = f"{pe_raw:.1f}x" if (pe_raw is not None and pe_raw > 0) else "N/A"
            div_str = f"{div_yield:.2f}%" if (div_yield is not None and div_yield > 0) else "N/A"
            tug_lines = [
                {
                    "num": 1,
                    "title": "Index Valuation & Earnings Yield",
                    "status": "WARNING" if (pe_raw is not None and pe_raw >= 24.0) else "PASS",
                    "icon": "🟡" if (pe_raw is not None and pe_raw >= 24.0) else "🟢",
                    "metric": f"Index P/E {pe_str} · Div Yield {div_str}",
                    "meaning": "Broad index multiples expand when yields fall and compress when 10Y yields press toward 5%.",
                },
                {
                    "num": 2,
                    "title": "Corporate Debt / Interest Tug-of-War",
                    "status": "INFO",
                    "icon": "🌐",
                    "metric": "Diversified Index Basket (N/A single-company debt)",
                    "meaning": "Track HYG vs TLT credit spreads instead of single-company interest coverage.",
                },
                {
                    "num": 3,
                    "title": "Macro & Liquidity Engine",
                    "status": "WARNING" if macro_note else "INFO",
                    "icon": "🏛️",
                    "metric": macro_note[:95] if macro_note else "Driven by Fed policy, CPI/PCE, and 10Y Treasury yields",
                    "meaning": "Broad indices follow liquidity tides (QE/QT, Fed path, and defensive rotation).",
                },
                {
                    "num": 4,
                    "title": "Portfolio Role (Barbell Context)",
                    "status": "PASS",
                    "icon": "⚖️",
                    "metric": "Market Weather Benchmark",
                    "meaning": "Use SPY/QQQ trend + 20/50/200-SMA to gate individual stock entries and size the SGOV shield.",
                },
            ]
            return {
                "symbol": sym,
                "is_market": True,
                "engine_code": "BROAD_MARKET_ETF",
                "engine_color": "sky",
                "engine_emoji": "🌐",
                "engine_tag": "Broad Market ETF — Macro & Breadth Driven",
                "short_pill": f"🌐 Broad Market ETF · P/E {pe_str} · Macro Driven",
                "underlying_engine": "Diversified Equity Index",
                "governance_override": False,
                "valuation": {
                    "eps_str": "Index Basket",
                    "pe_str": pe_str,
                    "peg_str": "N/A (ETF)",
                    "ps_ttm_str": "N/A (ETF)",
                    "ps_runrate_str": "N/A",
                    "ev_sales_str": "N/A (ETF)",
                    "summary_pill": f"P/E {pe_str} · Yield {div_str}",
                },
                "tug_of_war": tug_lines,
                "hq_geopolitical_note": str(hctx.get("hq_geopolitical_note") or ""),
            }

        # Corporate equity calculations from live quarterly financials + earnings + optional 10-Q health_context
        latest_q = q_fins[0] if q_fins else {}
        q_revs = [r for r in (_to_f(x.get("revenue")) for x in q_fins[:4]) if r is not None and r > 0]
        q_nis = [n for n in (_to_f(x.get("net_income")) for x in q_fins[:4]) if n is not None]
        q_gps = [g for g in (_to_f(x.get("gross_profit")) for x in q_fins[:4]) if g is not None]

        latest_rev = _to_f(hctx.get("latest_q_revenue"), _to_f(latest_q.get("revenue")))
        latest_gp = _to_f(hctx.get("latest_q_gross_profit"), _to_f(latest_q.get("gross_profit")))
        latest_ni = _to_f(hctx.get("latest_q_net_income"), _to_f(latest_q.get("net_income")))
        latest_nm = _to_f(hctx.get("latest_q_net_margin_pct"), _to_f(latest_q.get("net_margin")))
        period_lbl = str(
            hctx.get("period_label")
            or (
                f"Q{latest_q.get('fiscal_quarter')} FY{str(latest_q.get('fiscal_year', ''))[-2:]}"
                if latest_q.get("fiscal_quarter") and latest_q.get("fiscal_year")
                else "Latest Q"
            )
        )

        ttm_rev = _to_f(hctx.get("ttm_revenue"), sum(q_revs) if len(q_revs) == 4 else None)
        ttm_ni = _to_f(hctx.get("ttm_net_income"), sum(q_nis) if len(q_nis) == 4 else None)
        gross_margin_pct = _to_f(
            hctx.get("gross_margin_pct"),
            (latest_gp / latest_rev * 100.0) if (latest_gp is not None and latest_rev and latest_rev > 0) else None,
        )

        # EPS from earnings_results (TTM sum of up to 4 latest reported actual EPS) or health_context
        eps_actuals: list[float] = []
        for er in (earnings_results or []):
            if not isinstance(er, dict):
                continue
            eps_obj = er.get("eps") if isinstance(er.get("eps"), dict) else {}
            act = _to_f(eps_obj.get("actual"), _to_f(er.get("actual_eps")))
            if act is not None:
                eps_actuals.append(act)
        eps_latest = _to_f(hctx.get("eps_latest_q"), eps_actuals[0] if eps_actuals else None)
        eps_ttm = _to_f(hctx.get("eps_ttm"), sum(eps_actuals[:4]) if len(eps_actuals) >= 4 else None)
        if eps_ttm is None and pe_raw is not None and pe_raw > 0 and spot > 0:
            eps_ttm = spot / pe_raw

        # Optional 10-Q / balance sheet metrics from health_context
        op_inc = _to_f(hctx.get("operating_income"))
        int_exp = _to_f(hctx.get("interest_expense"))
        cash_sec = _to_f(hctx.get("cash_and_securities"))
        tot_debt = _to_f(hctx.get("total_debt"))
        rev_yoy_pct = _to_f(hctx.get("revenue_yoy_pct"))
        eps_growth_pct = _to_f(hctx.get("eps_growth_pct"))
        if rev_yoy_pct is None and len(q_revs) >= 4 and q_revs[-1] > 0:
            # 3-quarter sequential annualized proxy only if no explicit YoY given -> leave None to stay honest
            pass

        # Compute Interest Coverage & Net Cash
        interest_cov = _to_f(hctx.get("interest_coverage"))
        if interest_cov is None and op_inc is not None and int_exp is not None and int_exp > 0:
            interest_cov = op_inc / int_exp
        net_cash = (cash_sec - tot_debt) if (cash_sec is not None and tot_debt is not None) else None

        # Profitability flag
        is_net_loss = (
            (ttm_ni is not None and ttm_ni < 0)
            or (latest_ni is not None and latest_ni < 0 and (ttm_ni is None or ttm_ni <= 0))
            or (eps_ttm is not None and eps_ttm < 0)
            or (pe_raw is not None and pe_raw < 0)
        )

        # Valuation ratios
        if eps_ttm is not None:
            eps_str = f"${eps_ttm:.2f} TTM" + (f" (${eps_latest:.2f} Q)" if eps_latest is not None else "")
        elif eps_latest is not None:
            eps_str = f"${eps_latest:.2f} ({period_lbl})"
        else:
            eps_str = "N/A"

        if is_net_loss:
            pe_str = "N/A (Net Loss)"
            peg_str = "N/A (Net Loss)"
        elif pe_raw is not None and pe_raw > 0:
            pe_str = f"{pe_raw:.1f}x"
            g_ref = eps_growth_pct if (eps_growth_pct is not None and eps_growth_pct > 0) else rev_yoy_pct
            if g_ref is not None and g_ref > 0:
                peg_val = pe_raw / g_ref
                peg_str = f"{peg_val:.2f}x"
            else:
                peg_str = "N/A"
        else:
            pe_str = "N/A"
            peg_str = "N/A"

        ps_ttm = (mkt_cap / ttm_rev) if (mkt_cap and mkt_cap > 0 and ttm_rev and ttm_rev > 0) else None
        ps_run = (mkt_cap / (latest_rev * 4.0)) if (mkt_cap and mkt_cap > 0 and latest_rev and latest_rev > 0) else None
        ev_val = (mkt_cap + tot_debt - cash_sec) if (mkt_cap and mkt_cap > 0 and tot_debt is not None and cash_sec is not None) else None
        ev_sales = (ev_val / ttm_rev) if (ev_val is not None and ttm_rev and ttm_rev > 0) else (
            (ev_val / (latest_rev * 4.0)) if (ev_val is not None and latest_rev and latest_rev > 0) else None
        )

        ps_ttm_str = f"{ps_ttm:.1f}x" if ps_ttm is not None else "N/A"
        ps_run_str = f"{ps_run:.1f}x" if ps_run is not None else "N/A"
        ev_sales_str = f"{ev_sales:.1f}x" if ev_sales is not None else "N/A"

        # Determine underlying economic engine first
        has_financial_data = any(
            x is not None for x in (latest_rev, latest_ni, op_inc, pe_raw, ttm_rev, eps_ttm)
        )
        debt_dragging = (
            (interest_cov is not None and interest_cov < 3.0)
            or (op_inc is not None and op_inc > 0 and is_net_loss)
            or (net_cash is not None and net_cash < 0 and is_net_loss and (rev_yoy_pct or 0.0) >= 20.0)
        )
        if not has_financial_data:
            base_code = "PENDING"
            base_color = "slate"
            base_emoji = "⚪"
            base_tag = "Financials Pending — Verify 10-Q"
        elif debt_dragging:
            base_code = "DEBT_FIGHTING_PROFIT"
            base_color = "amber"
            base_emoji = "🟡"
            base_tag = "Debt Fighting Profit — Long-Term Caution"
        elif not is_net_loss and (interest_cov is None or interest_cov >= 5.0) and (net_cash is None or net_cash >= -0.25 * (mkt_cap or 1e12)):
            base_code = "CASH_FORTRESS"
            base_color = "emerald"
            base_emoji = "🟢"
            base_tag = "Cash Fortress"
        elif not is_net_loss:
            base_code = "LEVERAGED_PROFITABLE"
            base_color = "amber"
            base_emoji = "🟡"
            base_tag = "Profitable — Watch Leverage"
        else:
            base_code = "BURN_OR_DILUTION"
            base_color = "rose"
            base_emoji = "🔴"
            base_tag = "Burn or Dilution Trap"

        # Governance / Scandal Override check
        gov_blob = f"{macro_note} {hctx.get('governance_note', '')}".lower()
        gov_override = bool(hctx.get("governance_override")) or any(k in gov_blob for k in GOVERNANCE_FREEZE_KEYWORDS)

        if gov_override:
            eng_code = "GOVERNANCE_OVERRIDE"
            eng_color = "rose"
            eng_emoji = "🔴"
            eng_tag = f"Governance / Filing Freeze Override (Core: {base_emoji} {base_tag})"
            short_pill = f"🔴 Governance Freeze (Core: {base_emoji} {base_tag})"
        else:
            eng_code = base_code
            eng_color = base_color
            eng_emoji = base_emoji
            eng_tag = base_tag
            short_pill = f"{base_emoji} {base_tag}"

        # Build compact Valuation Summary Pill
        val_parts: list[str] = []
        if pe_str != "N/A":
            val_parts.append(f"P/E {pe_str}")
        if peg_str not in ("N/A", "N/A (Net Loss)"):
            val_parts.append(f"PEG {peg_str}")
        if ps_ttm is not None:
            val_parts.append(f"P/S {ps_ttm_str}")
        elif ps_run is not None:
            val_parts.append(f"P/S {ps_run_str} RR")
        if ev_sales is not None:
            val_parts.append(f"EV/S {ev_sales_str}")
        val_summary = " · ".join(val_parts) if val_parts else "Verify 10-Q"

        # Build 4-Line Profit-vs-Debt Tug-of-War
        # Line 1: Core Demand & Revenue
        l1_parts: list[str] = []
        if latest_rev is not None:
            l1_parts.append(f"{period_lbl} Rev {_fmt_money(latest_rev)}")
        if rev_yoy_pct is not None:
            l1_parts.append(f"({rev_yoy_pct:+.0f}% YoY)")
        if ttm_rev is not None:
            l1_parts.append(f"· TTM {_fmt_money(ttm_rev)}")
        l1_metric = " ".join(l1_parts) if l1_parts else "Verify latest 10-Q revenue"
        if rev_yoy_pct is not None and rev_yoy_pct >= 20.0:
            l1_st, l1_ico = "PASS", "🟢"
            l1_mean = "Real structural customer demand expanding rapidly."
        elif latest_rev is not None and latest_rev > 0:
            l1_st, l1_ico = "PASS", "🟢"
            l1_mean = "Established top-line scale generating active sales."
        else:
            l1_st, l1_ico = "INFO", "⚪"
            l1_mean = "Pass --financials-step or 10-Q health_context to display revenue trend."

        # Line 2: Operating Profit vs. Interest Coverage
        if op_inc is not None and int_exp is not None:
            cov_s = f"{interest_cov:.1f}x coverage" if interest_cov is not None else "N/A"
            l2_metric = f"Op Profit {_fmt_money(op_inc)} vs Interest {_fmt_money(int_exp)} ({cov_s})"
            if op_inc > 0 and (interest_cov is None or interest_cov >= 5.0):
                l2_st, l2_ico = "PASS", "🟢"
                l2_mean = "Core operating profit crushes debt interest — near-zero solvency squeeze."
            elif op_inc > 0 and interest_cov is not None and interest_cov < 3.0:
                l2_st, l2_ico = "WARNING", "🟡"
                l2_mean = "Core business makes money, but heavy interest payments eat operating profit!"
            else:
                l2_st, l2_ico = "FAIL", "🔴"
                l2_mean = "Operating loss plus interest burden creates real balance-sheet pressure."
        elif latest_ni is not None and latest_ni > 0:
            l2_metric = f"{period_lbl} Net Income {_fmt_money(latest_ni)} (Profitable)"
            l2_st, l2_ico = "PASS", "🟢"
            l2_mean = "Positive bottom-line earnings — pass 10-Q operating/interest data for exact coverage ratio."
        elif is_net_loss:
            l2_metric = f"{period_lbl} Net Loss {_fmt_money(latest_ni)} · Verify Interest & Debt"
            l2_st, l2_ico = "FAIL", "🔴"
            l2_mean = "Unprofitable bottom line — check whether interest expense or operating burn is dragging EPS."
        else:
            l2_metric = "Interest coverage not supplied"
            l2_st, l2_ico = "INFO", "⚪"
            l2_mean = "Add 10-Q operating_income & interest_expense in health_context for exact coverage audit."

        # Line 3: Gross Margin & Cash vs. Debt Structure
        l3_parts: list[str] = []
        if gross_margin_pct is not None:
            l3_parts.append(f"Gross Margin {gross_margin_pct:.1f}%")
        if cash_sec is not None and tot_debt is not None:
            nc_lbl = f"+{_fmt_money(net_cash)} Net Cash" if (net_cash or 0.0) >= 0 else f"{_fmt_money(net_cash)} Net Debt"
            l3_parts.append(f"Cash {_fmt_money(cash_sec)} vs Debt {_fmt_money(tot_debt)} ({nc_lbl})")
        if hctx.get("capex_note"):
            l3_parts.append(str(hctx["capex_note"]))
        l3_metric = " · ".join(l3_parts) if l3_parts else "Verify gross margin & cash-vs-debt balance"
        if net_cash is not None and net_cash >= 0 and (gross_margin_pct is None or gross_margin_pct >= 45.0):
            l3_st, l3_ico = "PASS", "🟢"
            l3_mean = "High pricing power backed by a net-cash fortress balance sheet."
        elif net_cash is not None and net_cash < 0:
            l3_st, l3_ico = "WARNING", "🟡"
            l3_mean = "Net-debt capital structure — sensitive to higher interest rates and refinancing cycles."
        elif gross_margin_pct is not None and gross_margin_pct >= 40.0:
            l3_st, l3_ico = "PASS", "🟢"
            l3_mean = "Healthy gross margins show strong product pricing power."
        else:
            l3_st, l3_ico = "INFO", "⚪"
            l3_mean = "Check 10-Q cash, total debt, and CapEx-to-CFO ratio before long-term sizing."

        # Line 4: Bottom-Line Net Income, Buybacks/Dilution & Governance
        l4_parts: list[str] = []
        if latest_ni is not None:
            nm_s = f" ({latest_nm:.1f}% margin)" if latest_nm is not None else ""
            l4_parts.append(f"{period_lbl} Net Income {_fmt_money(latest_ni)}{nm_s}")
        if hctx.get("buybacks_or_dilution"):
            l4_parts.append(str(hctx["buybacks_or_dilution"]))
        if gov_override:
            l4_parts.append(str(hctx.get("governance_note") or "Active Filing / Governance Freeze"))
        l4_metric = " · ".join(l4_parts) if l4_parts else f"EPS {eps_str} · P/E {pe_str}"
        if gov_override:
            l4_st, l4_ico = "FAIL", "🔴"
            l4_mean = "Governance / filing freeze overrides strong fundamentals until official SEC resolution ($0 new buys)."
        elif not is_net_loss and latest_ni is not None and latest_ni > 0:
            l4_st, l4_ico = "PASS", "🟢"
            l4_mean = "Strong bottom-line profitability compounding shareholder equity."
        elif is_net_loss:
            l4_st, l4_ico = "FAIL", "🔴"
            l4_mean = "Negative bottom line — watch share dilution / ATM offerings and path to GAAP breakeven."
        else:
            l4_st, l4_ico = "INFO", "⚪"
            l4_mean = "Confirm net income quality and share count dilution trend in latest 10-Q."

        tug_of_war = [
            {"num": 1, "title": "Core Demand & Revenue", "status": l1_st, "icon": l1_ico, "metric": l1_metric, "meaning": l1_mean},
            {"num": 2, "title": "Operating Profit vs. Interest", "status": l2_st, "icon": l2_ico, "metric": l2_metric, "meaning": l2_mean},
            {"num": 3, "title": "Margins, Cash vs. Debt & CapEx", "status": l3_st, "icon": l3_ico, "metric": l3_metric, "meaning": l3_mean},
            {"num": 4, "title": "Net Income, Dilution & Governance", "status": l4_st, "icon": l4_ico, "metric": l4_metric, "meaning": l4_mean},
        ]

        return {
            "symbol": sym,
            "is_market": False,
            "engine_code": eng_code,
            "engine_color": eng_color,
            "engine_emoji": eng_emoji,
            "engine_tag": eng_tag,
            "short_pill": short_pill,
            "underlying_engine": f"{base_emoji} {base_tag}",
            "governance_override": gov_override,
            "valuation": {
                "eps_str": eps_str,
                "pe_str": pe_str,
                "peg_str": peg_str,
                "ps_ttm_str": ps_ttm_str,
                "ps_runrate_str": ps_run_str,
                "ev_sales_str": ev_sales_str,
                "summary_pill": val_summary,
            },
            "tug_of_war": tug_of_war,
            "hq_geopolitical_note": str(hctx.get("hq_geopolitical_note") or ""),
        }
