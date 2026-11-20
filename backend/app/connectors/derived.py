"""Derived connector — computes series from existing observations.

Unlike source connectors that hit external APIs, this connector reads from
the local database and applies transformations. Outputs are stored under
source code "derived" so they show up alongside raw indicators.

Current derived series:
  - US_2Y10Y_SPREAD: DGS10 - DGS2 (classic recession-watch curve)
  - US_10Y_REAL: DGS10 - T10YIE (10Y breakeven-implied real yield)
  - US_30Y10Y_SPREAD: DGS30 - DGS10 (long-end curve)
  - FED_ECB_DIFF: FEDFUNDS - ECB_MRO (monthly; carry trade driver)
  - FED_BOJ_DIFF: FEDFUNDS - BOJ_CALL_RATE (monthly)
"""
import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.base import BaseConnector, IndicatorDef, Observation
from app.models import Indicator, SeriesMetadata, TimeSeries
from app.tasks.ingestion import get_db_session

logger = logging.getLogger(__name__)


def _load_series(session: Session, code: str) -> list[tuple[datetime, Decimal]]:
    """Return [(timestamp_utc, value)] for an indicator code, sorted by ts."""
    ind = session.scalar(select(Indicator).where(Indicator.code == code))
    if ind is None:
        return []
    sm = session.scalar(select(SeriesMetadata).where(SeriesMetadata.indicator_id == ind.id))
    if sm is None:
        return []
    rows = session.execute(
        select(TimeSeries.timestamp, TimeSeries.value)
        .where(TimeSeries.series_id == sm.id)
        .order_by(TimeSeries.timestamp)
    ).all()
    return [(ts, v) for ts, v in rows if v is not None]


def _to_utc(d: datetime) -> datetime:
    """Normalize a datetime to UTC (drop tzinfo if naive)."""
    if d.tzinfo is None:
        return d.replace(tzinfo=UTC)
    return d.astimezone(UTC)


def _as_date_key(d: datetime) -> date:
    """Collapse to a date for join keys."""
    return _to_utc(d).date()


def _join_by_date(
    left: list[tuple[datetime, Decimal]],
    right: list[tuple[datetime, Decimal]],
) -> list[tuple[date, Decimal, Decimal]]:
    """Inner-join two series on calendar date. Returns sorted (date, left_v, right_v)."""
    rmap = {_as_date_key(ts): v for ts, v in right}
    out: list[tuple[date, Decimal, Decimal]] = []
    for ts, lv in left:
        k = _as_date_key(ts)
        if k in rmap:
            out.append((k, lv, rmap[k]))
    out.sort(key=lambda x: x[0])
    return out


def _join_by_month(
    daily: list[tuple[datetime, Decimal]],
    monthly: list[tuple[datetime, Decimal]],
) -> list[tuple[date, Decimal, Decimal]]:
    """Forward-fill monthly onto daily; inner-join on month.

    The monthly value for month M applies to all daily observations in M.
    """
    mmap: dict[tuple[int, int], Decimal] = {}
    for ts, v in monthly:
        d = _as_date_key(ts)
        mmap[(d.year, d.month)] = v
    out: list[tuple[date, Decimal, Decimal]] = []
    for ts, dv in daily:
        d = _as_date_key(ts)
        mv = mmap.get((d.year, d.month))
        if mv is not None:
            out.append((d, dv, mv))
    out.sort(key=lambda x: x[0])
    return out


# ---------------------------------------------------------------------------
# Transformers: each takes joined [(date, a, b)] and returns [(date, value)]
# ---------------------------------------------------------------------------
def _diff(rows: list[tuple[date, Decimal, Decimal]]) -> list[tuple[date, Decimal]]:
    return [(d, a - b) for d, a, b in rows]


def _sum(rows: list[tuple[date, Decimal, Decimal]]) -> list[tuple[date, Decimal]]:
    return [(d, a + b) for d, a, b in rows]


# ---------------------------------------------------------------------------
# v4 transformers — richer than diff/sum; receive full joined history so
# they can build YoY maps or rescale units internally.
# ---------------------------------------------------------------------------
def _real_policy_rate(rows: list[tuple[date, Decimal, Decimal]]) -> list[tuple[date, Decimal]]:
    """a=政策利率水平, b=CPI 指数水平 → 事后实际政策利率 = a − CPI同比%。"""
    cpi: dict[tuple[int, int], Decimal] = {}
    for d, _fed, c in rows:
        cpi[(d.year, d.month)] = c
    out: list[tuple[date, Decimal]] = []
    for d, fed, c in rows:
        prev = cpi.get((d.year - 1, d.month))
        if prev in (None, 0):
            continue
        yoy = (c / prev - 1) * 100
        out.append((d, fed - yoy))
    return out


