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
