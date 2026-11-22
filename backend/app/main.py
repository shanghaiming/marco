"""FastAPI application factory."""
from contextlib import asynccontextmanager
from logging import getLogger
import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis.engine import warm_insights_cache
from app.api import alerts as alerts_router
from app.api import analytics as analytics_router
from app.api import auth as auth_router
from app.api import dashboards as dashboards_router
from app.api import indicators as indicators_router
from app.api import insights as insights_router
from app.api import reports as reports_router
from app.api import sources as sources_router
from app.config import get_settings
from app.db import get_engine, get_session_factory
from app.models import Base, DataSource

logger = getLogger(__name__)


SEED_SOURCES = [
    {
        "code": "fred",
        "name": "Federal Reserve Economic Data (FRED)",
        "connector": "app.connectors.fred.FREDConnector",
        "base_url": "https://api.stlouisfed.org/fred",
        "api_key_env": "FRED_API_KEY",
        "enabled": True,
    },
    {
        "code": "akshare",
        "name": "AKShare (中国宏观数据)",
        "connector": "app.connectors.akshare.AKShareConnector",
        "base_url": "https://akshare.akfamily.xyz",
        "api_key_env": None,
        "enabled": True,
    },
    {
        # Disabled: NBS retired the EasyQuery API (403 since 2026-05) and the
        # `nbsc` wrapper was never published to PyPI, so this source can never
        # fetch data. Re-enable only with a connector against the new API.
        "code": "statsgov",
        "name": "国家统计局 NBS Direct (via nbsc)",
        "connector": "app.connectors.nbsc_connector.NbscConnector",
        "base_url": "https://data.stats.gov.cn",
        "api_key_env": None,
        "enabled": False,
    },
    {
        "code": "pboc",
        "name": "People's Bank of China (PBoC rates/RRR/SHIBOR)",
        "connector": "app.connectors.pboc.PbocConnector",
        "base_url": "https://www.pbc.gov.cn",
        "api_key_env": None,
        "enabled": True,
    },
    {
        "code": "ecb",
        "name": "European Central Bank Data Portal",
        "connector": "app.connectors.ecb.EcbConnector",
        "base_url": "https://data-api.ecb.europa.eu",
        "api_key_env": None,
        "enabled": True,
    },
    {
        "code": "boj",
        "name": "Bank of Japan Time-Series Data Portal",
        "connector": "app.connectors.boj.BojConnector",
        "base_url": "https://www.stat-search.boj.or.jp",
        "api_key_env": None,
        "enabled": True,
    },
    {
        "code": "derived",
        "name": "Derived analytics (yield spreads, real rates, policy diffs)",
        "connector": "app.connectors.derived.DerivedConnector",
        "base_url": "internal://computed",
        "api_key_env": None,
        "enabled": True,
    },
    {
        "code": "imf",
        "name": "International Monetary Fund SDMX",
        "connector": "app.connectors.imf.ImfConnector",
        "base_url": "https://api.imf.org",
        "api_key_env": None,
        "enabled": True,
    },
    {
        "code": "worldbank",
        "name": "World Bank World Development Indicators",
        "connector": "app.connectors.worldbank.WorldBankConnector",
        "base_url": "https://api.worldbank.org",
        "api_key_env": None,
        "enabled": True,
    },
    {
        "code": "bis",
        "name": "Bank for International Settlements SDMX",
        "connector": "app.connectors.bis.BisConnector",
        "base_url": "https://stats.bis.org",
        "api_key_env": None,
        "enabled": True,
    },
    {
        "code": "oecd",
        "name": "OECD Main Economic Indicators (SDMX)",
        "connector": "app.connectors.oecd.OecdConnector",
        "base_url": "https://sdmx.oecd.org",
        "api_key_env": None,
        "enabled": True,
    },
    {
        "code": "yahoo",
        "name": "Yahoo Finance (Indices/FX/Commodities)",
        "connector": "app.connectors.yahoo.YahooConnector",
        "base_url": "https://finance.yahoo.com",
        "api_key_env": None,
        # Disabled: Yahoo is geo-blocked from CN IPs (returns 403).
        # AKShare covers US indices (S&P/NASDAQ/Dow/Nasdaq100) and US/CN yields.
        # FRED covers US yields + FX (EUR/USD, JPY/USD, CNY/USD, GBP/USD).
        # Re-enable when running from a non-blocked region or via VPN.
        "enabled": False,
    },
]


def seed_data_sources(session: Session) -> int:
    """Insert any missing DataSource rows. Returns count inserted."""
    inserted = 0
    for s in SEED_SOURCES:
        existing = session.scalar(select(DataSource).where(DataSource.code == s["code"]))
        if existing is None:
            session.add(DataSource(**s))
            inserted += 1
        else:
            existing.name = s["name"]
            existing.connector = s["connector"]
            existing.base_url = s["base_url"]
            existing.api_key_env = s["api_key_env"]
            existing.enabled = s["enabled"]
    session.commit()
    return inserted


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create tables and seed data sources on startup."""
    engine = get_engine()
    Base.metadata.create_all(engine)
    factory = get_session_factory()
    with factory() as s:
        n = seed_data_sources(s)
        if n:
            logger.info("Seeded %s data sources", n)
    # insights 全量计算 15~30s，启动后台预热避免首个用户请求撞前端 30s 超时
    threading.Thread(target=warm_insights_cache, daemon=True).start()
    yield


def create_app() -> FastAPI:
    """Build FastAPI app."""
    settings = get_settings()
    app = FastAPI(
        title="Marco Macro Platform",
        version="0.1.0",
        description="Aggregated macroeconomic data from FRED, AKShare, Yahoo Finance.",
        lifespan=lifespan,
    )

    origins = settings.cors_origins_list
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth_router.router)
    app.include_router(indicators_router.router)
    app.include_router(insights_router.router)
    app.include_router(sources_router.router)
    app.include_router(dashboards_router.router)
    app.include_router(analytics_router.router)
    app.include_router(alerts_router.router)
    app.include_router(reports_router.router)

    @app.get("/health", tags=["health"])
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
