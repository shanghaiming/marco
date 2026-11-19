"""AKShare connector — Chinese macro + global market data (Sina/Eastmoney-sourced).

The functions here work from mainland China without VPN, since they proxy
through Chinese financial data providers instead of Yahoo Finance directly.
"""
import logging
import re
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from functools import lru_cache
from typing import Any

import akshare as ak
import pandas as pd

from app.connectors.base import BaseConnector, IndicatorDef, Observation

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Date parsing helpers
# ---------------------------------------------------------------------------
def _parse_month(s: str) -> datetime | None:
    m = re.search(r"(\d{4})\D+(\d{1,2})", s)
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    if mo < 1 or mo > 12:
        return None
    return datetime(y, mo, 1, tzinfo=UTC)


def _parse_quarter(s: str) -> datetime | None:
    m = re.search(r"(\d{4})\D+([1-4])", s)
    if not m:
        return None
    y, q = int(m.group(1)), int(m.group(2))
    mo = {1: 1, 2: 4, 3: 7, 4: 10}.get(q)
    if mo is None:
        return None
    return datetime(y, mo, 1, tzinfo=UTC)


def _parse_date(s: Any) -> datetime | None:
    if isinstance(s, datetime):
        return s.astimezone(UTC) if s.tzinfo else s.replace(tzinfo=UTC)
    if hasattr(s, "to_pydatetime"):
        return s.to_pydatetime().astimezone(UTC)
    try:
        return datetime.fromisoformat(str(s)).replace(tzinfo=UTC)
    except (ValueError, TypeError):
        return None


def _safe_decimal(v: Any) -> Decimal | None:
    if v is None or (isinstance(v, float) and v != v):  # NaN check
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f:
        return None
    return Decimal(str(f))


# ---------------------------------------------------------------------------
# Per-series adapters (China macro)
# ---------------------------------------------------------------------------
def _pmi_adapter(df: pd.DataFrame) -> list[Observation]:
    obs: list[Observation] = []
    for _, row in df.iterrows():
        if len(row) < 2:
            continue
        ts = _parse_month(str(row.iloc[0]))
        value = _safe_decimal(row.iloc[1])
        if ts is None or value is None:
            continue
        obs.append(Observation("CN_PMI_MANUFACTURING", ts, value))
    return obs


# ---------------------------------------------------------------------------
# US/EU index adapter (single-symbol Sina call)
# ---------------------------------------------------------------------------
def _make_us_index_adapter(series_id: str) -> Callable[[pd.DataFrame], list[Observation]]:
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("date"))
            value = _safe_decimal(row.get("close"))
            if ts is None or value is None:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


# ---------------------------------------------------------------------------
# bond_zh_us_rate adapter — shared call, returns CN+US yields
# ---------------------------------------------------------------------------
def _bond_adapter_factory(series_id: str, column: str) -> Callable[[pd.DataFrame], list[Observation]]:
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("日期"))
            value = _safe_decimal(row.get(column))
            if ts is None or value is None:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


# ---------------------------------------------------------------------------
# USD/CNY adapter — Bank of China sina feed
# ---------------------------------------------------------------------------
def _usdcny_adapter(series_id: str) -> Callable[[pd.DataFrame], list[Observation]]:
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("日期") or row.iloc[0])
            # BOC sina quotes are per 100 USD (e.g. 671.18 = 6.7118 CNY/USD);
            # prefer the PBOC central parity, fall back to the BOC conversion price.
            value = _safe_decimal(row.get("央行中间价")) or _safe_decimal(
                row.get("中行折算价") or row.get("最新价")
            )
            if value is not None:
                value = value / 100
            if ts is None or value is None:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


# ---------------------------------------------------------------------------
# jin10 adapter — covers macro_china_* functions with 商品/日期/今值 schema
# Used for: industrial production, exports, imports, trade balance, M2, PMI, FX reserves
# ---------------------------------------------------------------------------
def _make_jin10_adapter(series_id: str) -> Callable[[pd.DataFrame], list[Observation]]:
    """Adapter for akshare functions returning jin10 schema: 商品 | 日期 | 今值 | 预测值 | 前值."""
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("日期"))
            value = _safe_decimal(row.get("今值"))
            if ts is None or value is None:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


