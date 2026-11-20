"""Schemas for the think-tank insights API."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class Mover(BaseModel):
    """A series that moved meaningfully, standardized for cross-asset compare."""
    code: str
    label: str
    latest: float
    chg_1d: float | None = None
    chg_5d: float | None = None
    chg_20d: float | None = None
    pct_5d: float | None = None
    sigma_5d: float | None = None
    spark: list[float] = []


class ThermometerRow(BaseModel):
    """Where a key series sits in its own history (0 = floor, 100 = ceiling)."""
    code: str
    label: str
    group: str
    latest: float
    unit: str
    percentile: float | None = None
    lo: float | None = None
    hi: float | None = None
    stale_days: int | None = None
    spark: list[float] = []
    trend: int | None = None  # +1 rising / -1 falling / 0 flat over recent window


class Signal(BaseModel):
    """A rule-engine finding, in analyst language."""
    id: str
    severity: str  # "critical" | "warn" | "info"
    title: str
    detail: str
    refs: list[str] = []


class ChartSeries(BaseModel):
    """One line on a chart, aligned to the chart's shared date axis."""
    code: str
    label: str
    values: list[float | None] = []


class ChartSpec(BaseModel):
    """An ECharts-ready line chart (absorbs the old dashboards page)."""
    id: str
    title: str
    unit: str = ""
    ref_line: float | None = None
    note: str | None = None
    dates: list[str] = []
    series: list[ChartSeries] = []


class CorrMatrix(BaseModel):
    """Pairwise Pearson correlation of daily % changes (old correlation page)."""
    codes: list[str]
    labels: list[str]
    window: str
    matrix: list[list[float | None]] = []


class ScorecardRule(BaseModel):
    """One recession/risk rule: current reading vs its threshold."""
    id: str
    label: str
    current: str
    detail: str
    triggered: bool
    severity: str  # "critical" | "warn" — severity when triggered


class Scorecard(BaseModel):
    """衰退/风险仪表盘：how many classic recession rules are flashing."""
    red: int
    total: int
    level: str  # "低" | "中" | "高"
    headline: str
    rules: list[ScorecardRule] = []


class RatioRow(BaseModel):
    """A cross-asset macro ratio with its own 5-year percentile."""
    id: str
    label: str
    latest: float | None = None
    unit: str = ""
    percentile_5y: float | None = None
    note: str | None = None


class RegimeFeature(BaseModel):
    """One rule input of the regime classifier, formatted for display."""
    id: str
    label: str
    value: str
    detail: str


class RegimeStat(BaseModel):
    """Walk-forward backtest stats for one regime (no lookahead)."""
    regime: str
    days: int
    fwd20_mean_pct: float | None = None
    fwd20_hit: float | None = None
    fwd60_mean_pct: float | None = None
    fwd60_vol_pct: float | None = None
    fwd120_maxdd_pct: float | None = None  # mean forward 120d max drawdown


class RegimeMonth(BaseModel):
    """Regime label of the last trading day of that month."""
    month: str  # YYYY-MM
    regime: str


class RegimeState(BaseModel):
    """Macro regime classifier output (crisis / stagflation / growth scare / …)."""
    label: str
    score: float | None = None  # risk appetite 0-100
    as_of: str | None = None
    since: str | None = None  # first day of the current regime streak
    description: str
    features: list[RegimeFeature] = []
    backtest: list[RegimeStat] = []
    history: list[RegimeMonth] = []  # last 24 months
    n_total: int = 0  # classifiable days in sample


class HMMStateRow(BaseModel):
    """One hidden state: auto-labelled by its mean realized volatility."""
    state: int                   # 原始状态编号（probs/transition 的下标）
    label: str
    days: int
    share: float
    vol20: float                 # 状态内平均 20 日已实现波动（年化%）
    fwd20_mean: float | None = None
    fwd20_hit: float | None = None
    duration: float              # 期望持续期 1/(1-p_ii)，日


class HMMOut(BaseModel):
    """Gaussian HMM regime detection — statistical counterpart to the rules."""
    n_obs: int
    sample_start: str | None = None
    sample_end: str | None = None
    current_label: str | None = None
    probs: list[float] = []      # P(state) for the latest day
    states: list[HMMStateRow] = []
    transition: list[list[float]] = []
    rule_agreement: float | None = None  # 近 24 个月与规则模型月度一致率
    note: str = ""


class PCAOut(BaseModel):
    """First-eigenvalue share of the asset correlation matrix (absorption ratio)."""
    absorption: float
    absorption_avg: float | None = None   # 近三年均值
    absorption_max: float | None = None   # 近三年峰值
    n_assets: int
    note: str = ""


class ImportanceRow(BaseModel):
    """Standardized logistic coefficient of one feature (signed)."""
    feature: str
    label: str
    weight: float


class ProbPoint(BaseModel):
    """One out-of-sample month of the walk-forward recession probability."""
    month: str  # YYYY-MM
    p: float
    rec: int    # 当月是否 NBER 衰退（画阴影用）


class RecessionOut(BaseModel):
    """Walk-forward 衰退概率分类模型（逻辑回归 + 梯度提升）。"""
    n_obs: int
    start: str | None = None
    end: str | None = None
    n_recessions: int
    auc_logit: float
    auc_gbm: float
    brier: float
    current_prob: float
    prob_history: list[ProbPoint] = []
    importances: list[ImportanceRow] = []
    sahm: float | None = None
    note: str = ""


class MLBlock(BaseModel):
    hmm: HMMOut | None = None
    pca: PCAOut | None = None
    recession: RecessionOut | None = None


class InsightsPayload(BaseModel):
    as_of: datetime
    narrative: list[str]
    movers_up: list[Mover]
    movers_down: list[Mover]
    thermometer: list[ThermometerRow]
    signals: list[Signal]
    charts: list[ChartSpec] = []
    correlation: CorrMatrix | None = None
    scorecard: Scorecard | None = None
    ratios: list[RatioRow] = []
    regime: RegimeState | None = None
    ml: MLBlock | None = None
    data_notes: list[str] = []
