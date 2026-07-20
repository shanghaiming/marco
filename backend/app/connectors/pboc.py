"""PBoC connector — People's Bank of China data via akshare scrapers.

Bundles PBoC-published data that akshare wraps:
  - `bond_china_yield` → CN government bond yield curve (chinabond.com.cn)
  - `macro_china_reserve_requirement_ratio` → RRR announcements
  - `macro_china_shibor_all` → SHIBOR fixings (shibor.org)

These are official PBoC / PBoC-administered releases. Source attribution:
"pboc" (People's Bank of China).

Distinct from the `akshare` source — these indicators are specific to PBoC
policy/rates and are grouped under a dedicated source for clarity in the UI.
"""
import logging
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from functools import lru_cache
from typing import Callable

import akshare as ak
import pandas as pd

from app.connectors.base import BaseConnector, IndicatorDef, Observation

logger = logging.getLogger(__name__)


_CN_DATE_RE = re.compile(r"^(\d{4})年(\d{1,2})月(\d{1,2})日$")


def _safe_decimal(v) -> Decimal | None:
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f:  # NaN
        return None
    return Decimal(str(f))


def _parse_date(v) -> datetime | None:
    """Parse dates from CN strings ('2025年05月07日'), ISO strings, datetimes, dates, Timestamps.

    Returns None for NaT / NaN / empty / unparseable input.
    """
    if v is None:
        return None
    if isinstance(v, float) and v != v:  # NaN
        return None
    if isinstance(v, datetime):
        ts = v
    elif isinstance(v, pd.Timestamp):
        if pd.isna(v):
            return None
        ts = v.to_pydatetime()
    elif isinstance(v, date):
        ts = datetime(v.year, v.month, v.day)
    elif isinstance(v, str):
        m = _CN_DATE_RE.match(v.strip())
        if m:
            try:
                ts = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                return None
        else:
            try:
                parsed = pd.to_datetime(v, errors="coerce")
            except (TypeError, ValueError):
                return None
            if pd.isna(parsed):
                return None
            ts = parsed.to_pydatetime()
    else:
        try:
            parsed = pd.to_datetime(v, errors="coerce")
        except (TypeError, ValueError):
            return None
        if pd.isna(parsed):
            return None
        ts = parsed.to_pydatetime()

    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


# ---------------------------------------------------------------------------
# Adapters
# ---------------------------------------------------------------------------
def _cn_bond_yield_adapter(series_id: str, column: str) -> Callable[[pd.DataFrame], list[Observation]]:
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        gov = df[df["曲线名称"] == "中债国债收益率曲线"]
        obs: list[Observation] = []
        for _, row in gov.iterrows():
            ts = _parse_date(row.get("日期"))
            v = _safe_decimal(row.get(column))
            if ts is None or v is None:
                continue
            obs.append(Observation(series_id, ts, v))
        return obs

    return _adapter


def _rrr_adapter(df: pd.DataFrame) -> list[Observation]:
    """RRR adjustments — key on announcement date (公布时间), value = new rate for large banks."""
    obs: list[Observation] = []
    for _, row in df.iterrows():
        ts = _parse_date(row.get("公布时间"))
        v = _safe_decimal(row.get("大型金融机构-调整后"))
        if ts is None or v is None:
            continue
        obs.append(Observation("CN_RRR_LARGE_BANKS", ts, v))
    return obs


