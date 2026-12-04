"""TradingView-Style Anchored Rays, Diagonal Pullback Channels & Event Boxes (MVVMC Domain Service — Rule 5).

Produces clean, non-overlapping visual annotations directly matching institutional TradingView markup:
  - Solid Red Resistance & Key Pivot Rays anchored at exact historical swing-high candles
  - Solid Bright-Green Upside Target Ray above structural resistance
  - Solid Green S1 / S2 / S3 Support Rays anchored at exact historical bounce/base candles
  - Golden-Yellow direct text labels positioned cleanly in the open right-side forecast margin
  - Crisp White Diagonal Pullback Channels / Flags with golden support-touch dots
  - Catalyst Event Highlight Boxes (e.g. Earnings, IPO Liquidity Drain, FOMC windows)
"""

from __future__ import annotations

from typing import Any

from .models import (
    AnnotatedRay,
    ChartAnnotationBundle,
    DiagonalChannel,
    EventBoxAnnotation,
    L2OrderBookSnapshot,
    OHLCVBar,
    SupportLevelAssessment,
    TimeframeSeries,
)


def _fmt_price(price: float) -> str:
    if price >= 1000:
        return f"{price:,.0f}"
    if price >= 100:
        return f"${price:.2f}"
    return f"${price:.2f}"