# ---------------------------------------------------------------------------
# LPR adapter — eastmoney schema: TRADE_DATE | LPR1Y | LPR5Y
# ---------------------------------------------------------------------------
def _lpr_adapter(df: pd.DataFrame) -> list[Observation]:
    obs: list[Observation] = []
    for _, row in df.iterrows():
        ts = _parse_date(row.get("TRADE_DATE"))
        value = _safe_decimal(row.get("LPR1Y"))
        if ts is None or value is None:
            continue
        obs.append(Observation("CN_LPR_1Y", ts, value))
    return obs


# ---------------------------------------------------------------------------
# Catalog + mapping
# ---------------------------------------------------------------------------
_CATALOG = [
    # China macro
    IndicatorDef("CN_CPI_YOY", "CN_CPI_YOY", "中国CPI同比", "M", "%", "inflation", "CN"),
    IndicatorDef("CN_PPI_YOY", "CN_PPI_YOY", "中国PPI同比", "M", "%", "inflation", "CN"),
    IndicatorDef(
        "CN_PMI_MANUFACTURING",
        "CN_PMI_MANUFACTURING",
        "制造业PMI",
        "M",
        "index",
        "survey",
        "CN",
    ),
    IndicatorDef("CN_GDP_YOY", "CN_GDP_YOY", "中国GDP同比", "Q", "%", "gdp", "CN"),
    # China macro — extended (via jin10/eastmoney scrapes of official releases)
    IndicatorDef("CN_IP_YOY", "CN_IP_YOY", "工业增加值同比", "M", "%", "activity", "CN"),
    IndicatorDef("CN_EXPORTS_YOY_USD", "CN_EXPORTS_YOY_USD", "出口同比（美元计价）", "M", "%", "trade", "CN"),
    IndicatorDef("CN_IMPORTS_YOY_USD", "CN_IMPORTS_YOY_USD", "进口同比（美元计价）", "M", "%", "trade", "CN"),
    IndicatorDef("CN_TRADE_BALANCE_USD", "CN_TRADE_BALANCE_USD", "贸易差额（美元）", "M", "bn_usd", "trade", "CN"),
    IndicatorDef("CN_M2_YOY", "CN_M2_YOY", "M2货币供应同比", "M", "%", "monetary", "CN"),
    IndicatorDef(
        "CN_PMI_NON_MANUFACTURING",
        "CN_PMI_NON_MANUFACTURING",
        "非制造业PMI",
        "M",
        "index",
        "survey",
        "CN",
    ),
    IndicatorDef("CN_FX_RESERVES", "CN_FX_RESERVES", "外汇储备", "M", "bn_usd", "fx", "CN"),
    IndicatorDef("CN_LPR_1Y", "CN_LPR_1Y", "贷款市场报价利率 LPR 1Y", "D", "%", "rates", "CN"),
    # US equity indices (Sina-sourced — works in CN without VPN)
    IndicatorDef("US_SPX", "US_SPX", "标普500指数", "D", "index", "equity_index", "US"),
    IndicatorDef("US_IXIC", "US_IXIC", "纳斯达克综合指数", "D", "index", "equity_index", "US"),
    IndicatorDef("US_DJI", "US_DJI", "道琼斯工业指数", "D", "index", "equity_index", "US"),
    IndicatorDef("US_NDX", "US_NDX", "纳斯达克100指数", "D", "index", "equity_index", "US"),
    # Treasury yields (Sina-sourced)
    IndicatorDef("US_YIELD_2Y", "US_YIELD_2Y", "美国国债收益率 2Y（新浪）", "D", "%", "yields", "US"),
    IndicatorDef("US_YIELD_10Y", "US_YIELD_10Y", "美国国债收益率 10Y（新浪）", "D", "%", "yields", "US"),
    IndicatorDef("US_YIELD_30Y", "US_YIELD_30Y", "美国国债收益率 30Y（新浪）", "D", "%", "yields", "US"),
    IndicatorDef("CN_YIELD_10Y", "CN_YIELD_10Y", "中债国债到期收益率 10Y（新浪）", "D", "%", "yields", "CN"),
    # FX
    IndicatorDef("USDCNY", "USDCNY", "美元/人民币 中间价", "D", "CNY", "fx", "CN"),
]


