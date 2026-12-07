"""Protocol-oriented Dependency Injection contracts (MVVMC Rule 4)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

from .models import (
    ChartAnnotationBundle,
    FactorCheckResult,
    InvestmentChecklistReport,
    L2OrderBookSnapshot,
    OHLCVBar,
    RawPatternCandidate,
    SupportLevelAssessment,
    SwingPoint,
    Timeframe,
    TimeframeSeries,
    TradingChartReport,
    TrendLine,
    TwelveFactorValidationReport,
    ValidatedPattern,
)


class MarketDataProviderProtocol(Protocol):
    """Normalizes raw Robinhood MCP payloads into Daily/Weekly/Monthly series and L2 snapshots."""

    def build_series_bundle(
        self, payload: dict[str, Any]
    ) -> tuple[str, str, float, float | None, dict[Timeframe, TimeframeSeries], L2OrderBookSnapshot | None]:
        ...


class SwingPivotExtractorProtocol(Protocol):
    """Extracts ATR-filtered swing highs/lows, linear trendlines, and S/R clusters."""

    def extract_swings(self, series: TimeframeSeries, window: int = 3) -> list[SwingPoint]:
        ...

    def fit_trendline(self, points: list[tuple[int, float]]) -> TrendLine:
        ...

    def cluster_sr_levels(
        self, series: TimeframeSeries, swings: list[SwingPoint]
    ) -> tuple[list[float], list[float]]:
        ...


class ChartPatternDetectorProtocol(Protocol):
    """Detects all 40 classical price-chart patterns on an OHLCV series."""

    @property
    def supported_patterns(self) -> tuple[str, ...]:
        ...

    def detect(
        self, series: TimeframeSeries, swings: list[SwingPoint]
    ) -> list[RawPatternCandidate]:
        ...


class CandlePatternDetectorProtocol(Protocol):
    """Detects all 30 single-, two-, and three-candle formations with prior-trend context."""

    @property
    def supported_patterns(self) -> tuple[str, ...]:
        ...

    def detect(self, series: TimeframeSeries) -> list[RawPatternCandidate]:
        ...


class PatternValidatorProtocol(Protocol):
    """Runs 5-factor institutional validation and classifies strict 4-state lifecycle."""

    def validate(
        self,
        candidate: RawPatternCandidate,
        series: TimeframeSeries,
        all_series: dict[Timeframe, TimeframeSeries],
        sr_levels: tuple[list[float], list[float]],
        l2_book: L2OrderBookSnapshot | None,
    ) -> ValidatedPattern:
        ...


class TradingChartViewModelProtocol(Protocol):
    """Transforms validated signals into ranked actionable outputs and chart overlay JSON."""

    def build_report(
        self,
        symbol: str,
        as_of: str,
        live_price: float,
        market_value: float | None,
        all_series: dict[Timeframe, TimeframeSeries],
        validated: list[ValidatedPattern],
        macro_gate_note: str,
    ) -> TradingChartReport:
        ...


class ChartHtmlRendererProtocol(Protocol):
    """Reusable UI renderer transforming a TradingChartReport into an 8/8 validated HTML5 chart."""

    def render(self, report: TradingChartReport, render_ctx: dict[str, Any]) -> str:
        ...


class SupportLevelScorerProtocol(Protocol):
    """Computes institutional 6-factor S1/S2/S3 support assessments from L2 book, history, and OHLCV reaction."""

    def compute_support_levels(
        self,
        spot: float,
        l2_book: L2OrderBookSnapshot | None,
        l2_history: tuple[L2OrderBookSnapshot, ...] = (),
        daily: TimeframeSeries | None = None,
        weekly: TimeframeSeries | None = None,
        intraday_bars: tuple[OHLCVBar, ...] = (),
    ) -> tuple[SupportLevelAssessment, ...]:
        ...


class ChartAnnotationBuilderProtocol(Protocol):
    """Builds TradingView-style anchored rays, diagonal pullback channels, and event highlight boxes."""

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
        ...


class MarketValidationCheckProtocol(Protocol):
    """Independent pluggable sub-rule check inside the 12-Factor Market Validation Rule."""

    @property
    def factor_id(self) -> int:
        ...

    @property
    def name(self) -> str:
        ...

    @property
    def weight(self) -> float:
        ...

    def evaluate(self, context: dict[str, Any]) -> FactorCheckResult:
        ...


class TwelveFactorValidatorProtocol(Protocol):
    """Runs all independent sub-rules and aggregates normalized score excluding NOT AVAILABLE."""

    @property
    def checks(self) -> tuple[MarketValidationCheckProtocol, ...]:
        ...

    def evaluate(self, context: dict[str, Any]) -> TwelveFactorValidationReport:
        ...


class InvestmentChecklistEvaluatorProtocol(Protocol):
    """Evaluates the 5-Stage Stock Investment & Profit-Taking Checklist (PASS / WARNING / FAIL per stage)."""

    def evaluate(self, context: dict[str, Any]) -> InvestmentChecklistReport:
        ...


class EntrySignalEvaluatorProtocol(Protocol):
    """Computes session VWAP, RVOL pace, the 3-check Entry Score (Location + Crowd + Winner + R:R) and Exit Watch."""

    def evaluate(
        self,
        *,
        live_price: float,
        intraday_bars: tuple[OHLCVBar, ...] | list[OHLCVBar],
        rvol_info: dict[str, Any] | None,
        support_levels: tuple[SupportLevelAssessment, ...] | list[SupportLevelAssessment],
        active_neckline: dict[str, Any] | None,
        risk_reward_box: dict[str, Any] | None,
        now_et: Any = None,
    ) -> dict[str, Any]:
        ...


class CatalystPredictionProtocol(Protocol):
    """Evaluates Micro + Macro catalysts alongside L2 depth & macro tide to predict If/Then paths."""

    def evaluate(
        self,
        symbol: str,
        spot: float,
        macro_events: list[dict[str, Any]] | None = None,
        micro_events: list[dict[str, Any]] | None = None,
        earnings_results: list[dict[str, Any]] | None = None,
        fundamentals: dict[str, Any] | None = None,
        l2_book: L2OrderBookSnapshot | None = None,
        support_levels: tuple[SupportLevelAssessment, ...] = (),
        active_neckline: dict[str, Any] | None = None,
        vix: float | None = None,
        macro_quotes: dict[str, Any] | None = None,
        as_of_date: str | None = None,
    ) -> dict[str, Any]:
        ...


class OpenGapScannerProtocol(Protocol):
    """Scans up to 12M daily OHLCV bars for unfilled Lower & Upper Open Gaps."""

    def scan(
        self,
        daily: TimeframeSeries | None,
        spot: float,
        min_gap_pct: float = 0.5,
        lookback_bars: int = 252,
    ) -> dict[str, Any]:
        ...


class OptionsTelemetryProtocol(Protocol):
    """Normalizes live options scan & multi-expiry ATM quotes into IV, Put/Call, and Expected Move cones."""

    def analyze(
        self,
        symbol: str,
        spot: float,
        options_scan: dict[str, Any] | list[dict[str, Any]] | None = None,
        options_flow: dict[str, Any] | None = None,
        option_horizons: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        ...


class SurgeConfidenceEvaluatorProtocol(Protocol):
    """Evaluates 3-Layer Surge Confidence (Tape Fuel + Business Power + Reality Brakes & Data Trust)."""

    def evaluate(
        self,
        *,
        symbol: str,
        spot: float,
        r1: float,
        r2: float,
        s1: float,
        s2: float,
        daily: TimeframeSeries | None = None,
        weekly: TimeframeSeries | None = None,
        monthly: TimeframeSeries | None = None,
        rvol_info: dict[str, Any] | None = None,
        l2_book: L2OrderBookSnapshot | None = None,
        has_live_l2: bool = False,
        support_levels: tuple[SupportLevelAssessment, ...] = (),
        open_gaps: dict[str, Any] | None = None,
        options_telemetry: dict[str, Any] | None = None,
        catalyst_prediction: dict[str, Any] | None = None,
        earnings_results: list[dict[str, Any]] | None = None,
        fundamentals: dict[str, Any] | None = None,
        vix: float | None = None,
        macro_quotes: dict[str, Any] | None = None,
        peers: list[dict[str, Any]] | None = None,
        entry_signal: dict[str, Any] | None = None,
        surge_context: dict[str, Any] | None = None,
        as_of: str = "",
    ) -> dict[str, Any]:
        ...


class SurgeCalibrationStoreProtocol(Protocol):
    """Persists surge predictions and computes empirical hit-rate & Brier calibration metrics."""

    def record_prediction(self, prediction: dict[str, Any]) -> None:
        ...

    def record_outcome(
        self,
        prediction_id: str,
        *,
        hit_r1: bool,
        hit_r2: bool,
        broke_s2: bool,
        realized_high: float | None = None,
        realized_low: float | None = None,
        evaluated_at: str = "",
    ) -> bool:
        ...

    def summarize_calibration(self, symbol: str | None = None) -> dict[str, Any]:
        ...


class ChartIndexStoreProtocol(Protocol):
    """Persists generated chart metadata, updates chart_library_index.md, and formats the 1-line Quick Bar."""

    def record_chart(
        self,
        *,
        symbol: str,
        html_path: str | Path,
        as_of: str = "",
        spot: float | None = None,
        change_pct: float | None = None,
        s1: float | None = None,
        s2: float | None = None,
        r1: float | None = None,
        r2: float | None = None,
        r1_prob: float | None = None,
        long_term_pct: float | None = None,
        is_market: bool = False,
        note: str = "",
    ) -> dict[str, Any]:
        ...

    def render_index_markdown(self) -> str:
        ...

    def write_index_markdown(self) -> Path:
        ...

    def format_quick_links_bar(self, max_tickers: int = 8) -> str:
        ...


class MarketDropRiskEvaluatorProtocol(Protocol):
    """Evaluates the 7-Pillar Market Drop Risk % (0-100%) meter across rotation, yields, credit, VIX, breadth, macro, and options."""

    def evaluate(
        self,
        *,
        macro_quotes: dict[str, Any] | None = None,
        vix: float | None = None,
        ten_year_yield: float | None = None,
        fed_hike_odds_pct: float | None = None,
        spy_daily: TimeframeSeries | None = None,
        spy_rvol_info: dict[str, Any] | None = None,
        macro_gate_state: str = "",
        catalyst_prediction: dict[str, Any] | None = None,
        spy_options_telemetry: dict[str, Any] | None = None,
        liquidity_drain_active: bool = False,
        as_of: str = "",
    ) -> dict[str, Any]:
        ...


class SymbolStaticCacheProtocol(Protocol):
    """Per-symbol, per-trading-date isolated static cache preventing cross-stock and stale-live leaks."""

    def load(self, symbol: str, trading_date: str) -> dict[str, Any] | None:
        ...

    def save(self, symbol: str, trading_date: str, static_data: dict[str, Any]) -> Path:
        ...


class BusinessHealthXRayProtocol(Protocol):
    """Computes live Valuation Strip (EPS, P/E, PEG, P/S, EV/Sales), 3-Color Business Engine Tag, and 4-Line Profit-vs-Debt Tug-of-War."""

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
        ...


class TradingChartCoordinatorProtocol(Protocol):
    """MVVMC Router orchestrating data ingestion, 70-pattern scan, validation, and rendering."""

    def run_scan(self, payload: dict[str, Any]) -> TradingChartReport:
        ...
