"""BIS connector — Bank for International Settlements SDMX-JSON API.

Source: https://stats.bis.org/api/v1/data/<flow>/<series_key>?format=sdmx-json
Free, no API key.

Coverage:
  - WS_CBPOL: Central bank policy rates (monthly) — cross-check vs FRED/ECB.
  - WS_DSR:   Debt-service ratios (quarterly) — unique to BIS.
  - WS_EER:   Effective exchange rates, nominal broad (monthly) — unique to BIS.

The SDMX-JSON response uses positional indices in series keys and
observation keys; _parse_sdmx_json decodes them against the structure.

series_id encoding: "BIS:{flow}:{dim1}/{dim2}/..." e.g. "BIS:WS_DSR:Q/US/H".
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

API_BASE = "https://stats.bis.org/api/v1/data"
_USER_AGENT = "marco-backend/0.1 (+research)"
_HTTP_TIMEOUT = 30

_MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")
_QUARTER_RE = re.compile(r"^(\d{4})-Q(\d)$")


def _to_decimal(v) -> Decimal | None:
    if v is None or v == "":
        return None
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if d != d:  # NaN
        return None
    return d


def _parse_period(s: str) -> datetime | None:
    """Parse BIS period: '2025-M01' (monthly) or '2025-Q1' (quarterly)."""
    if not s:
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


_CATALOG = [
    # Policy rates (monthly) — cross-reference vs FRED/ECB/BoJ/PBoC
    IndicatorDef(
        "BIS:WS_CBPOL:M/US", "BIS_FED_POLICY",
        "BIS Fed Policy Rate", "M", "%",
        "rates", "US",
        description="BIS-compiled central bank policy rate.",
    ),
    IndicatorDef(
        "BIS:WS_CBPOL:M/DE", "BIS_ECB_POLICY",
        "BIS ECB Policy Rate", "M", "%",
        "rates", "DE",
    ),
    IndicatorDef(
        "BIS:WS_CBPOL:M/JP", "BIS_BOJ_POLICY",
        "BIS BoJ Policy Rate", "M", "%",
        "rates", "JP",
    ),
    IndicatorDef(
        "BIS:WS_CBPOL:M/CN", "BIS_PBOC_POLICY",
        "BIS PBoC Policy Rate", "M", "%",
        "rates", "CN",
    ),
    IndicatorDef(
        "BIS:WS_CBPOL:M/GB", "BIS_BOE_POLICY",
        "BIS BoE Policy Rate", "M", "%",
        "rates", "GB",
    ),
    # Debt-service ratios (quarterly) — households
    IndicatorDef(
        "BIS:WS_DSR:Q/US/H", "BIS_US_DSR_HH",
        "US Household Debt Service Ratio", "Q", "%",
        "credit", "US",
        description="Debt service costs (interest + amortisation) as % of income.",
    ),
    IndicatorDef(
        "BIS:WS_DSR:Q/CN/H", "BIS_CN_DSR_HH",
        "China Household Debt Service Ratio", "Q", "%",
        "credit", "CN",
    ),
    IndicatorDef(
        "BIS:WS_DSR:Q/DE/H", "BIS_DE_DSR_HH",
        "Germany Household Debt Service Ratio", "Q", "%",
        "credit", "DE",
    ),
    # Effective exchange rates (monthly) — nominal broad
    IndicatorDef(
        "BIS:WS_EER:M/N/B/US", "BIS_US_NEER",
        "US Nominal Effective Exchange Rate (Broad)", "M", "index",
        "fx", "US",
        description="BIS nominal EER, broad basket, 2020=100.",
    ),
    IndicatorDef(
        "BIS:WS_EER:M/N/B/CN", "BIS_CN_NEER",
        "China Nominal Effective Exchange Rate (Broad)", "M", "index",
        "fx", "CN",
    ),
    IndicatorDef(
        "BIS:WS_EER:M/R/B/US", "BIS_US_REER",
        "US Real Effective Exchange Rate (Broad)", "M", "index",
        "fx", "US",
        description="BIS real EER (CPI-deflated), broad basket, 2020=100.",
    ),
    IndicatorDef(
        "BIS:WS_EER:M/R/B/CN", "BIS_CN_REER",
        "China Real Effective Exchange Rate (Broad)", "M", "index",
        "fx", "CN",
    ),
]


class BisConnector(BaseConnector):
    """Bank for International Settlements connector."""

    source_code = "bis"

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        try:
            _, flow, dims_str = series_id.split(":", 2)
        except ValueError:
            logger.warning("BIS bad series_id: %s", series_id)
            return []

        dims = dims_str.split("/")
        try:
            payload = _fetch_sdmx(
                flow,
                tuple(dims),
                start.isoformat() if start else None,
                end.isoformat() if end else None,
            )
        except Exception as exc:
            logger.warning("BIS fetch failed: %s", exc)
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


def _build_url(flow: str, dims: tuple[str, ...], start: date | None, end: date | None) -> str:
    # BIS uses '.' to separate key dimensions (SDMX REST allows both . and /, BIS picks .).
    key = ".".join(quote(d, safe="") for d in dims)
    params = ["format=sdmx-json"]
    if start:
        params.append(f"startPeriod={start.isoformat()}")
    if end:
        params.append(f"endPeriod={end.isoformat()}")
    qs = "&".join(params)
    return f"{API_BASE}/{flow}/{key}?{qs}"


@lru_cache(maxsize=128)
def _fetch_sdmx(
    flow: str,
    dims: tuple[str, ...],
    start_key: str | None,
    end_key: str | None,
) -> list[tuple[datetime | None, Decimal | None]]:
    """Fetch and decode one BIS series. Cached by (flow, dims, start, end).

    Returns a flat list of (timestamp, value) tuples.
    """
    start = date.fromisoformat(start_key) if start_key else None
    end = date.fromisoformat(end_key) if end_key else None
    url = _build_url(flow, dims, start, end)
    req = Request(url, headers={"User-Agent": _USER_AGENT, "Accept": "application/json"})
    with urlopen(req, timeout=_HTTP_TIMEOUT) as r:
        raw = r.read().decode("utf-8", errors="ignore")
    parsed = json.loads(raw)
    return _parse_sdmx_json(parsed)


def _parse_sdmx_json(payload: dict) -> list[tuple[datetime | None, Decimal | None]]:
    """Decode SDMX-JSON: map index-based series/observation keys to real values."""
    data = payload.get("data") or {}
    datasets = data.get("dataSets") or []
    if not datasets:
        return []
    dataset = datasets[0]
    series_map = dataset.get("series") or {}
    if not series_map:
        return []

    structure = data.get("structure") or {}
    dims_def = (structure.get("dimensions") or {}).get("series") or []
    obs_def = (structure.get("dimensions") or {}).get("observation") or []

    # TIME_PERIOD is the only obs dimension in practice.
    period_values: list[str] = []
    for d in obs_def:
        if d.get("id") == "TIME_PERIOD":
            period_values = [v.get("id", "") for v in d.get("values", [])]
            break

    # All series in the response should match our query (single series expected),
    # but we accept any series and emit observations from all of them.
    out: list[tuple[datetime | None, Decimal | None]] = []
    for _series_key, series_body in series_map.items():
        observations = (series_body or {}).get("observations") or {}
        for obs_idx_str, obs_value in observations.items():
            try:
                obs_idx = int(obs_idx_str)
            except ValueError:
                continue
            if obs_idx >= len(period_values):
                continue
            period_str = period_values[obs_idx]
            ts = _parse_period(period_str)
            value_raw = obs_value[0] if obs_value else None
            value = _to_decimal(value_raw)
            out.append((ts, value))
    return out
