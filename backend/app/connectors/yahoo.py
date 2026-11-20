"""Yahoo Finance connector — global market data (indices, FX, commodities, yields).

Uses the `yfinance` library which handles Yahoo's crumb/cookie auth so we
avoid the 403/429 errors that direct API calls hit.
"""
import logging
import time
from datetime import UTC, date
from decimal import Decimal, InvalidOperation
from typing import Any

import yfinance as yt

from app.connectors.base import BaseConnector, IndicatorDef, Observation

logger = logging.getLogger(__name__)

# Yahoo rate-limits rapid successive requests ("Too Many Requests").
# A 2-second delay between calls avoids the limit during bulk syncs (~50s for 23 tickers).
_FETCH_DELAY_SECONDS = 2.0

_CATALOG = [
    # US indices
    IndicatorDef("^GSPC", "^GSPC", "S&P 500", "D", "index", "equity_index", "US"),
    IndicatorDef("^IXIC", "^IXIC", "NASDAQ Composite", "D", "index", "equity_index", "US"),
    IndicatorDef("^DJI", "^DJI", "Dow Jones Industrial Average", "D", "index", "equity_index", "US"),
    IndicatorDef("^VIX", "^VIX", "CBOE Volatility Index", "D", "index", "volatility", "US"),
    # EU indices
    IndicatorDef("^GDAXI", "^GDAXI", "DAX", "D", "index", "equity_index", "DE"),
    IndicatorDef("^FTSE", "^FTSE", "FTSE 100", "D", "index", "equity_index", "GB"),
    IndicatorDef("^FCHI", "^FCHI", "CAC 40", "D", "index", "equity_index", "FR"),
    # Asia indices
    IndicatorDef("^N225", "^N225", "Nikkei 225", "D", "index", "equity_index", "JP"),
    IndicatorDef("^HSI", "^HSI", "Hang Seng Index", "D", "index", "equity_index", "HK"),
    IndicatorDef("000001.SS", "000001.SS", "Shanghai Composite", "D", "index", "equity_index", "CN"),
    IndicatorDef("000300.SS", "000300.SS", "CSI 300 (沪深300)", "D", "index", "equity_index", "CN"),
    IndicatorDef("^STOXX50E", "^STOXX50E", "Euro Stoxx 50", "D", "index", "equity_index", "EU"),
    # FX
    IndicatorDef("DX-Y.NYB", "DX-Y.NYB", "US Dollar Index", "D", "index", "fx", "US"),
    IndicatorDef("USDJPY=X", "USDJPY=X", "USD/JPY", "D", "rate", "fx", "JP"),
    IndicatorDef("USDCNY=X", "USDCNY=X", "USD/CNY", "D", "rate", "fx", "CN"),
    IndicatorDef("EURUSD=X", "EURUSD=X", "EUR/USD", "D", "rate", "fx", "EU"),
    IndicatorDef("GBPUSD=X", "GBPUSD=X", "GBP/USD", "D", "rate", "fx", "GB"),
    # Commodities
    IndicatorDef("GC=F", "GC=F", "Gold Futures", "D", "USD/oz", "commodities", "US"),
    IndicatorDef("SI=F", "SI=F", "Silver Futures", "D", "USD/oz", "commodities", "US"),
    IndicatorDef("CL=F", "CL=F", "WTI Crude Oil Futures", "D", "USD/bbl", "commodities", "US"),
    IndicatorDef("BZ=F", "BZ=F", "Brent Crude Oil Futures", "D", "USD/bbl", "commodities", "US"),
    IndicatorDef("HG=F", "HG=F", "Copper Futures", "D", "USD/lb", "commodities", "US"),
    # Treasury yields
    IndicatorDef("^TNX", "^TNX", "US 10Y Treasury Yield", "D", "%", "yields", "US"),
    IndicatorDef("^IRX", "^IRX", "US 13-week Treasury Yield", "D", "%", "yields", "US"),
]


def _to_decimal(v: Any) -> Decimal | None:
    """Convert numpy/pandas scalar to Decimal, returning None for NaN/None."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f:  # NaN
        return None
    try:
        return Decimal(str(f))
    except InvalidOperation:
        return None


class YahooConnector(BaseConnector):
    """Connector backed by the `yfinance` library."""

    source_code = "yahoo"

    def __init__(self, timeout: float = 30.0) -> None:
        self.timeout = timeout

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        period_start = start.isoformat() if start else None
        period_end = (end or date.today()).isoformat()

        ticker = yt.Ticker(series_id, session=self._build_session())
        try:
            df = ticker.history(start=period_start, end=period_end, interval="1d", auto_adjust=False)
        except Exception as exc:
            logger.warning("yfinance history failed for %s: %s", series_id, exc)
            return []
        finally:
            time.sleep(_FETCH_DELAY_SECONDS)

        if df is None or df.empty or "Close" not in df.columns:
            return []

        obs: list[Observation] = []
        for ts, row in df.iterrows():
            close = row.get("Close")
            value = _to_decimal(close)
            if value is None:
                continue
            ts_utc = ts.to_pydatetime().astimezone(UTC) if hasattr(ts, "to_pydatetime") else ts
            obs.append(
                Observation(
                    source_series_id=series_id,
                    timestamp=ts_utc,
                    value=value,
                )
            )
        return obs

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)

    @staticmethod
    def _build_session() -> Any:
        """Use a curl-cffi-style impersonation session if available, else None."""
        try:
            import requests

            session = requests.Session()
            session.headers.update(
                {
                    "User-Agent": (
                        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Safari/537.36"
                    )
                }
            )
            return session
        except Exception:
            return None
