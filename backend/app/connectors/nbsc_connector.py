"""NbscConnector — direct stats.gov.cn via the `nbsc` library.

The `nbsc` package wraps NBS EasyQuery API and ships built-in WAF retry,
so it works from non-China IPs where akshare's `macro_china_nbs_*` and
`cn-stats`/`nbsdata` all fail with 403/"server is busy".

Source attribution: "statsgov" — these are official 国家统计局 releases.
"""
import logging
import time
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Callable

import pandas as pd

from app.connectors.base import BaseConnector, IndicatorDef, Observation

try:
    import nbsc as _nbsc
except ImportError:  # pragma: no cover
    _nbsc = None

logger = logging.getLogger(__name__)


def _safe_decimal(v) -> Decimal | None:
    """NaN/None-safe float → Decimal conversion."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f:  # NaN
        return None
    return Decimal(str(f))


def _period_to_datetime(period: pd.Period, freq: str) -> datetime | None:
    """Convert a pandas PeriodIndex element to UTC datetime.

    freq is the expected frequency ('M' or 'Q'); but we trust the period's own
    freq when converting since nbsc returns Period objects that know their freq.
    """
    try:
        # Period.start_time gives a Timestamp at the beginning of the period
        ts = period.start_time
        if ts.tzinfo is None:
            return ts.to_pydatetime().replace(tzinfo=timezone.utc)
        return ts.to_pydatetime().astimezone(timezone.utc)
    except (AttributeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Catalog — NBS direct indicators (not in our akshare connector)
# Note: some codes overlap with akshare (M2_YOY, PPI_YOY, etc.) — same concept,
# different source. The schema permits this since (source_id, source_series_id)
# is the unique key.
# ---------------------------------------------------------------------------
_CATALOG = [
    # Money supply (People's Bank of China, republished by NBS)
    IndicatorDef("CN_M0_ABS", "CN_M0_ABS", "China M0 Money Supply", "M", "bn_cny", "monetary", "CN"),
    IndicatorDef("CN_M0_YOY", "CN_M0_YOY", "China M0 YoY", "M", "%", "monetary", "CN"),
    IndicatorDef("CN_M1_ABS", "CN_M1_ABS", "China M1 Money Supply", "M", "bn_cny", "monetary", "CN"),
    IndicatorDef("CN_M1_YOY", "CN_M1_YOY", "China M1 YoY", "M", "%", "monetary", "CN"),
    IndicatorDef("CN_M2_ABS", "CN_M2_ABS", "China M2 Money Supply", "M", "bn_cny", "monetary", "CN"),
    # PMI composite
    IndicatorDef(
        "CN_PMI_COMPOSITE",
        "CN_PMI_COMPOSITE",
        "China Composite PMI",
        "M",
        "index",
        "survey",
        "CN",
    ),
    # Prices — PPI MoM (akshare only has YoY)
    IndicatorDef("CN_PPI_MOM", "CN_PPI_MOM", "China PPI MoM", "M", "index", "inflation", "CN"),
    # Labor
    IndicatorDef(
        "CN_UNEMPLOYMENT_URBAN",
        "CN_UNEMPLOYMENT_URBAN",
        "China Urban Surveyed Unemployment Rate",
        "M",
        "%",
        "labor",
        "CN",
    ),
    # GDP — absolute value (akshare only has YoY)
    IndicatorDef(
        "CN_GDP_REAL_QUARTERLY",
        "CN_GDP_REAL_QUARTERLY",
        "China GDP Real (Quarterly, 100M CNY)",
        "Q",
        "100m_cny",
        "gdp",
        "CN",
    ),
    IndicatorDef(
        "CN_GDP_NOMINAL_QUARTERLY",
        "CN_GDP_NOMINAL_QUARTERLY",
        "China GDP Nominal (Quarterly, 100M CNY)",
        "Q",
        "100m_cny",
        "gdp",
        "CN",
    ),
    IndicatorDef(
        "CN_GDP_INDEX_QUARTERLY",
        "CN_GDP_INDEX_QUARTERLY",
        "China GDP Index (same period last year=100)",
        "Q",
        "index",
        "gdp",
        "CN",
    ),
    IndicatorDef(
        "CN_GDP_QOQ_GROWTH",
        "CN_GDP_QOQ_GROWTH",
        "China GDP QoQ Growth Rate",
        "Q",
        "%",
        "gdp",
        "CN",
    ),
    # Cumulative GDP variants
    IndicatorDef(
        "CN_GDP_REAL_CUMULATIVE",
        "CN_GDP_REAL_CUMULATIVE",
        "China GDP Real Cumulative (YTD, 100M CNY)",
        "Q",
        "100m_cny",
        "gdp",
        "CN",
    ),
    IndicatorDef(
        "CN_GDP_NOMINAL_CUMULATIVE",
        "CN_GDP_NOMINAL_CUMULATIVE",
        "China GDP Nominal Cumulative (YTD, 100M CNY)",
        "Q",
        "100m_cny",
        "gdp",
        "CN",
    ),
    # Inflation MoM
    IndicatorDef(
        "CN_CPI_MOM",
        "CN_CPI_MOM",
        "China CPI MoM (recent month)",
        "M",
        "%",
        "inflation",
        "CN",
    ),
]


# Map: code -> nbsc function name
_SERIES_MAPPING: dict[str, str] = {
    "CN_M0_ABS": "get_m0",
    "CN_M0_YOY": "get_m0_yoy",
    "CN_M1_ABS": "get_m1",
    "CN_M1_YOY": "get_m1_yoy",
    "CN_M2_ABS": "get_m2",
    "CN_PMI_COMPOSITE": "get_composite_pmi",
    "CN_PPI_MOM": "get_ppi_mom",
    "CN_UNEMPLOYMENT_URBAN": "get_unemployment_rate",
    "CN_GDP_REAL_QUARTERLY": "get_gdp_real",
    "CN_GDP_NOMINAL_QUARTERLY": "get_gdp_nominal",
    "CN_GDP_INDEX_QUARTERLY": "get_gdp_index",
    "CN_GDP_QOQ_GROWTH": "get_gdp_qoq_growth",
    "CN_GDP_REAL_CUMULATIVE": "get_gdp_real_cumulative",
    "CN_GDP_NOMINAL_CUMULATIVE": "get_gdp_nominal_cumulative",
    "CN_CPI_MOM": "get_recent_inflation",
}


class NbscConnector(BaseConnector):
    """Connector for direct NBS data via the `nbsc` library."""

    source_code = "statsgov"

    def __init__(self, api_key: str | None = None) -> None:
        # api_key kept for BaseConnector signature compat; nbsc doesn't use it.
        self._api_key = api_key

    @property
    def enabled(self) -> bool:
        return _nbsc is not None

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        if not self.enabled:
            return []
        if series_id not in _SERIES_MAPPING:
            return []
        fn_name = _SERIES_MAPPING[series_id]
        fn: Callable = getattr(_nbsc, fn_name, None)
        if fn is None:
            return []

        try:
            series: pd.Series = fn()
        except NotImplementedError as exc:
            logger.warning("nbsc.%s not implemented: %s", fn_name, exc)
            return []
        except Exception as exc:
            logger.warning("nbsc.%s failed: %s", fn_name, exc)
            return []

        if series is None or series.empty:
            return []

        obs: list[Observation] = []
        for period, value in series.items():
            ts = _period_to_datetime(period, "M")
            if ts is None:
                continue
            v = _safe_decimal(value)
            if v is None:
                continue
            obs.append(Observation(series_id, ts, v))

        if start:
            obs = [o for o in obs if o.timestamp.date() >= start]
        if end:
            obs = [o for o in obs if o.timestamp.date() <= end]
        return obs