# Each series maps to either:
#   ("simple", fetcher_name, adapter)                — call fetcher(), pass df to adapter
#   ("sina_index", symbol, adapter)                  — call index_us_stock_sina(symbol=...)
#   ("bond_zh_us_rate", None, adapter)               — shared call, cache via lru_cache
#   ("usdcny", None, adapter)                        — call currency_boc_sina(symbol="美元")
_SERIES_MAPPING: dict[str, tuple[str, str | None, Callable[..., list[Observation]]]] = {
    "CN_CPI_YOY": ("simple", "macro_china_cpi_yearly", _make_jin10_adapter("CN_CPI_YOY")),
    "CN_PPI_YOY": ("simple", "macro_china_ppi_yearly", _make_jin10_adapter("CN_PPI_YOY")),
    "CN_PMI_MANUFACTURING": ("simple", "macro_china_pmi", _pmi_adapter),
    "CN_GDP_YOY": ("simple", "macro_china_gdp_yearly", _make_jin10_adapter("CN_GDP_YOY")),
    "CN_IP_YOY": ("simple", "macro_china_industrial_production_yoy", _make_jin10_adapter("CN_IP_YOY")),
    "CN_EXPORTS_YOY_USD": ("simple", "macro_china_exports_yoy", _make_jin10_adapter("CN_EXPORTS_YOY_USD")),
    "CN_IMPORTS_YOY_USD": ("simple", "macro_china_imports_yoy", _make_jin10_adapter("CN_IMPORTS_YOY_USD")),
    "CN_TRADE_BALANCE_USD": ("simple", "macro_china_trade_balance", _make_jin10_adapter("CN_TRADE_BALANCE_USD")),
    "CN_M2_YOY": ("simple", "macro_china_m2_yearly", _make_jin10_adapter("CN_M2_YOY")),
    "CN_PMI_NON_MANUFACTURING": ("simple", "macro_china_non_man_pmi", _make_jin10_adapter("CN_PMI_NON_MANUFACTURING")),
    "CN_FX_RESERVES": ("simple", "macro_china_fx_reserves_yearly", _make_jin10_adapter("CN_FX_RESERVES")),
    "CN_LPR_1Y": ("simple", "macro_china_lpr", _lpr_adapter),
    "US_SPX": ("sina_index", ".INX", _make_us_index_adapter("US_SPX")),
    "US_IXIC": ("sina_index", ".IXIC", _make_us_index_adapter("US_IXIC")),
    "US_DJI": ("sina_index", ".DJI", _make_us_index_adapter("US_DJI")),
    "US_NDX": ("sina_index", ".NDX", _make_us_index_adapter("US_NDX")),
    "US_YIELD_2Y": ("bond_zh_us_rate", None, _bond_adapter_factory("US_YIELD_2Y", "美国国债收益率2年")),
    "US_YIELD_10Y": ("bond_zh_us_rate", None, _bond_adapter_factory("US_YIELD_10Y", "美国国债收益率10年")),
    "US_YIELD_30Y": ("bond_zh_us_rate", None, _bond_adapter_factory("US_YIELD_30Y", "美国国债收益率30年")),
    "CN_YIELD_10Y": ("bond_zh_us_rate", None, _bond_adapter_factory("CN_YIELD_10Y", "中国国债收益率10年")),
    "USDCNY": ("usdcny", None, _usdcny_adapter("USDCNY")),
}


@lru_cache(maxsize=1)
def _fetch_bond_zh_us_rate() -> pd.DataFrame:
    """Cached call — bond_zh_us_rate is one DataFrame with all CN+US yields."""
    return ak.bond_zh_us_rate(start_date="2000-01-01")


class AKShareConnector(BaseConnector):
    """Connector for AKShare — Chinese macro + global market data via Sina/Eastmoney."""

    source_code = "akshare"

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        if series_id not in _SERIES_MAPPING:
            return []
        kind, payload, adapter = _SERIES_MAPPING[series_id]

        try:
            if kind == "simple":
                fetcher = getattr(ak, payload, None)
                if fetcher is None:
                    return []
                df = fetcher()
            elif kind == "sina_index":
                df = ak.index_us_stock_sina(symbol=payload)
            elif kind == "bond_zh_us_rate":
                df = _fetch_bond_zh_us_rate()
            elif kind == "usdcny":
                end_str = (end or date.today()).strftime("%Y%m%d")
                start_str = (start or date(2000, 1, 1)).strftime("%Y%m%d")
                df = ak.currency_boc_sina(symbol="美元", start_date=start_str, end_date=end_str)
            else:
                return []
        except Exception as exc:
            raise RuntimeError(f"AKShare {kind}({payload}) failed: {exc}") from exc

        if df is None or df.empty:
            return []

        obs = adapter(df) if kind != "usdcny" else adapter(df)
        if start:
            obs = [o for o in obs if o.timestamp.date() >= start]
        if end:
            obs = [o for o in obs if o.timestamp.date() <= end]
        return obs

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)
