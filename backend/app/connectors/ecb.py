"""ECB connector — European Central Bank Data Portal via SDMX REST.

Source: https://data-api.ecb.europa.eu/help
Free, no API key. Returns CSV with header row + data rows.

Covers:
  - Key ECB rates (MRO, Deposit Facility, Marginal Lending) — daily, since 1999
  - ECB reference exchange rates (EUR/USD, EUR/JPY, EUR/GBP, EUR/CNY, EUR/CHF) — daily
  - HICP (Euro area headline inflation) — monthly, since 1997

All series are official ECB releases.
"""
import csv
import io
import logging
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Callable
from urllib.request import Request, urlopen

from app.connectors.base import BaseConnector, IndicatorDef, Observation

logger = logging.getLogger(__name__)

API_BASE = "https://data-api.ecb.europa.eu/service/data"
_USER_AGENT = "marco-backend/0.1 (+research)"
_HTTP_TIMEOUT = 30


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


def _parse_period(s: str, freq: str) -> datetime | None:
    """Parse ECB TIME_PERIOD format based on frequency."""
    if not s:
        return None
    try:
        if freq == "D":
            return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        if freq == "M":
            return datetime.strptime(s, "%Y-%m").replace(tzinfo=timezone.utc)
        if freq == "Q":
            y, q = s.split("-Q")
            month = (int(q) - 1) * 3 + 1
            return datetime(int(y), month, 1, tzinfo=timezone.utc)
        if freq == "A":
            return datetime(int(s), 1, 1, tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None
    return None


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------
_CATALOG = [
    # Key interest rates (daily)
    IndicatorDef("FM/D.U2.EUR.4F.KR.MRR_FR.LEV", "ECB_MRO", "ECB Main Refinancing Operations Rate", "D", "%", "policy_rate", "EU"),
    IndicatorDef("FM/D.U2.EUR.4F.KR.DFR.LEV", "ECB_DEPOSIT_FACILITY", "ECB Deposit Facility Rate", "D", "%", "policy_rate", "EU"),
    IndicatorDef("FM/D.U2.EUR.4F.KR.MLFR.LEV", "ECB_MARGINAL_LENDING", "ECB Marginal Lending Facility Rate", "D", "%", "policy_rate", "EU"),
    # Reference exchange rates (daily, EUR base)
    IndicatorDef("EXR/D.USD.EUR.SP00.A", "EURUSD", "EUR/USD ECB Reference Rate", "D", "rate", "fx", "EU"),
    IndicatorDef("EXR/D.JPY.EUR.SP00.A", "EURJPY", "EUR/JPY ECB Reference Rate", "D", "rate", "fx", "EU"),
    IndicatorDef("EXR/D.GBP.EUR.SP00.A", "EURGBP", "EUR/GBP ECB Reference Rate", "D", "rate", "fx", "EU"),
    IndicatorDef("EXR/D.CNY.EUR.SP00.A", "EURCNY", "EUR/CNY ECB Reference Rate", "D", "rate", "fx", "EU"),
    IndicatorDef("EXR/D.CHF.EUR.SP00.A", "EURCHF", "EUR/CHF ECB Reference Rate", "D", "rate", "fx", "EU"),
    # HICP inflation (monthly)
    IndicatorDef("ICP/M.U2.N.000000.4.ANR", "EA_HICP_YOY", "Euro Area HICP YoY", "M", "%", "inflation", "EU"),
    IndicatorDef("ICP/M.U2.N.000000.4.INX", "EA_HICP_INDEX", "Euro Area HICP Index (2015=100)", "M", "index", "inflation", "EU"),
]


class EcbConnector(BaseConnector):
    """European Central Bank Data Portal connector."""

    source_code = "ecb"

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        # series_id is the full ECB key (e.g., "FM/D.U2.EUR.4F.KR.MRR_FR.LEV")
        freq = self._detect_freq(series_id)
        url = self._build_url(series_id, start, end)
        try:
            rows = self._fetch_csv(url)
        except Exception as exc:
            logger.warning("ECB fetch failed for %s: %s", series_id, exc)
            return []

        obs: list[Observation] = []
        for row in rows:
            ts = _parse_period(row.get("TIME_PERIOD", ""), freq)
            value = _to_decimal(row.get("OBS_VALUE"))
            if ts is None or value is None:
                continue
            obs.append(Observation(series_id, ts, value))

        if start:
            obs = [o for o in obs if o.timestamp.date() >= start]
        if end:
            obs = [o for o in obs if o.timestamp.date() <= end]
        return obs

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)

    @staticmethod
    def _detect_freq(series_key: str) -> str:
        """Extract frequency from key like 'FM/D.U2...' -> 'D'."""
        try:
            flow, key = series_key.split("/", 1)
            first_dim = key.split(".")[0]
            if first_dim in ("D", "M", "Q", "A", "W"):
                return first_dim
        except (ValueError, IndexError):
            pass
        return "D"

    @staticmethod
    def _build_url(series_id: str, start: date | None, end: date | None) -> str:
        params = ["format=csvdata"]
        if start:
            params.append(f"startPeriod={start.isoformat()}")
        if end:
            params.append(f"endPeriod={end.isoformat()}")
        return f"{API_BASE}/{series_id}?{'&'.join(params)}"

    @staticmethod
    def _fetch_csv(url: str) -> list[dict[str, str]]:
        req = Request(url, headers={"User-Agent": _USER_AGENT, "Accept": "text/csv"})
        with urlopen(req, timeout=_HTTP_TIMEOUT) as r:
            text = r.read().decode("utf-8")
        reader = csv.DictReader(io.StringIO(text))
        return list(reader)
