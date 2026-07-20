"""BoJ connector — Bank of Japan Time-Series Data Portal via CSV downloads.

Source: https://www.stat-search.boj.or.jp/ssi/mtshtml/csv/{filename}.csv
Free, no API key. CSVs are Shift-JIS encoded with Japanese metadata header (9 rows)
followed by date,value(,value...) rows.

Covers (all monthly, since 1970s-1980s):
  - Basic discount rate (IR01'MADR1M)
  - Uncollateralized call rate O/N, month-end (FM02'STRECLUCON)
  - USD/JPY spot Tokyo, month-end (FM08'FXERM06)
  - M2 YoY (MD02'MAM1YAM2M2MO)
  - Monetary base YoY (MD01'MABS1AN11@)

All series are official Bank of Japan releases.
"""
import csv
import io
import logging
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from typing import Callable
from urllib.request import Request, urlopen

from app.connectors.base import BaseConnector, IndicatorDef, Observation

logger = logging.getLogger(__name__)

_CSV_BASE = "https://www.stat-search.boj.or.jp/ssi/mtshtml/csv"
_USER_AGENT = "marco-backend/0.1 (+research)"
_HTTP_TIMEOUT = 30
_METADATA_ROWS = 9  # rows before the date,value data begins


def _to_decimal(v) -> Decimal | None:
    if v is None or v == "" or v == "...":
        return None
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if d != d:  # NaN
        return None
    return d


def _parse_month(s: str) -> datetime | None:
    """Parse 'YYYY/MM' format."""
    if not s:
        return None
    try:
        y, m = s.split("/")
        return datetime(int(y), int(m), 1, tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Adapter: each indicator knows which CSV file and which 1-based column index
# ---------------------------------------------------------------------------
def _make_csv_column_adapter(
    series_id: str, column_index: int
) -> Callable[[list[list[str]]], list[Observation]]:
    """Build an adapter that extracts a specific column from a BoJ CSV.

    column_index is 1-based (column 1 is the date column, column 2+ are data).
    """
    py_index = column_index - 1  # convert to 0-based for Python indexing

    def _adapter(rows: list[list[str]]) -> list[Observation]:
        obs: list[Observation] = []
        for row in rows:
            if len(row) <= py_index:
                continue
            ts = _parse_month(row[0])
            value = _to_decimal(row[py_index])
            if ts is None or value is None:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------
_CATALOG = [
    IndicatorDef("ir01_m_1:2", "BOJ_DISCOUNT_RATE", "Japan Basic Discount Rate", "M", "%", "policy_rate", "JP"),
    IndicatorDef("fm02_m_1:2", "BOJ_CALL_RATE", "Japan Uncollateralized Call Rate O/N (month-end)", "M", "%", "rates", "JP"),
    IndicatorDef("fm08_m_1:2", "USDJPY", "USD/JPY Tokyo Spot (month-end)", "M", "rate", "fx", "JP"),
    IndicatorDef("fm09_m_1:2", "BOJ_NOMINAL_NEER", "Japan Nominal Effective Exchange Rate (2020=100)", "M", "index", "fx", "JP"),
    IndicatorDef("fm09_m_1:3", "BOJ_REAL_NEER", "Japan Real Effective Exchange Rate (2020=100)", "M", "index", "fx", "JP"),
    IndicatorDef("md02_m_1:2", "BOJ_M2_YOY", "Japan M2 Money Stock YoY", "M", "%", "monetary", "JP"),
    IndicatorDef("md02_m_1:3", "BOJ_M3_YOY", "Japan M3 Money Stock YoY", "M", "%", "monetary", "JP"),
    IndicatorDef("md02_m_1:4", "BOJ_M1_YOY", "Japan M1 Money Stock YoY", "M", "%", "monetary", "JP"),
    IndicatorDef("md01_m_1:2", "BOJ_MONETARY_BASE_YOY", "Japan Monetary Base YoY", "M", "%", "monetary", "JP"),
    IndicatorDef("md01_m_1:6", "BOJ_MONETARY_BASE_ABS", "Japan Monetary Base (100M JPY)", "M", "100m_jpy", "monetary", "JP"),
]


class BojConnector(BaseConnector):
    """Bank of Japan Time-Series Data Portal connector."""

    source_code = "boj"

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        # series_id is encoded as "csv_filename:column_index"
        try:
            csv_file, col_str = series_id.split(":")
            column_index = int(col_str)
        except (ValueError, AttributeError):
            logger.warning("BoJ bad series_id: %s", series_id)
            return []

        try:
            rows = _fetch_csv_cached(csv_file)
        except Exception as exc:
            logger.warning("BoJ fetch failed for %s: %s", csv_file, exc)
            return []

        adapter = _make_csv_column_adapter(series_id, column_index)
        obs = adapter(rows)

        if start:
            obs = [o for o in obs if o.timestamp.date() >= start]
        if end:
            obs = [o for o in obs if o.timestamp.date() <= end]
        return obs

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)


@lru_cache(maxsize=32)
def _fetch_csv_cached(csv_file: str) -> list[list[str]]:
    """Fetch, decode Shift-JIS, skip metadata rows, return data rows."""
    url = f"{_CSV_BASE}/{csv_file}.csv"
    req = Request(url, headers={"User-Agent": _USER_AGENT})
    with urlopen(req, timeout=_HTTP_TIMEOUT) as r:
        raw = r.read()
    text = raw.decode("shift_jis", errors="ignore")
    reader = csv.reader(io.StringIO(text))
    all_rows = list(reader)
    # Skip metadata header; data rows start at index _METADATA_ROWS
    return all_rows[_METADATA_ROWS:]