def _buffett(rows: list[tuple[date, Decimal, Decimal]]) -> list[tuple[date, Decimal]]:
    """a=非金融企业股权市值(M$), b=名义GDP(B$) → 市值/GDP ×100（Buffett 指标）。"""
    return [(d, (a / 1000) / b * 100) for d, a, b in rows if b]


def _output_gap(rows: list[tuple[date, Decimal, Decimal]]) -> list[tuple[date, Decimal]]:
    """a=实际GDP, b=潜在GDP → 产出缺口 %。"""
    return [(d, (a / b - 1) * 100) for d, a, b in rows if b]


def _credit_to_gdp(rows: list[tuple[date, Decimal, Decimal]]) -> list[tuple[date, Decimal]]:
    """a=银行信贷(B$), b=名义GDP(B$) → 信贷/GDP %。"""
    return [(d, a / b * 100) for d, a, b in rows if b]


def _earnings_yield(rows: list[tuple[date, Decimal, Decimal]]) -> list[tuple[date, Decimal]]:
    """a=企业税后利润(B$), b=股权市值(M$) → 盈利收益率 %（ERP 的分子）。"""
    return [(d, a * 1000 / b * 100) for d, a, b in rows if b]


def _ratio_pct(rows: list[tuple[date, Decimal, Decimal]]) -> list[tuple[date, Decimal]]:
    """a/b ×100（同单位）→ 占比 %。"""
    return [(d, a / b * 100) for d, a, b in rows if b]


def _fed_deficit(rows: list[tuple[date, Decimal, Decimal]]) -> list[tuple[date, Decimal]]:
    """a=联邦支出(B$ SAAR, Q), b=联邦收入(B$ SAAR, Q) → 赤字 b−a = B$ SAAR。"""
    return [(d, b - a) for d, a, b in rows]