class TradingViewAnnotationBuilder:
    """Implements ChartAnnotationBuilderProtocol generically for any ticker or index."""

    def build_annotations(
        self,
        series: TimeframeSeries,
        visible_limit: int,
        spot: float,
        support_levels: tuple[SupportLevelAssessment, ...] = (),
        l2_book: L2OrderBookSnapshot | None = None,
        event_windows: list[dict[str, Any]] | None = None,
        earnings_results: list[dict[str, Any]] | None = None,
    ) -> ChartAnnotationBundle:
        bars_all = series.bars
        if not bars_all or spot <= 0:
            return ChartAnnotationBundle()

        bars = bars_all[-visible_limit:] if (visible_limit > 0 and len(bars_all) > visible_limit) else bars_all
        n = len(bars)
        atr = series.latest_atr if series.latest_atr > 0 else max(spot * 0.025, 0.25)
        sma20_last = series.sma20[-1] if (series.sma20 and series.sma20[-1] is not None) else None

        vis_high = max(b.high for b in bars)
        vis_low = min(b.low for b in bars)
        vis_span = max(vis_high - vis_low, spot * 0.02, atr * 2.0)
        is_intraday_span = vis_span < spot * 0.14
        min_ray_gap = max(vis_span * 0.09, atr * 0.9) if is_intraday_span else max(vis_span * 0.075, spot * 0.022)

        rays: list[AnnotatedRay] = []
        used_prices: list[float] = []

        def _too_close(p: float, gap: float = min_ray_gap) -> bool:
            return any(abs(p - up) < gap for up in used_prices)

        # ------------------------------------------------------------------
        # 1. ANCHORED RESISTANCE & KEY PIVOT RAYS (Solid Red, above spot)
        # ------------------------------------------------------------------
        swing_highs = self._find_swing_highs(bars)
        # Sort by price descending so major structural peaks anchor clean red rays
        res_candidates: list[tuple[float, int, str]] = []
        res_min_mult = 1.004 if is_intraday_span else 1.015
        for idx, hi in sorted(swing_highs, key=lambda x: -x[1]):
            if spot * res_min_mult <= hi <= max(vis_high * 1.02, spot * 1.85):
                if all(abs(hi - rp) >= min_ray_gap for rp, _, _ in res_candidates):
                    res_candidates.append((hi, idx, "swing"))
            if len(res_candidates) >= 4:
                break

        # Reserve slots cleanly: top 2 macro swing highs + 20-SMA inflection pivot + nearest L2 Ask Wall
        swing_top = res_candidates[:2]
        pivot_and_ask: list[tuple[float, int, str]] = []

        # Key 20-SMA inflection pivot above spot ("imp to hold & get above")
        if sma20_last and spot * 1.02 <= sma20_last <= vis_high * 1.02:
            if all(abs(sma20_last - rp) >= min_ray_gap * 0.75 for rp, _, _ in swing_top):
                origin = self._find_nearest_touch_origin(bars, sma20_last, side="high", default_idx=max(0, int(n * 0.55)))
                pivot_and_ask.append((round(sma20_last, 2), origin, "pivot"))

        # Nearest strong L2 Ask Wall right above spot ("to clear (Ask Wall)")
        if l2_book and l2_book.ask_walls:
            for w in l2_book.ask_walls:
                if spot * 1.005 <= w.price <= spot * 1.25:
                    if all(abs(w.price - rp) >= min_ray_gap * 0.55 for rp, _, _ in [*swing_top, *pivot_and_ask]):
                        pivot_and_ask.append((round(w.price, 2), max(0, n - 14), "ask"))
                    break

        # Fill up to 4 total overhead rays with next distinct swing highs if room remains
        chosen_res = [*swing_top, *pivot_and_ask]
        for cand in res_candidates[2:]:
            if len(chosen_res) >= 4:
                break
            if all(abs(cand[0] - rp) >= min_ray_gap * 0.75 for rp, _, _ in chosen_res):
                chosen_res.append(cand)
        chosen_res.sort(key=lambda x: -x[0])
        for r_idx, (rp, origin_i, r_src) in enumerate(chosen_res):
            if _too_close(rp, min_ray_gap * 0.7):
                continue
            p_str = _fmt_price(rp)
            if r_src == "pivot" or (r_idx == len(chosen_res) - 1 and len(chosen_res) >= 2 and rp <= spot * 1.22):
                kind = "pivot"
                lbl = f"{p_str} imp to hold & get above"
                hdr = f"🔴 Key Inflection Pivot ({p_str})"
                take = f"Important resistance/pivot shelf anchored from {bars[origin_i].timestamp[:10]} — must reclaim & hold above {p_str} to flip momentum bullish."
                col = "#f43f5e"
                pill = f"{p_str} PIVOT"
            elif r_src == "ask":
                kind = "resistance"
                lbl = f"{p_str} to clear (Ask Wall)"
                hdr = f"🔴 Overhead L2 Ask Wall ({p_str})"
                take = f"Active live Level-2 supply ceiling near {p_str} — watch for rejection or heavy-volume breakout."
                col = "#fb7185"
                pill = f"{p_str} ASK"
            else:
                kind = "resistance"
                lbl = f"Resistance {p_str}"
                hdr = f"🔴 Structural Resistance ({p_str})"
                take = f"Historical swing-high supply shelf anchored at {bars[origin_i].timestamp[:10]} ({p_str}) — profit-harvest / overhead resistance zone."
                col = "#ef4444"
                pill = f"{p_str} RES"
            rays.append(
                AnnotatedRay(
                    kind=kind,
                    price=round(rp, 2),
                    origin_idx=origin_i,
                    label=lbl,
                    color=col,
                    pill_text=pill,
                    action_header=hdr,
                    action_take=take,
                )
            )
            used_prices.append(rp)

        # ------------------------------------------------------------------
        # 2. TOP UPSIDE TARGET RAY (Bright Solid Green, above highest resistance)
        # ------------------------------------------------------------------
        top_anchor = max((r.price for r in rays), default=vis_high)
        target_p = round(max(top_anchor + max(atr * 1.1, vis_span * 0.08), vis_high * 1.03), 2)
        if not _too_close(target_p, min_ray_gap * 0.65):
            t_str = _fmt_price(target_p)
            rays.append(
                AnnotatedRay(
                    kind="target",
                    price=target_p,
                    origin_idx=max(0, int(n * 0.42)),
                    label=f"Target {t_str}",
                    color="#4ade80",
                    pill_text=f"{t_str} TGT",
                    action_header=f"🎯 Upside Expansion Target ({t_str})",
                    action_take=f"Projected upside breakout target above { _fmt_price(top_anchor) } structural resistance if trend reclaims and expands on volume.",
                )
            )
            used_prices.append(target_p)

        # ------------------------------------------------------------------
        # 3. ANCHORED SUPPORT RAYS (Solid Green — S1 / S2 / S3 6-Factor Floors)
        # ------------------------------------------------------------------
        sup_specs = [
            ("S1", lambda p, sc: f"{_fmt_price(p)} Support (S1 · {sc}/100)", "#22c55e"),
            ("S2", lambda p, sc: f"{_fmt_price(p)} need to hold (S2 · {sc}/100)", "#10b981"),
            ("S3", lambda p, sc: f"Support {_fmt_price(p)} (S3 · {sc}/100)", "#16a34a"),
        ]
        if support_levels:
            ordered_sup = sorted(support_levels[:3], key=lambda s: -s.price)
            for idx_s, sup in enumerate(ordered_sup):
                tier, lbl_fn, col = sup_specs[min(idx_s, len(sup_specs) - 1)]
                sp = round(sup.price, 2)
                origin_i = self._find_nearest_touch_origin(
                    bars, sp, side="low", default_idx=max(0, int(n * (0.65 - 0.22 * idx_s)))
                )
                sc_int = int(round(sup.factors.total_score))
                delta_tag = f"{sup.delta_status} ({sup.delta_pct:+.0f}%)" if sup.delta_pct is not None else sup.delta_status
                react_tag = (
                    f"{sup.reaction_label} {sup.reaction_holds}/{sup.reaction_touches} (+{sup.reaction_avg_bounce_pct:.1f}%)"
                    if sup.reaction_touches > 0
                    else "UNTESTED"
                )
                shs_int = int(round(sup.cluster_bid_shares))
                if shs_int >= 1_000_000:
                    shs_short = f"{shs_int / 1_000_000:.1f}M"
                elif shs_int >= 1_000:
                    shs_short = f"{shs_int / 1_000:.1f}k"
                else:
                    shs_short = str(shs_int)
                pill_cnt = (
                    f"·{shs_short}"
                    if shs_int > 0
                    else (f"({sup.reaction_holds}/{sup.reaction_touches})" if sup.reaction_touches > 0 else f"({sc_int})")
                )
                lbl_cnt = f" · {shs_short} shs ({sup.cluster_tick_count} bids)" if shs_int > 0 else ""
                rays.append(
                    AnnotatedRay(
                        kind="support",
                        price=sp,
                        origin_idx=origin_i,
                        label=lbl_fn(sp, sc_int) + lbl_cnt,
                        color=col,
                        pill_text=f"{_fmt_price(sp)} {tier} {pill_cnt}",
                        action_header=f"🟢 {tier} L2 Bid Floor ({_fmt_price(sp)} · {shs_int:,} shs · {sup.cluster_tick_count} bids · {sup.factors.total_score:.1f}/100)",
                        action_take=(
                            f"Anchored at {bars[origin_i].timestamp[:10]} · Zone {_fmt_price(sup.cluster_low)}–{_fmt_price(sup.cluster_high)} "
                            f"({sup.cluster_tick_count} bid ticks {sup.concentration_label}) · Imbal {sup.local_imbalance_ratio:.2f}x loc / {sup.book_imbalance_ratio:.2f}x bk · "
                            f"ΔTime {delta_tag} · React {react_tag}. "
                            f"RVOL Rule: Quiet red (<0.9x) + green bounce (>=1.5x) = HOLD; heavy red (>=1.5x) slice = BROKEN, wait for next floor!"
                        ),
                    )
                )
                used_prices.append(sp)

        # ------------------------------------------------------------------
        # 4. DIAGONAL WHITE PULLBACK CHANNELS & GOLDEN SUPPORT TOUCH DOTS
        # ------------------------------------------------------------------
        channels = self._detect_pullback_channels(bars, atr)

        # ------------------------------------------------------------------
        # 5. CATALYST EVENT HIGHLIGHT BOXES (100% Ticker-Specific & Dynamic)
        # ------------------------------------------------------------------
        effective_events = (
            event_windows
            if event_windows
            else self._derive_ticker_event_windows(series.symbol, bars, earnings_results)
        )
        boxes = self._build_event_boxes(bars, atr, effective_events)

        return ChartAnnotationBundle(
            rays=tuple(rays),
            channels=tuple(channels),
            event_boxes=tuple(boxes),
        )

    @staticmethod
    def _find_swing_highs(bars: tuple[OHLCVBar, ...], window: int = 3) -> list[tuple[int, float]]:
        n = len(bars)
        out: list[tuple[int, float]] = []
        if n < 2 * window + 1:
            return out
        for i in range(window, n - window):
            hi = bars[i].high
            if all(hi >= bars[j].high for j in range(i - window, i + window + 1) if j != i):
                out.append((i, hi))
        return out

    @staticmethod
    def _find_nearest_touch_origin(
        bars: tuple[OHLCVBar, ...],
        level: float,
        side: str,
        default_idx: int,
    ) -> int:
        """Finds the earliest clear historical touch in the visible slice so the ray extends cleanly rightward."""
        tol = max(level * 0.016, 0.15)
        for i, b in enumerate(bars):
            if side == "low":
                if abs(b.low - level) <= tol or (b.low <= level <= b.high):
                    return i
            else:
                if abs(b.high - level) <= tol or (b.low <= level <= b.high):
                    return i
        # Nearest bar by proximity if never directly touched inside slice
        best_i = min(
            range(len(bars)),
            key=lambda i: abs((bars[i].low if side == "low" else bars[i].high) - level),
        )
        return best_i if best_i < len(bars) - 2 else default_idx

    @staticmethod
    def _detect_pullback_channels(
        bars: tuple[OHLCVBar, ...], atr: float
    ) -> list[DiagonalChannel]:
        """Finds up to 2 crisp historical pullback / consolidation channels (thin white parallel rails)."""
        n = len(bars)
        if n < 22:
            return []

        channels: list[DiagonalChannel] = []
        # Scan two non-overlapping windows inside the visible chart (mid-left and recent-mid)
        win_len = max(10, min(22, n // 4))
        scan_starts = [max(2, int(n * 0.14)), max(2, int(n * 0.44))]

        for s_start in scan_starts:
            best_chan: DiagonalChannel | None = None
            best_score = -1.0
            max_start = min(n - win_len - 2, s_start + max(6, n // 5))
            for i0 in range(s_start, max(s_start + 1, max_start), 2):
                i1 = min(n - 2, i0 + win_len)
                seg = bars[i0 : i1 + 1]
                k = len(seg)
                if k < 9:
                    continue
                # Linear slope of highs and lows
                xs = list(range(k))
                mx = (k - 1) / 2.0
                denom = sum((x - mx) ** 2 for x in xs) or 1.0
                hi_y = [b.high for b in seg]
                lo_y = [b.low for b in seg]
                m_hi = sum(hi_y) / k
                m_lo = sum(lo_y) / k
                slope_hi = sum((x - mx) * (y - m_hi) for x, y in zip(xs, hi_y)) / denom
                slope_lo = sum((x - mx) * (y - m_lo) for x, y in zip(xs, lo_y)) / denom

                # Require genuine diagonal slope (falling pullback flag or rising channel) & parallel rails
                avg_slope = 0.5 * (slope_hi + slope_lo)
                slope_mag = abs(avg_slope) * k
                if slope_mag < max(atr * 0.75, seg[0].close * 0.025):
                    continue
                if slope_hi * slope_lo <= 0:
                    continue
                slope_ratio = min(abs(slope_hi), abs(slope_lo)) / max(abs(slope_hi), abs(slope_lo), 1e-6)
                if slope_ratio < 0.45:
                    continue

                # Fit tight enveloping parallel upper & lower lines using avg_slope
                upper_off = max(b.high - avg_slope * x for x, b in enumerate(seg))
                lower_off = min(b.low - avg_slope * x for x, b in enumerate(seg))
                chan_height = upper_off - lower_off
                if chan_height <= 0 or chan_height > max(atr * 4.2, seg[0].close * 0.24):
                    continue

                # Count clean touches on both rails
                tol = max(chan_height * 0.14, atr * 0.20)
                u_touches = 0
                l_points: list[tuple[int, float]] = []
                for x, b in enumerate(seg):
                    if abs(b.high - (avg_slope * x + upper_off)) <= tol:
                        u_touches += 1
                    if abs(b.low - (avg_slope * x + lower_off)) <= tol:
                        l_points.append((i0 + x, b.low))

                if u_touches >= 2 and len(l_points) >= 2:
                    score = u_touches + len(l_points) + slope_ratio * 2.0
                    if score > best_score:
                        best_score = score
                        best_chan = DiagonalChannel(
                            start_idx=i0,
                            end_idx=i1,
                            upper_start=upper_off,
                            upper_end=avg_slope * (k - 1) + upper_off,
                            lower_start=lower_off,
                            lower_end=avg_slope * (k - 1) + lower_off,
                            touch_points=tuple(l_points[:4]),
                            label="Support" if avg_slope < 0 else "Trend Channel",
                        )
            if best_chan:
                if not any(not (best_chan.end_idx < c.start_idx or best_chan.start_idx > c.end_idx) for c in channels):
                    channels.append(best_chan)
        return channels[:2]

    @staticmethod
    def _derive_ticker_event_windows(
        symbol: str,
        bars: tuple[OHLCVBar, ...],
        earnings_results: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        """Derives 100% ticker-specific event highlight boxes from live earnings & OHLCV bars.

        Never injects static or reference-screenshot IPO/event labels.
        """
        if not bars:
            return []
        first_d = bars[0].timestamp[:10]
        last_d = bars[-1].timestamp[:10]
        sym_up = (symbol or "").upper()
        dates = [b.timestamp[:10] for b in bars]

        derived: list[dict[str, Any]] = []
        used_bar_idxs: list[int] = []

        # Priority 1: Verified reported quarterly earnings for this exact ticker inside the visible slice
        raw_rows: list[dict[str, Any]] = []
        if isinstance(earnings_results, list):
            raw_rows = [r for r in earnings_results if isinstance(r, dict)]
        elif isinstance(earnings_results, dict):
            data = earnings_results.get("data", earnings_results)
            if isinstance(data, dict) and isinstance(data.get("results"), list):
                raw_rows = [r for r in data["results"] if isinstance(r, dict)]

        visible_earnings: list[dict[str, Any]] = []
        for row in raw_rows:
            row_sym = str(row.get("symbol", "")).upper()
            if row_sym and sym_up and row_sym != sym_up:
                continue
            rep = row.get("report") if isinstance(row.get("report"), dict) else {}
            r_date = str(rep.get("date") or row.get("report_date") or "")[:10]
            if not r_date or not (first_d <= r_date <= last_d):
                continue
            eps = row.get("eps") if isinstance(row.get("eps"), dict) else {}
            actual = eps.get("actual")
            estimate = eps.get("estimate")
            if actual in (None, ""):
                continue
            try:
                act_f = float(actual)
            except (TypeError, ValueError):
                continue
            est_f: float | None = None
            if estimate not in (None, ""):
                try:
                    est_f = float(estimate)
                except (TypeError, ValueError):
                    est_f = None
            q_num = row.get("quarter")
            q_tag = f"Q{q_num}" if q_num not in (None, "") else "EPS"
            visible_earnings.append(
                {
                    "date": r_date,
                    "q_tag": q_tag,
                    "actual": act_f,
                    "estimate": est_f,
                }
            )

        visible_earnings.sort(key=lambda x: x["date"])
        for ev in visible_earnings[-2:]:
            r_date = ev["date"]
            matches = [i for i, d in enumerate(dates) if d >= r_date]
            if not matches:
                continue
            anchor_i = matches[0]
            end_i = min(len(bars) - 1, anchor_i + 2)
            # Color box by post-earnings price reaction (blue/emerald if held up, rose if sold off)
            pre_close = bars[max(0, anchor_i - 1)].close
            post_close = bars[end_i].close
            box_color = "#38bdf8" if post_close >= pre_close * 0.985 else "#f43f5e"
            act_f = ev["actual"]
            est_f = ev["estimate"]
            if est_f is not None:
                verdict = "Beat" if act_f > est_f else ("Miss" if act_f < est_f else "In-Line")
                lbl = f"{ev['q_tag']} EPS ${act_f:.2f} {verdict}"
                note = f"{r_date} reported EPS ${act_f:.2f} vs ${est_f:.2f} est"
            else:
                lbl = f"{ev['q_tag']} EPS ${act_f:.2f}"
                note = f"{r_date} reported EPS ${act_f:.2f}"
            derived.append(
                {
                    "start_date": dates[anchor_i],
                    "end_date": dates[end_i],
                    "label": lbl,
                    "color": box_color,
                    "note": note,
                }
            )
            used_bar_idxs.append(anchor_i)

        # Priority 2: If fewer than 2 earnings boxes, highlight visible major flush low (strictly data-driven)
        if len(derived) < 2 and len(bars) >= 18:
            vis_high = max(b.high for b in bars)
            min_i = min(range(len(bars)), key=lambda i: bars[i].low)
            min_bar = bars[min_i]
            drawdown_pct = ((vis_high - min_bar.low) / max(vis_high, 1e-6)) * 100.0
            far_from_used = all(abs(min_i - ui) >= 6 for ui in used_bar_idxs)
            if drawdown_pct >= 8.0 and far_from_used and 2 <= min_i <= len(bars) - 2:
                mon_names = (
                    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
                    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
                )
                d_str = dates[min_i]
                try:
                    m_idx = int(d_str[5:7])
                    day_num = int(d_str[8:10])
                    short_d = f"{mon_names[m_idx]} {day_num}"
                except (ValueError, IndexError):
                    short_d = d_str
                derived.append(
                    {
                        "start_date": dates[max(0, min_i - 1)],
                        "end_date": dates[min(len(bars) - 1, min_i + 1)],
                        "label": f"{short_d} Swing Low ({_fmt_price(min_bar.low)})",
                        "color": "#f59e0b",
                        "note": f"Visible range low {_fmt_price(min_bar.low)} (-{drawdown_pct:.1f}% off visible high)",
                    }
                )

        return derived[:3]

    @staticmethod
    def _build_event_boxes(
        bars: tuple[OHLCVBar, ...],
        atr: float,
        event_windows: list[dict[str, Any]],
    ) -> list[EventBoxAnnotation]:
        if not bars or not event_windows:
            return []
        dates = [b.timestamp[:10] for b in bars]
        boxes: list[EventBoxAnnotation] = []
        for ev in event_windows[:4]:
            s_date = str(ev.get("start_date", ""))[:10]
            e_date = str(ev.get("end_date", s_date))[:10]
            lbl = str(ev.get("label", "")).strip()
            if not s_date or not lbl:
                continue
            idxs = [i for i, d in enumerate(dates) if s_date <= d <= e_date]
            if not idxs:
                # Try nearest single trading date within 4 calendar days
                matches = [i for i, d in enumerate(dates) if d >= s_date]
                if not matches:
                    continue
                i0 = matches[0]
                i1 = min(len(bars) - 1, i0 + 3)
            else:
                i0 = max(0, idxs[0] - 1)
                i1 = min(len(bars) - 1, idxs[-1] + 1)
            seg = bars[i0 : i1 + 1]
            hi = max(b.high for b in seg) + atr * 0.25
            lo = min(b.low for b in seg) - atr * 0.25
            boxes.append(
                EventBoxAnnotation(
                    start_idx=i0,
                    end_idx=i1,
                    price_high=hi,
                    price_low=lo,
                    label=lbl,
                    color=str(ev.get("color", "#f43f5e")),
                    note=str(ev.get("note", "")),
                )
            )
        return boxes
