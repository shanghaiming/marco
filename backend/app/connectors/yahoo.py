"""Yahoo Finance connector — global market data (indices, FX, commodities)."""
from datetime import date, datetime, timezone
from decimal import Decimal
from urllib.parse import quote

import httpx

from app.connectors.base import BaseConnector, IndicatorDef, Observation

YHOO_BASE = "https://query1.finance.yahoo.com/v8/finance/chart"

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
    IndicatorDef("^STOXX50E", "^STOXX50E", "Euro Stoxx 50", "D", "index", "equity_index", "EU"),
    # FX
    IndicatorDef("DX-Y.NYB", "DX-Y.NYB", "US Dollar Index", "D", "index", "fx", "US"),
    IndicatorDef("USDJPY=X", "USDJPY=X", "USD/JPY", "D", "rate", "fx", "JP"),
    IndicatorDef("USDCNY=X", "USDCNY=X", "USD/CNY", "D", "rate", "fx", "CN"),
    IndicatorDef("EURUSD=X", "EURUSD=X", "EUR/USD", "D", "rate", "fx", "EU"),
    IndicatorDef("GBPUSD=X", "GBPUSD=X", "GBP/USD", "D", "rate", "fx", "GB"),
    # Commodities
    IndicatorDef("GC=F", "GC=F", "Gold Futures", "D", "USD/oz", "commodity", "US"),
    IndicatorDef("SI=F", "SI=F", "Silver Futures", "D", "USD/oz", "commodity", "US"),
    IndicatorDef("CL=F", "CL=F", "WTI Crude Oil Futures", "D", "USD/bbl", "commodity", "US"),
    IndicatorDef("BZ=F", "BZ=F", "Brent Crude Oil Futures", "D", "USD/bbl", "commodity", "US"),
    IndicatorDef("HG=F", "HG=F", "Copper Futures", "D", "USD/lb", "commodity", "US"),
    # Treasury yields
    IndicatorDef("^TNX", "^TNX", "US 10Y Treasury Yield", "D", "%", "yields", "US"),
    IndicatorDef("^IRX", "^IRX", "US 13-week Treasury Yield", "D", "%", "yields", "US"),
]


class YahooConnector(BaseConnector):
    """Connector for Yahoo Finance chart API."""

    source_code = "yahoo"

    def __init__(self, timeout: float = 30.0) -> None:
        self.timeout = timeout

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        params: dict[str, str | int] = {"interval": "1d"}
        period1 = int(datetime.combine(start, datetime.min.time()).timestamp()) if start else None
        period2 = int(datetime.combine(end or date.today(), datetime.max.time()).timestamp())
        if period1 is not None:
            params["period1"] = period1
        params["period2"] = period2

        url = f"{YHOO_BASE}/{quote(series_id, safe='^=')}"
        resp = httpx.get(
            url,
            params=params,
            timeout=self.timeout,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept": "application/json",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        resp.raise_for_status()
        data = resp.json()
        chart = data.get("chart", {})
        if chart.get("error"):
            raise RuntimeError(f"Yahoo error: {chart['error']}")
        result = (chart.get("result") or [None])[0]
        if result is None:
            return []

        ts_list = result.get("timestamp") or []
        quotes = (result.get("indicators") or {}).get("quote") or [{}]
        closes = quotes[0].get("close") or []

        obs: list[Observation] = []
        for ts, close in zip(ts_list, closes, strict=False):
            if close is None:
                continue
            obs.append(
                Observation(
                    source_series_id=series_id,
                    timestamp=datetime.fromtimestamp(ts, tz=timezone.utc),
                    value=Decimal(str(close)),
                )
            )
        return obs

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)
