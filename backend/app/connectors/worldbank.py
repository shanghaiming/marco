"""World Bank connector — World Development Indicators API.

Source: https://api.worldbank.org/v2/country/{country}/indicator/{code}
Free, no API key. JSON response: [metadata, [observations]].

Annual macro/development indicators for major economies — GDP, population,
inflation, unemployment, current account, FDI, real interest rate, etc.

series_id encoding: "WB:{country}:{indicator_code}" e.g. "WB:CN:NY.GDP.MKTP.CD".
"""
import json
import logging
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.connectors.base import BaseConnector, IndicatorDef, Observation

logger = logging.getLogger(__name__)

API_BASE = "https://api.worldbank.org/v2"
_USER_AGENT = "marco-backend/0.1 (+research)"
_HTTP_TIMEOUT = 30
_DATE_RE = re.compile(r"^\d{4}$")


def _to_decimal(v) -> Decimal | None:
    if v is None:
        return None
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if d != d:  # NaN
        return None
    return d


def _parse_year(s: str) -> datetime | None:
    """Parse WB annual date: '2023' -> datetime(2023,1,1,UTC)."""
    if not s or not _DATE_RE.match(s):
        return None
    try:
        return datetime(int(s), 1, 1, tzinfo=timezone.utc)
    except ValueError:
        return None


_CATALOG = [
    # China
    IndicatorDef(
        "WB:CN:NY.GDP.MKTP.CD", "CN_GDP_USD",
        "China GDP (current USD)", "A", "usd",
        "gdp", "CN",
        description="World Bank, annual GDP in current US$.",
    ),
    IndicatorDef(
        "WB:CN:NY.GDP.PCAP.CD", "CN_GDP_PER_CAPITA",
        "China GDP per capita (current USD)", "A", "usd",
        "gdp", "CN",
    ),
    IndicatorDef(
        "WB:CN:SP.POP.TOTL", "CN_POPULATION",
        "China Population total", "A", "persons",
        "demographics", "CN",
    ),
    IndicatorDef(
        "WB:CN:FP.CPI.TOTL.ZG", "CN_CPI_WB_YOY",
        "China CPI inflation (annual %, WB)", "A", "%",
        "inflation", "CN",
        description="Annual % change in consumer price index.",
    ),
    IndicatorDef(
        "WB:CN:SL.UEM.TOTL.ZS", "CN_UNEMPLOYMENT",
        "China Unemployment (% of labor force)", "A", "%",
        "labor", "CN",
    ),
    IndicatorDef(
        "WB:CN:BN.CAB.XOKA.GD.ZS", "CN_CURRENT_ACCOUNT_PCT_GDP",
        "China Current account (% of GDP)", "A", "%",
        "balance_of_payments", "CN",
    ),
    # United States
    IndicatorDef(
        "WB:US:NY.GDP.MKTP.CD", "US_GDP_USD",
        "United States GDP (current USD)", "A", "usd",
        "gdp", "US",
    ),
    IndicatorDef(
        "WB:US:NY.GDP.PCAP.CD", "US_GDP_PER_CAPITA",
        "United States GDP per capita (current USD)", "A", "usd",
        "gdp", "US",
    ),
    IndicatorDef(
        "WB:US:FP.CPI.TOTL.ZG", "US_CPI_WB_YOY",
        "United States CPI inflation (annual %, WB)", "A", "%",
        "inflation", "US",
    ),
    IndicatorDef(
        "WB:US:SL.UEM.TOTL.ZS", "US_UNEMPLOYMENT",
        "United States Unemployment (% of labor force)", "A", "%",
        "labor", "US",
    ),
    IndicatorDef(
        "WB:US:BN.CAB.XOKA.GD.ZS", "US_CURRENT_ACCOUNT_PCT_GDP",
        "United States Current account (% of GDP)", "A", "%",
        "balance_of_payments", "US",
    ),
    # Japan
    IndicatorDef(
        "WB:JP:NY.GDP.MKTP.CD", "JP_GDP_USD",
        "Japan GDP (current USD)", "A", "usd",
        "gdp", "JP",
    ),
    IndicatorDef(
        "WB:JP:FP.CPI.TOTL.ZG", "JP_CPI_WB_YOY",
        "Japan CPI inflation (annual %, WB)", "A", "%",
        "inflation", "JP",
    ),
    IndicatorDef(
        "WB:JP:SL.UEM.TOTL.ZS", "JP_UNEMPLOYMENT",
        "Japan Unemployment (% of labor force)", "A", "%",
        "labor", "JP",
    ),
    # Germany (EU proxy)
    IndicatorDef(
        "WB:DE:NY.GDP.MKTP.CD", "DE_GDP_USD",
        "Germany GDP (current USD)", "A", "usd",
        "gdp", "DE",
    ),
    IndicatorDef(
        "WB:DE:FP.CPI.TOTL.ZG", "DE_CPI_WB_YOY",
        "Germany CPI inflation (annual %, WB)", "A", "%",
        "inflation", "DE",
    ),
    IndicatorDef(
        "WB:DE:SL.UEM.TOTL.ZS", "DE_UNEMPLOYMENT",
        "Germany Unemployment (% of labor force)", "A", "%",
        "labor", "DE",
    ),
    # United Kingdom
    IndicatorDef(
        "WB:GB:NY.GDP.MKTP.CD", "GB_GDP_USD",
        "United Kingdom GDP (current USD)", "A", "usd",
        "gdp", "GB",
    ),
    IndicatorDef(
        "WB:GB:FP.CPI.TOTL.ZG", "GB_CPI_WB_YOY",
        "United Kingdom CPI inflation (annual %, WB)", "A", "%",
        "inflation", "GB",
    ),
]


class WorldBankConnector(BaseConnector):
    """World Bank World Development Indicators connector."""

    source_code = "worldbank"

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        try:
            _, country, code = series_id.split(":", 2)
        except ValueError:
            logger.warning("WorldBank bad series_id: %s", series_id)
            return []

        start_year = start.year if start else 1960
        end_year = end.year if end else date.today().year

        try:
            payload = _fetch_indicator(country, code, start_year, end_year)
        except Exception as exc:
            logger.warning("WorldBank fetch failed: %s", exc)
            return []

        out: list[Observation] = []
        for item in payload:
            ts = _parse_year(str(item.get("date", "")))
            value = _to_decimal(item.get("value"))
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


def _build_url(country: str, code: str, start_year: int, end_year: int) -> str:
    qs = urlencode({
        "format": "json",
        "date": f"{start_year}:{end_year}",
        "per_page": 1000,
    })
    return f"{API_BASE}/country/{country}/indicator/{code}?{qs}"


@lru_cache(maxsize=128)
def _fetch_indicator(country: str, code: str, start_year: int, end_year: int) -> list[dict]:
    """Fetch one indicator. Cached by (country, code, year range).

    Returns the observation list (second element of the WB JSON envelope).
    """
    url = _build_url(country, code, start_year, end_year)
    req = Request(url, headers={"User-Agent": _USER_AGENT, "Accept": "application/json"})
    with urlopen(req, timeout=_HTTP_TIMEOUT) as r:
        raw = r.read().decode("utf-8", errors="ignore")
    parsed = json.loads(raw)
    if not isinstance(parsed, list) or len(parsed) < 2:
        return []
    obs = parsed[1]
    return obs if isinstance(obs, list) else []