# ---------------------------------------------------------------------------
# Catalog — each entry is a derived indicator with a compute fn
# ---------------------------------------------------------------------------
_CATALOG = [
    IndicatorDef(
        "US_2Y10Y_SPREAD",
        "US_2Y10Y_SPREAD",
        "US 10Y-2Y Treasury Spread (yield curve)",
        "D",
        "%",
        "yield_curve",
        "US",
        description="DGS10 - DGS2. Negative values precede US recessions.",
    ),
    IndicatorDef(
        "US_10Y_REAL",
        "US_10Y_REAL",
        "US 10Y Real Yield (breakeven-implied)",
        "D",
        "%",
        "real_rates",
        "US",
        description="DGS10 - T10YIE (10Y nominal minus 10Y breakeven inflation).",
    ),
    IndicatorDef(
        "US_30Y10Y_SPREAD",
        "US_30Y10Y_SPREAD",
        "US 30Y-10Y Treasury Spread",
        "D",
        "%",
        "yield_curve",
        "US",
        description="DGS30 - DGS10.",
    ),
    IndicatorDef(
        "FED_ECB_DIFF",
        "FED_ECB_DIFF",
        "Fed-ECB Policy Rate Differential",
        "M",
        "%",
        "policy_diff",
        "US",
        description="FEDFUNDS - ECB_MRO. Monthly; drives EUR/USD carry.",
    ),
    IndicatorDef(
        "FED_BOJ_DIFF",
        "FED_BOJ_DIFF",
        "Fed-BoJ Policy Rate Differential",
        "M",
        "%",
        "policy_diff",
        "US",
        description="FEDFUNDS - BOJ_CALL_RATE. Monthly; drives USD/JPY carry.",
    ),
    IndicatorDef(
        "US_10Y_3M_SPREAD",
        "US_10Y_3M_SPREAD",
        "US 10Y-3M Treasury Spread",
        "D",
        "%",
        "yield_curve",
        "US",
        description="DGS10 - DGS3MO. Classic NBER recession signal; negative ~12-18mo before recessions.",
    ),
    IndicatorDef(
        "US_30Y_5Y_SPREAD",
        "US_30Y_5Y_SPREAD",
        "US 30Y-5Y Treasury Spread",
        "D",
        "%",
        "yield_curve",
        "US",
        description="DGS30 - DGS5. Long-end curve steepness.",
    ),
    IndicatorDef(
        "US_DE_10Y_SPREAD",
        "US_DE_10Y_SPREAD",
        "US-Germany 10Y Spread",
        "M",
        "%",
        "yield_curve",
        "US",
        description="DGS10 (monthly avg proxy via DE_10Y) - DE_10Y. Drives EUR/USD long-end carry.",
    ),
    IndicatorDef(
        "US_CN_10Y_SPREAD",
        "US_CN_10Y_SPREAD",
        "中美 10 年期国债利差",
        "D",
        "%",
        "yield_curve",
        "US",
        description="DGS10 - 中债 10Y。倒挂（<0）=资本外流与人民币贬值压力。",
    ),
    IndicatorDef(
        "REAL_POLICY_RATE",
        "REAL_POLICY_RATE",
        "事后实际政策利率",
        "M",
        "%",
        "real_rates",
        "US",
        description="联邦基金利率 - CPI 同比。>0 才是真紧缩；2022 假阳性衰退信号的解药。",
    ),
    IndicatorDef(
        "IMPLIED_POLICY_1Y",
        "IMPLIED_POLICY_1Y",
        "市场隐含未来 1 年政策利率变化",
        "M",
        "%",
        "rates",
        "US",
        description="DGS1 - FEDFUNDS：1 年国债 - 当期政策利率 ≈ 市场定价的净降息/加息幅度。",
    ),
    IndicatorDef(
        "BUFFETT",
        "BUFFETT",
        "Buffett 指标（非金融企业股权市值/GDP）",
        "Q",
        "%",
        "valuation",
        "US",
        description="CORP_EQUITY_MV/GDP。历史极值区=长期回报反噬。",
    ),
    IndicatorDef(
        "CREDIT_TO_GDP",
        "CREDIT_TO_GDP",
        "银行信贷/GDP",
        "Q",
        "%",
        "credit",
        "US",
        description="BANK_CREDIT/GDP。杠杆周期的水平读数。",
    ),
    IndicatorDef(
        "OUTPUT_GAP",
        "OUTPUT_GAP",
        "产出缺口（实际/潜在 GDP）",
        "Q",
        "%",
        "gdp",
        "US",
        description="GDPC1/GDPPOT-1。正缺口=过热，负缺口=萧条。",
    ),
    IndicatorDef(
        "EARNINGS_YIELD",
        "EARNINGS_YIELD",
        "企业盈利收益率（利润/股权市值）",
        "Q",
        "%",
        "valuation",
        "US",
        description="CORP_PROFITS/CORP_EQUITY_MV。与 10Y 国债之差即股权风险溢价代理。",
    ),
    IndicatorDef(
        "INTEREST_BURDEN",
        "INTEREST_BURDEN",
        "联邦利息负担（利息支出/GDP）",
        "Q",
        "%",
        "fiscal",
        "US",
        description="FED_INTEREST_PAYMENTS/GDP。财政螺旋：利息增速持续快于经济→挤出与再融资风险。",
    ),
    IndicatorDef(
        "SOFR_IOER_SPREAD",
        "SOFR_IOER_SPREAD",
        "货币市场压力：SOFR−IOER",
        "D",
        "%",
        "funding",
        "US",
        description="SOFR−IOER（2018-2021 段）。>0=回购市场抢钱，2019-09 危机时飙至 +3pp。",
    ),
    IndicatorDef(
        "SOFR_IORB_SPREAD",
        "SOFR_IORB_SPREAD",
        "货币市场压力：SOFR−IORB",
        "D",
        "%",
        "funding",
        "US",
        description="SOFR−准备金利息（2021-07 起，IORB 接续 IOR）。持续为正=准备金稀缺信号。",
    ),
    IndicatorDef(
        "FED_DEFICIT",
        "FED_DEFICIT",
        "联邦赤字（支出−收入）",
        "Q",
        "B$",
        "fiscal",
        "US",
        description="FGEXPND−FGRECPT（SAAR，十亿美元）。逆周期赤字扩张=自动稳定器启动。",
    ),
    IndicatorDef(
        "QUALITY_SPREAD",
        "QUALITY_SPREAD",
        "信用质量利差（穆迪 BAA−AAA）",
        "M",
        "%",
        "credit",
        "US",
        description="BAA_SPREAD−AAA_SPREAD（1953+）。低评级与高评级利差之差=市场对脆弱借款人的定价，长史衰退经典信号。",
    ),
]


