"""6-Factor Institutional S1 / S2 / S3 Support Level Engine (MVVMC Domain Service — Rule 4 & 5).

Scores candidate support zones below live spot across 6 verifiable microstructure & reaction factors:
  1. Bid Price & Resting Bid Quantity (0-20 pts)
  2. Competing Ask Liquidity directly overhead (0-15 pts)
  3. Bid / Ask Imbalance — local zone + ±15% book (0-15 pts)
  4. Concentration & Multi-Tick Layering vs. single-tick spoof risk (0-15 pts)
  5. Changes in Liquidity Over Time across timestamped L2 snapshots (0-15 pts)
  6. Actual Historical & Intraday Price Reaction upon approach (0-20 pts)
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import (
    L2OrderBookSnapshot,
    L2Wall,
    OHLCVBar,
    SupportFactorBreakdown,
    SupportLevelAssessment,
    TimeframeSeries,
)


@dataclass
class _CandidateZone:
    anchor_price: float
    cluster_low: float
    cluster_high: float
    bid_shares: float
    bid_usd: float
    tick_walls: list[L2Wall]
    is_structural_seed: bool = False


class InstitutionalSupportLevelEngine:
    """Implements SupportLevelScorerProtocol with pure, deterministic 6-factor microstructure scoring."""

    def compute_support_levels(
        self,
        spot: float,
        l2_book: L2OrderBookSnapshot | None,
        l2_history: tuple[L2OrderBookSnapshot, ...] = (),
        daily: TimeframeSeries | None = None,
        weekly: TimeframeSeries | None = None,
        intraday_bars: tuple[OHLCVBar, ...] = (),
    ) -> tuple[SupportLevelAssessment, ...]:
        if spot <= 0:
            return ()

        atr = daily.latest_atr if daily else max(spot * 0.025, 0.5)
        cluster_tol = max(spot * 0.004, min(atr * 0.16, spot * 0.0075))
        min_ok = spot * 0.55
        max_ok = spot * 0.999

        bids = list((l2_book.all_bids or l2_book.bid_walls) if l2_book else ())
        asks = list((l2_book.all_asks or l2_book.ask_walls) if l2_book else ())
        eligible_bids = [w for w in bids if min_ok <= w.price <= max_ok and w.shares > 0]

        # 1. Build Bid Liquidity Clusters (greedy peak-notional anchor clustering)
        zones = self._build_bid_clusters(eligible_bids, cluster_tol)

        # 2. Seed historical structural swing lows so proven price-reaction levels also compete
        structural_prices = self._extract_structural_lows(spot, min_ok, daily, weekly, intraday_bars)
        for sp in structural_prices:
            if not any(abs(z.anchor_price - sp) <= cluster_tol for z in zones):
                in_zone = [w for w in eligible_bids if abs(w.price - sp) <= cluster_tol]
                b_shs = sum(w.shares for w in in_zone)
                b_usd = sum(w.notional_usd for w in in_zone)
                zones.append(
                    _CandidateZone(
                        anchor_price=round(sp, 2),
                        cluster_low=round(min((w.price for w in in_zone), default=sp), 2),
                        cluster_high=round(max((w.price for w in in_zone), default=sp), 2),
                        bid_shares=b_shs,
                        bid_usd=b_usd,
                        tick_walls=in_zone,
                        is_structural_seed=True,
                    )
                )

        # Backfill default ATR-stepped structural zones if fewer than 3 distinct candidates exist
        if len(zones) < 3:
            for mult in (0.975, 0.935, 0.885, 0.82):
                cand_p = round(spot * mult, 2)
                if min_ok <= cand_p < max_ok and not any(abs(z.anchor_price - cand_p) <= cluster_tol for z in zones):
                    zones.append(
                        _CandidateZone(
                            anchor_price=cand_p,
                            cluster_low=cand_p,
                            cluster_high=cand_p,
                            bid_shares=0.0,
                            bid_usd=0.0,
                            tick_walls=[],
                            is_structural_seed=True,
                        )
                    )

        near_bid_usd = (
            l2_book.near_bid_usd
            if (l2_book and l2_book.near_bid_usd > 0)
            else sum(w.notional_usd for w in eligible_bids)
        )
        max_cluster_usd = max((z.bid_usd for z in zones), default=1.0) or 1.0
        book_ratio = l2_book.bid_ask_ratio if l2_book else 1.0

        # Chronological history excluding identical current snapshot if caller included it at end
        prior_snaps = self._filter_prior_snapshots(l2_book, l2_history)

        # 3. Score EVERY candidate across all 6 institutional factors
        scored: list[SupportLevelAssessment] = []
        for z in zones:
            scored.append(
                self._score_candidate(
                    zone=z,
                    spot=spot,
                    atr=atr,
                    cluster_tol=cluster_tol,
                    asks=asks,
                    near_bid_usd=near_bid_usd,
                    max_cluster_usd=max_cluster_usd,
                    book_ratio=book_ratio,
                    prior_snaps=prior_snaps,
                    daily=daily,
                    intraday_bars=intraday_bars,
                )
            )

        # 4. Select tiered, well-separated S1 (Primary) > S2 (Deep) > S3 (Structural)
        return self._select_s1_s2_s3(scored, spot, atr)

    @staticmethod
    def _build_bid_clusters(
        eligible_bids: list[L2Wall], cluster_tol: float
    ) -> list[_CandidateZone]:
        if not eligible_bids:
            return []
        ordered = sorted(eligible_bids, key=lambda w: (-w.notional_usd, -w.price))
        used: set[int] = set()
        zones: list[_CandidateZone] = []

        for idx, anchor in enumerate(ordered):
            if idx in used:
                continue
            members: list[L2Wall] = [anchor]
            used.add(idx)
            for j, other in enumerate(ordered):
                if j in used:
                    continue
                if abs(other.price - anchor.price) <= cluster_tol:
                    members.append(other)
                    used.add(j)

            total_shs = sum(w.shares for w in members)
            total_usd = sum(w.notional_usd for w in members)
            # Use volume-weighted cluster center nudged toward strongest resting wall price
            vw_price = sum(w.price * w.notional_usd for w in members) / max(total_usd, 1e-6)
            rep_price = anchor.price if anchor.notional_usd >= 0.55 * total_usd else vw_price
            zones.append(
                _CandidateZone(
                    anchor_price=round(rep_price, 2),
                    cluster_low=round(min(w.price for w in members), 2),
                    cluster_high=round(max(w.price for w in members), 2),
                    bid_shares=total_shs,
                    bid_usd=total_usd,
                    tick_walls=members,
                )
            )
            if len(zones) >= 18:
                break
        return zones

    @staticmethod
    def _extract_structural_lows(
        spot: float,
        min_ok: float,
        daily: TimeframeSeries | None,
        weekly: TimeframeSeries | None,
        intraday_bars: tuple[OHLCVBar, ...],
    ) -> list[float]:
        lows: list[float] = []
        if intraday_bars and len(intraday_bars) >= 4:
            # Key intraday absorption low
            i_low = min(b.low for b in intraday_bars)
            if min_ok <= i_low <= spot * 0.998:
                lows.append(i_low)
        if daily and daily.bars:
            bars = daily.bars
            for win in (10, 25, 65, 160):
                seg = bars[-win:] if len(bars) >= win else bars
                if seg:
                    lv = min(b.low for b in seg)
                    if min_ok <= lv <= spot * 0.996:
                        lows.append(lv)
            # Also add recent 5-bar local swing lows in last 65 daily bars
            recent = bars[-65:] if len(bars) > 65 else bars
            for i in range(2, len(recent) - 2):
                cur = recent[i].low
                if (
                    min_ok <= cur <= spot * 0.996
                    and cur <= recent[i - 1].low
                    and cur <= recent[i - 2].low
                    and cur <= recent[i + 1].low
                    and cur <= recent[i + 2].low
                ):
                    lows.append(cur)
        if weekly and weekly.bars:
            for win in (12, 52):
                seg = weekly.bars[-win:] if len(weekly.bars) >= win else weekly.bars
                if seg:
                    lv = min(b.low for b in seg)
                    if min_ok <= lv <= spot * 0.995:
                        lows.append(lv)
        return lows

    @staticmethod
    def _filter_prior_snapshots(
        current: L2OrderBookSnapshot | None,
        history: tuple[L2OrderBookSnapshot, ...],
    ) -> list[L2OrderBookSnapshot]:
        if not history:
            return []
        priors: list[L2OrderBookSnapshot] = []
        cur_ts = current.captured_at if current else ""
        for snap in history:
            if current is not None and snap is current:
                continue
            if cur_ts and snap.captured_at and snap.captured_at == cur_ts:
                continue
            priors.append(snap)
        return priors

    def _score_candidate(
        self,
        zone: _CandidateZone,
        spot: float,
        atr: float,
        cluster_tol: float,
        asks: list[L2Wall],
        near_bid_usd: float,
        max_cluster_usd: float,
        book_ratio: float,
        prior_snaps: list[L2OrderBookSnapshot],
        daily: TimeframeSeries | None,
        intraday_bars: tuple[OHLCVBar, ...],
    ) -> SupportLevelAssessment:
        p = zone.anchor_price
        dist_pct = max(0.0, (spot - p) / max(spot, 1e-6))

        # --- FACTOR 1: Bid Price & Resting Bid Quantity (0-20) ---
        if zone.bid_usd > 0:
            rel_max = min(1.0, zone.bid_usd / max(max_cluster_usd, 1.0))
            rel_book = min(1.0, (zone.bid_usd / max(near_bid_usd, 1.0)) / 0.22)
            qty_pts = 14.0 * (0.60 * rel_max + 0.40 * rel_book)
        else:
            qty_pts = 0.0

        # Actionable distance proximity score (0-6 pts)
        if 0.004 <= dist_pct <= 0.12:
            prox_pts = 6.0
        elif dist_pct < 0.004:
            prox_pts = 4.2
        elif dist_pct <= 0.20:
            prox_pts = 4.8
        else:
            prox_pts = 3.0
        f1 = min(20.0, round(qty_pts + prox_pts, 2))

        # --- FACTOR 2: Competing Ask Liquidity Overhead (0-15) ---
        # Distance-decayed overhead asks within +10% above candidate level p:
        # asks within +3% directly cap bounce (1.0x), +3%-6% moderate (0.55x), +6%-10% distant (0.20x).
        ask_ceiling = p * 1.10
        competing_asks = [a for a in asks if p < a.price <= ask_ceiling and a.shares > 0]
        comp_ask_shs = sum(a.shares for a in competing_asks)
        comp_ask_usd = sum(a.notional_usd for a in competing_asks)
        weighted_ask_usd = 0.0
        for a in competing_asks:
            rel_gap = (a.price - p) / max(p, 1e-6)
            if rel_gap <= 0.03:
                w_mult = 1.0
            elif rel_gap <= 0.06:
                w_mult = 0.55
            else:
                w_mult = 0.20
            weighted_ask_usd += a.notional_usd * w_mult

        if not asks:
            f2 = 9.0  # No L2 asks available (e.g. cash index) -> neutral
        elif not competing_asks:
            # Clean air directly above this support zone (no asks inside +10%)
            f2 = 13.5 if zone.bid_usd > 0 else 10.5
        elif zone.bid_usd <= 0:
            f2 = 5.5 if weighted_ask_usd > 0 else 9.0
        else:
            ask_pressure = weighted_ask_usd / max(zone.bid_usd, 1.0)
            if ask_pressure <= 0.35:
                f2 = 15.0
            elif ask_pressure <= 0.75:
                f2 = 13.5 - ((ask_pressure - 0.35) / 0.40) * 2.5
            elif ask_pressure <= 1.50:
                f2 = 11.0 - ((ask_pressure - 0.75) / 0.75) * 4.0
            elif ask_pressure <= 3.00:
                f2 = 7.0 - ((ask_pressure - 1.50) / 1.50) * 4.0
            else:
                f2 = max(1.0, 3.0 - min(2.0, (ask_pressure - 3.0) * 0.4))
        f2 = round(min(15.0, max(1.0, f2)), 2)

        # --- FACTOR 3: Bid / Ask Imbalance — Local Zone + ±15% Book (0-15) ---
        local_ask_band = [a for a in asks if p < a.price <= p + max(4.0 * cluster_tol, spot * 0.025)]
        local_ask_usd = sum(a.notional_usd for a in local_ask_band)
        if zone.bid_usd > 0 and local_ask_usd > 0:
            local_ratio = zone.bid_usd / local_ask_usd
        elif zone.bid_usd > 0 and local_ask_usd == 0:
            local_ratio = 2.5
        elif zone.bid_usd == 0 and local_ask_usd > 0:
            local_ratio = 0.25
        else:
            local_ratio = book_ratio

        eff_ratio = 0.60 * min(local_ratio, 3.5) + 0.40 * min(book_ratio, 3.5)
        if eff_ratio >= 1.80:
            f3 = min(15.0, 13.5 + (eff_ratio - 1.80) * 1.0)
        elif eff_ratio >= 1.15:
            f3 = 10.0 + ((eff_ratio - 1.15) / 0.65) * 3.5
        elif eff_ratio >= 0.85:
            f3 = 7.5 + ((eff_ratio - 0.85) / 0.30) * 2.5
        elif eff_ratio >= 0.50:
            f3 = 4.0 + ((eff_ratio - 0.50) / 0.35) * 3.5
        else:
            f3 = max(1.0, 4.0 * (eff_ratio / 0.50))
        f3 = round(min(15.0, max(1.0, f3)), 2)

        # --- FACTOR 4: Concentration & Multi-Tick Layering (0-15) ---
        n_ticks = len(zone.tick_walls)
        share_pct = (zone.bid_usd / max(near_bid_usd, 1.0)) * 100.0 if near_bid_usd > 0 else 0.0
        if n_ticks == 0 or zone.bid_usd <= 0:
            hhi = 0.0
            conc_lbl = "STRUCTURAL"
            f4 = 5.5
        else:
            hhi = sum((w.notional_usd / max(zone.bid_usd, 1e-6)) ** 2 for w in zone.tick_walls)
            if n_ticks >= 3 and hhi <= 0.68 and share_pct >= 4.0:
                conc_lbl = "LAYERED POCKET"
                f4 = min(15.0, 11.5 + min(3.5, (share_pct / 15.0) * 2.5 + (1.0 - hhi) * 1.5))
            elif n_ticks >= 2 and share_pct >= 3.0:
                conc_lbl = "CONCENTRATED"
                f4 = min(12.5, 8.5 + min(4.0, (share_pct / 15.0) * 3.0 + (1.0 - hhi) * 1.2))
            elif n_ticks == 1 and share_pct >= 5.0:
                # Single isolated tick — meaningful size, but higher spoof/pull risk than layered pocket
                conc_lbl = "SINGLE-TICK"
                f4 = min(8.2, 5.8 + min(2.4, share_pct / 12.0))
            else:
                conc_lbl = "THIN"
                f4 = max(2.0, min(6.0, 2.0 + share_pct))
        f4 = round(f4, 2)

        # --- FACTOR 5: Changes in Liquidity Over Time (0-15) ---
        f5, delta_status, delta_pct = self._score_liquidity_delta(
            zone_price=p,
            cluster_tol=cluster_tol,
            now_shares=zone.bid_shares,
            prior_snaps=prior_snaps,
        )

        # --- FACTOR 6: Price Reaction Upon Approach (0-20) ---
        (
            f6,
            touches,
            holds,
            slices,
            hold_rate_pct,
            avg_bounce_pct,
            react_lbl,
        ) = self._score_price_reaction(
            level=p,
            atr=atr,
            daily=daily,
            intraday_bars=intraday_bars,
        )

        total = round(min(100.0, f1 + f2 + f3 + f4 + f5 + f6), 1)
        factors = SupportFactorBreakdown(
            bid_qty_score=f1,
            competing_ask_score=f2,
            imbalance_score=f3,
            concentration_score=f4,
            liquidity_delta_score=f5,
            price_reaction_score=f6,
            total_score=total,
        )

        delta_txt = (
            f"ΔL2 {delta_status} ({delta_pct:+.0f}%)"
            if delta_pct is not None
            else f"ΔL2 {delta_status}"
        )
        react_txt = (
            f"React {react_lbl} ({holds}/{touches} held, avg +{avg_bounce_pct:.1f}%)"
            if touches > 0
            else "React UNTESTED"
        )
        summary = (
            f"Score {total:.1f}/100 · Cluster {int(round(zone.bid_shares)):,} shs (${zone.bid_usd/1e6:.2f}M, {n_ticks} ticks {conc_lbl}) · "
            f"Overhead Asks {int(round(comp_ask_shs)):,} shs (${comp_ask_usd/1e6:.2f}M) · "
            f"Local B/A {local_ratio:.2f}x (Book {book_ratio:.2f}x) · {delta_txt} · {react_txt}."
        )

        return SupportLevelAssessment(
            tier="",
            price=p,
            cluster_low=zone.cluster_low,
            cluster_high=zone.cluster_high,
            cluster_bid_shares=zone.bid_shares,
            cluster_bid_usd=zone.bid_usd,
            cluster_tick_count=n_ticks,
            competing_ask_shares=comp_ask_shs,
            competing_ask_usd=comp_ask_usd,
            local_imbalance_ratio=local_ratio,
            book_imbalance_ratio=book_ratio,
            concentration_hhi=hhi,
            concentration_share_pct=share_pct,
            concentration_label=conc_lbl,
            delta_status=delta_status,
            delta_pct=delta_pct,
            delta_snapshots_used=1 + len(prior_snaps),
            reaction_touches=touches,
            reaction_holds=holds,
            reaction_slices=slices,
            reaction_hold_rate_pct=hold_rate_pct,
            reaction_avg_bounce_pct=avg_bounce_pct,
            reaction_label=react_lbl,
            factors=factors,
            summary_note=summary,
        )

    @staticmethod
    def _score_liquidity_delta(
        zone_price: float,
        cluster_tol: float,
        now_shares: float,
        prior_snaps: list[L2OrderBookSnapshot],
    ) -> tuple[float, str, float | None]:
        if not prior_snaps:
            return 7.5, "BASELINE", None

        def _shares_in_zone(snap: L2OrderBookSnapshot) -> float:
            src = snap.all_bids or snap.bid_walls
            return sum(w.shares for w in src if abs(w.price - zone_price) <= cluster_tol)

        hist_series = [_shares_in_zone(s) for s in prior_snaps]
        baseline = hist_series[0]
        peak_prior = max(hist_series)
        ref = peak_prior if (peak_prior > 0 and baseline == 0) else baseline

        if ref <= 0 and now_shares <= 0:
            return 6.5, "BASELINE", 0.0
        if ref <= 0 and now_shares > 0:
            return 14.0, "BUILDING", 100.0

        delta_pct = ((now_shares - ref) / max(ref, 1.0)) * 100.0
        # Also detect sharp recent pull from peak_prior (e.g. spoofed wall vanished!)
        peak_drop_pct = ((now_shares - peak_prior) / max(peak_prior, 1.0)) * 100.0 if peak_prior > 0 else delta_pct
        eff_delta = min(delta_pct, peak_drop_pct) if peak_drop_pct <= -45.0 else delta_pct

        if eff_delta >= 15.0:
            score = min(15.0, 12.0 + min(3.0, (eff_delta - 15.0) / 30.0))
            return round(score, 2), "BUILDING", eff_delta
        if eff_delta > -15.0:
            score = 10.8 + (eff_delta / 15.0) * 1.0
            return round(score, 2), "STICKY", eff_delta
        if eff_delta > -50.0:
            score = 4.5 + ((eff_delta + 50.0) / 35.0) * 3.0
            return round(score, 2), "DRAINING", eff_delta
        # Pulled / vanished liquidity wall (<= -50%)
        score = max(1.0, 3.5 + ((eff_delta + 50.0) / 50.0) * 2.5)
        return round(score, 2), "PULLED", eff_delta

    @staticmethod
    def _score_price_reaction(
        level: float,
        atr: float,
        daily: TimeframeSeries | None,
        intraday_bars: tuple[OHLCVBar, ...],
    ) -> tuple[float, int, int, int, float, float, str]:
        touches = 0
        holds = 0
        slices = 0
        bounce_pcts: list[float] = []
        vol_boosts = 0

        def _scan_bars(bars: tuple[OHLCVBar, ...] | list[OHLCVBar], tol: float, lookahead: int) -> None:
            nonlocal touches, holds, slices, vol_boosts
            if not bars:
                return
            vols = [b.volume for b in bars if b.volume > 0]
            avg_vol = (sum(vols) / len(vols)) if vols else 1.0
            last_touch_idx = -10
            for i, b in enumerate(bars):
                # Approach from above or testing the bid floor inside tolerance
                if b.low <= level + tol and b.high >= level - tol:
                    if i - last_touch_idx <= 2:
                        continue
                    touches += 1
                    last_touch_idx = i
                    fut = bars[i + 1 : min(len(bars), i + 1 + lookahead)]
                    max_fut_hi = max((x.high for x in fut), default=b.high)
                    max_fut_close = max((x.close for x in fut), default=b.close)
                    bounce_pct = max(0.0, (max(b.close, max_fut_hi) - level) / max(level, 1e-6) * 100.0)
                    lower_wick_ratio = b.lower_wick / max(b.range_size, 1e-6)
                    held_close = b.close >= level - 0.25 * tol or max_fut_close >= level + 0.25 * tol
                    if held_close and (lower_wick_ratio >= 0.22 or bounce_pct >= 0.45):
                        holds += 1
                        bounce_pcts.append(bounce_pct)
                        if b.volume >= 1.20 * avg_vol:
                            vol_boosts += 1
                    elif b.close < level - 0.50 * tol and max_fut_close < level:
                        slices += 1
                    elif held_close:
                        holds += 1
                        bounce_pcts.append(bounce_pct)

        if daily and daily.bars:
            d_bars = daily.bars[-120:] if len(daily.bars) > 120 else daily.bars
            d_tol = max(level * 0.008, min(atr * 0.35, level * 0.015))
            _scan_bars(d_bars, d_tol, lookahead=3)

        if intraday_bars:
            i_tol = max(level * 0.0035, min(atr * 0.12, level * 0.006))
            _scan_bars(intraday_bars, i_tol, lookahead=4)

        if touches == 0:
            return 7.5, 0, 0, 0, 0.0, 0.0, "UNTESTED"

        hold_rate = holds / touches
        hold_rate_pct = hold_rate * 100.0
        avg_bounce = (sum(bounce_pcts) / len(bounce_pcts)) if bounce_pcts else 0.0

        if holds >= 2 and hold_rate >= 0.68:
            lbl = "PROVEN BOUNCE"
            score = min(20.0, 14.5 + min(3.0, avg_bounce * 0.8) + min(2.5, vol_boosts * 1.0))
        elif holds >= 1 and hold_rate >= 0.65:
            lbl = "TESTED & HELD"
            score = min(17.5, 12.5 + min(3.0, avg_bounce * 0.9) + min(2.0, vol_boosts * 1.0))
        elif hold_rate >= 0.40:
            lbl = "MIXED"
            score = 8.0 + (hold_rate - 0.40) * 14.0
        else:
            lbl = "SLICED"
            score = max(1.5, 5.5 - slices * 1.2 + hold_rate * 4.0)

        return round(score, 2), touches, holds, slices, hold_rate_pct, avg_bounce, lbl

    @staticmethod
    def _select_s1_s2_s3(
        scored: list[SupportLevelAssessment],
        spot: float,
        atr: float,
    ) -> tuple[SupportLevelAssessment, ...]:
        if not scored:
            return ()

        min_sep = max(spot * 0.015, min(atr * 0.45, spot * 0.030))

        def _pick_best(
            pool: list[SupportLevelAssessment],
            min_dist_pct: float,
            max_dist_pct: float,
            upper_bound: float,
        ) -> SupportLevelAssessment | None:
            in_band = [
                c
                for c in pool
                if c.price <= upper_bound
                and min_dist_pct <= (spot - c.price) / max(spot, 1e-6) <= max_dist_pct
            ]
            if not in_band:
                in_band = [c for c in pool if c.price <= upper_bound]
            if not in_band:
                return None
            # Prefer highest composite score; tie-break by stronger bid notional then closer proximity
            return max(
                in_band,
                key=lambda c: (c.factors.total_score, c.cluster_bid_usd, -abs(spot - c.price)),
            )

        from dataclasses import replace

        selected: list[SupportLevelAssessment] = []
        used_prices: list[float] = []

        # S1: Primary institutional support (near-to-mid zone below spot: 0.1% to 6.5%)
        s1 = _pick_best(scored, 0.001, 0.065, spot * 0.999)
        if s1:
            selected.append(replace(s1, tier="S1"))
            used_prices.append(s1.price)

        # S2: Deep support cleanly separated below S1 (at least min_sep below S1)
        s1_cap = (selected[0].price - min_sep) if selected else spot * 0.96
        rem_s2 = [c for c in scored if c.price <= s1_cap]
        s2 = _pick_best(rem_s2, 0.025, 0.13, s1_cap)
        if s2:
            selected.append(replace(s2, tier="S2"))
            used_prices.append(s2.price)

        # S3: Structural defense cleanly separated below S2
        s2_cap = (selected[-1].price - min_sep) if selected else spot * 0.91
        rem_s3 = [c for c in scored if c.price <= s2_cap]
        s3 = _pick_best(rem_s3, 0.055, 0.30, s2_cap)
        if s3:
            selected.append(replace(s3, tier="S3"))
            used_prices.append(s3.price)

        # Guarantee 3 tiers descending even on ultra-tight books
        tier_names = ("S1", "S2", "S3")
        while len(selected) < 3:
            idx = len(selected)
            fallback_p = round((selected[-1].price if selected else spot) - max(min_sep, spot * 0.03), 2)
            fallback_p = max(0.01, fallback_p)
            fb_factors = SupportFactorBreakdown(4.0, 8.0, 7.5, 4.0, 7.5, 7.5, 38.5)
            selected.append(
                SupportLevelAssessment(
                    tier=tier_names[idx],
                    price=fallback_p,
                    cluster_low=fallback_p,
                    cluster_high=fallback_p,
                    cluster_bid_shares=0.0,
                    cluster_bid_usd=0.0,
                    cluster_tick_count=0,
                    competing_ask_shares=0.0,
                    competing_ask_usd=0.0,
                    local_imbalance_ratio=1.0,
                    book_imbalance_ratio=1.0,
                    concentration_hhi=0.0,
                    concentration_share_pct=0.0,
                    concentration_label="STRUCTURAL",
                    delta_status="BASELINE",
                    delta_pct=None,
                    delta_snapshots_used=1,
                    reaction_touches=0,
                    reaction_holds=0,
                    reaction_slices=0,
                    reaction_hold_rate_pct=0.0,
                    reaction_avg_bounce_pct=0.0,
                    reaction_label="UNTESTED",
                    factors=fb_factors,
                    summary_note="ATR-derived structural fallback floor (thin deep L2 book).",
                )
            )

        selected.sort(key=lambda x: -x.price)
        return tuple(replace(s, tier=t) for s, t in zip(selected[:3], tier_names))


def aggregate_l2_zone_depth(
    l2_book: L2OrderBookSnapshot | None,
    target_price: float,
    side: str = "bid",
    band_pct: float = 0.01,
    support_assessment: SupportLevelAssessment | None = None,
) -> dict[str, float | int | str]:
    """Pure MVVMC domain aggregator returning resting L2 queues (min order count), shares & USD near a price level.

    Note on exchange microstructure: Level-2 feeds merge multiple traders at the exact same penny into
    one price queue, so `queues` represents the minimum number of distinct resting orders (`N+`) waiting
    to buy (bids) or sell (asks) `shares` / `usd` inside the price band.
    """
    side_norm = "ask" if str(side).lower().startswith("a") else "bid"
    if (
        side_norm == "bid"
        and support_assessment is not None
        and support_assessment.cluster_bid_shares > 0
        and support_assessment.cluster_tick_count > 0
    ):
        tol = max(target_price * band_pct, 0.25)
        peak_price = round(support_assessment.price, 2)
        peak_shares = float(support_assessment.cluster_bid_shares)
        exact_shares = 0.0
        if l2_book is not None:
            walls = list(l2_book.all_bids or l2_book.bid_walls)
            in_cluster = [
                w for w in walls
                if support_assessment.cluster_low - 1e-4 <= w.price <= support_assessment.cluster_high + 1e-4
                and w.shares > 0
            ]
            if in_cluster:
                top_w = max(in_cluster, key=lambda w: w.shares)
                peak_price = round(top_w.price, 2)
                peak_shares = float(top_w.shares)
            exact_shares = sum(w.shares for w in walls if abs(w.price - target_price) <= 0.015 and w.shares > 0)
        return {
            "side": "bid",
            "price": round(target_price, 2),
            "queues": int(support_assessment.cluster_tick_count),
            "shares": int(round(support_assessment.cluster_bid_shares)),
            "usd": round(float(support_assessment.cluster_bid_usd), 2),
            "band_low": round(float(support_assessment.cluster_low), 2),
            "band_high": round(float(support_assessment.cluster_high), 2),
            "peak_price": peak_price,
            "peak_shares": int(round(peak_shares)),
            "exact_shares": int(round(exact_shares)),
            "band_tol": round(tol, 2),
        }

    if l2_book is None or target_price <= 0:
        return {
            "side": side_norm,
            "price": round(max(target_price, 0.0), 2),
            "queues": 0,
            "shares": 0,
            "usd": 0.0,
            "band_low": round(max(target_price, 0.0), 2),
            "band_high": round(max(target_price, 0.0), 2),
            "peak_price": round(max(target_price, 0.0), 2),
            "peak_shares": 0,
            "exact_shares": 0,
            "band_tol": 0.0,
        }

    raw_walls = (l2_book.all_bids or l2_book.bid_walls) if side_norm == "bid" else (l2_book.all_asks or l2_book.ask_walls)
    tol = max(target_price * band_pct, 0.25)
    in_band = [w for w in raw_walls if abs(w.price - target_price) <= tol and w.shares > 0]
    if not in_band:
        return {
            "side": side_norm,
            "price": round(target_price, 2),
            "queues": 0,
            "shares": 0,
            "usd": 0.0,
            "band_low": round(max(0.0, target_price - tol), 2),
            "band_high": round(target_price + tol, 2),
            "peak_price": round(target_price, 2),
            "peak_shares": 0,
            "exact_shares": 0,
            "band_tol": round(tol, 2),
        }

    total_shs = sum(w.shares for w in in_band)
    total_usd = sum(w.notional_usd if w.notional_usd > 0 else (w.price * w.shares) for w in in_band)
    top_w = max(in_band, key=lambda w: w.shares)
    exact_shs = sum(w.shares for w in in_band if abs(w.price - target_price) <= 0.015)
    return {
        "side": side_norm,
        "price": round(target_price, 2),
        "queues": len(in_band),
        "shares": int(round(total_shs)),
        "usd": round(float(total_usd), 2),
        "band_low": round(min(w.price for w in in_band), 2),
        "band_high": round(max(w.price for w in in_band), 2),
        "peak_price": round(top_w.price, 2),
        "peak_shares": int(round(top_w.shares)),
        "exact_shares": int(round(exact_shs)),
        "band_tol": round(tol, 2),
    }

