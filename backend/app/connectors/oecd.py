"""OECD connector — SDMX 3.0 JSON (DF_MEI dataset from OECD Data API v2).

Source: https://sdmx.oecd.org/archive/rest/data/OECD,DF_MEI,1.0/<key>?format=jsondata
Free, no API key. Rate-limited (~30 req/min observed) — connector keeps
the catalog small and caches fetches with lru_cache.

Coverage focuses on indicators OECD standardizes across countries:
  - CPGRLE01: Core CPI (all items less food and energy), YoY % growth.
  - LRUNTTTT: Harmonised unemployment rate, level, monthly.
  - PRINTO01: Industrial production index, monthly.

series_id encoding: "OECD:DF_MEI:<LOCATION>/<SUBJECT>/<MEASURE>/<FREQ>"
e.g. "OECD:DF_MEI:USA/CPGRLE01/GY/M".

Note: OECD deprecated the legacy stats.oecd.org/SDMX-JSON endpoint;
the 301 redirect strips query params, so we must hit the new host
directly with the full URN form.
"""
import json
import logging
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from urllib.parse import quote
from urllib.request import Request, urlopen

from app.connectors.base import BaseConnector, IndicatorDef, Observation

logger = logging.getLogger(__name__)

API_BASE = "https://sdmx.oecd.org/archive/rest/data"
DATAFLOW = "OECD,DF_MEI,1.0"
_USER_AGENT = "marco-backend/0.1 (+research)"
_HTTP_TIMEOUT = 30

_MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")
_QUARTER_RE = re.compile(r"^(\d{4})-Q(\d)$")
_YEAR_RE = re.compile(r"^(\d{4})$")


def _to_decimal(v) -> Decimal | None:
    if v is None or v == "":
        return None
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if d != d:  # NaN check
        return None
    return d


def _parse_period(s: str) -> datetime | None:
    """Parse OECD TIME_PERIOD: '2024', '2024-03', '2024-Q1'."""
    if not s:
        return None
    m = _YEAR_RE.match(s)
    if m:
        try:
            return datetime(int(m.group(1)), 1, 1, tzinfo=timezone.utc)
        except ValueError:
            return None
    m = _MONTH_RE.match(s)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), 1, tzinfo=timezone.utc)
        except ValueError:
            return None
    m = _QUARTER_RE.match(s)
    if m:
        q = int(m.group(2))
        if q < 1 or q > 4:
            return None
        month = {1: 1, 2: 4, 3: 7, 4: 10}[q]
        try:
            return datetime(int(m.group(1)), month, 1, tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _indicator(country, subject, measure, freq, code, name, category, units="%"):
    """Shorthand for the catalog: 7 chars of typing saved per row."""
    return IndicatorDef(
        source_series_id=f"OECD:DF_MEI:{country}/{subject}/{measure}/{freq}",
        code=code,
        name=name,
        frequency=freq,
        unit=units,
        category=category,
        country=country,
    )


_CATALOG = [
    # Core CPI (less food & energy) — OECD's standardized core inflation measure
    _indicator("USA", "CPGRLE01", "GY", "M", "OECD_US_CORE_CPI_YOY",
               "US Core CPI YoY (OECD)", "inflation"),
    _indicator("DEU", "CPGRLE01", "GY", "M", "OECD_DE_CORE_CPI_YOY",
               "Germany Core CPI YoY (OECD)", "inflation"),
    _indicator("FRA", "CPGRLE01", "GY", "M", "OECD_FR_CORE_CPI_YOY",
               "France Core CPI YoY (OECD)", "inflation"),
    _indicator("GBR", "CPGRLE01", "GY", "M", "OECD_GB_CORE_CPI_YOY",
               "UK Core CPI YoY (OECD)", "inflation"),
    # Harmonised unemployment rate — cross-country comparable
    _indicator("USA", "LRUNTTTT", "ST", "M", "OECD_US_UNEMP",
               "US Harmonised Unemployment (OECD)", "labor", units="%"),
    _indicator("DEU", "LRUNTTTT", "ST", "M", "OECD_DE_UNEMP",
               "Germany Harmonised Unemployment (OECD)", "labor", units="%"),
    _indicator("FRA", "LRUNTTTT", "ST", "M", "OECD_FR_UNEMP",
               "France Harmonised Unemployment (OECD)", "labor", units="%"),
    _indicator("GBR", "LRUNTTTT", "ST", "M", "OECD_GB_UNEMP",
               "UK Harmonised Unemployment (OECD)", "labor", units="%"),
    _indicator("JPN", "LRUNTTTT", "ST", "M", "OECD_JP_UNEMP",
               "Japan Harmonised Unemployment (OECD)", "labor", units="%"),
    # Industrial production index — OECD's standardized series
    _indicator("USA", "PRINTO01", "IX", "M", "OECD_US_IP",
               "US Industrial Production Index (OECD)", "industry", units="index"),
    _indicator("DEU", "PRINTO01", "IX", "M", "OECD_DE_IP",
               "Germany Industrial Production Index (OECD)", "industry", units="index"),
]


class OecdConnector(BaseConnector):
    """OECD Main Economic Indicators connector (SDMX 3.0 JSON)."""

    source_code = "oecd"

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        try:
            _, flow, dims_str = series_id.split(":", 2)
        except ValueError:
            logger.warning("OECD bad series_id: %s", series_id)
            return []
        if flow != "DF_MEI":
            logger.warning("OECD unsupported flow: %s", flow)
            return []

        try:
            country, subject, measure, freq = dims_str.split("/")
        except ValueError:
            logger.warning("OECD bad dims: %s", dims_str)
            return []

        try:
            payload = _fetch_sdmx(
                country, subject, measure, freq,
                start.isoformat() if start else None,
                end.isoformat() if end else None,
            )
        except Exception as exc:
            logger.warning("OECD fetch failed: %s", exc)
            return []

        out: list[Observation] = []
        for ts, value in payload:
            if ts is None or value is None:
                continue
            if start and ts.date() < start:
                continue
            if end and ts.date() > end:
                continue
            out.append(Observation(series_id, ts, value))
        return out

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)