# Each derived indicator knows its inputs and how to combine them.
_SPECS: dict[str, dict] = {
    "US_2Y10Y_SPREAD": {
        "inputs": ("DGS10", "DGS2"),
        "join": "date",
        "fn": _diff,
    },
    "US_10Y_REAL": {
        "inputs": ("DGS10", "T10YIE"),
        "join": "date",
        "fn": _diff,
    },
    "US_30Y10Y_SPREAD": {
        "inputs": ("DGS30", "DGS10"),
        "join": "date",
        "fn": _diff,
    },
    "FED_ECB_DIFF": {
        "inputs": ("FEDFUNDS", "ECB_MRO"),
        "join": "month",
        "fn": _diff,
    },
    "FED_BOJ_DIFF": {
        "inputs": ("FEDFUNDS", "BOJ_CALL_RATE"),
        "join": "month",
        "fn": _diff,
    },
    "US_10Y_3M_SPREAD": {
        "inputs": ("DGS10", "DGS3MO"),
        "join": "date",
        "fn": _diff,
    },
    "US_30Y_5Y_SPREAD": {
        "inputs": ("DGS30", "DGS5"),
        "join": "date",
        "fn": _diff,
    },
    "US_DE_10Y_SPREAD": {
        "inputs": ("DGS10", "DE_10Y"),
        "join": "month",
        "fn": _diff,
    },
    "US_CN_10Y_SPREAD": {
        "inputs": ("DGS10", "CN_YIELD_10Y"),
        "join": "date",
        "fn": _diff,
    },
    "REAL_POLICY_RATE": {
        "inputs": ("FEDFUNDS", "CPIAUCSL"),
        "join": "month",
        "fn": _real_policy_rate,
    },
    "IMPLIED_POLICY_1Y": {
        "inputs": ("DGS1", "FEDFUNDS"),
        "join": "month",
        "fn": _diff,
    },
    "BUFFETT": {
        "inputs": ("CORP_EQUITY_MV", "GDP"),
        "join": "month",
        "fn": _buffett,
    },
    "CREDIT_TO_GDP": {
        "inputs": ("BANK_CREDIT", "GDP"),
        "join": "month",
        "fn": _credit_to_gdp,
    },
    "OUTPUT_GAP": {
        "inputs": ("GDPC1", "GDP_POTENTIAL"),
        "join": "month",
        "fn": _output_gap,
    },
    "EARNINGS_YIELD": {
        "inputs": ("CORP_PROFITS", "CORP_EQUITY_MV"),
        "join": "month",
        "fn": _earnings_yield,
    },
    "INTEREST_BURDEN": {
        "inputs": ("US_INT_EXPENSE", "GDP"),
        "join": "month",
        "fn": _ratio_pct,
    },
    "SOFR_IOER_SPREAD": {
        "inputs": ("SOFR", "IOER"),
        "join": "date",
        "fn": _diff,
    },
    "SOFR_IORB_SPREAD": {
        "inputs": ("SOFR", "IORB"),
        "join": "date",
        "fn": _diff,
    },
    "FED_DEFICIT": {
        "inputs": ("FED_OUTLAYS_M", "FED_RECEIPTS_M"),
        "join": "date",
        "fn": _fed_deficit,
    },
    "QUALITY_SPREAD": {
        "inputs": ("BAA_SPREAD", "AAA_SPREAD"),
        "join": "date",
        "fn": _diff,
    },
}


class DerivedConnector(BaseConnector):
    """Connector that derives series from existing observations in the DB."""

    source_code = "derived"

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        spec = _SPECS.get(series_id)
        if spec is None:
            logger.warning("Derived: unknown series_id %s", series_id)
            return []

        a_code, b_code = spec["inputs"]
        join = spec["join"]
        fn: Callable = spec["fn"]

        session = get_db_session()
        try:
            a = _load_series(session, a_code)
            b = _load_series(session, b_code)
        finally:
            session.close()

        if not a or not b:
            logger.warning(
                "Derived %s: missing inputs (a=%s rows, b=%s rows)",
                series_id, len(a), len(b),
            )
            return []

        if join == "date":
            joined = _join_by_date(a, b)
        elif join == "month":
            joined = _join_by_month(a, b)
        else:
            logger.error("Derived %s: unknown join mode %s", series_id, join)
            return []

        computed = fn(joined)

        obs: list[Observation] = []
        for d, v in computed:
            ts = datetime(d.year, d.month, d.day, tzinfo=UTC)
            if start and ts.date() < start:
                continue
            if end and ts.date() > end:
                continue
            obs.append(Observation(series_id, ts, v))
        return obs

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)
