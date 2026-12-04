"""5-Stage Stock Investment and Profit-Taking Checklist Engine (MVVMC Domain Service).

Implements the master 7-section lifecycle framework (Before Buying, While Holding, Before Selling)
as 5 separate, independent workflow stages for the stock charting system:
  1. Market Filter      -> PASS / WARNING / FAIL
  2. Company Filter     -> PASS / WARNING / FAIL
  3. Technical Filter   -> PASS / WARNING / FAIL
  4. Risk Filter        -> PASS / WARNING / FAIL
  5. Profit Filter      -> PASS / WARNING / FAIL

Core Rule: Never buy a stock based only on a chart pattern. A good company, a favorable market,
a confirmed entry, and a predefined exit plan must work together.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .models import (
    ChecklistStageResult,
    FactorStatus,
    InvestmentChecklistReport,
    L2OrderBookSnapshot,
    PatternLifecycleState,
    SupportLevelAssessment,
    Timeframe,
    TimeframeSeries,
    TradeExecutionPlan,
    TradingChartReport,
)


def _to_f(val: Any, default: float | None = None) -> float | None:
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _compute_ema(values: list[float], period: int) -> list[float]:
    if not values:
        return []
    k = 2.0 / (period + 1.0)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1.0 - k))
    return out


def _compute_macd(closes: list[float]) -> tuple[float, float, float, str]:
    """Computes standard MACD (12, 26, 9) -> (macd_line, signal_line, histogram, status_label)."""
    if len(closes) < 26:
        return 0.0, 0.0, 0.0, "Neutral (insufficient bars)"
    ema12 = _compute_ema(closes, 12)
    ema26 = _compute_ema(closes, 26)
    macd_series = [a - b for a, b in zip(ema12, ema26)]
    sig_series = _compute_ema(macd_series, 9)
    m_val = macd_series[-1]
    s_val = sig_series[-1]
    hist = m_val - s_val
    prev_hist = (macd_series[-2] - sig_series[-2]) if len(macd_series) >= 2 else hist
    if m_val > s_val and hist >= prev_hist:
        lbl = f"Bullish ({m_val:+.2f} > Sig {s_val:+.2f}, Hist {hist:+.2f} rising)"
    elif m_val > s_val:
        lbl = f"Bullish Cooling ({m_val:+.2f} > Sig {s_val:+.2f}, Hist {hist:+.2f})"
    elif m_val < s_val and hist > prev_hist:
        lbl = f"Bearish Bottoming ({m_val:+.2f} < Sig {s_val:+.2f}, Hist {hist:+.2f} curling up)"
    else:
        lbl = f"Bearish ({m_val:+.2f} < Sig {s_val:+.2f}, Hist {hist:+.2f})"
    return m_val, s_val, hist, lbl


def _compute_fib_retracement(series: TimeframeSeries | None, spot: float) -> tuple[float, float, float, str]:
    """Computes 60-bar Swing Low -> Swing High Fibonacci retracement levels (0.382, 0.500, 0.618 Golden Pocket)."""
    if not series or len(series.bars) < 10:
        return spot * 0.96, spot * 0.94, spot * 0.92, "N/A"
    window = series.bars[-60:] if len(series.bars) > 60 else series.bars
    hi = max(b.high for b in window)
    lo = min(b.low for b in window)
    span = max(hi - lo, 1e-6)
    fib_382 = hi - 0.382 * span
    fib_500 = hi - 0.500 * span
    fib_618 = hi - 0.618 * span
    if fib_618 * 0.98 <= spot <= fib_382 * 1.02:
        zone_note = f"Inside Fib Retracement Zone (38.2% ${fib_382:.2f} / 50% ${fib_500:.2f} / 61.8% ${fib_618:.2f})"
    elif spot < fib_618:
        zone_note = f"Deep Pullback Below 61.8% Golden Pocket (${fib_618:.2f}; 60d Range ${lo:.2f}–${hi:.2f})"
    else:
        zone_note = f"Above 38.2% Fib (${fib_382:.2f}; Golden Pocket 50%–61.8% at ${fib_500:.2f}–${fib_618:.2f})"
    return fib_382, fib_500, fib_618, zone_note


class FiveStageInvestmentChecklistEvaluator:
    """Implements InvestmentChecklistEvaluatorProtocol with 5 separate PASS/WARNING/FAIL stages."""

    def evaluate(self, context: dict[str, Any]) -> InvestmentChecklistReport:
        sym = str(context.get("symbol", "UNKNOWN")).upper()
        as_of = str(context.get("as_of", ""))
        spot = _to_f(context.get("live_price"), 1.0) or 1.0
        all_series: dict[Timeframe, TimeframeSeries] = context.get("all_series") or {}
        daily = all_series.get(Timeframe.DAILY)
        weekly = all_series.get(Timeframe.WEEKLY)
        monthly = all_series.get(Timeframe.MONTHLY)
        report: TradingChartReport | None = context.get("report")
        support_levels: tuple[SupportLevelAssessment, ...] = tuple(context.get("support_levels") or ())
        l2_book: L2OrderBookSnapshot | None = context.get("l2_book")
        tv_annotations: dict[str, Any] = context.get("tv_annotations") or {}

        # First compute the Trade & Profit-Taking Execution Plan so Stages 4 & 5 reference exact levels
        trade_plan = self._build_trade_plan(
            spot=spot,
            daily=daily,
            support_levels=support_levels,
            l2_book=l2_book,
            tv_annotations=tv_annotations,
            account=context.get("account") or {},
        )

        s1_market = self._eval_stage1_market(context)
        s2_company = self._eval_stage2_company(context, spot)
        s3_technical = self._eval_stage3_technical(
            spot=spot,
            daily=daily,
            weekly=weekly,
            monthly=monthly,
            report=report,
            support_levels=support_levels,
            l2_book=l2_book,
        )
        s4_risk = self._eval_stage4_risk(
            spot=spot,
            daily=daily,
            trade_plan=trade_plan,
            account=context.get("account") or {},
        )
        s5_profit = self._eval_stage5_profit(
            spot=spot,
            trade_plan=trade_plan,
            l2_book=l2_book,
        )

        stages = (s1_market, s2_company, s3_technical, s4_risk, s5_profit)
        pass_cnt = sum(1 for s in stages if s.status == FactorStatus.PASS)
        warn_cnt = sum(1 for s in stages if s.status == FactorStatus.WARNING)
        fail_cnt = sum(1 for s in stages if s.status == FactorStatus.FAIL)
        overall_score = sum(s.score for s in stages) / len(stages)

        # Enforce core rule: Never buy a stock based only on a chart pattern!
        if fail_cnt == 0 and pass_cnt >= 4:
            overall_status = FactorStatus.PASS
            master_verdict = (
                f"🟢 ALL-CLEAR ({pass_cnt}/5 PASS): Market, Company, Technical Confirmation, Risk Sizing, "
                f"and Profit Plan align for {sym}."
            )
        elif fail_cnt >= 2 or s2_company.status == FactorStatus.FAIL or s4_risk.status == FactorStatus.FAIL:
            overall_status = FactorStatus.FAIL
            master_verdict = (
                f"🔴 DO NOT CHASE ({pass_cnt}P/{warn_cnt}W/{fail_cnt}F): Never buy based on a pattern alone — "
                f"wait for failing filters ({', '.join(s.name.split('. ')[-1] for s in stages if s.status == FactorStatus.FAIL)}) to clear."
            )
        else:
            overall_status = FactorStatus.WARNING
            master_verdict = (
                f"🟡 STAGED CAUTION ({pass_cnt}P/{warn_cnt}W/{fail_cnt}F): Company/Risk structure viable, "
                f"but wait for confirmed support/volume & macro clearance before deploying new cash."
            )

        holding_monitor = self._build_holding_monitor(
            sym=sym,
            spot=spot,
            trade_plan=trade_plan,
            s2_company=s2_company,
            s3_technical=s3_technical,
            account=context.get("account") or {},
        )
        post_trade_review = self._build_post_trade_review(
            sym=sym,
            spot=spot,
            trade_plan=trade_plan,
            account=context.get("account") or {},
        )

        return InvestmentChecklistReport(
            symbol=sym,
            as_of=as_of,
            overall_status=overall_status,
            overall_score=round(overall_score, 1),
            master_verdict=master_verdict,
            pass_count=pass_cnt,
            warning_count=warn_cnt,
            fail_count=fail_cnt,
            stages=stages,
            trade_plan=trade_plan,
            holding_monitor_checks=holding_monitor,
            post_trade_review_prompts=post_trade_review,
        )

    def _build_trade_plan(
        self,
        spot: float,
        daily: TimeframeSeries | None,
        support_levels: tuple[SupportLevelAssessment, ...],
        l2_book: L2OrderBookSnapshot | None,
        tv_annotations: dict[str, Any],
        account: dict[str, Any],
    ) -> TradeExecutionPlan:
        atr = daily.latest_atr if (daily and daily.latest_atr > 0) else max(spot * 0.03, 0.50)
        s1_price = support_levels[0].price if len(support_levels) >= 1 else round(spot * 0.96, 2)
        s2_price = support_levels[1].price if len(support_levels) >= 2 else round(spot * 0.92, 2)

        # Planned staged entry at S1 (if spot is within 4% of S1, use spot/S1 zone; if stretched, stage at S1)
        entry_price = round(spot if abs(spot - s1_price) / max(spot, 1e-6) <= 0.035 else s1_price, 2)
        # Invalidation / Stop-Loss placed -2.5% below S1 (or at S2 if tight)
        raw_stop = min(entry_price - max(atr * 0.65, entry_price * 0.025), s1_price * 0.975)
        stop_price = round(max(raw_stop, entry_price * 0.88), 2)
        if stop_price >= entry_price:
            stop_price = round(entry_price * 0.95, 2)
        invalidation_price = stop_price
        risk_per_share = max(round(entry_price - stop_price, 2), 0.01)

        # 1% account risk budget (default $100 if account total not supplied)
        acct_total = _to_f(account.get("total_value"), 0.0) or 0.0
        max_dollar_risk = round(acct_total * 0.01, 2) if acct_total >= 1000.0 else 100.00
        position_shares = round(max_dollar_risk / risk_per_share, 2)
        position_dollars = round(position_shares * entry_price, 2)
        sizing_formula_str = (
            f"Shares = ${max_dollar_risk:.2f} Max Risk / (${entry_price:.2f} Entry - ${stop_price:.2f} Stop) "
            f"= {position_shares:.2f} shs (${position_dollars:,.2f})"
        )

        # Target 1 (First Profit Target: max of +2R or nearest overhead resistance / SMA20 / Ask Wall)
        sma20 = daily.sma20[-1] if (daily and daily.sma20 and daily.sma20[-1] is not None) else None
        ask_candidates: list[float] = []
        if l2_book and l2_book.ask_walls:
            ask_candidates.extend(w.price for w in l2_book.ask_walls if w.price >= entry_price * 1.03)
        daily_ann = tv_annotations.get("Daily") or {}
        for ray in daily_ann.get("rays") or []:
            rp = _to_f(ray.get("price"))
            if rp and rp >= entry_price * 1.04:
                ask_candidates.append(rp)
        if sma20 and sma20 >= entry_price * 1.04:
            ask_candidates.append(float(sma20))
        ask_candidates.sort()

        min_t1 = round(entry_price + 2.0 * risk_per_share, 2)
        target_1 = round(ask_candidates[0], 2) if (ask_candidates and ask_candidates[0] >= entry_price + 1.5 * risk_per_share) else min_t1
        min_t2 = round(max(target_1 + 1.25 * risk_per_share, entry_price + 3.0 * risk_per_share), 2)
        higher_asks = [p for p in ask_candidates if p >= target_1 * 1.03]
        target_2 = round(higher_asks[0], 2) if higher_asks else min_t2

        t1_r = round((target_1 - entry_price) / risk_per_share, 2)
        t2_r = round((target_2 - entry_price) / risk_per_share, 2)
        rr_ratio = t1_r
        trailing_rule = (
            f"At Target 1 (${target_1:.2f} · +{t1_r:.1f}R): sell 25%–33% partial profit & raise stop to breakeven (${entry_price:.2f}). "
            f"At Target 2 (${target_2:.2f} · +{t2_r:.1f}R): harvest second tranche & trail stop below 20-SMA / prior swing low."
        )
        return TradeExecutionPlan(
            entry_price=entry_price,
            stop_price=stop_price,
            invalidation_price=invalidation_price,
            risk_per_share=risk_per_share,
            max_dollar_risk=max_dollar_risk,
            position_shares=position_shares,
            position_dollars=position_dollars,
            sizing_formula_str=sizing_formula_str,
            target_1_price=target_1,
            target_1_r_multiple=t1_r,
            target_2_price=target_2,
            target_2_r_multiple=t2_r,
            reward_risk_ratio=rr_ratio,
            trailing_stop_rule=trailing_rule,
        )

    def _eval_stage1_market(self, context: dict[str, Any]) -> ChecklistStageResult:
        mq = context.get("macro_quotes") or {}
        vix = _to_f(context.get("vix"))
        spy_pct = _to_f((mq.get("SPY") or {}).get("pct"), 0.0) or 0.0
        qqq_pct = _to_f((mq.get("QQQ") or {}).get("pct"), 0.0) or 0.0
        xlk_pct = _to_f((mq.get("XLK") or {}).get("pct"), 0.0) or 0.0
        xlp_pct = _to_f((mq.get("XLP") or {}).get("pct"), 0.0) or 0.0
        tlt_pct = _to_f((mq.get("TLT") or {}).get("pct"), 0.0) or 0.0
        corp_events = context.get("corporate_events") or []

        # 1. Overall market trend
        if spy_pct >= 0.3 and qqq_pct >= 0.3 and (vix is None or vix < 20.0):
            mkt_trend = "Bullish Risk-On"
        elif (vix is not None and vix >= 25.0) or (spy_pct < -1.0 and tlt_pct > 0.2):
            mkt_trend = "Bearish / Flight-to-Safety"
        else:
            mkt_trend = "Sideways / Stabilization"

        # 2. Sector vs market
        sec_spread = xlk_pct - xlp_pct
        sec_note = (
            f"Offensive tech outperforming defensives (XLK-XLP {sec_spread:+.2f}%)"
            if sec_spread >= 0.5
            else (
                f"Defensive Staples leading Tech (XLK-XLP {sec_spread:+.2f}% — rotation warning)"
                if sec_spread <= -1.5
                else f"Balanced sector tape (XLK-XLP {sec_spread:+.2f}%)"
            )
        )

        # 3. Rates / VIX / Events
        vix_note = f"VIX {vix:.2f} ({'Calm <20' if vix < 20 else ('Elevated 20–25 Caution' if vix <= 25 else 'High Fear >25')})" if vix is not None else "VIX N/A"
        ev_count = len(corp_events)
        ev_note = f"{ev_count} scheduled macro/corporate catalyst(s) tracked on calendar gate" if ev_count > 0 else "Check 72h/14d Macro Calendar Gate"

        items = (
            f"Overall Market Regime: {mkt_trend} (SPY {spy_pct:+.2f}% · QQQ {qqq_pct:+.2f}%).",
            f"Sector Relative Performance: {sec_note}.",
            f"Volatility, Rates & Bond Seesaw: {vix_note} · TLT {tlt_pct:+.2f}%.",
            f"Upcoming Major Market Events: {ev_note}.",
        )

        if (vix is not None and vix > 25.0) or sec_spread <= -2.5:
            status = FactorStatus.FAIL
            score = 28.0
            action = "Market Filter FAILED — Flight-to-Safety / high VIX active; enforce $0.00 new growth buys."
        elif (vix is not None and vix >= 20.0) or mkt_trend == "Sideways / Stabilization":
            status = FactorStatus.WARNING
            score = 58.0
            action = "Market in Sideways Stabilization / VIX 20–25 Caution — stage only at deep S2/S3 floors after Tier-1 events."
        else:
            status = FactorStatus.PASS
            score = 88.0
            action = "Market Filter PASSED — supportive broad tape & calm volatility."

        return ChecklistStageResult(
            stage_id=1,
            name="1. Market Filter",
            status=status,
            score=score,
            headline=f"{mkt_trend} · {vix_note}",
            items=items,
            action_note=action,
        )

    def _eval_stage2_company(self, context: dict[str, Any], spot: float) -> ChecklistStageResult:
        fund = context.get("fundamentals") or {}
        earnings = context.get("earnings_results") or []
        inst = context.get("institutional_activity") or {}
        is_market = bool(context.get("is_market", False))

        if is_market:
            return ChecklistStageResult(
                stage_id=2,
                name="2. Company Filter",
                status=FactorStatus.PASS,
                score=85.0,
                headline="Broad Market Index / ETF Basket",
                items=(
                    "Diversified index benchmark — zero single-company earnings or dilution risk.",
                    "Tracks institutional large-cap earnings & cash-flow engine.",
                ),
                action_note="Index ETF bypasses single-company balance-sheet risk.",
            )

        pe = _to_f(fund.get("pe_ratio"))
        pb = _to_f(fund.get("pb_ratio"))
        mcap = _to_f(fund.get("market_cap"), 0.0) or 0.0
        mkt_val = _to_f(context.get("market_value"), spot) or spot

        # Parse earnings track record & EPS YoY growth + next report date
        reported: list[tuple[str, float, float]] = []
        upcoming_dates: list[str] = []
        for row in earnings:
            if not isinstance(row, dict):
                continue
            rep = row.get("report") if isinstance(row.get("report"), dict) else {}
            r_date = str(rep.get("date") or row.get("date") or "")[:10]
            eps_obj = row.get("eps") if isinstance(row.get("eps"), dict) else {}
            act = _to_f(eps_obj.get("actual", row.get("eps_actual")))
            est = _to_f(eps_obj.get("estimate", row.get("eps_estimate")))
            if act is not None:
                reported.append((r_date, act, est if est is not None else act))
            elif r_date:
                upcoming_dates.append(r_date)

        reported.sort(key=lambda x: x[0])
        upcoming_dates.sort()
        recent4 = reported[-4:]
        beats = sum(1 for _, a, e in recent4 if a >= e)
        eps_growth_pos = (len(reported) >= 2 and reported[-1][1] >= reported[0][1] and reported[-1][1] > 0)
        next_earn_str = upcoming_dates[0] if upcoming_dates else "Verify on Robinhood Earnings Calendar"

        buy_pct = _to_f(inst.get("analyst_buy_pct"))
        inst_str = (
            f"Wall St {buy_pct:.0f}% Buy ({inst.get('summary', 'Reviewed')})"
            if buy_pct is not None
            else "Review SEC Form 4 insider & 13F institutional activity before entry"
        )

        profitable = pe is not None and pe > 0
        pe_str = f"P/E {pe:.1f}x (GAAP Profitable)" if profitable else (f"P/E {pe:.1f}x (Unprofitable / Negative EPS)" if pe is not None else "P/E N/A")
        pb_str = f" · P/B {pb:.2f}x" if pb is not None else ""

        items = (
            f"Revenue & EPS Growth: {beats}/{len(recent4) or 4} recent EPS beats ({'Positive EPS trajectory' if eps_growth_pos or profitable else 'Negative/Mixed EPS'}).",
            f"Profitability, FCF & Debt Health: {pe_str}{pb_str} · Cap ${mcap / 1e9:.2f}B (Wall St Value ${mkt_val:.2f}).",
            f"Institutional & Insider Review: {inst_str}.",
            f"Next Known Earnings Date: {next_earn_str}.",
        )

        if pe is not None and pe < 0:
            status = FactorStatus.FAIL
            score = 25.0
            action = "Company Filter FAILED — negative earnings (P/E < 0) & cash-burn/dilution risk."
        elif profitable and (len(recent4) == 0 or beats >= 3) and pe <= 45.0:
            status = FactorStatus.PASS
            score = 90.0
            action = "Company Filter PASSED — profitable earnings execution, reasonable valuation, and clear earnings calendar."
        else:
            status = FactorStatus.WARNING
            score = 62.0
            action = "Company Filter CAUTION — verify forward margin expansion, debt load, and institutional buying."

        return ChecklistStageResult(
            stage_id=2,
            name="2. Company Filter",
            status=status,
            score=score,
            headline=f"{pe_str} · {beats}/{len(recent4) or 4} EPS Beats · Next {next_earn_str}",
            items=items,
            action_note=action,
        )

    def _eval_stage3_technical(
        self,
        spot: float,
        daily: TimeframeSeries | None,
        weekly: TimeframeSeries | None,
        monthly: TimeframeSeries | None,
        report: TradingChartReport | None,
        support_levels: tuple[SupportLevelAssessment, ...],
        l2_book: L2OrderBookSnapshot | None,
    ) -> ChecklistStageResult:
        d_trend = daily.trend_direction if daily else "SIDEWAYS"
        w_trend = weekly.trend_direction if weekly else "SIDEWAYS"
        m_trend = monthly.trend_direction if monthly else "SIDEWAYS"
        rsi = daily.rsi14 if (daily and daily.rsi14 is not None) else 50.0

        closes = [b.close for b in daily.bars] if (daily and daily.bars) else [spot]
        _, _, macd_hist, macd_lbl = _compute_macd(closes)
        _, fib_500, fib_618, fib_note = _compute_fib_retracement(daily, spot)

        sma20 = daily.sma20[-1] if (daily and daily.sma20 and daily.sma20[-1] is not None) else spot
        sma50 = daily.sma50[-1] if (daily and daily.sma50 and daily.sma50[-1] is not None) else spot
        sma200 = daily.sma200[-1] if (daily and daily.sma200 and daily.sma200[-1] is not None) else spot

        # Volume RVOL
        rvol = 1.0
        if daily and len(daily.bars) >= 6:
            latest_v = daily.bars[-1].volume
            prior_v = [b.volume for b in daily.bars[-21:-1] if b.volume > 0]
            avg_v = (sum(prior_v) / len(prior_v)) if prior_v else 1.0
            rvol = latest_v / max(avg_v, 1.0)

        # 70-Pattern check (enforce: wait for price confirmation rather than buying just because a pattern appears!)
        dets = report.detections if report else ()
        bull_confirmed = [
            d for d in dets
            if d.lifecycle_state == PatternLifecycleState.CONFIRMED_BREAKOUT and d.resolved_bias.value == "Bullish"
        ]
        forming = [d for d in dets if d.lifecycle_state == PatternLifecycleState.FORMING]
        if bull_confirmed:
            top_p = bull_confirmed[0]
            pat_note = f"Confirmed Bullish Breakout: [{top_p.candidate.timeframe.value}] {top_p.candidate.name} ({top_p.validation.total_score:.0f}/100)"
        elif forming:
            top_f = forming[0]
            pat_note = f"Forming Only (UNCONFIRMED — wait for trigger): [{top_f.candidate.timeframe.value}] {top_f.candidate.name} (Trig ${top_f.candidate.breakout_level:.2f})"
        else:
            pat_note = "No confirmed bullish breakout pattern yet — rely on S1/S2 support floors."

        s1_p = support_levels[0].price if len(support_levels) >= 1 else spot * 0.96
        s2_p = support_levels[1].price if len(support_levels) >= 2 else spot * 0.92
        l2_note = (
            f"L2 Ratio {l2_book.bid_ask_ratio:.2f}x $ ({l2_book.effective_bid_levels:,} Buy queues / {l2_book.effective_ask_levels:,} Sell queues)"
            if (l2_book and (l2_book.effective_bid_levels > 0 or l2_book.effective_ask_levels > 0))
            else "Monitor S1/S2 structural bid floors during regular hours"
        )

        items = (
            f"Trend & Moving Averages: D:{d_trend} / W:{w_trend} / M:{m_trend} · 20-SMA ${sma20:.2f} · 50-SMA ${sma50:.2f} · 200-SMA ${sma200:.2f}.",
            f"Momentum (RSI-14 & MACD): RSI {rsi:.1f} · MACD {macd_lbl}.",
            f"Volume, Fibonacci & L2 Liquidity: RVOL {rvol:.2f}x · {fib_note} · {l2_note}.",
            f"Pattern & Price Confirmation: {pat_note} · Support S1 ${s1_p:.2f} / S2 ${s2_p:.2f}.",
        )

        if (d_trend == "UPTREND" or bull_confirmed) and rvol >= 1.0 and macd_hist >= 0:
            status = FactorStatus.PASS
            score = 86.0
            action = "Technical Filter PASSED — trend, volume, and price confirmation aligned."
        elif d_trend == "DOWNTREND" and w_trend == "DOWNTREND" and not bull_confirmed and rvol < 0.8:
            status = FactorStatus.FAIL
            score = 28.0
            action = (
                f"Technical Filter FAILED — multi-timeframe downtrend with thin {rvol:.2f}x volume & no confirmed breakout; "
                f"wait for confirmed hold at S1 ${s1_p:.2f} / S2 ${s2_p:.2f} or 20-SMA ${sma20:.2f} reclaim."
            )
        else:
            status = FactorStatus.WARNING
            score = 56.0
            action = (
                f"Technical Filter CAUTION — do not buy unconfirmed forming patterns mid-air; "
                f"wait for volume confirmation (>=1.2x RVOL) at S1 ${s1_p:.2f} / Fib Golden Pocket ${fib_500:.2f}–${fib_618:.2f}."
            )

        return ChecklistStageResult(
            stage_id=3,
            name="3. Technical Filter",
            status=status,
            score=score,
            headline=f"D:{d_trend[:2]}/W:{w_trend[:2]} · RSI {rsi:.1f} · RVOL {rvol:.2f}x · {'Confirmed' if bull_confirmed else 'Unconfirmed'}",
            items=items,
            action_note=action,
        )

    def _eval_stage4_risk(
        self,
        spot: float,
        daily: TimeframeSeries | None,
        trade_plan: TradeExecutionPlan,
        account: dict[str, Any],
    ) -> ChecklistStageResult:
        qty = _to_f(account.get("quantity"), 0.0) or 0.0
        acct_total = _to_f(account.get("total_value"), 0.0) or 0.0
        cur_weight_pct = ((qty * spot) / acct_total * 100.0) if (qty > 0 and acct_total > 0) else 0.0

        sma20 = daily.sma20[-1] if (daily and daily.sma20 and daily.sma20[-1] is not None) else spot
        stretched_chase = spot > sma20 * 1.05

        items = (
            f"Predefined Entry, Stop & Invalidation: Entry ${trade_plan.entry_price:.2f} · Stop-Loss / Invalidation ${trade_plan.stop_price:.2f} (-${trade_plan.risk_per_share:.2f}/sh risk).",
            f"Position Sizing Formula (1% Risk): {trade_plan.sizing_formula_str}.",
            f"Reward-to-Risk Ratio: {trade_plan.reward_risk_ratio:.2f}x to Target 1 (${trade_plan.target_1_price:.2f}) — {'Meets >=2.0x standard' if trade_plan.reward_risk_ratio >= 2.0 else 'Below 2.0x minimum'}.",
            f"Portfolio Concentration & Anti-Chase Check: Current weight {cur_weight_pct:.2f}% (Cap <=15.0%) · {'Stretched >5% above 20-SMA (Chase Risk!)' if stretched_chase else 'Not chasing rapid spike above 20-SMA'}.",
        )

        if cur_weight_pct > 15.5:
            status = FactorStatus.FAIL
            score = 30.0
            action = (
                f"Risk Filter FAILED — existing position is {cur_weight_pct:.1f}% of portfolio (exceeds 15% single-stock cap); "
                f"$0.00 new buys and trim 20%–30% on bounces."
            )
        elif trade_plan.reward_risk_ratio < 1.6 or stretched_chase:
            status = FactorStatus.WARNING
            score = 55.0
            action = "Risk Filter CAUTION — wait for pullback closer to S1/S2 entry floor so Reward/Risk exceeds 2.0x without chasing."
        else:
            status = FactorStatus.PASS
            score = 90.0
            action = f"Risk Filter PASSED — {trade_plan.reward_risk_ratio:.2f}x R:R, <=15% cap respected, and exact 1%-risk share size defined."

        return ChecklistStageResult(
            stage_id=4,
            name="4. Risk Filter",
            status=status,
            score=score,
            headline=f"R:R {trade_plan.reward_risk_ratio:.2f}x · Weight {cur_weight_pct:.1f}% (<=15% Cap) · Size {trade_plan.position_shares:.1f} shs",
            items=items,
            action_note=action,
        )

    def _eval_stage5_profit(
        self,
        spot: float,
        trade_plan: TradeExecutionPlan,
        l2_book: L2OrderBookSnapshot | None,
    ) -> ChecklistStageResult:
        ask_wall_note = (
            f"L2 Ask Wall overhead at ${l2_book.ask_walls[0].price:.2f} ({int(round(l2_book.ask_walls[0].shares)):,} shs waiting to sell)"
            if (l2_book and l2_book.ask_walls)
            else f"Resistance mapped at ${trade_plan.target_1_price:.2f} (R1) & ${trade_plan.target_2_price:.2f} (R2)"
        )
        items = (
            f"Target 1 (Partial Profit at +{trade_plan.target_1_r_multiple:.1f}R / Next Resistance): ${trade_plan.target_1_price:.2f} — sell 25%–33% & move stop to breakeven (${trade_plan.entry_price:.2f}).",
            f"Target 2 (Second Resistance at +{trade_plan.target_2_r_multiple:.1f}R): ${trade_plan.target_2_price:.2f} — harvest second tranche & trail stop.",
            f"Overhead Supply Check: {ask_wall_note}.",
            f"Capital Protection Rule: Never let a green +1R/+2R trade turn into a red loss; exit immediately below ${trade_plan.invalidation_price:.2f} invalidation.",
        )

        if trade_plan.target_1_r_multiple >= 2.0 and trade_plan.target_2_price > trade_plan.target_1_price:
            status = FactorStatus.PASS
            score = 92.0
            action = (
                f"Profit Filter PASSED — predefined exits locked at Target 1 ${trade_plan.target_1_price:.2f} "
                f"(+{trade_plan.target_1_r_multiple:.1f}R), Target 2 ${trade_plan.target_2_price:.2f} (+{trade_plan.target_2_r_multiple:.1f}R), "
                f"and Stop ${trade_plan.stop_price:.2f}."
            )
        else:
            status = FactorStatus.WARNING
            score = 65.0
            action = "Profit Filter CAUTION — overhead resistance sits close to entry; harvest partial profits early at +1.5R–2R."

        return ChecklistStageResult(
            stage_id=5,
            name="5. Profit Filter",
            status=status,
            score=score,
            headline=f"T1 ${trade_plan.target_1_price:.2f} (+{trade_plan.target_1_r_multiple:.1f}R) · T2 ${trade_plan.target_2_price:.2f} (+{trade_plan.target_2_r_multiple:.1f}R) · Stop ${trade_plan.stop_price:.2f}",
            items=items,
            action_note=action,
        )

    @staticmethod
    def _build_holding_monitor(
        sym: str,
        spot: float,
        trade_plan: TradeExecutionPlan,
        s2_company: ChecklistStageResult,
        s3_technical: ChecklistStageResult,
        account: dict[str, Any],
    ) -> tuple[str, ...]:
        qty = _to_f(account.get("quantity"), 0.0) or 0.0
        avg_cost = _to_f(account.get("average_buy_price"), 0.0) or 0.0
        pos_str = f"Holding {qty:.4f} shs @ ${avg_cost:.2f} avg" if qty > 0 else f"0 shs {sym} currently held (Watchlist mode)"
        return (
            f"Business & Earnings Outlook ({pos_str}): {s2_company.headline} — verify thesis remains intact.",
            f"Support Floor Integrity: Watching S1/Entry ${trade_plan.entry_price:.2f} and Hard Invalidation ${trade_plan.invalidation_price:.2f} (Live ${spot:.2f}).",
            f"Institutional & Trend Pulse: {s3_technical.headline} — monitor L2 buyer/seller balance and news.",
            f"Opportunity Cost & Rebalance: Keep single-stock weight <=15% and recycle Target 1 (${trade_plan.target_1_price:.2f}) trims into SGOV safe shield.",
        )

    @staticmethod
    def _build_post_trade_review(
        sym: str,
        spot: float,
        trade_plan: TradeExecutionPlan,
        account: dict[str, Any],
    ) -> tuple[str, ...]:
        qty = _to_f(account.get("quantity"), 0.0) or 0.0
        avg_cost = _to_f(account.get("average_buy_price"), 0.0) or 0.0
        if qty > 0 and avg_cost > 0:
            pnl_d = (spot - avg_cost) * qty
            pnl_p = (spot - avg_cost) / avg_cost * 100.0
            rec_line = f"Recorded Entry: ${avg_cost:.2f} avg ({qty:.4f} shs) · Current Mark: ${spot:.2f} ({pnl_d:+,.2f} / {pnl_p:+.2f}%)."
        else:
            rec_line = f"Planned Entry: ${trade_plan.entry_price:.2f} · Planned Stop: ${trade_plan.stop_price:.2f} · Planned T1/T2: ${trade_plan.target_1_price:.2f} / ${trade_plan.target_2_price:.2f}."
        return (
            rec_line,
            f"Entry & Exit Reason Audit: Enter only when all 5 filters align; exit partial at T1 ${trade_plan.target_1_price:.2f}, more at T2 ${trade_plan.target_2_price:.2f}, or stop out below ${trade_plan.stop_price:.2f}.",
            "Plan Discipline Check: Did we wait for price/volume confirmation (9:45–10:30 AM ET) and obey the 15% single-stock cap?",
        )
