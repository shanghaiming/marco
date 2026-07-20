"""IMF connector — International Monetary Fund SDMX 2.1 API.

Source: https://api.imf.org/external/sdmx/2.1/data/PCPS/?startPeriod=...&endPeriod=...
Free, no API key. Returns SDMX 2.1 structure-specific XML.

Currently covers PCPS (Primary Commodity Price System) — gold, silver, copper,
crude oil (Brent + WTI), aluminum. Monthly data going back to 1990s.
Replaces Yahoo Finance commodity coverage (which is geo-blocked from CN).

The IMF SDMX 2.1 endpoint rejects explicit dimension keys for PCPS, so we use
a wildcard query (fetch all PCPS series) and filter client-side by INDICATOR
attribute. The response is shared via lru_cache so multiple series in the
catalog only trigger one HTTP fetch per sync run.
"""
import logging
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from urllib.request import Request, urlopen

from app.connectors.base import BaseConnector, IndicatorDef, Observation

logger = logging.getLogger(__name__)

API_BASE = "https://api.imf.org/external/sdmx/2.1/data"
_USER_AGENT = "marco-backend/0.1 (+research)"
_HTTP_TIMEOUT = 60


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


def _parse_month(s: str) -> datetime | None:
    """Parse IMF monthly TIME_PERIOD: '2025-M01' -> datetime(2025,1,1,UTC)."""
    if not s:
        return None
    m = re.match(r"^(\d{4})-M(\d{2})$", s)
    if not m:
        return None
    try:
        return datetime(int(m.group(1)), int(m.group(2)), 1, tzinfo=timezone.utc)
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Catalog — IMF PCPS commodity prices (monthly, USD)
# series_id format: "PCPS:{INDICATOR}" — the connector translates to a
# wildcard fetch and filters by INDICATOR attribute.
# ---------------------------------------------------------------------------
_CATALOG = [
    IndicatorDef(
        "PCPS:PGOLD", "IMF_GOLD",
        "IMF Gold Price (USD/oz)", "M", "usd/oz",
        "commodity", "US",
        description="IMF Primary Commodity Price System. Monthly average London PM fix.",
    ),
    IndicatorDef(
        "PCPS:PSILVER", "IMF_SILVER",
        "IMF Silver Price (USD/oz)", "M", "usd/oz",
        "commodity", "US",
    ),
    IndicatorDef(
        "PCPS:PCOPP", "IMF_COPPER",
        "IMF Copper Price (USD/ton)", "M", "usd/ton",
        "commodity", "US",
        description="LME copper cash price, monthly average.",
    ),
    IndicatorDef(
        "PCPS:POILBRE", "IMF_BRENT",
        "IMF Brent Crude (USD/bbl)", "M", "usd/bbl",
        "commodity", "US",
        description="Brent crude oil, monthly average.",
    ),
    IndicatorDef(
        "PCPS:POILWTI", "IMF_WTI",
        "IMF WTI Crude (USD/bbl)", "M", "usd/bbl",
        "commodity", "US",
        description="WTI crude oil, monthly average.",
    ),
    IndicatorDef(
        "PCPS:PALUM", "IMF_ALUMINUM",
        "IMF Aluminum Price (USD/ton)", "M", "usd/ton",
        "commodity", "US",
    ),
]


class ImfConnector(BaseConnector):
    """International Monetary Fund SDMX 2.1 connector."""

    source_code = "imf"

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        try:
            flow, indicator = series_id.split(":", 1)
        except ValueError:
            logger.warning("IMF bad series_id: %s", series_id)
            return []

        try:
            xml_text = _fetch_pcps_xml(
                start.isoformat() if start else None,
                end.isoformat() if end else None,
            )
        except Exception as exc:
            logger.warning("IMF fetch failed: %s", exc)
            return []

        all_series = _parse_series_by_indicator(xml_text)
        rows = all_series.get(indicator, [])

        return [
            Observation(series_id, ts, v)
            for ts, v in rows
            if (start is None or ts.date() >= start)
            and (end is None or ts.date() <= end)
        ]

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)


def _build_url(start: date | None, end: date | None) -> str:
    params = []
    if start:
        params.append(f"startPeriod={start.strftime('%Y-%m')}")
    if end:
        params.append(f"endPeriod={end.strftime('%Y-%m')}")
    qs = "&".join(params)
    return f"{API_BASE}/PCPS/?{qs}" if qs else f"{API_BASE}/PCPS/"


@lru_cache(maxsize=1)
def _fetch_pcps_xml(start_key: str | None, end_key: str | None) -> str:
    """Fetch the full PCPS dataset for the given period. Cached per (start, end).

    IMF returns 5MB of XML for ~5 years of monthly data. The lru_cache prevents
    re-fetching when iterating over the catalog during a sync run.
    """
    start = date.fromisoformat(start_key) if start_key else None
    end = date.fromisoformat(end_key) if end_key else None
    url = _build_url(start, end)
    req = Request(
        url,
        headers={
            "User-Agent": _USER_AGENT,
            "Accept": "application/vnd.sdmx.structurespecificdata+xml;version=2.1",
        },
    )
    with urlopen(req, timeout=_HTTP_TIMEOUT) as r:
        return r.read().decode("utf-8", errors="ignore")


_SERIES_RE = re.compile(r"<Series ([^>]+)(?:/>|>(.*?)</Series>)", re.DOTALL)
_ATTR_RE = re.compile(r'(\w+)="([^"]+)"')
_OBS_RE = re.compile(r'TIME_PERIOD="([^"]+)"\s+OBS_VALUE="([^"]+)"')


def _parse_series_by_indicator(xml_text: str) -> dict[str, list[tuple[datetime, Decimal]]]:
    """Group observations by INDICATOR attribute.

    Only includes FREQUENCY=M and DATA_TRANSFORMATION=USD series — those are
    what our catalog maps to.
    """
    out: dict[str, list[tuple[datetime, Decimal]]] = {}
    for m in _SERIES_RE.finditer(xml_text):
        attrs = dict(_ATTR_RE.findall(m.group(1)))
        if attrs.get("FREQUENCY") != "M":
            continue
        if attrs.get("DATA_TRANSFORMATION") != "USD":
            continue
        indicator = attrs.get("INDICATOR")
        if not indicator:
            continue
        body = m.group(2) or ""
        for period_str, value_str in _OBS_RE.findall(body):
            ts = _parse_month(period_str)
            value = _to_decimal(value_str)
            if ts is None or value is None:
                continue
            out.setdefault(indicator, []).append((ts, value))
    return out