def _shibor_adapter(series_id: str, column: str) -> Callable[[pd.DataFrame], list[Observation]]:
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("日期"))
            v = _safe_decimal(row.get(column))
            if ts is None or v is None:
                continue
            obs.append(Observation(series_id, ts, v))
        return obs

    return _adapter


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------
_CATALOG = [
    # CN government bond yield curve (daily)
    IndicatorDef("CN_GOV_YIELD_3M", "CN_GOV_YIELD_3M", "China Gov Bond Yield 3M", "D", "%", "rates", "CN"),
    IndicatorDef("CN_GOV_YIELD_1Y", "CN_GOV_YIELD_1Y", "China Gov Bond Yield 1Y", "D", "%", "rates", "CN"),
    IndicatorDef("CN_GOV_YIELD_10Y", "CN_GOV_YIELD_10Y", "China Gov Bond Yield 10Y", "D", "%", "rates", "CN"),
    IndicatorDef("CN_GOV_YIELD_30Y", "CN_GOV_YIELD_30Y", "China Gov Bond Yield 30Y", "D", "%", "rates", "CN"),
    # RRR (event-based — announcement dates)
    IndicatorDef("CN_RRR_LARGE_BANKS", "CN_RRR_LARGE_BANKS", "China RRR Large Banks (after adj.)", "I", "%", "policy", "CN"),
    # SHIBOR (daily fixings)
    IndicatorDef("CN_SHIBOR_ON", "CN_SHIBOR_ON", "SHIBOR Overnight", "D", "%", "rates", "CN"),
    IndicatorDef("CN_SHIBOR_1W", "CN_SHIBOR_1W", "SHIBOR 1 Week", "D", "%", "rates", "CN"),
    IndicatorDef("CN_SHIBOR_1M", "CN_SHIBOR_1M", "SHIBOR 1 Month", "D", "%", "rates", "CN"),
    IndicatorDef("CN_SHIBOR_1Y", "CN_SHIBOR_1Y", "SHIBOR 1 Year", "D", "%", "rates", "CN"),
]


_SERIES_MAPPING: dict[str, tuple[str, str | None, Callable[..., list[Observation]]]] = {
    "CN_GOV_YIELD_3M": ("bond_china_yield", None, _cn_bond_yield_adapter("CN_GOV_YIELD_3M", "3月")),
    "CN_GOV_YIELD_1Y": ("bond_china_yield", None, _cn_bond_yield_adapter("CN_GOV_YIELD_1Y", "1年")),
    "CN_GOV_YIELD_10Y": ("bond_china_yield", None, _cn_bond_yield_adapter("CN_GOV_YIELD_10Y", "10年")),
    "CN_GOV_YIELD_30Y": ("bond_china_yield", None, _cn_bond_yield_adapter("CN_GOV_YIELD_30Y", "30年")),
    "CN_RRR_LARGE_BANKS": ("simple", "macro_china_reserve_requirement_ratio", _rrr_adapter),
    "CN_SHIBOR_ON": ("simple", "macro_china_shibor_all", _shibor_adapter("CN_SHIBOR_ON", "O/N-定价")),
    "CN_SHIBOR_1W": ("simple", "macro_china_shibor_all", _shibor_adapter("CN_SHIBOR_1W", "1W-定价")),
    "CN_SHIBOR_1M": ("simple", "macro_china_shibor_all", _shibor_adapter("CN_SHIBOR_1M", "1M-定价")),
    "CN_SHIBOR_1Y": ("simple", "macro_china_shibor_all", _shibor_adapter("CN_SHIBOR_1Y", "1Y-定价")),
}


@lru_cache(maxsize=1)
def _fetch_bond_china_yield_cached() -> pd.DataFrame:
    """Cached call — bond_china_yield only returns data within a single year,
    so we iterate over the last 5 years and concat."""
    this_year = date.today().year
    frames: list[pd.DataFrame] = []
    for y in range(this_year - 4, this_year + 1):
        try:
            df = ak.bond_china_yield(start_date=f"{y}0101", end_date=f"{y}1231")
        except Exception as exc:
            logger.warning("bond_china_yield(%s) failed: %s", y, exc)
            continue
        if df is not None and not df.empty:
            frames.append(df)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


class PbocConnector(BaseConnector):
    """Connector for PBoC-published rates, RRR, and SHIBOR via akshare."""

    source_code = "pboc"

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
            if kind == "bond_china_yield":
                df = _fetch_bond_china_yield_cached()
            elif kind == "simple":
                fetcher = getattr(ak, payload, None)
                if fetcher is None:
                    return []
                df = fetcher()
            else:
                return []
        except Exception as exc:
            raise RuntimeError(f"PBoC {kind}({payload}) failed: {exc}") from exc

        if df is None or df.empty:
            return []

        obs = adapter(df)
        if start:
            obs = [o for o in obs if o.timestamp.date() >= start]
        if end:
            obs = [o for o in obs if o.timestamp.date() <= end]
        return obs

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)

    @property
    def enabled(self) -> bool:
        return True
