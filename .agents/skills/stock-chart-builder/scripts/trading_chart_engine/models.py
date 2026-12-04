"""Domain models for the tradingChart 70-Pattern Detection Engine (MVVM Model Layer)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Timeframe(str, Enum):
    DAILY = "Daily"
    WEEKLY = "Weekly"
    MONTHLY = "Monthly"


class PatternKind(str, Enum):
    PRICE_CHART = "Price Chart"
    CANDLESTICK = "Candlestick"


class PatternBias(str, Enum):
    BULLISH = "Bullish"
    BEARISH = "Bearish"
    NEUTRAL = "Neutral"


class PatternLifecycleState(str, Enum):
    FORMING = "Forming"
    CONFIRMED_BREAKOUT = "Confirmed Breakout"
    FAILED_BREAKOUT = "Failed Breakout"
    INVALIDATED = "Invalidated"


@dataclass(frozen=True)
class OHLCVBar:
    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    interpolated: bool = False
    is_live_incomplete: bool = False

    @property
    def body(self) -> float:
        return abs(self.close - self.open)

    @property
    def signed_body(self) -> float:
        return self.close - self.open

    @property
    def range_size(self) -> float:
        return max(self.high - self.low, 1e-9)

    @property
    def upper_wick(self) -> float:
        return max(self.high - max(self.open, self.close), 0.0)

    @property
    def lower_wick(self) -> float:
        return max(min(self.open, self.close) - self.low, 0.0)

    @property
    def is_bullish(self) -> bool:
        return self.close > self.open

    @property
    def is_bearish(self) -> bool:
        return self.close < self.open

    @property
    def body_ratio(self) -> float:
        return self.body / self.range_size

    @property
    def midpoint(self) -> float:
        return (self.open + self.close) / 2.0


@dataclass(frozen=True)
class L2Wall:
    price: float
    shares: float
    notional_usd: float
    side: str  # "bid" or "ask"


@dataclass(frozen=True)
class L2OrderBookSnapshot:
    spot: float
    bid_walls: tuple[L2Wall, ...] = ()
    ask_walls: tuple[L2Wall, ...] = ()
    near_bid_usd: float = 0.0
    near_ask_usd: float = 0.0
    total_bid_levels: int = 0
    total_ask_levels: int = 0
    near_bid_levels: int = 0
    near_ask_levels: int = 0
    total_bid_shares: float = 0.0
    total_ask_shares: float = 0.0
    near_bid_shares: float = 0.0
    near_ask_shares: float = 0.0
    total_bid_usd: float = 0.0
    total_ask_usd: float = 0.0
    all_bids: tuple[L2Wall, ...] = ()
    all_asks: tuple[L2Wall, ...] = ()
    captured_at: str = ""

    @property
    def bid_ask_ratio(self) -> float:
        if self.near_ask_usd <= 0:
            return 1.0
        return self.near_bid_usd / self.near_ask_usd

    @property
    def share_ratio(self) -> float:
        if self.near_ask_shares <= 0:
            if self.effective_ask_shares > 0:
                return self.effective_bid_shares / self.effective_ask_shares
            return 1.0
        return self.near_bid_shares / self.near_ask_shares

    @property
    def effective_bid_levels(self) -> int:
        return self.total_bid_levels if self.total_bid_levels > 0 else len(self.all_bids or self.bid_walls)

    @property
    def effective_ask_levels(self) -> int:
        return self.total_ask_levels if self.total_ask_levels > 0 else len(self.all_asks or self.ask_walls)

    @property
    def effective_bid_shares(self) -> float:
        if self.total_bid_shares > 0:
            return self.total_bid_shares
        return sum(w.shares for w in (self.all_bids or self.bid_walls))

    @property
    def effective_ask_shares(self) -> float:
        if self.total_ask_shares > 0:
            return self.total_ask_shares
        return sum(w.shares for w in (self.all_asks or self.ask_walls))


@dataclass(frozen=True)
class SupportFactorBreakdown:
    """Explicit 6-factor institutional scoring breakdown for S1/S2/S3 support zones (total 0-100)."""

    bid_qty_score: float            # 0-20: Bid price proximity & clustered resting bid qty/notional
    competing_ask_score: float      # 0-15: Freedom from heavy competing ask walls directly overhead
    imbalance_score: float          # 0-15: Local zone + ±15% book bid/ask imbalance
    concentration_score: float      # 0-15: Cluster share & multi-tick layering vs isolated spoof tick
    liquidity_delta_score: float    # 0-15: Liquidity change over time (Building/Sticky vs Draining/Pulled)
    price_reaction_score: float     # 0-20: Actual historical/intraday price reaction & bounce upon approach
    total_score: float              # 0-100 composite

    def to_dict(self) -> dict[str, float]:
        return {
            "bid_qty": round(self.bid_qty_score, 1),
            "competing_ask": round(self.competing_ask_score, 1),
            "imbalance": round(self.imbalance_score, 1),
            "concentration": round(self.concentration_score, 1),
            "liquidity_delta": round(self.liquidity_delta_score, 1),
            "price_reaction": round(self.price_reaction_score, 1),
            "total": round(self.total_score, 1),
        }


@dataclass(frozen=True)
class SupportLevelAssessment:
    """Evaluated institutional S1/S2/S3 support zone carrying all 6 microstructure & reaction metrics."""

    tier: str                        # "S1", "S2", "S3"
    price: float
    cluster_low: float
    cluster_high: float
    cluster_bid_shares: float
    cluster_bid_usd: float
    cluster_tick_count: int
    competing_ask_shares: float
    competing_ask_usd: float
    local_imbalance_ratio: float
    book_imbalance_ratio: float
    concentration_hhi: float         # 0.0-1.0 (1.0 = single isolated tick; lower = multi-tick layered pocket)
    concentration_share_pct: float   # % of near-book bid notional concentrated in this cluster
    concentration_label: str         # "LAYERED POCKET", "CONCENTRATED", "SINGLE-TICK", "THIN", "STRUCTURAL"
    delta_status: str                # "BUILDING", "STICKY", "DRAINING", "PULLED", "BASELINE"
    delta_pct: float | None          # % change in cluster bid shares vs earliest/prior snapshot
    delta_snapshots_used: int
    reaction_touches: int
    reaction_holds: int
    reaction_slices: int
    reaction_hold_rate_pct: float
    reaction_avg_bounce_pct: float
    reaction_label: str              # "PROVEN BOUNCE", "TESTED & HELD", "MIXED", "UNTESTED", "SLICED"
    factors: SupportFactorBreakdown
    summary_note: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "tier": self.tier,
            "price": round(self.price, 2),
            "cluster_low": round(self.cluster_low, 2),
            "cluster_high": round(self.cluster_high, 2),
            "cluster_bid_shares": int(round(self.cluster_bid_shares)),
            "cluster_bid_usd": round(self.cluster_bid_usd, 2),
            "cluster_tick_count": self.cluster_tick_count,
            "competing_ask_shares": int(round(self.competing_ask_shares)),
            "competing_ask_usd": round(self.competing_ask_usd, 2),
            "local_imbalance_ratio": round(self.local_imbalance_ratio, 2),
            "book_imbalance_ratio": round(self.book_imbalance_ratio, 2),
            "concentration_hhi": round(self.concentration_hhi, 2),
            "concentration_share_pct": round(self.concentration_share_pct, 1),
            "concentration_label": self.concentration_label,
            "delta_status": self.delta_status,
            "delta_pct": round(self.delta_pct, 1) if self.delta_pct is not None else None,
            "delta_snapshots_used": self.delta_snapshots_used,
            "reaction_touches": self.reaction_touches,
            "reaction_holds": self.reaction_holds,
            "reaction_slices": self.reaction_slices,
            "reaction_hold_rate_pct": round(self.reaction_hold_rate_pct, 1),
            "reaction_avg_bounce_pct": round(self.reaction_avg_bounce_pct, 2),
            "reaction_label": self.reaction_label,
            "factors": self.factors.to_dict(),
            "composite_score": round(self.factors.total_score, 1),
            "summary_note": self.summary_note,
        }


@dataclass(frozen=True)
class AnnotatedRay:
    """TradingView-style anchored horizontal ray originating at a historical candle index."""

    kind: str               # "target", "resistance", "pivot", "support"
    price: float
    origin_idx: int         # Bar index (relative to exported slice) where ray starts
    label: str              # Direct golden-yellow on-line text (e.g. "7600 imp to hold & get above")
    color: str              # "#4ade80" target, "#ef4444" resistance, "#22c55e" support
    pill_text: str          # Crisp right-axis price pill text
    action_header: str
    action_take: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "price": round(self.price, 2),
            "origin_idx": int(self.origin_idx),
            "label": self.label,
            "color": self.color,
            "pill_text": self.pill_text,
            "actionHeader": self.action_header,
            "actionTake": self.action_take,
        }


@dataclass(frozen=True)
class DiagonalChannel:
    """Thin white parallel pullback channel / trendline rails with golden support touch dots."""

    start_idx: int
    end_idx: int
    upper_start: float
    upper_end: float
    lower_start: float
    lower_end: float
    touch_points: tuple[tuple[int, float], ...] = ()
    label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "start_idx": int(self.start_idx),
            "end_idx": int(self.end_idx),
            "upper_start": round(self.upper_start, 4),
            "upper_end": round(self.upper_end, 4),
            "lower_start": round(self.lower_start, 4),
            "lower_end": round(self.lower_end, 4),
            "touch_points": [[int(i), round(p, 4)] for i, p in self.touch_points],
            "label": self.label,
        }


@dataclass(frozen=True)
class EventBoxAnnotation:
    """TradingView-style catalyst highlight rectangle (e.g. Earnings, IPO Liquidity Drain, FOMC)."""

    start_idx: int
    end_idx: int
    price_high: float
    price_low: float
    label: str
    color: str = "#f43f5e"
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "start_idx": int(self.start_idx),
            "end_idx": int(self.end_idx),
            "price_high": round(self.price_high, 4),
            "price_low": round(self.price_low, 4),
            "label": self.label,
            "color": self.color,
            "note": self.note,
        }


@dataclass(frozen=True)
class ChartAnnotationBundle:
    """Complete TradingView-style visual overlay bundle for one timeframe slice."""

    rays: tuple[AnnotatedRay, ...] = ()
    channels: tuple[DiagonalChannel, ...] = ()
    event_boxes: tuple[EventBoxAnnotation, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "rays": [r.to_dict() for r in self.rays],
            "channels": [c.to_dict() for c in self.channels],
            "event_boxes": [b.to_dict() for b in self.event_boxes],
        }


@dataclass(frozen=True)
class SwingPoint:
    index: int
    timestamp: str
    price: float
    kind: str  # "HIGH" or "LOW"


@dataclass(frozen=True)
class TrendLine:
    start_idx: int
    start_price: float
    end_idx: int
    end_price: float
    slope: float
    intercept: float
    r_squared: float

    def value_at(self, idx: int) -> float:
        return self.slope * idx + self.intercept


@dataclass(frozen=True)
class TimeframeSeries:
    symbol: str
    timeframe: Timeframe
    bars: tuple[OHLCVBar, ...]
    sma20: tuple[float | None, ...] = ()
    sma50: tuple[float | None, ...] = ()
    sma200: tuple[float | None, ...] = ()
    atr14: tuple[float, ...] = ()
    vol_sma20: tuple[float, ...] = ()
    rsi14: float | None = None
    trend_direction: str = "SIDEWAYS"  # "UPTREND", "DOWNTREND", "SIDEWAYS"

    @property
    def latest_bar(self) -> OHLCVBar | None:
        return self.bars[-1] if self.bars else None

    @property
    def latest_atr(self) -> float:
        if self.atr14:
            return max(self.atr14[-1], 1e-6)
        if self.bars:
            return max(self.bars[-1].range_size, 1e-6)
        return 1.0


@dataclass(frozen=True)
class RawPatternCandidate:
    pattern_id: str
    name: str
    category: str
    kind: PatternKind
    bias: PatternBias
    timeframe: Timeframe
    start_idx: int
    end_idx: int
    breakout_level: float
    invalidation_level: float
    target_price: float
    geometry_score: float  # 0.0 to 20.0
    geometry_points: tuple[tuple[int, float], ...] = ()
    secondary_breakout_level: float | None = None  # For bilateral patterns (lower rail)
    notes: str = ""


@dataclass(frozen=True)
class ValidationBreakdown:
    geometry_score: float
    volume_score: float
    breakout_score: float
    sr_l2_score: float
    mtf_trend_score: float
    total_score: float
    volume_ratio: float
    breakout_buffer_atr: float
    l2_alignment_note: str
    mtf_note: str


@dataclass(frozen=True)
class ValidatedPattern:
    candidate: RawPatternCandidate
    lifecycle_state: PatternLifecycleState
    resolved_bias: PatternBias
    validation: ValidationBreakdown
    is_live_incomplete_capped: bool = False
    action_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        c = self.candidate
        v = self.validation
        return {
            "pattern_id": c.pattern_id,
            "name": c.name,
            "category": c.category,
            "kind": c.kind.value,
            "bias": self.resolved_bias.value,
            "lifecycle_state": self.lifecycle_state.value,
            "timeframe": c.timeframe.value,
            "start_idx": c.start_idx,
            "end_idx": c.end_idx,
            "breakout_level": round(c.breakout_level, 4),
            "invalidation_level": round(c.invalidation_level, 4),
            "target_price": round(c.target_price, 4),
            "confidence_score": round(v.total_score, 1),
            "scores": {
                "geometry": round(v.geometry_score, 1),
                "volume": round(v.volume_score, 1),
                "breakout": round(v.breakout_score, 1),
                "sr_l2": round(v.sr_l2_score, 1),
                "mtf_trend": round(v.mtf_trend_score, 1),
            },
            "volume_ratio": round(v.volume_ratio, 2),
            "breakout_buffer_atr": round(v.breakout_buffer_atr, 2),
            "l2_note": v.l2_alignment_note,
            "mtf_note": v.mtf_note,
            "is_live_incomplete_capped": self.is_live_incomplete_capped,
            "action_summary": self.action_summary,
            "geometry_points": [[i, round(p, 4)] for i, p in c.geometry_points],
            "notes": c.notes,
        }


@dataclass(frozen=True)
class TradingChartReport:
    symbol: str
    as_of: str
    live_price: float
    market_value: float | None
    timeframe_summaries: dict[str, dict[str, Any]]
    detections: tuple[ValidatedPattern, ...]
    canvas_overlays: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    macro_gate_note: str = "Verify Tier-0 Weather Light & 72h Macro Calendar before execution."

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "as_of": self.as_of,
            "live_price": round(self.live_price, 4),
            "market_value": round(self.market_value, 4) if self.market_value is not None else None,
            "macro_gate_note": self.macro_gate_note,
            "timeframe_summaries": self.timeframe_summaries,
            "detection_count": len(self.detections),
            "detections": [d.to_dict() for d in self.detections],
            "canvas_overlays": self.canvas_overlays,
        }


class FactorStatus(str, Enum):
    PASS = "PASS"
    WARNING = "WARNING"
    FAIL = "FAIL"
    NOT_AVAILABLE = "NOT AVAILABLE"


@dataclass(frozen=True)
class FactorCheckResult:
    """Result emitted by one independent sub-rule in the 12-Factor Market Validation Rule."""

    factor_id: int
    name: str
    status: FactorStatus
    score: float | None         # 0.0-100.0 when available; None when NOT AVAILABLE
    weight: float = 1.0
    metric: str = ""
    detail: str = ""
    stance: str = "UNAVAILABLE"  # "SUPPORTS", "CONTRADICTS", "CAUTION", "UNAVAILABLE"
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "factor_id": int(self.factor_id),
            "name": self.name,
            "status": self.status.value,
            "score": round(self.score, 1) if self.score is not None else None,
            "weight": round(self.weight, 2),
            "metric": self.metric,
            "detail": self.detail,
            "stance": self.stance,
            "meta": dict(self.meta),
        }


@dataclass(frozen=True)
class TwelveFactorValidationReport:
    """Consolidated 12-Factor Market Validation result (N/A excluded from denominator)."""

    symbol: str
    overall_score: float | None
    verdict: str
    available_count: int
    total_count: int
    pass_count: int
    warning_count: int
    fail_count: int
    na_count: int
    checks: tuple[FactorCheckResult, ...]
    supporting: tuple[str, ...]
    contradicting: tuple[str, ...]
    caution: tuple[str, ...] = ()
    unavailable: tuple[str, ...] = ()
    volume_profile_poc: float | None = None
    volume_profile_vah: float | None = None
    volume_profile_val: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "overall_score": round(self.overall_score, 1) if self.overall_score is not None else None,
            "verdict": self.verdict,
            "available_count": self.available_count,
            "total_count": self.total_count,
            "pass_count": self.pass_count,
            "warning_count": self.warning_count,
            "fail_count": self.fail_count,
            "na_count": self.na_count,
            "supporting": list(self.supporting),
            "contradicting": list(self.contradicting),
            "caution": list(self.caution),
            "unavailable": list(self.unavailable),
            "volume_profile": {
                "poc": round(self.volume_profile_poc, 2) if self.volume_profile_poc is not None else None,
                "vah": round(self.volume_profile_vah, 2) if self.volume_profile_vah is not None else None,
                "val": round(self.volume_profile_val, 2) if self.volume_profile_val is not None else None,
            },
            "checks": [c.to_dict() for c in self.checks],
        }


@dataclass(frozen=True)
class ChecklistStageResult:
    """Result of one of the 5 stages in the Stock Investment & Profit-Taking Checklist."""

    stage_id: int
    name: str
    status: FactorStatus            # FactorStatus.PASS, WARNING, or FAIL
    score: float
    headline: str
    items: tuple[str, ...]
    action_note: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage_id": self.stage_id,
            "name": self.name,
            "status": self.status.value,
            "score": round(self.score, 1),
            "headline": self.headline,
            "items": list(self.items),
            "action_note": self.action_note,
        }


@dataclass(frozen=True)
class TradeExecutionPlan:
    """Predefined Risk & Profit-Taking Trade Plan (Entry, Stop/Invalidation, T1, T2, Position Sizing)."""

    entry_price: float
    stop_price: float
    invalidation_price: float
    risk_per_share: float
    max_dollar_risk: float
    position_shares: float
    position_dollars: float
    sizing_formula_str: str
    target_1_price: float
    target_1_r_multiple: float
    target_2_price: float
    target_2_r_multiple: float
    reward_risk_ratio: float
    trailing_stop_rule: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_price": round(self.entry_price, 2),
            "stop_price": round(self.stop_price, 2),
            "invalidation_price": round(self.invalidation_price, 2),
            "risk_per_share": round(self.risk_per_share, 2),
            "max_dollar_risk": round(self.max_dollar_risk, 2),
            "position_shares": round(self.position_shares, 2),
            "position_dollars": round(self.position_dollars, 2),
            "sizing_formula_str": self.sizing_formula_str,
            "target_1_price": round(self.target_1_price, 2),
            "target_1_r_multiple": round(self.target_1_r_multiple, 2),
            "target_2_price": round(self.target_2_price, 2),
            "target_2_r_multiple": round(self.target_2_r_multiple, 2),
            "reward_risk_ratio": round(self.reward_risk_ratio, 2),
            "trailing_stop_rule": self.trailing_stop_rule,
        }


@dataclass(frozen=True)
class InvestmentChecklistReport:
    """Master 5-Stage + 7-Section Stock Investment and Profit-Taking Checklist Report."""

    symbol: str
    as_of: str
    overall_status: FactorStatus
    overall_score: float
    master_verdict: str
    pass_count: int
    warning_count: int
    fail_count: int
    stages: tuple[ChecklistStageResult, ...]
    trade_plan: TradeExecutionPlan
    holding_monitor_checks: tuple[str, ...]
    post_trade_review_prompts: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "as_of": self.as_of,
            "overall_status": self.overall_status.value,
            "overall_score": round(self.overall_score, 1),
            "master_verdict": self.master_verdict,
            "pass_count": self.pass_count,
            "warning_count": self.warning_count,
            "fail_count": self.fail_count,
            "stages": [s.to_dict() for s in self.stages],
            "trade_plan": self.trade_plan.to_dict(),
            "holding_monitor_checks": list(self.holding_monitor_checks),
            "post_trade_review_prompts": list(self.post_trade_review_prompts),
        }
