"""AKShare connector — Chinese macro/financial data."""
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Callable

import akshare as ak
import pandas as pd

from app.connectors.base import BaseConnector, IndicatorDef, Observation


def _parse_month(s: str) -> datetime | None:
    m = re.search(r"(\d{4})\D+(\d{1,2})", s)
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    if mo < 1 or mo > 12:
        return None
    return datetime(y, mo, 1, tzinfo=timezone.utc)


def _parse_quarter(s: str) -> datetime | None:
    m = re.search(r"(\d{4})\D+([1-4])", s)
    if not m:
        return None
    y, q = int(m.group(1)), int(m.group(2))
    mo = {1: 1, 2: 4, 3: 7, 4: 10}.get(q)
    if mo is None:
        return None
    return datetime(y, mo, 1, tzinfo=timezone.utc)


def _parse_date(s: str) -> datetime | None:
    try:
        return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def _cpi_yearly_adapter(df: pd.DataFrame) -> list[Observation]:
    obs: list[Observation] = []
    for _, row in df.iterrows():
        try:
            month = str(row["月份"])
            value = row.get("同比增长")
            ts = _parse_month(month)
            if ts is None or pd.isna(value):
                continue
            obs.append(
                Observation(
                    source_series_id="CN_CPI_YOY",
                    timestamp=ts,
                    value=Decimal(str(value)),
                )
            )
        except (KeyError, ValueError):
            continue
    return obs


def _ppi_yearly_adapter(df: pd.DataFrame) -> list[Observation]:
    obs: list[Observation] = []
    for _, row in df.iterrows():
        try:
            month = str(row["月份"])
            value = row.get("当月同比")
            if value is None or pd.isna(value):
                value = row.get("同比增长")
            ts = _parse_month(month)
            if ts is None or value is None or pd.isna(value):
                continue
            obs.append(
                Observation(
                    source_series_id="CN_PPI_YOY",
                    timestamp=ts,
                    value=Decimal(str(value)),
                )
            )
        except (KeyError, ValueError):
            continue
    return obs


def _pmi_adapter(df: pd.DataFrame) -> list[Observation]:
    obs: list[Observation] = []
    for _, row in df.iterrows():
        try:
            month = str(row.iloc[0])
            value = row.iloc[1] if len(row) > 1 else None
            ts = _parse_month(month)
            if ts is None or value is None or pd.isna(value):
                continue
            obs.append(
                Observation(
                    source_series_id="CN_PMI_MANUFACTURING",
                    timestamp=ts,
                    value=Decimal(str(value)),
                )
            )
        except (KeyError, ValueError, IndexError):
            continue
    return obs


def _gdp_adapter(df: pd.DataFrame) -> list[Observation]:
    obs: list[Observation] = []
    for _, row in df.iterrows():
        try:
            quarter = str(row.iloc[0])
            value = row.iloc[1] if len(row) > 1 else None
            ts = _parse_quarter(quarter)
            if ts is None or value is None or pd.isna(value):
                continue
            obs.append(
                Observation(
                    source_series_id="CN_GDP_YOY",
                    timestamp=ts,
                    value=Decimal(str(value)),
                )
            )
        except (KeyError, ValueError, IndexError):
            continue
    return obs


_SERIES_MAPPING: dict[str, tuple[str, Callable[[pd.DataFrame], list[Observation]]]] = {
    "CN_CPI_YOY": ("macro_china_cpi_yearly", _cpi_yearly_adapter),
    "CN_PPI_YOY": ("macro_china_ppi_yearly", _ppi_yearly_adapter),
    "CN_PMI_MANUFACTURING": ("macro_china_pmi", _pmi_adapter),
    "CN_GDP_YOY": ("macro_china_gdp_yearly", _gdp_adapter),
}

_CATALOG = [
    IndicatorDef("CN_CPI_YOY", "CN_CPI_YOY", "China CPI YoY", "M", "%", "inflation", "CN"),
    IndicatorDef("CN_PPI_YOY", "CN_PPI_YOY", "China PPI YoY", "M", "%", "inflation", "CN"),
    IndicatorDef(
        "CN_PMI_MANUFACTURING",
        "CN_PMI_MANUFACTURING",
        "China Manufacturing PMI",
        "M",
        "index",
        "survey",
        "CN",
    ),
    IndicatorDef("CN_GDP_YOY", "CN_GDP_YOY", "China GDP YoY", "Q", "%", "gdp", "CN"),
]


class AKShareConnector(BaseConnector):
    """Connector for AKShare — Chinese macro/financial data."""

    source_code = "akshare"

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        if series_id not in _SERIES_MAPPING:
            return []
        fetcher_name, adapter = _SERIES_MAPPING[series_id]
        fetcher = getattr(ak, fetcher_name, None)
        if fetcher is None:
            return []
        try:
            df = fetcher()
        except Exception as exc:
            raise RuntimeError(f"AKShare {fetcher_name} failed: {exc}") from exc

        obs = adapter(df)
        if start:
            obs = [o for o in obs if o.timestamp.date() >= start]
        if end:
            obs = [o for o in obs if o.timestamp.date() <= end]
        return obs

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)