def _build_url(country: str, subject: str, measure: str, freq: str,
               start: str | None, end: str | None) -> str:
    key = ".".join(quote(x, safe="") for x in (country, subject, measure, freq))
    params = ["format=jsondata"]
    if start:
        params.append(f"startPeriod={start}")
    if end:
        params.append(f"endPeriod={end}")
    return f"{API_BASE}/{DATAFLOW}/{key}?{'&'.join(params)}"


@lru_cache(maxsize=128)
def _fetch_sdmx(
    country: str,
    subject: str,
    measure: str,
    freq: str,
    start_key: str | None,
    end_key: str | None,
) -> list[tuple[datetime | None, Decimal | None]]:
    """Fetch and decode one OECD MEI series. Cached by (key, start, end)."""
    url = _build_url(country, subject, measure, freq, start_key, end_key)
    req = Request(url, headers={"User-Agent": _USER_AGENT, "Accept": "application/json"})
    with urlopen(req, timeout=_HTTP_TIMEOUT) as r:
        raw = r.read().decode("utf-8", errors="ignore")
    parsed = json.loads(raw)
    return _parse_sdmx3_json(parsed)


def _parse_sdmx3_json(payload: dict) -> list[tuple[datetime | None, Decimal | None]]:
    """Decode SDMX 3.0 JSON: positional observation indices map to TIME_PERIOD values.

    SDMX 3.0 layout (differs from 2.1):
      data.structures[0].dimensions.observation[i] where dim.id == 'TIME_PERIOD'
      data.dataSets[0].series[<colon-key>].observations[<idx_str>] -> [value, ...]
    """
    data = payload.get("data") or {}
    datasets = data.get("dataSets") or []
    if not datasets:
        return []
    dataset = datasets[0]
    series_map = dataset.get("series") or {}
    if not series_map:
        return []

    structures = data.get("structures") or []
    if not structures:
        return []
    dims = (structures[0].get("dimensions") or {})

    period_values: list[str] = []
    for d in dims.get("observation") or []:
        if d.get("id") == "TIME_PERIOD":
            period_values = [v.get("id", "") for v in d.get("values", [])]
            break

    out: list[tuple[datetime | None, Decimal | None]] = []
    for _key, body in series_map.items():
        observations = (body or {}).get("observations") or {}
        for obs_idx_str, obs_value in observations.items():
            try:
                obs_idx = int(obs_idx_str)
            except ValueError:
                continue
            if obs_idx >= len(period_values):
                continue
            ts = _parse_period(period_values[obs_idx])
            value_raw = obs_value[0] if obs_value else None
            value = _to_decimal(value_raw)
            out.append((ts, value))
    return out
