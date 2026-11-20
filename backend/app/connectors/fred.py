"""FRED (St. Louis Fed) connector."""
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

import httpx

from app.connectors.base import BaseConnector, IndicatorDef, Observation

FRED_BASE = "https://api.stlouisfed.org/fred"


# Curated set: rates, inflation, GDP, employment, treasuries, FX, balance sheet
_CATALOG: list[IndicatorDef] = [
    IndicatorDef("FEDFUNDS", "FEDFUNDS", "Fed Funds Effective Rate", "M", "%", "rates", "US"),
    IndicatorDef("DFF", "DFF", "Fed Funds Rate (Daily)", "D", "%", "rates", "US"),
    # US Treasury full curve (daily Constant Maturity - Treasury CMT)
    IndicatorDef("DGS1MO", "DGS1MO", "1-Month Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS3MO", "DGS3MO", "3-Month Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS6MO", "DGS6MO", "6-Month Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS1", "DGS1", "1-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS2", "DGS2", "2-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS5", "DGS5", "5-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS7", "DGS7", "7-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS10", "DGS10", "10-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS20", "DGS20", "20-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS30", "DGS30", "30-Year Treasury", "D", "%", "yields", "US"),
    # International government bond benchmarks (OECD-sourced, monthly via FRED)
    IndicatorDef("IRLTLT01JPM156N", "JP_10Y", "Japan 10-Year Government Bond Yield", "M", "%", "yields", "JP"),
    IndicatorDef("IRLTLT01DEM156N", "DE_10Y", "Germany 10-Year Bund Yield", "M", "%", "yields", "DE"),
    IndicatorDef("IRLTLT01GBM156N", "GB_10Y", "United Kingdom 10-Year Gilt Yield", "M", "%", "yields", "GB"),
    IndicatorDef("IRLTLT01CAM156N", "CA_10Y", "Canada 10-Year Government Bond Yield", "M", "%", "yields", "CA"),
    # International short-term rates (3-month T-bill / money market)
    IndicatorDef("IR3TBB01JPM156N", "JP_3M", "Japan 3-Month Treasury Bill", "M", "%", "rates", "JP"),
    IndicatorDef("IR3TBB01DEM156N", "DE_3M", "Germany 3-Month Treasury Bill", "M", "%", "rates", "DE"),
    IndicatorDef("T10YIE", "T10YIE", "10-Year Breakeven Inflation", "D", "%", "inflation", "US"),
    # Inflation swaps / breakeven term structure (TIPS-derived, daily)
    IndicatorDef("T5YIE", "T5YIE", "5-Year Breakeven Inflation", "D", "%", "inflation", "US"),
    IndicatorDef("T5YIFR", "T5YIFR", "5-Year Forward Inflation Expectation", "D", "%", "inflation", "US"),
    IndicatorDef("T5YIFRM", "T5YIFRM", "5Y5Y Forward Inflation Expectation Rate", "D", "%", "inflation", "US",
                  description="Forward 5-year inflation rate starting 5 years ahead. Key Fed/ECB policy anchor."),
    IndicatorDef("T10YIEM", "T10YIEM", "10-Year Breakeven Inflation (Median CPI)", "D", "%", "inflation", "US"),
    # Real yields (TIPS) — direct from Treasury, complement the breakeven view
    IndicatorDef("DFII10", "DFII10", "10-Year TIPS Real Yield", "D", "%", "real_rates", "US"),
    IndicatorDef("DFII5", "DFII5", "5-Year TIPS Real Yield", "D", "%", "real_rates", "US"),
    IndicatorDef("DFII30", "DFII30", "30-Year TIPS Real Yield", "D", "%", "real_rates", "US"),
    IndicatorDef("CPIAUCSL", "CPIAUCSL", "CPI All Urban Consumers", "M", "index", "inflation", "US"),
    IndicatorDef("CPILFESL", "CPILFESL", "Core CPI (less food & energy)", "M", "index", "inflation", "US"),
    IndicatorDef("PCEPI", "PCEPI", "PCE Price Index", "M", "index", "inflation", "US"),
    IndicatorDef("PCEPILFE", "PCEPILFE", "Core PCE Price Index", "M", "index", "inflation", "US"),
    IndicatorDef("GDP", "GDP", "Nominal GDP", "Q", "B$", "gdp", "US"),
    IndicatorDef("GDPC1", "GDPC1", "Real GDP (chained 2017)", "Q", "B$", "gdp", "US"),
    IndicatorDef("UNRATE", "UNRATE", "Civilian Unemployment Rate", "M", "%", "labor", "US"),
    IndicatorDef("PAYEMS", "PAYEMS", "Total Nonfarm Payrolls", "M", "k", "labor", "US"),
    IndicatorDef("DEXUSEU", "DEXUSEU", "USD/EUR Exchange Rate", "D", "rate", "fx", "EU"),
    IndicatorDef("DEXCHUS", "DEXCHUS", "美元/人民币汇率（美联储）", "D", "rate", "fx", "CN"),
    IndicatorDef("DEXJPUS", "DEXJPUS", "JPY/USD Exchange Rate", "D", "rate", "fx", "JP"),
    IndicatorDef("WALCL", "WALCL", "Fed Total Assets", "W", "M$", "balance_sheet", "US"),
    # Volatility, credit, funding — derivatives & stress proxies (daily)
    IndicatorDef("VIXCLS", "VIX", "CBOE Volatility Index (VIX)", "D", "index", "volatility", "US",
                 description="30-day implied volatility on S&P 500 — equity fear gauge."),
    IndicatorDef("BAMLH0A0HYM2", "HY_OAS", "ICE BofA US High Yield OAS", "D", "%", "credit", "US",
                 description="Option-adjusted spread on USD high-yield corporate debt — credit stress."),
    IndicatorDef("BAMLHE0EHYIOAS", "EM_HY_OAS", "ICE BofA Emerging Markets HY OAS", "D", "%", "credit", "EM",
                 description="EM USD-denominated high yield OAS."),
    IndicatorDef("BAMLCC0A4AABBB", "IG_BBB_OAS", "ICE BofA BBB US Corp OAS", "D", "%", "credit", "US",
                 description="Investment-grade BBB option-adjusted spread."),
    IndicatorDef("TEDRATE", "TED", "TED Spread (3M LIBOR - 3M T-Bill)", "D", "%", "credit", "US",
                 description="Interbank credit stress. Discontinued after LIBOR 2023; historical only."),
    IndicatorDef("SOFR", "SOFR", "Secured Overnight Financing Rate", "D", "%", "rates", "US",
                 description="Replacement for USD LIBOR; collateralized overnight Treasury repo rate."),
    IndicatorDef("DCOILBRENTEU", "BRENT", "Europe Brent Crude Oil Spot Price", "D", "$/bbl", "commodities", "EU"),
    IndicatorDef("DCOILWTICO", "WTI", "WTI Crude Oil Spot Price", "D", "$/bbl", "commodities", "US"),
    # United Kingdom (partial — BoE direct iadb requires session cookies; FRED carries these)
    IndicatorDef("GBRCPIALLMINMEI", "UK_CPI_YOY", "UK CPI YoY", "M", "%", "inflation", "GB"),
    IndicatorDef("DEXUSUK", "GBPUSD", "GBP/USD Exchange Rate", "D", "rate", "fx", "GB"),
    # --- 长历史与扩展因子（宏观模型 2.0） ---
    IndicatorDef("USREC", "USREC", "NBER 衰退标记（1=衰退月）", "M", "0/1", "gdp", "US"),
    IndicatorDef("INDPRO", "INDPRO", "工业生产指数", "M", "index", "industry", "US"),
    IndicatorDef("HOUST", "HOUST", "新屋开工（年化千套）", "M", "k", "activity", "US"),
    IndicatorDef("GFDEGDQ188S", "US_DEBT_GDP", "美国联邦债务/GDP", "Q", "%", "credit", "US"),
    IndicatorDef("A091RC1Q027SBEA", "US_INT_EXPENSE", "联邦政府利息支出（年化）", "Q", "B$", "credit", "US"),
    IndicatorDef("M2SL", "M2", "M2 货币供应量", "M", "B$", "monetary", "US"),
    IndicatorDef("EXPGS", "US_EXPORTS", "美国商品与服务出口（月）", "M", "B$", "trade", "US"),
    IndicatorDef("IMPGS", "US_IMPORTS", "美国商品与服务进口（月）", "M", "B$", "trade", "US"),
    IndicatorDef("BOPGSTB", "US_TRADE_BALANCE", "美国贸易差额（月）", "M", "B$", "trade", "US"),
    IndicatorDef("AAA", "AAA_YIELD", "穆迪 AAA 公司债收益率", "M", "%", "credit", "US"),
    IndicatorDef("BAA", "BAA_YIELD", "穆迪 BAA 公司债收益率", "M", "%", "credit", "US"),
    IndicatorDef("BAA10YM", "BAA_SPREAD", "穆迪 BAA−10Y 利差（1953 起）", "M", "%", "credit", "US"),
    IndicatorDef("AAA10YM", "AAA_SPREAD", "穆迪 AAA−10Y 利差（1953 起）", "M", "%", "credit", "US"),
    IndicatorDef("GS1", "GS1", "1 年期国债收益率（月频，1953 起）", "M", "%", "yields", "US"),
    IndicatorDef("GS3", "GS3", "3 年期国债收益率（月频，1953 起）", "M", "%", "yields", "US"),
    IndicatorDef("GS5", "GS5", "5 年期国债收益率（月频，1953 起）", "M", "%", "yields", "US"),
    IndicatorDef("GS10", "GS10", "10 年期国债收益率（月频，1953 起）", "M", "%", "yields", "US"),
]


class FREDConnector(BaseConnector):
    """Fetches observations from FRED API."""

    source_code = "fred"

    def __init__(self, api_key: str, timeout: float = 30.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        if not self.enabled:
            raise RuntimeError("FREDConnector requires api_key")

        params = {
            "series_id": series_id,
            "api_key": self.api_key,
            "file_type": "json",
        }
        if start:
            params["observation_start"] = start.isoformat()
        if end:
            params["observation_end"] = end.isoformat()

        resp = httpx.get(
            f"{FRED_BASE}/series/observations",
            params=params,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        return [self._parse(o, series_id) for o in data.get("observations", [])]

    @staticmethod
    def _parse(raw: dict, series_id: str) -> Observation:
        ts_str = raw["date"]
        ts = datetime.fromisoformat(ts_str).replace(tzinfo=UTC)
        value_raw = raw.get("value", ".")
        try:
            value = Decimal(value_raw) if value_raw not in {".", ""} else None
        except (InvalidOperation, ValueError):
            value = None
        return Observation(source_series_id=series_id, timestamp=ts, value=value, raw=raw)

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)
