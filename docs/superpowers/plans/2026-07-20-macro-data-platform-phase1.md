# 宏观数据采集分析平台 Phase 1 — 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 搭建本地宏观数据采集分析平台的基础设施,接入 FRED / AKShare / Yahoo Finance 三个聚合源,提供可视化前端。

**Architecture:** FastAPI 后端 + PostgreSQL/TimescaleDB + Celery/Redis 调度 + React/Vite/ECharts SPA。Monorepo,Docker Compose 一键启动。Connector 抽象基类为后续接入官方源留好扩展点。

**Tech Stack:** Python 3.11 · FastAPI · SQLAlchemy 2.0 · Pydantic v2 · Alembic · Celery · Redis · PostgreSQL 16 + TimescaleDB · React 18 · Vite · TypeScript · TailwindCSS · shadcn/ui · Apache ECharts · TanStack Query/Table · Zustand

---

## 文件结构(总览)

```
marco/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                       # FastAPI 入口
│   │   ├── config.py                     # Pydantic Settings
│   │   ├── db.py                         # SQLAlchemy session
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   ├── deps.py                   # FastAPI dependencies
│   │   │   ├── auth.py                   # /api/auth/*
│   │   │   ├── indicators.py             # /api/indicators/*
│   │   │   ├── sources.py                # /api/sources/*
│   │   │   └── logs.py                   # /api/ingestion/*
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── base.py                   # DeclarativeBase
│   │   │   ├── source.py                 # DataSource
│   │   │   ├── indicator.py              # Indicator
│   │   │   ├── series.py                 # SeriesMetadata, TimeSeries
│   │   │   └── log.py                    # IngestionLog
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   ├── auth.py
│   │   │   ├── indicator.py
│   │   │   ├── source.py
│   │   │   └── log.py
│   │   ├── connectors/
│   │   │   ├── __init__.py
│   │   │   ├── base.py                   # BaseConnector + Observation
│   │   │   ├── fred.py                   # FREDConnector
│   │   │   ├── akshare.py                # AKShareConnector
│   │   │   └── yahoo.py                  # YahooConnector
│   │   ├── tasks/
│   │   │   ├── __init__.py
│   │   │   ├── celery_app.py             # Celery 实例
│   │   │   ├── beat_schedule.py          # 定时任务
│   │   │   └── ingestion.py              # 采集任务
│   │   └── core/
│   │       ├── __init__.py
│   │       ├── auth.py                   # JWT 工具
│   │       └── security.py               # 密码哈希
│   ├── alembic/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/
│   │       └── 001_initial.py
│   ├── tests/
│   │   ├── __init__.py
│   │   ├── conftest.py                   # Pytest fixtures
│   │   ├── test_config.py
│   │   ├── test_auth.py
│   │   ├── test_models.py
│   │   ├── test_connector_base.py
│   │   ├── test_connector_fred.py
│   │   ├── test_connector_akshare.py
│   │   ├── test_connector_yahoo.py
│   │   ├── test_task_ingestion.py
│   │   ├── test_api_auth.py
│   │   ├── test_api_indicators.py
│   │   ├── test_api_sources.py
│   │   └── test_api_logs.py
│   ├── pyproject.toml
│   ├── Dockerfile
│   └── .dockerignore
├── frontend/
│   ├── src/
│   │   ├── main.tsx
│   │   ├── App.tsx
│   │   ├── pages/
│   │   │   ├── Dashboard.tsx
│   │   │   ├── Indicators.tsx
│   │   │   ├── IndicatorDetail.tsx
│   │   │   ├── Sources.tsx
│   │   │   ├── Logs.tsx
│   │   │   └── Login.tsx
│   │   ├── components/
│   │   │   ├── Layout.tsx
│   │   │   ├── Sidebar.tsx
│   │   │   ├── IndicatorChart.tsx
│   │   │   └── ui/                       # shadcn primitives
│   │   ├── api/
│   │   │   ├── client.ts
│   │   │   ├── auth.ts
│   │   │   ├── indicators.ts
│   │   │   └── sources.ts
│   │   ├── stores/
│   │   │   └── auth.ts
│   │   ├── types/
│   │   │   └── api.ts
│   │   └── lib/
│   │       └── utils.ts
│   ├── index.html
│   ├── package.json
│   ├── vite.config.ts
│   ├── tailwind.config.ts
│   ├── postcss.config.js
│   ├── tsconfig.json
│   ├── tsconfig.node.json
│   ├── components.json
│   ├── Dockerfile
│   └── nginx.conf
├── docker/
│   ├── docker-compose.yml
│   ├── .env.example
│   └── init-db.sql                       # CREATE EXTENSION timescaledb
├── docs/
│   └── superpowers/
│       ├── specs/
│       │   └── 2026-07-20-macro-data-platform-design.md
│       └── plans/
│           └── 2026-07-20-macro-data-platform-phase1.md  ← 本文件
├── Makefile
├── .gitignore
└── README.md
```

## 关键约定

- **后端**:类型注解全部用 Python 3.11+ 语法(`X | None`、`list[T]`)。所有 DB 操作通过 SQLAlchemy 2.0 同步 session(Phase 1 不用异步,避免复杂度)。所有时间戳存 `TIMESTAMPTZ` 并以 UTC 处理。
- **测试**:pytest。`tests/conftest.py` 用 sqlite + 内存库跑单元测试;集成测试用 testcontainers 单独 mark。`pytest -m "not integration"` 跑快速测试。
- **前端**:strict TS。所有 API 调用走 TanStack Query。组件默认函数式 + 命名导出。
- **提交**:每个 Task 末尾 commit。消息 `<type>: <desc>`,类型用 `feat/refactor/test/chore/docs`。

---

## Task 1: 项目骨架 + Python 依赖

**Files:**
- Create: `backend/pyproject.toml`
- Create: `backend/app/__init__.py`
- Create: `backend/app/main.py` (placeholder)
- Create: `backend/tests/__init__.py`
- Create: `backend/tests/conftest.py`
- Create: `backend/.dockerignore`

- [ ] **Step 1: 创建 backend/pyproject.toml**

```toml
[project]
name = "marco-backend"
version = "0.1.0"
description = "Macro data collection and analysis platform - backend"
requires-python = ">=3.11"
dependencies = [
    "fastapi==0.115.0",
    "uvicorn[standard]==0.32.0",
    "sqlalchemy==2.0.36",
    "alembic==1.13.3",
    "psycopg[binary]==3.2.3",
    "pydantic==2.9.2",
    "pydantic-settings==2.6.0",
    "python-jose[cryptography]==3.3.0",
    "passlib[bcrypt]==1.7.4",
    "celery==5.4.0",
    "redis==5.1.1",
    "httpx==0.27.2",
    "akshare==1.14.84",
    "yfinance==0.2.43",
    "tenacity==9.0.0",
    "python-dateutil==2.9.0",
    "orjson==3.10.7",
]

[project.optional-dependencies]
dev = [
    "pytest==8.3.3",
    "pytest-asyncio==0.24.0",
    "pytest-cov==5.0.0",
    "pytest-mock==3.14.0",
    "testcontainers[postgres]==4.8.1",
    "ruff==0.7.1",
    "mypy==1.13.0",
    "httpx==0.27.2",
    "respx==0.21.1",
]

[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
where = ["."]
include = ["app*"]

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
addopts = "-ra -q --strict-markers"
markers = [
    "integration: marks tests that require docker (testcontainers)",
    "slow: marks slow tests",
]

[tool.ruff]
line-length = 100
target-version = "py311"

[tool.ruff.lint]
select = ["E", "F", "I", "N", "W", "UP", "B", "C4", "SIM"]
ignore = ["E501"]

[tool.mypy]
python_version = "3.11"
strict = true
plugins = ["pydantic.mypy"]
```

- [ ] **Step 2: 创建 backend/app/__init__.py(空)**

```python
"""Marco backend application."""
__version__ = "0.1.0"
```

- [ ] **Step 3: 创建 backend/app/main.py 占位**

```python
"""FastAPI entry point. Will be expanded in later tasks."""


def app() -> None:
    """Placeholder."""
    return None
```

- [ ] **Step 4: 创建 backend/tests/__init__.py(空文件)**

```python
```

- [ ] **Step 5: 创建 backend/tests/conftest.py 最小骨架**

```python
"""Pytest fixtures shared across tests."""
import os

# Set test env before app import
os.environ.setdefault("DATABASE_URL", "sqlite:///test.db")
os.environ.setdefault("JWT_SECRET", "test-secret-32-bytes-aaaaaaaaaaaaa")
os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-pass")
os.environ.setdefault("FRED_API_KEY", "test-key")
os.environ.setdefault("REDIS_URL", "memory://")


import pytest


@pytest.fixture(scope="session")
def app_config():
    """Application config for tests."""
    from app.config import Settings

    return Settings()
```

- [ ] **Step 6: 创建 backend/.dockerignore**

```
__pycache__
*.pyc
.pytest_cache
.coverage
.mypy_cache
.ruff_cache
.venv
venv
env
tests
*.egg-info
build
dist
```

- [ ] **Step 7: 安装依赖验证**

Run: `cd backend && python -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"`
Expected: 安装成功,无错误

- [ ] **Step 8: 验证 import 通过**

Run: `cd backend && python -c "from app import __version__; print(__version__)"`
Expected: 输出 `0.1.0`

- [ ] **Step 9: Commit**

```bash
git add backend/
git commit -m "feat(backend): scaffold project with pyproject.toml and minimal structure"
```

---

## Task 2: Docker Compose + Dockerfiles + 初始化 SQL

**Files:**
- Create: `docker/docker-compose.yml`
- Create: `docker/init-db.sql`
- Create: `backend/Dockerfile`
- Create: `frontend/Dockerfile` (placeholder)
- Create: `frontend/nginx.conf`
- Modify: `docker/.env.example`

- [ ] **Step 1: 创建 docker/init-db.sql**

```sql
-- Initialize TimescaleDB extension
CREATE EXTENSION IF NOT EXISTS timescaledb;
```

- [ ] **Step 2: 创建 backend/Dockerfile**

```dockerfile
FROM python:3.11-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml ./
RUN pip install --upgrade pip && pip install -e ".[dev]"

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 3: 创建 frontend/Dockerfile(占位,Task 14 完善)**

```dockerfile
# Placeholder - filled in Task 14
FROM node:20-alpine
WORKDIR /app
CMD ["echo", "frontend placeholder"]
```

- [ ] **Step 4: 创建 frontend/nginx.conf(占位)**

```nginx
# Placeholder - filled in Task 14
server {
    listen 80;
    location / {
        root /usr/share/nginx/html;
        try_files $uri /index.html;
    }
}
```

- [ ] **Step 5: 创建 docker/docker-compose.yml**

```yaml
services:
  db:
    image: timescale/timescaledb:2.17.2-pg16
    environment:
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: ${POSTGRES_DB}
    volumes:
      - db-data:/var/lib/postgresql/data
      - ./init-db.sql:/docker-entrypoint-initdb.d/init-db.sql:ro
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER}"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 5s
      retries: 5

  backend:
    build:
      context: ../backend
      dockerfile: Dockerfile
    env_file:
      - .env
    depends_on:
      db:
        condition: service_healthy
      redis:
        condition: service_healthy
    ports:
      - "8000:8000"
    volumes:
      - ../backend:/app

  worker:
    build:
      context: ../backend
      dockerfile: Dockerfile
    command: celery -A app.tasks.celery_app worker --loglevel=info
    env_file:
      - .env
    depends_on:
      backend:
        condition: service_started
      redis:
        condition: service_healthy
    volumes:
      - ../backend:/app

  beat:
    build:
      context: ../backend
      dockerfile: Dockerfile
    command: celery -A app.tasks.celery_app beat --loglevel=info
    env_file:
      - .env
    depends_on:
      backend:
        condition: service_started
      redis:
        condition: service_healthy
    volumes:
      - ../backend:/app

  frontend:
    build:
      context: ../frontend
      dockerfile: Dockerfile
    ports:
      - "3000:80"
    depends_on:
      - backend

volumes:
  db-data:
```

- [ ] **Step 6: 创建 docker/.env.example**

```bash
# ========== Database ==========
POSTGRES_USER=marco
POSTGRES_PASSWORD=change_me_in_production_please
POSTGRES_DB=marco

# ========== Redis ==========
REDIS_URL=redis://redis:6379/0

# ========== Backend ==========
DATABASE_URL=postgresql+psycopg://marco:change_me_in_production_please@db:5432/marco
JWT_SECRET=please_change_me_to_random_32_bytes_min
ADMIN_USERNAME=admin
ADMIN_PASSWORD=change_me_too

# ========== Source API Keys ==========
FRED_API_KEY=

# ========== Ingestion ==========
DEFAULT_HISTORY_YEARS=10

# ========== Frontend ==========
VITE_API_BASE_URL=http://localhost:8000/api
```

- [ ] **Step 7: 验证 compose 文件语法**

Run: `cd docker && docker compose config > /dev/null`
Expected: 无错误输出

- [ ] **Step 8: Commit**

```bash
git add docker/ backend/Dockerfile frontend/Dockerfile frontend/nginx.conf
git commit -m "chore: add docker-compose setup with postgres/timescaledb/redis/backend/worker/beat"
```

---

## Task 3: Pydantic Settings 配置模块

**Files:**
- Create: `backend/app/config.py`
- Create: `backend/tests/test_config.py`

- [ ] **Step 1: 写失败测试**

```python
# backend/tests/test_config.py
"""Tests for Settings."""
from app.config import Settings


def test_settings_loads_from_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h/db")
    monkeypatch.setenv("JWT_SECRET", "a" * 32)
    monkeypatch.setenv("ADMIN_USERNAME", "adminuser")
    monkeypatch.setenv("ADMIN_PASSWORD", "adminpass")
    monkeypatch.setenv("FRED_API_KEY", "fredkey")
    monkeypatch.setenv("REDIS_URL", "redis://r:6379/0")

    s = Settings()

    assert s.database_url == "postgresql://u:p@h/db"
    assert s.jwt_secret == "a" * 32
    assert s.admin_username == "adminuser"
    assert s.admin_password == "adminpass"
    assert s.fred_api_key == "fredkey"
    assert s.redis_url == "redis://r:6379/0"
    assert s.default_history_years == 10  # default


def test_fred_api_key_optional(monkeypatch):
    """Settings must load even when FRED_API_KEY is empty."""
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h/db")
    monkeypatch.setenv("JWT_SECRET", "a" * 32)
    monkeypatch.setenv("ADMIN_USERNAME", "adminuser")
    monkeypatch.setenv("ADMIN_PASSWORD", "adminpass")
    monkeypatch.setenv("REDIS_URL", "redis://r:6379/0")

    s = Settings()
    assert s.fred_api_key == ""
```

- [ ] **Step 2: 运行测试验证失败**

Run: `cd backend && python -m pytest tests/test_config.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.config'`

- [ ] **Step 3: 实现 config.py**

```python
# backend/app/config.py
"""Application settings loaded from environment."""
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All settings come from environment variables (or .env file)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Database
    database_url: str = Field(..., description="SQLAlchemy database URL")

    # Redis
    redis_url: str = Field(..., description="Redis URL for Celery broker")

    # Auth
    jwt_secret: str = Field(..., min_length=32, description="JWT signing secret")
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7  # 7 days
    admin_username: str = Field(..., description="Admin username")
    admin_password: str = Field(..., description="Admin password (bcrypt-hashed at startup)")

    # Source API keys
    fred_api_key: str = Field(default="", description="FRED API key (optional)")

    # Ingestion
    default_history_years: int = Field(default=10, ge=1, le=100)


def get_settings() -> Settings:
    """Factory; cached via lru_cache in production usage."""
    return Settings()
```

- [ ] **Step 4: 运行测试验证通过**

Run: `cd backend && python -m pytest tests/test_config.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add backend/app/config.py backend/tests/test_config.py
git commit -m "feat(backend): add pydantic settings module with env-based config"
```

---

## Task 4: SQLAlchemy Models

**Files:**
- Create: `backend/app/models/__init__.py`
- Create: `backend/app/models/base.py`
- Create: `backend/app/models/source.py`
- Create: `backend/app/models/indicator.py`
- Create: `backend/app/models/series.py`
- Create: `backend/app/models/log.py`
- Create: `backend/tests/test_models.py`

- [ ] **Step 1: 写失败测试**

```python
# backend/tests/test_models.py
"""Tests for SQLAlchemy models."""
from datetime import UTC, datetime, date

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.base import Base
from app.models.source import DataSource
from app.models.indicator import Indicator
from app.models.series import SeriesMetadata, TimeSeries
from app.models.log import IngestionLog


def test_models_create_schema():
    """All models should be creatable in a fresh sqlite DB."""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        src = DataSource(code="fred", name="FRED", connector="app.connectors.fred.FREDConnector")
        session.add(src)
        session.flush()

        ind = Indicator(
            code="CPIAUCSL",
            name="US CPI All Urban Consumers",
            source_id=src.id,
            frequency="M",
            unit="index",
            category="inflation",
            country="US",
        )
        session.add(ind)
        session.flush()

        sm = SeriesMetadata(
            indicator_id=ind.id,
            source_series_id="CPIAUCSL",
            frequency="M",
            units="index",
            observation_start=date(2010, 1, 1),
            observation_end=date(2024, 1, 1),
        )
        session.add(sm)
        session.flush()

        ts = TimeSeries(series_id=sm.id, timestamp=datetime(2024, 1, 1, tzinfo=UTC), value=308.417)
        session.add(ts)

        log = IngestionLog(
            source_id=src.id,
            series_id=sm.id,
            started_at=datetime(2024, 1, 2, tzinfo=UTC),
            finished_at=datetime(2024, 1, 2, tzinfo=UTC),
            status="success",
            records_fetched=1,
        )
        session.add(log)
        session.commit()

        assert session.query(DataSource).count() == 1
        assert session.query(Indicator).count() == 1
        assert session.query(SeriesMetadata).count() == 1
        assert session.query(TimeSeries).count() == 1
        assert session.query(IngestionLog).count() == 1
```

- [ ] **Step 2: 运行测试验证失败**

Run: `cd backend && python -m pytest tests/test_models.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.models'`

- [ ] **Step 3: 实现 models/base.py**

```python
# backend/app/models/base.py
"""Declarative base for all SQLAlchemy models."""
from datetime import UTC, datetime

from sqlalchemy import DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """All ORM models inherit from this."""


class TimestampMixin:
    """Adds created_at and updated_at columns."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


def utcnow() -> datetime:
    """Helper for UTC now (used in tests)."""
    return datetime.now(UTC)
```

- [ ] **Step 4: 实现 models/source.py**

```python
# backend/app/models/source.py
"""DataSource model — represents one external data provider."""
from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class DataSource(Base, TimestampMixin):
    __tablename__ = "data_source"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    connector: Mapped[str] = mapped_column(String(256), nullable=False)
    base_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    api_key_env: Mapped[str | None] = mapped_column(String(64), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    def __repr__(self) -> str:
        return f"<DataSource {self.code}>"
```

- [ ] **Step 5: 实现 models/indicator.py**

```python
# backend/app/models/indicator.py
"""Indicator model — represents one macroeconomic indicator (e.g., CPI)."""
from datetime import date

from sqlalchemy import Date, ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Indicator(Base, TimestampMixin):
    __tablename__ = "indicator"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_source.id"), nullable=False, index=True)
    frequency: Mapped[str] = mapped_column(String(8), nullable=False)  # D,W,M,Q,A
    unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    category: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    country: Mapped[str | None] = mapped_column(String(8), nullable=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    first_observed: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_observed: Mapped[date | None] = mapped_column(Date, nullable=True)

    def __repr__(self) -> str:
        return f"<Indicator {self.code}>"
```

- [ ] **Step 6: 实现 models/series.py**

```python
# backend/app/models/series.py
"""SeriesMetadata and TimeSeries (hypertable) models."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class SeriesMetadata(Base, TimestampMixin):
    __tablename__ = "series_metadata"
    __table_args__ = (
        UniqueConstraint("indicator_id", "source_series_id", name="uq_series_indicator_source"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    indicator_id: Mapped[int] = mapped_column(
        ForeignKey("indicator.id"), nullable=False, index=True
    )
    source_series_id: Mapped[str] = mapped_column(String(128), nullable=False)
    frequency: Mapped[str] = mapped_column(String(8), nullable=False)
    units: Mapped[str | None] = mapped_column(String(64), nullable=True)
    observation_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    observation_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def __repr__(self) -> str:
        return f"<SeriesMetadata {self.source_series_id}>"


class TimeSeries(Base):
    """TimescaleDB hypertable. Time + value for each series."""

    __tablename__ = "time_series"

    series_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("series_metadata.id"),
        primary_key=True,
        nullable=False,
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, nullable=False, index=True
    )
    value: Mapped[Decimal | None] = mapped_column(Numeric(28, 10), nullable=True)

    def __repr__(self) -> str:
        return f"<TimeSeries series={self.series_id} ts={self.timestamp}>"
```

- [ ] **Step 7: 实现 models/log.py**

```python
# backend/app/models/log.py
"""IngestionLog — record of every connector run."""
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class IngestionLog(Base):
    __tablename__ = "ingestion_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_source.id"), nullable=False, index=True)
    series_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("series_metadata.id"), nullable=True, index=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # success/failed/running
    records_fetched: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:
        return f"<IngestionLog {self.id} {self.status}>"
```

- [ ] **Step 8: 实现 models/__init__.py**

```python
# backend/app/models/__init__.py
"""ORM models. Importing this package registers all tables on Base.metadata."""
from app.models.base import Base, TimestampMixin, utcnow
from app.models.indicator import Indicator
from app.models.log import IngestionLog
from app.models.series import SeriesMetadata, TimeSeries
from app.models.source import DataSource

__all__ = [
    "Base",
    "DataSource",
    "Indicator",
    "SeriesMetadata",
    "TimeSeries",
    "IngestionLog",
    "TimestampMixin",
    "utcnow",
]
```

- [ ] **Step 9: 运行测试验证通过**

Run: `cd backend && python -m pytest tests/test_models.py -v`
Expected: 1 passed

- [ ] **Step 10: Commit**

```bash
git add backend/app/models/ backend/tests/test_models.py
git commit -m "feat(backend): add sqlalchemy models for source/indicator/series/log"
```

---

## Task 5: DB Session + Alembic 配置 + 初始迁移

**Files:**
- Create: `backend/app/db.py`
- Create: `backend/alembic.ini`
- Create: `backend/alembic/env.py`
- Create: `backend/alembic/script.py.mako`
- Create: `backend/alembic/versions/001_initial.py`

- [ ] **Step 1: 实现 app/db.py**

```python
# backend/app/db.py
"""Database engine and session factory."""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings


def make_engine(settings: Settings | None = None):
    """Create a SQLAlchemy engine from settings."""
    settings = settings or get_settings()
    connect_args = {}
    if settings.database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        connect_args=connect_args,
        future=True,
    )


def make_session_factory(engine) -> sessionmaker[Session]:
    """Create a session factory bound to the given engine."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


_engine = None
_session_factory: sessionmaker[Session] | None = None


def get_engine():
    """Lazy singleton engine."""
    global _engine
    if _engine is None:
        _engine = make_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Lazy singleton session factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = make_session_factory(get_engine())
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a DB session."""
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()
```

- [ ] **Step 2: 创建 alembic.ini(根目录)**

```ini
# backend/alembic.ini
[alembic]
script_location = alembic
prepend_sys_path = .
sqlalchemy.url =

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARN
handlers = console
qualname =

[logger_sqlalchemy]
level = WARN
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
datefmt = %H:%M:%S
```

- [ ] **Step 3: 创建 alembic/env.py**

```python
# backend/alembic/env.py
"""Alembic environment. Reads URL from app Settings."""
import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

# Ensure backend/ is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings  # noqa: E402
from app.models import Base  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Use settings DB URL
settings = Settings()
config.set_main_option("sqlalchemy.url", settings.database_url)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

- [ ] **Step 4: 创建 alembic/script.py.mako**

```mako
"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
Create Date: ${create_date}

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
${imports if imports else ""}

revision: str = ${repr(up_revision)}
down_revision: Union[str, None] = ${repr(down_revision)}
branch_labels: Union[str, Sequence[str], None] = ${repr(branch_labels)}
depends_on: Union[str, Sequence[str], None] = ${repr(depends_on)}


def upgrade() -> None:
    ${upgrades if upgrades else "pass"}


def downgrade() -> None:
    ${downgrades if downgrades else "pass"}
```

- [ ] **Step 5: 创建 alembic/versions/001_initial.py**

```python
"""initial schema with timescaledb hypertable

Revision ID: 001
Revises:
Create Date: 2026-07-20
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # data_source
    op.create_table(
        "data_source",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(32), nullable=False, unique=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("connector", sa.String(256), nullable=False),
        sa.Column("base_url", sa.String(512), nullable=True),
        sa.Column("api_key_env", sa.String(64), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_data_source_code", "data_source", ["code"])

    # indicator
    op.create_table(
        "indicator",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(256), nullable=False),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("data_source.id"), nullable=False),
        sa.Column("frequency", sa.String(8), nullable=False),
        sa.Column("unit", sa.String(64), nullable=True),
        sa.Column("category", sa.String(64), nullable=True),
        sa.Column("country", sa.String(8), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("tags", sa.JSON(), nullable=True),
        sa.Column("first_observed", sa.Date(), nullable=True),
        sa.Column("last_observed", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_indicator_code", "indicator", ["code"])
    op.create_index("ix_indicator_source_id", "indicator", ["source_id"])
    op.create_index("ix_indicator_category", "indicator", ["category"])
    op.create_index("ix_indicator_country", "indicator", ["country"])

    # series_metadata
    op.create_table(
        "series_metadata",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("indicator_id", sa.Integer(), sa.ForeignKey("indicator.id"), nullable=False),
        sa.Column("source_series_id", sa.String(128), nullable=False),
        sa.Column("frequency", sa.String(8), nullable=False),
        sa.Column("units", sa.String(64), nullable=True),
        sa.Column("observation_start", sa.Date(), nullable=True),
        sa.Column("observation_end", sa.Date(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("indicator_id", "source_series_id", name="uq_series_indicator_source"),
    )
    op.create_index("ix_series_metadata_indicator_id", "series_metadata", ["indicator_id"])

    # time_series (hypertable)
    op.create_table(
        "time_series",
        sa.Column("series_id", sa.BigInteger(), sa.ForeignKey("series_metadata.id"), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("value", sa.Numeric(28, 10), nullable=True),
        sa.PrimaryKeyConstraint("series_id", "timestamp"),
    )
    op.create_index("ix_time_series_timestamp", "time_series", ["timestamp"])

    # Make time_series a hypertable (no-op on sqlite, real on pg+timescaledb)
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.execute(
            sa.text(
                "SELECT create_hypertable('time_series', 'timestamp', "
                "chunk_time_interval => INTERVAL '7 days', if_not_exists => TRUE)"
            )
        )

    # ingestion_log
    op.create_table(
        "ingestion_log",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("data_source.id"), nullable=False),
        sa.Column("series_id", sa.BigInteger(), sa.ForeignKey("series_metadata.id"), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("records_fetched", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
    )
    op.create_index("ix_ingestion_log_source_id", "ingestion_log", ["source_id"])
    op.create_index("ix_ingestion_log_series_id", "ingestion_log", ["series_id"])
    op.create_index("ix_ingestion_log_started_at", "ingestion_log", ["started_at"])


def downgrade() -> None:
    op.drop_table("ingestion_log")
    op.drop_table("time_series")
    op.drop_table("series_metadata")
    op.drop_table("indicator")
    op.drop_table("data_source")
```

- [ ] **Step 6: 在 sqlite 下验证 alembic 能生成 schema**

Run: `cd backend && rm -f test_alembic.db && DATABASE_URL="sqlite:///test_alembic.db" alembic upgrade head`
Expected: 输出 `Running upgrade -> 001` 无错误

- [ ] **Step 7: 验证表已创建**

Run: `cd backend && sqlite3 test_alembic.db ".tables"`
Expected: 输出包含 `alembic_version data_source indicator ingestion_log series_metadata time_series`

- [ ] **Step 8: 清理**

Run: `cd backend && rm -f test_alembic.db`

- [ ] **Step 9: Commit**

```bash
git add backend/app/db.py backend/alembic.ini backend/alembic/
git commit -m "feat(backend): add db session factory and alembic initial migration"
```

---

## Task 6: 密码哈希 + JWT 工具

**Files:**
- Create: `backend/app/core/__init__.py`
- Create: `backend/app/core/security.py`
- Create: `backend/app/core/auth.py`
- Create: `backend/tests/test_auth.py`

- [ ] **Step 1: 写失败测试**

```python
# backend/tests/test_auth.py
"""Tests for password hashing and JWT."""
from datetime import timedelta

import pytest

from app.core.auth import create_access_token, decode_access_token
from app.core.security import verify_password, hash_password


def test_hash_and_verify_password():
    raw = "my-secret-pw"
    hashed = hash_password(raw)
    assert hashed != raw
    assert verify_password(raw, hashed) is True
    assert verify_password("wrong", hashed) is False


def test_create_and_decode_jwt():
    token = create_access_token({"sub": "admin"}, expires_delta=timedelta(minutes=5))
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "admin"
    assert "exp" in payload


def test_decode_invalid_jwt_returns_none():
    payload = decode_access_token("invalid.token.here")
    assert payload is None


def test_expired_jwt_returns_none():
    token = create_access_token({"sub": "admin"}, expires_delta=timedelta(seconds=-1))
    payload = decode_access_token(token)
    assert payload is None
```

- [ ] **Step 2: 运行测试验证失败**

Run: `cd backend && python -m pytest tests/test_auth.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.core'`

- [ ] **Step 3: 实现 core/__init__.py(空)**

```python
# backend/app/core/__init__.py
"""Core utilities: security, auth."""
```

- [ ] **Step 4: 实现 core/security.py**

```python
# backend/app/core/security.py
"""Password hashing utilities (bcrypt via passlib)."""
from passlib.context import CryptContext

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(raw: str) -> str:
    """Return bcrypt hash of raw password."""
    return _pwd_context.hash(raw)


def verify_password(raw: str, hashed: str) -> bool:
    """Verify raw password matches hashed."""
    try:
        return _pwd_context.verify(raw, hashed)
    except (ValueError, TypeError):
        return False
```

- [ ] **Step 5: 实现 core/auth.py**

```python
# backend/app/core/auth.py
"""JWT creation and verification."""
from datetime import UTC, datetime, timedelta
from typing import Any

from jose import JWTError, jwt

from app.config import get_settings


def create_access_token(
    data: dict[str, Any],
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT containing the given claims."""
    settings = get_settings()
    to_encode = data.copy()
    expire = datetime.now(UTC) + (expires_delta or timedelta(minutes=settings.jwt_expire_minutes))
    to_encode["exp"] = expire
    return jwt.encode(to_encode, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any] | None:
    """Decode and verify a JWT. Return payload or None on failure."""
    settings = get_settings()
    try:
        payload: dict[str, Any] = jwt.decode(
            token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
        )
        return payload
    except JWTError:
        return None
```

- [ ] **Step 6: 运行测试验证通过**

Run: `cd backend && python -m pytest tests/test_auth.py -v`
Expected: 4 passed

- [ ] **Step 7: Commit**

```bash
git add backend/app/core/ backend/tests/test_auth.py
git commit -m "feat(backend): add bcrypt password hashing and JWT utilities"
```

---

## Task 7: Connector 框架 + Observation 数据结构

**Files:**
- Create: `backend/app/connectors/__init__.py`
- Create: `backend/app/connectors/base.py`
- Create: `backend/tests/test_connector_base.py`

- [ ] **Step 1: 写失败测试**

```python
# backend/tests/test_connector_base.py
"""Tests for connector base and Observation dataclass."""
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.connectors.base import BaseConnector, IndicatorDef, Observation


def test_observation_creation():
    o = Observation(
        source_series_id="CPIAUCSL",
        timestamp=datetime(2024, 1, 1, tzinfo=UTC),
        value=Decimal("308.417"),
    )
    assert o.source_series_id == "CPIAUCSL"
    assert o.value == Decimal("308.417")


def test_observation_value_can_be_none():
    """Missing data should be representable."""
    o = Observation(
        source_series_id="X",
        timestamp=datetime(2024, 1, 1, tzinfo=UTC),
        value=None,
    )
    assert o.value is None


def test_indicator_def_creation():
    d = IndicatorDef(
        source_series_id="CPIAUCSL",
        code="CPIAUCSL",
        name="US CPI",
        frequency="M",
        unit="index",
        category="inflation",
        country="US",
    )
    assert d.frequency == "M"
    assert d.country == "US"


def test_base_connector_cannot_instantiate():
    """BaseConnector is abstract."""
    with pytest.raises(TypeError):
        BaseConnector()  # type: ignore[abstract]


def test_base_connector_concrete_works():
    """A minimal concrete subclass should work."""

    class Dummy(BaseConnector):
        source_code = "dummy"

        def fetch_series(self, series_id, start, end):
            return [
                Observation(
                    source_series_id=series_id,
                    timestamp=datetime(2024, 1, 1, tzinfo=UTC),
                    value=Decimal("1.0"),
                )
            ]

        def list_indicators(self):
            return [
                IndicatorDef(
                    source_series_id="X",
                    code="X",
                    name="X",
                    frequency="D",
                )
            ]

    d = Dummy()
    obs = d.fetch_series("X", None, None)
    assert len(obs) == 1
    inds = d.list_indicators()
    assert len(inds) == 1
```

- [ ] **Step 2: 运行测试验证失败**

Run: `cd backend && python -m pytest tests/test_connector_base.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.connectors'`

- [ ] **Step 3: 实现 connectors/__init__.py**

```python
# backend/app/connectors/__init__.py
"""Data source connectors."""
from app.connectors.base import BaseConnector, IndicatorDef, Observation

__all__ = ["BaseConnector", "Observation", "IndicatorDef"]
```

- [ ] **Step 4: 实现 connectors/base.py**

```python
# backend/app/connectors/base.py
"""Abstract base connector. All source connectors inherit from this."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class Observation:
    """One observation in a time series."""

    source_series_id: str
    timestamp: datetime
    value: Decimal | None
    raw: dict[str, Any] | None = field(default=None, repr=False)


@dataclass(frozen=True)
class IndicatorDef:
    """Definition of an indicator that a connector can provide."""

    source_series_id: str
    code: str
    name: str
    frequency: str  # D,W,M,Q,A
    unit: str | None = None
    category: str | None = None
    country: str | None = None
    description: str | None = None
    tags: dict[str, Any] | None = None


class BaseConnector(ABC):
    """Abstract connector. Subclasses implement fetch_series and list_indicators."""

    source_code: str = ""

    @abstractmethod
    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        """Fetch observations for series_id between start and end (inclusive)."""

    @abstractmethod
    def list_indicators(self) -> list[IndicatorDef]:
        """Return indicator definitions provided by this connector."""

    @property
    def enabled(self) -> bool:
        """Override to disable based on env (e.g., missing API key)."""
        return True
```

- [ ] **Step 5: 运行测试验证通过**

Run: `cd backend && python -m pytest tests/test_connector_base.py -v`
Expected: 5 passed

- [ ] **Step 6: Commit**

```bash
git add backend/app/connectors/ backend/tests/test_connector_base.py
git commit -m "feat(backend): add abstract BaseConnector and Observation/IndicatorDef dataclasses"
```

---

## Task 8: FRED Connector

**Files:**
- Create: `backend/app/connectors/fred.py`
- Create: `backend/tests/test_connector_fred.py`
- Create: `backend/tests/fixtures/fred_cpi_observations.json`

- [ ] **Step 1: 创建测试 fixture(真实 FRED API 响应样例)**

```json
{
  "realtime_start": "2024-01-01",
  "realtime_end": "2024-01-31",
  "observation_start": "2023-01-01",
  "observation_end": "2024-01-01",
  "count": 13,
  "observations": [
    {"date": "2023-01-01", "value": "299.170"},
    {"date": "2023-02-01", "value": "300.840"},
    {"date": "2023-03-01", "value": "301.137"},
    {"date": "2023-04-01", "value": "301.787"},
    {"date": "2023-05-01", "value": "302.304"},
    {"date": "2023-06-01", "value": "303.049"},
    {"date": "2023-07-01", "value": "303.702"},
    {"date": "2023-08-01", "value": "304.827"},
    {"date": "2023-09-01", "value": "305.889"},
    {"date": "2023-10-01", "value": "306.538"},
    {"date": "2023-11-01", "value": "306.730"},
    {"date": "2023-12-01", "value": "306.746"},
    {"date": "2024-01-01", "value": "308.417"}
  ]
}
```

- [ ] **Step 2: 写失败测试(用 respx 拦截 HTTP)**

```python
# backend/tests/test_connector_fred.py
"""Tests for FRED connector."""
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import respx
from httpx import Response

from app.connectors.fred import FREDConnector

FIXTURE = Path(__file__).parent / "fixtures" / "fred_cpi_observations.json"


@pytest.fixture
def fred_connector(monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "test-key")
    # Reimport to pick up env
    from importlib import reload
    from app.config import get_settings
    get_settings.cache_clear() if hasattr(get_settings, "cache_clear") else None
    return FREDConnector(api_key="test-key")


def test_fred_source_code():
    assert FREDConnector.source_code == "fred"


def test_fred_disabled_when_no_key(monkeypatch):
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    c = FREDConnector(api_key="")
    assert c.enabled is False


@respx.mock
def test_fetch_series_normalizes_observations(fred_connector):
    payload = json.loads(FIXTURE.read_text())
    respx.get(
        "https://api.stlouisfed.org/fred/series/observations"
    ).mock(return_value=Response(200, json=payload))

    obs = fred_connector.fetch_series(
        "CPIAUCSL",
        start=date(2023, 1, 1),
        end=date(2024, 1, 1),
    )
    assert len(obs) == 13
    assert obs[0].source_series_id == "CPIAUCSL"
    assert obs[0].value == Decimal("299.170")
    # Verify URL had expected params
    request = respx.calls[0].request
    assert "series_id=CPIAUCSL" in str(request.url)
    assert "api_key=test-key" in str(request.url)
    assert "file_type=json" in str(request.url)


@respx.mock
def test_fetch_series_handles_dot_value(fred_connector):
    """FRED uses '.' to indicate missing data."""
    payload = {
        "observations": [
            {"date": "2024-01-01", "value": "."},
            {"date": "2024-02-01", "value": "308.417"},
        ]
    }
    respx.get("https://api.stlouisfed.org/fred/series/observations").mock(
        return_value=Response(200, json=payload)
    )
    obs = fred_connector.fetch_series("CPIAUCSL")
    assert len(obs) == 2
    assert obs[0].value is None
    assert obs[1].value == Decimal("308.417")


def test_list_indicators_static_set(fred_connector):
    """FRED connector exposes a curated set of indicators."""
    indicators = fred_connector.list_indicators()
    codes = {i.code for i in indicators}
    assert "CPIAUCSL" in codes  # CPI
    assert "FEDFUNDS" in codes  # Fed Funds Rate
    assert "GDP" in codes
    assert "DGS10" in codes  # 10y treasury


@respx.mock
def test_fetch_series_raises_on_http_error(fred_connector):
    respx.get("https://api.stlouisfed.org/fred/series/observations").mock(
        return_value=Response(500)
    )
    with pytest.raises(Exception):
        fred_connector.fetch_series("CPIAUCSL")
```

- [ ] **Step 3: 运行测试验证失败**

Run: `cd backend && python -m pytest tests/test_connector_fred.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.connectors.fred'`

- [ ] **Step 4: 实现 connectors/fred.py**

```python
# backend/app/connectors/fred.py
"""FRED (St. Louis Fed) connector."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import httpx

from app.connectors.base import BaseConnector, IndicatorDef, Observation

FRED_BASE = "https://api.stlouisfed.org/fred"


# Curated set: covers rates, inflation, GDP, employment, treasuries
_CATALOG: list[IndicatorDef] = [
    IndicatorDef("FEDFUNDS", "FEDFUNDS", "Fed Funds Effective Rate", "M", "%", "rates", "US"),
    IndicatorDef("DFF", "DFF", "Fed Funds Rate (Daily)", "D", "%", "rates", "US"),
    IndicatorDef("DGS1", "DGS1", "1-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS2", "DGS2", "2-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS5", "DGS5", "5-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS10", "DGS10", "10-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS30", "DGS30", "30-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("T10YIE", "T10YIE", "10-Year Breakeven Inflation", "D", "%", "inflation", "US"),
    IndicatorDef("CPIAUCSL", "CPIAUCSL", "CPI All Urban Consumers", "M", "index", "inflation", "US"),
    IndicatorDef("CPILFESL", "CPILFESL", "Core CPI (less food & energy)", "M", "index", "inflation", "US"),
    IndicatorDef("PCEPI", "PCEPI", "PCE Price Index", "M", "index", "inflation", "US"),
    IndicatorDef("PCEPILFE", "PCEPILFE", "Core PCE Price Index", "M", "index", "inflation", "US"),
    IndicatorDef("GDP", "GDP", "Real GDP", "Q", "B$", "gdp", "US"),
    IndicatorDef("GDPC1", "GDPC1", "Real GDP (chained 2017)", "Q", "B$", "gdp", "US"),
    IndicatorDef("UNRATE", "UNRATE", "Civilian Unemployment Rate", "M", "%", "employment", "US"),
    IndicatorDef("PAYEMS", "PAYEMS", "Total Nonfarm Payrolls", "M", "k", "employment", "US"),
    IndicatorDef("DEXUSEU", "DEXUSEU", "USD/EUR Exchange Rate", "D", "rate", "fx", "US"),
    IndicatorDef("DEXCHUS", "DEXCHUS", "CNY/USD Exchange Rate", "D", "rate", "fx", "CN"),
    IndicatorDef("DEXJPUS", "DEXJPUS", "JPY/USD Exchange Rate", "D", "rate", "fx", "JP"),
    IndicatorDef("WALCL", "WALCL", "Fed Total Assets", "W", "M$", "balance_sheet", "US"),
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
        # FRED dates are like "2024-01-01" — treat as UTC midnight
        ts = datetime.fromisoformat(ts_str).replace(tzinfo=__import__("datetime").timezone.utc)
        value_raw = raw.get("value", ".")
        try:
            value = Decimal(value_raw) if value_raw not in {".", ""} else None
        except (InvalidOperation, ValueError):
            value = None
        return Observation(source_series_id=series_id, timestamp=ts, value=value, raw=raw)

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)
```

- [ ] **Step 5: 运行测试验证通过**

Run: `cd backend && python -m pytest tests/test_connector_fred.py -v`
Expected: 6 passed

- [ ] **Step 6: Commit**

```bash
git add backend/app/connectors/fred.py backend/tests/test_connector_fred.py backend/tests/fixtures/fred_cpi_observations.json
git commit -m "feat(backend): add FRED connector with curated catalog and tests"
```

---

## Task 9: AKShare Connector

**Files:**
- Create: `backend/app/connectors/akshare.py`
- Create: `backend/tests/test_connector_akshare.py`

- [ ] **Step 1: 写失败测试(用 monkeypatch 拦截 akshare 调用)**

```python
# backend/tests/test_connector_akshare.py
"""Tests for AKShare connector."""
from decimal import Decimal
from unittest.mock import patch

import pandas as pd

from app.connectors.akshare import AKShareConnector


def test_source_code():
    assert AKShareConnector.source_code == "akshare"


def test_enabled_without_key():
    c = AKShareConnector()
    assert c.enabled is True


def test_list_indicators_has_china_macro():
    c = AKShareConnector()
    codes = {i.code for i in c.list_indicators()}
    assert "CN_CPI_YOY" in codes
    assert "CN_PPI_YOY" in codes
    assert "CN_PMI_MANUFACTURING" in codes
    assert "CN_GDP_YOY" in codes


def test_fetch_cn_cpi_yoy_normalizes(monkeypatch):
    """CPI YoY uses macro_china_cpi_yearly."""
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "月份": ["2024-01", "2024-02", "2024-03"],
            "同比增长": [0.9, 0.7, 0.1],  # AKShare returns fraction
        }
    )
    monkeypatch.setattr(
        "app.connectors.akshare.ak.macro_china_cpi_yearly",
        lambda: fake_df,
    )
    obs = c.fetch_series("CN_CPI_YOY")
    assert len(obs) == 3
    assert obs[0].value == Decimal("0.9")


def test_fetch_unknown_series_returns_empty(monkeypatch):
    c = AKShareConnector()
    obs = c.fetch_series("UNKNOWN_CODE")
    assert obs == []


def test_fetch_handles_missing_columns(monkeypatch):
    """If akshare returns unexpected schema, no crash."""
    c = AKShareConnector()
    fake_df = pd.DataFrame({"wrong_column": ["x"]})
    monkeypatch.setattr(
        "app.connectors.akshare.ak.macro_china_cpi_yearly",
        lambda: fake_df,
    )
    obs = c.fetch_series("CN_CPI_YOY")
    assert obs == []
```

- [ ] **Step 2: 运行测试验证失败**

Run: `cd backend && python -m pytest tests/test_connector_akshare.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: 实现 connectors/akshare.py**

```python
# backend/app/connectors/akshare.py
"""AKShare connector — Chinese macro/financial data.

Uses akshare as `ak` import alias.
"""
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Callable

import akshare as ak
import pandas as pd

from app.connectors.base import BaseConnector, IndicatorDef, Observation


def _to_utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


# (code, fetcher, df_to_observations_adapter)
# Each adapter takes a DataFrame and returns list[Observation]


def _cpi_yearly_adapter(df: pd.DataFrame) -> list[Observation]:
    """macro_china_cpi_yearly returns columns [月份, 同比增长, ...]."""
    obs = []
    for _, row in df.iterrows():
        try:
            month = str(row["月份"])  # e.g. "2024年1月份" or "2024-1"
            value = row.get("同比增长")
            ts = _parse_month(month)
            if ts is None or pd.isna(value):
                continue
            obs.append(
                Observation(
                    source_series_id="CN_CPI_YOY",
                    timestamp=ts,
                    value=Decimal(str(value)),
                    raw={"month": month, "value": str(value)},
                )
            )
        except (KeyError, ValueError):
            continue
    return obs


def _ppi_yearly_adapter(df: pd.DataFrame) -> list[Observation]:
    obs = []
    for _, row in df.iterrows():
        try:
            month = str(row["月份"])
            value = row.get("同比增长")
            ts = _parse_month(month)
            if ts is None or pd.isna(value):
                continue
            obs.append(
                Observation(
                    source_series_id="CN_PPI_YOY",
                    timestamp=ts,
                    value=Decimal(str(value)),
                )
            )
        except (KeyError, ValueError):
            continue
    return obs


def _pmi_adapter(df: pd.DataFrame) -> list[Observation]:
    """macro_china_pmi returns制造业 PMI."""
    obs = []
    for _, row in df.iterrows():
        try:
            month = str(row["月份"])
            value = row.get("制造业-LF")
            if pd.isna(value):
                value = row.iloc[-1]  # fallback to last column
            ts = _parse_month(month)
            if ts is None or pd.isna(value):
                continue
            obs.append(
                Observation(
                    source_series_id="CN_PMI_MANUFACTURING",
                    timestamp=ts,
                    value=Decimal(str(value)),
                )
            )
        except (KeyError, ValueError, IndexError):
            continue
    return obs


def _gdp_adapter(df: pd.DataFrame) -> list[Observation]:
    """macro_china_gdp_yearly returns GDP YoY."""
    obs = []
    for _, row in df.iterrows():
        try:
            quarter = str(row.iloc[0])
            value = row.iloc[1] if len(row) > 1 else None
            ts = _parse_quarter(quarter)
            if ts is None or pd.isna(value):
                continue
            obs.append(
                Observation(
                    source_series_id="CN_GDP_YOY",
                    timestamp=ts,
                    value=Decimal(str(value)),
                )
            )
        except (KeyError, ValueError, IndexError):
            continue
    return obs


def _shibor_adapter(df: pd.DataFrame) -> list[Observation]:
    """rate_interbank returns SHIBOR."""
    obs = []
    for _, row in df.iterrows():
        try:
            ts_str = str(row["日期"])
            value = row.get("SHIBON.3M") or row.get("3M")
            ts = _parse_date(ts_str)
            if ts is None or pd.isna(value):
                continue
            obs.append(
                Observation(
                    source_series_id="CN_SHIBOR_3M",
                    timestamp=ts,
                    value=Decimal(str(value)),
                )
            )
        except (KeyError, ValueError):
            continue
    return obs


def _parse_month(s: str) -> datetime | None:
    """Parse strings like '2024-1', '2024年1月份' to UTC datetime (1st day)."""
    import re

    m = re.search(r"(\d{4})\D+(\d{1,2})", s)
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    if mo < 1 or mo > 12:
        return None
    return datetime(y, mo, 1, tzinfo=timezone.utc)


def _parse_quarter(s: str) -> datetime | None:
    """Parse strings like '2024Q1', '2024年一季度'."""
    import re

    m = re.search(r"(\d{4})\D+([1-4])", s)
    if not m:
        return None
    y, q = int(m.group(1)), int(m.group(2))
    mo = {1: 1, 2: 4, 3: 7, 4: 10}.get(q)
    if mo is None:
        return None
    return datetime(y, mo, 1, tzinfo=timezone.utc)


def _parse_date(s: str) -> datetime | None:
    """Parse 'YYYY-MM-DD' to UTC datetime."""
    try:
        return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


# Map: code -> (fetcher_callable_name, adapter_callable)
_FRED_MAPPING: dict[str, tuple[str, Callable[[pd.DataFrame], list[Observation]]]] = {
    "CN_CPI_YOY": ("macro_china_cpi_yearly", _cpi_yearly_adapter),
    "CN_PPI_YOY": ("macro_china_ppi_yearly", _ppi_yearly_adapter),
    "CN_PMI_MANUFACTURING": ("macro_china_pmi", _pmi_adapter),
    "CN_GDP_YOY": ("macro_china_gdp_yearly", _gdp_adapter),
    "CN_SHIBOR_3M": ("rate_interbank", _shibor_adapter),
}

_CATALOG = [
    IndicatorDef("CN_CPI_YOY", "CN_CPI_YOY", "China CPI YoY", "M", "%", "inflation", "CN"),
    IndicatorDef("CN_PPI_YOY", "CN_PPI_YOY", "China PPI YoY", "M", "%", "inflation", "CN"),
    IndicatorDef("CN_PMI_MANUFACTURING", "CN_PMI_MANUFACTURING", "China Manufacturing PMI", "M", "index", "survey", "CN"),
    IndicatorDef("CN_GDP_YOY", "CN_GDP_YOY", "China GDP YoY", "Q", "%", "gdp", "CN"),
    IndicatorDef("CN_SHIBOR_3M", "CN_SHIBOR_3M", "China SHIBOR 3M", "D", "%", "rates", "CN"),
]


class AKShareConnector(BaseConnector):
    """Connector for AKShare — Chinese macro/financial data."""

    source_code = "akshare"

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        if series_id not in _FRED_MAPPING:
            return []
        fetcher_name, adapter = _FRED_MAPPING[series_id]
        fetcher = getattr(ak, fetcher_name, None)
        if fetcher is None:
            return []
        try:
            df = fetcher()
        except Exception as exc:  # AKShare raises various errors
            raise RuntimeError(f"AKShare {fetcher_name} failed: {exc}") from exc

        obs = adapter(df)
        if start:
            obs = [o for o in obs if o.timestamp.date() >= start]
        if end:
            obs = [o for o in obs if o.timestamp.date() <= end]
        return obs

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)
```

- [ ] **Step 4: 运行测试验证通过**

Run: `cd backend && python -m pytest tests/test_connector_akshare.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add backend/app/connectors/akshare.py backend/tests/test_connector_akshare.py
git commit -m "feat(backend): add AKShare connector covering China CPI/PPI/PMI/GDP/SHIBOR"
```

---

## Task 10: Yahoo Finance Connector

**Files:**
- Create: `backend/app/connectors/yahoo.py`
- Create: `backend/tests/test_connector_yahoo.py`
- Create: `backend/tests/fixtures/yahoo_spx.json`

- [ ] **Step 1: 创建 Yahoo 响应 fixture**

```json
{
  "chart": {
    "result": [
      {
        "meta": {
          "currency": "USD",
          "symbol": "^GSPC",
          "exchangeName": "SNP",
          "instrumentType": "INDEX",
          "firstTradeDate": -1325539200,
          "regularMarketTime": 1700000000,
          "gmtoffset": -18000,
          "timezone": "EST",
          "exchangeTimezoneName": "America/New_York",
          "regularMarketPrice": 4580,
          "chartPreviousClose": 4500,
          "previousClose": 4500,
          "scale": 3,
          "priceHint": 2,
          "currentTradingPeriod": {"pre": {}, "regular": {}, "post": {}},
          "tradingPeriods": []
        },
        "timestamp": [1700000000, 1700086400, 1700172800],
        "indicators": {
          "quote": [
            {
              "close": [4500.5, 4550.3, 4580.0],
              "open": [4498.0, 4501.2, 4555.0],
              "high": [4510.0, 4560.0, 4585.0],
              "low": [4490.0, 4495.0, 4550.0],
              "volume": [1000000, 1200000, 980000]
            }
          ]
        }
      }
    ],
    "error": null
  }
}
```

- [ ] **Step 2: 写失败测试**

```python
# backend/tests/test_connector_yahoo.py
"""Tests for Yahoo Finance connector."""
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import respx
from httpx import Response

from app.connectors.yahoo import YahooConnector

FIXTURE = Path(__file__).parent / "fixtures" / "yahoo_spx.json"


@pytest.fixture
def connector():
    return YahooConnector()


def test_source_code(connector):
    assert connector.source_code == "yahoo"


def test_list_indicators_has_indices(connector):
    codes = {i.code for i in connector.list_indicators()}
    assert "^GSPC" in codes
    assert "^IXIC" in codes
    assert "^N225" in codes
    assert "USDJPY=X" in codes


@respx.mock
def test_fetch_index(connector):
    payload = json.loads(FIXTURE.read_text())
    respx.get(
        "https://query1.finance.yahoo.com/v8/finance/chart/^GSPC"
    ).mock(return_value=Response(200, json=payload))

    obs = connector.fetch_series("^GSPC", start=date(2023, 1, 1))
    assert len(obs) == 3
    assert obs[0].source_series_id == "^GSPC"
    assert obs[0].value == Decimal("4500.5")


@respx.mock
def test_fetch_filters_none_close(connector):
    payload = {
        "chart": {
            "result": [
                {
                    "timestamp": [1700000000, 1700086400],
                    "indicators": {"quote": [{"close": [100.0, None]}]},
                }
            ],
            "error": None,
        }
    }
    respx.get("https://query1.finance.yahoo.com/v8/finance/chart/^GSPC").mock(
        return_value=Response(200, json=payload)
    )
    obs = connector.fetch_series("^GSPC")
    assert len(obs) == 1
    assert obs[0].value == Decimal("100.0")


@respx.mock
def test_fetch_raises_on_error_field(connector):
    respx.get("https://query1.finance.yahoo.com/v8/finance/chart/^GSPC").mock(
        return_value=Response(200, json={"chart": {"result": None, "error": "Rate limit"}})
    )
    with pytest.raises(RuntimeError, match="Yahoo"):
        connector.fetch_series("^GSPC")


@respx.mock
def test_fetch_raises_on_http_error(connector):
    respx.get("https://query1.finance.yahoo.com/v8/finance/chart/^GSPC").mock(
        return_value=Response(404)
    )
    with pytest.raises(Exception):
        connector.fetch_series("^GSPC")
```

- [ ] **Step 3: 运行测试验证失败**

Run: `cd backend && python -m pytest tests/test_connector_yahoo.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 4: 实现 connectors/yahoo.py**

```python
# backend/app/connectors/yahoo.py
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

        url = f"{YHOO_BASE}/{quote(series_id)}"
        # Some symbols (^GSPC) need to remain as-is; quote keeps ^ but encodes /
        resp = httpx.get(
            url,
            params=params,
            timeout=self.timeout,
            headers={"User-Agent": "Mozilla/5.0 marco/0.1"},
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
```

- [ ] **Step 5: 运行测试验证通过**

Run: `cd backend && python -m pytest tests/test_connector_yahoo.py -v`
Expected: 6 passed

- [ ] **Step 6: Commit**

```bash
git add backend/app/connectors/yahoo.py backend/tests/test_connector_yahoo.py backend/tests/fixtures/yahoo_spx.json
git commit -m "feat(backend): add Yahoo Finance connector for global market data"
```

---

(后续 Task 11-21 因篇幅继续在后文中给出)

## Task 11: Celery App + 采集任务 + Beat 调度

**Files:**
- Create: `backend/app/tasks/__init__.py`
- Create: `backend/app/tasks/celery_app.py`
- Create: `backend/app/tasks/beat_schedule.py`
- Create: `backend/app/tasks/ingestion.py`
- Create: `backend/tests/test_task_ingestion.py`

- [ ] **Step 1: 写失败测试**

```python
# backend/tests/test_task_ingestion.py
"""Tests for ingestion task logic (without Celery broker)."""
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.base import Base
from app.models.source import DataSource
from app.models.indicator import Indicator
from app.models.series import SeriesMetadata, TimeSeries
from app.models.log import IngestionLog
from app.tasks.ingestion import (
    register_indicators,
    sync_series,
    sync_source,
)


@pytest.fixture
def memory_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def test_register_indicators_inserts_new(memory_db):
    """Indicator catalog is registered into DB."""
    src = DataSource(code="fred", name="FRED", connector="app.connectors.fred.FREDConnector")
    with Session(memory_db) as s:
        s.add(src)
        s.commit()

        from app.connectors.base import IndicatorDef
        fake_defs = [
            IndicatorDef("X", "X", "X", "M", "index", "test", "US"),
        ]
        register_indicators(s, src, fake_defs)
        s.commit()

        from app.models import Indicator

        assert s.query(Indicator).count() == 1
        ind = s.query(Indicator).first()
        assert ind.code == "X"


def test_register_indicators_idempotent(memory_db):
    """Re-registering same indicator should update rather than duplicate."""
    src = DataSource(code="fred", name="FRED", connector="x")
    with Session(memory_db) as s:
        s.add(src)
        s.commit()
        from app.connectors.base import IndicatorDef
        defs = [IndicatorDef("X", "X", "X", "M")]
        register_indicators(s, src, defs)
        s.commit()
        register_indicators(s, src, [IndicatorDef("X", "X", "X-updated", "M")])
        s.commit()
        from app.models import Indicator
        assert s.query(Indicator).count() == 1
        assert s.query(Indicator).first().name == "X-updated"


def test_sync_series_upserts_observations(memory_db):
    engine = memory_db
    with Session(engine) as s:
        src = DataSource(code="yahoo", name="Yahoo", connector="y")
        s.add(src)
        s.commit()
        ind = Indicator(code="X", name="X", source_id=src.id, frequency="D")
        s.add(ind)
        s.commit()
        sm = SeriesMetadata(indicator_id=ind.id, source_series_id="X", frequency="D")
        s.add(sm)
        s.commit()

        from app.connectors.base import Observation
        obs_list = [
            Observation("X", datetime(2024, 1, 1, tzinfo=UTC), Decimal("1.0")),
            Observation("X", datetime(2024, 1, 2, tzinfo=UTC), Decimal("2.0")),
        ]
        n = sync_series(s, sm, obs_list)
        s.commit()
        assert n == 2
        assert s.query(TimeSeries).count() == 2

        # Re-sync same data: no duplicates
        n2 = sync_series(s, sm, obs_list)
        s.commit()
        assert n2 == 0
        assert s.query(TimeSeries).count() == 2


def test_sync_source_logs_success(memory_db, monkeypatch):
    """sync_source should write a success IngestionLog."""
    with Session(memory_db) as s:
        src = DataSource(code="akshare", name="AKShare", connector="x")
        s.add(src)
        s.commit()

        # Use a fake connector
        from app.connectors.base import BaseConnector, IndicatorDef, Observation

        class FakeConnector(BaseConnector):
            source_code = "akshare"

            def list_indicators(self):
                return [IndicatorDef("Y", "Y", "Y", "M")]

            def fetch_series(self, series_id, start=None, end=None):
                return [
                    Observation(series_id, datetime(2024, 1, 1, tzinfo=UTC), Decimal("1.0")),
                ]

        with patch("app.tasks.ingestion.get_connector_class", return_value=FakeConnector):
            with patch("app.tasks.ingestion.get_db_session", return_value=s):
                sync_source("akshare")

        from app.models import IngestionLog
        log = s.query(IngestionLog).filter_by(status="success").first()
        assert log is not None
        assert log.records_fetched >= 1


def test_sync_source_logs_failure(memory_db, monkeypatch):
    with Session(memory_db) as s:
        src = DataSource(code="fred", name="FRED", connector="x")
        s.add(src)
        s.commit()

        class BrokenConnector:
            source_code = "fred"

            def list_indicators(self):
                raise RuntimeError("network down")

            def fetch_series(self, series_id, start=None, end=None):
                return []

        with patch("app.tasks.ingestion.get_connector_class", return_value=BrokenConnector):
            with patch("app.tasks.ingestion.get_db_session", return_value=s):
                sync_source("fred")

        from app.models import IngestionLog
        log = s.query(IngestionLog).filter_by(status="failed").first()
        assert log is not None
        assert "network down" in (log.error_message or "")
```

- [ ] **Step 2: 运行测试验证失败**

Run: `cd backend && python -m pytest tests/test_task_ingestion.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.tasks'`

- [ ] **Step 3: 实现 tasks/__init__.py**

```python
# backend/app/tasks/__init__.py
"""Celery tasks."""
```

- [ ] **Step 4: 实现 tasks/celery_app.py**

```python
# backend/app/tasks/celery_app.py
"""Celery application and beat schedule."""
from celery import Celery
from celery.schedules import crontab

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "marco",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_max_tasks_per_child=200,
    task_default_retry_delay=60,
    task_time_limit=60 * 30,
    beat_schedule={
        # Daily full incremental sync at 06:00 UTC
        "sync-all-daily": {
            "task": "app.tasks.ingestion.sync_all_sources",
            "schedule": crontab(hour=6, minute=0),
        },
    },
)

# Auto-discover tasks
celery_app.autodiscover_tasks(["app.tasks"])
```

- [ ] **Step 5: 实现 tasks/ingestion.py**

```python
# backend/app/tasks/ingestion.py
"""Ingestion tasks. Each task syncs one or all sources."""
import importlib
import logging
from datetime import UTC, date, datetime, timedelta
from typing import Type

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.connectors.base import BaseConnector, IndicatorDef, Observation
from app.models import DataSource, Indicator, IngestionLog, SeriesMetadata, TimeSeries

logger = logging.getLogger(__name__)


def get_connector_class(connector_path: str) -> type[BaseConnector]:
    """Import a connector class by dotted path."""
    module_path, _, class_name = connector_path.rpartition(".")
    module = importlib.import_module(module_path)
    cls = getattr(module, class_name)
    if not isinstance(cls, type) or not issubclass(cls, BaseConnector):
        raise TypeError(f"{connector_path} is not a BaseConnector subclass")
    return cls


def get_db_session() -> Session:
    """Lazy DB session for use within tasks (not a FastAPI request)."""
    from app.db import get_session_factory

    return get_session_factory()()


def _instantiate(connector_cls: type[BaseConnector], source: DataSource) -> BaseConnector | None:
    """Instantiate connector with appropriate env-based config."""
    if source.code == "fred":
        from app.config import get_settings

        settings = get_settings()
        if not settings.fred_api_key:
            logger.warning("FRED_API_KEY missing; skipping FRED")
            return None
        return connector_cls(api_key=settings.fred_api_key)  # type: ignore[call-arg]
    return connector_cls()  # AKShare, Yahoo


def register_indicators(session: Session, source: DataSource, defs: list[IndicatorDef]) -> None:
    """Upsert indicators into DB."""
    for d in defs:
        existing = session.scalar(select(Indicator).where(Indicator.code == d.code))
        if existing:
            existing.name = d.name
            existing.frequency = d.frequency
            existing.unit = d.unit
            existing.category = d.category
            existing.country = d.country
            existing.description = d.description
            existing.source_id = source.id
        else:
            session.add(
                Indicator(
                    code=d.code,
                    name=d.name,
                    source_id=source.id,
                    frequency=d.frequency,
                    unit=d.unit,
                    category=d.category,
                    country=d.country,
                    description=d.description,
                    tags=d.tags,
                )
            )
    session.flush()


def sync_series(session: Session, series_meta: SeriesMetadata, obs_list: list[Observation]) -> int:
    """Upsert observations. Returns count of NEW rows inserted."""
    if not obs_list:
        return 0

    rows = [
        {"series_id": series_meta.id, "timestamp": o.timestamp, "value": o.value}
        for o in obs_list
    ]

    if session.bind.dialect.name == "postgresql":
        stmt = pg_insert(TimeSeries).values(rows)
        stmt = stmt.on_conflict_do_nothing(index_elements=["series_id", "timestamp"])
        result = session.execute(stmt)
        inserted = result.rowcount or 0
    else:
        # sqlite fallback for tests
        inserted = 0
        existing_keys = set(
            session.execute(
                select(TimeSeries.series_id, TimeSeries.timestamp).where(
                    TimeSeries.series_id == series_meta.id
                )
            ).all()
        )
        for r in rows:
            key = (r["series_id"], r["timestamp"])
            if key in existing_keys:
                continue
            session.add(TimeSeries(**r))
            inserted += 1
        session.flush()

    # Update series metadata
    series_meta.last_synced_at = datetime.now(UTC)
    if obs_list:
        starts = [o.timestamp.date() for o in obs_list]
        ends = [o.timestamp.date() for o in obs_list]
        series_meta.observation_start = (
            min([series_meta.observation_start or date.max, min(starts)]) if series_meta.observation_start else min(starts)
        )
        series_meta.observation_end = (
            max([series_meta.observation_end or date.min, max(ends)]) if series_meta.observation_end else max(ends)
        )
    return inserted


def _ensure_series_metadata(session: Session, indicator: Indicator) -> SeriesMetadata:
    """Get or create SeriesMetadata for an indicator (one series per indicator in Phase 1)."""
    sm = session.scalar(
        select(SeriesMetadata).where(SeriesMetadata.indicator_id == indicator.id)
    )
    if sm is None:
        sm = SeriesMetadata(
            indicator_id=indicator.id,
            source_series_id=indicator.code,
            frequency=indicator.frequency,
            units=indicator.unit,
        )
        session.add(sm)
        session.flush()
    return sm


def sync_source(source_code: str) -> dict:
    """Sync a single source. Returns summary dict."""
    session = get_db_session()
    started_at = datetime.now(UTC)
    source: DataSource | None = None
    try:
        source = session.scalar(select(DataSource).where(DataSource.code == source_code))
        if source is None:
            raise RuntimeError(f"Source {source_code} not registered")
        if not source.enabled:
            logger.info("Source %s disabled, skipping", source_code)
            return {"source": source_code, "status": "skipped", "records": 0}

        connector_cls = get_connector_class(source.connector)
        connector = _instantiate(connector_cls, source)
        if connector is None:
            return {"source": source_code, "status": "skipped", "records": 0}

        # Register catalog
        defs = connector.list_indicators()
        register_indicators(session, source, defs)
        session.commit()

        total = 0
        years_back = 10  # default; could read from settings
        end = date.today()
        start = end - timedelta(days=years_back * 365)

        for d in defs:
            ind = session.scalar(select(Indicator).where(Indicator.code == d.code))
            if ind is None:
                continue
            sm = _ensure_series_metadata(session, ind)
            session.commit()

            try:
                obs_list = connector.fetch_series(d.source_series_id, start=start, end=end)
                inserted = sync_series(session, sm, obs_list)
                total += inserted
                # Per-series log
                session.add(
                    IngestionLog(
                        source_id=source.id,
                        series_id=sm.id,
                        started_at=started_at,
                        finished_at=datetime.now(UTC),
                        status="success",
                        records_fetched=len(obs_list),
                    )
                )
                session.commit()
            except Exception as exc:
                logger.exception("Failed to sync %s", d.code)
                session.add(
                    IngestionLog(
                        source_id=source.id,
                        series_id=sm.id,
                        started_at=started_at,
                        finished_at=datetime.now(UTC),
                        status="failed",
                        error_message=str(exc),
                    )
                )
                session.commit()

        # Source-level success log
        session.add(
            IngestionLog(
                source_id=source.id,
                series_id=None,
                started_at=started_at,
                finished_at=datetime.now(UTC),
                status="success",
                records_fetched=total,
            )
        )
        session.commit()
        return {"source": source_code, "status": "success", "records": total}

    except Exception as exc:
        logger.exception("Source sync failed: %s", source_code)
        if source is not None:
            session.add(
                IngestionLog(
                    source_id=source.id,
                    series_id=None,
                    started_at=started_at,
                    finished_at=datetime.now(UTC),
                    status="failed",
                    error_message=str(exc),
                )
            )
            session.commit()
        return {"source": source_code, "status": "failed", "error": str(exc)}
    finally:
        session.close()


def sync_all_sources() -> dict:
    """Sync every enabled source. Called by Celery Beat daily."""
    session = get_db_session()
    try:
        sources = session.scalars(select(DataSource).where(DataSource.enabled.is_(True))).all()
        results = {}
        for src in sources:
            results[src.code] = sync_source(src.code)
        return results
    finally:
        session.close()


# Celery task bindings
from app.tasks.celery_app import celery_app  # noqa: E402


@celery_app.task(name="app.tasks.ingestion.sync_source", bind=True, max_retries=3)
def sync_source_task(self, source_code: str) -> dict:
    """Celery wrapper around sync_source."""
    try:
        return sync_source(source_code)
    except Exception as exc:
        from celery.exceptions import Retry

        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries)) from exc


@celery_app.task(name="app.tasks.ingestion.sync_all_sources")
def sync_all_sources_task() -> dict:
    """Celery wrapper around sync_all_sources."""
    return sync_all_sources()
```

- [ ] **Step 6: 实现 tasks/beat_schedule.py**

```python
# backend/app/tasks/beat_schedule.py
"""Beat schedule - imported by celery_app."""
# Already configured in celery_app.py via celery_app.conf.beat_schedule.
# This file is a placeholder for future expansion.
```

- [ ] **Step 7: 运行测试验证通过**

Run: `cd backend && python -m pytest tests/test_task_ingestion.py -v`
Expected: 5 passed

- [ ] **Step 8: Commit**

```bash
git add backend/app/tasks/ backend/tests/test_task_ingestion.py
git commit -m "feat(backend): add celery ingestion task with upsert logic and beat schedule"
```

---

## Task 12: FastAPI 主入口 + 数据库初始化(seeding)

**Files:**
- Modify: `backend/app/main.py`
- Create: `backend/app/api/__init__.py`
- Create: `backend/app/api/deps.py`
- Create: `backend/app/seed.py`

- [ ] **Step 1: 实现 api/__init__.py**

```python
# backend/app/api/__init__.py
"""FastAPI routers."""
```

- [ ] **Step 2: 实现 api/deps.py**

```python
# backend/app/api/deps.py
"""Shared FastAPI dependencies."""
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.auth import decode_access_token
from app.db import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def get_session() -> Session:
    """Same as get_db but typed for direct use."""
    yield from get_db()


SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def require_admin(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    settings: SettingsDep,
) -> str:
    """Validate JWT and return username. Raises 401 on failure."""
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    payload = decode_access_token(token)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    username = payload.get("sub")
    if username != settings.admin_username:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
    return username
```

- [ ] **Step 3: 实现 seed.py(写入三个 DataSource)**

```python
# backend/app/seed.py
"""Seed the database with default DataSource rows."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DataSource

_SOURCES = [
    {
        "code": "fred",
        "name": "FRED (St. Louis Fed)",
        "connector": "app.connectors.fred.FREDConnector",
        "base_url": "https://api.stlouisfed.org",
        "api_key_env": "FRED_API_KEY",
    },
    {
        "code": "akshare",
        "name": "AKShare (China)",
        "connector": "app.connectors.akshare.AKShareConnector",
        "base_url": "",
        "api_key_env": "",
    },
    {
        "code": "yahoo",
        "name": "Yahoo Finance",
        "connector": "app.connectors.yahoo.YahooConnector",
        "base_url": "https://query1.finance.yahoo.com",
        "api_key_env": "",
    },
]


def seed_data_sources(session: Session) -> None:
    """Insert default data sources if missing."""
    for src in _SOURCES:
        existing = session.scalar(select(DataSource).where(DataSource.code == src["code"]))
        if existing is None:
            session.add(DataSource(**src))
    session.commit()
```

- [ ] **Step 4: 实现 main.py**

```python
# backend/app/main.py
"""FastAPI application."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth as auth_api
from app.api import indicators as indicators_api
from app.api import logs as logs_api
from app.api import sources as sources_api
from app.db import get_engine
from app.seed import seed_data_sources
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup hook: run migrations and seed."""
    # Note: In production, run `alembic upgrade head` via entrypoint.
    # For dev convenience, create tables if missing (sqlite only).
    from app.models import Base

    engine = get_engine()
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(engine)
    with Session(engine) as session:
        seed_data_sources(session)
    yield


app = FastAPI(
    title="Marco API",
    description="Macro data collection and analysis platform",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


app.include_router(auth_api.router, prefix="/api/auth", tags=["auth"])
app.include_router(indicators_api.router, prefix="/api/indicators", tags=["indicators"])
app.include_router(sources_api.router, prefix="/api/sources", tags=["sources"])
app.include_router(logs_api.router, prefix="/api/ingestion", tags=["ingestion"])
```

- [ ] **Step 5: 创建空 api 文件占位**

```python
# backend/app/api/auth.py
from fastapi import APIRouter

router = APIRouter()


@router.post("/login")
def login():
    return {"detail": "not implemented yet"}
```

```python
# backend/app/api/indicators.py
from fastapi import APIRouter

router = APIRouter()
```

```python
# backend/app/api/sources.py
from fastapi import APIRouter

router = APIRouter()
```

```python
# backend/app/api/logs.py
from fastapi import APIRouter

router = APIRouter()
```

- [ ] **Step 6: 验证 app 可以加载**

Run: `cd backend && python -c "from app.main import app; print(app.routes[:3])"`
Expected: 输出若干 Route 对象,无错误

- [ ] **Step 7: Commit**

```bash
git add backend/app/main.py backend/app/api/ backend/app/seed.py
git commit -m "feat(backend): add FastAPI app entrypoint with seed data and placeholder routers"
```

---

## Task 13: Auth API(/api/auth/login)

**Files:**
- Modify: `backend/app/api/auth.py`
- Create: `backend/app/schemas/__init__.py`
- Create: `backend/app/schemas/auth.py`
- Create: `backend/tests/test_api_auth.py`

- [ ] **Step 1: 写失败测试**

```python
# backend/tests/test_api_auth.py
"""Tests for /api/auth/login."""
from fastapi.testclient import TestClient


def test_login_success(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "admin")
    monkeypatch.setenv("ADMIN_PASSWORD", "plain-pass")
    # Reimport to pick up env
    from importlib import reload
    from app.config import get_settings
    if hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()
    from app.main import app
    from app.core.security import hash_password

    # The app seeds plain password; need to support both forms for dev convenience.
    # In tests, we'll patch: store hash if not already hashed
    client = TestClient(app)
    r = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "plain-pass"},
    )
    assert r.status_code == 200
    data = r.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_login_wrong_password(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "admin")
    monkeypatch.setenv("ADMIN_PASSWORD", "right-pass")
    from app.config import get_settings
    if hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()
    from app.main import app

    client = TestClient(app)
    r = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert r.status_code == 401


def test_login_unknown_user(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "admin")
    monkeypatch.setenv("ADMIN_PASSWORD", "right-pass")
    from app.config import get_settings
    if hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()
    from app.main import app

    client = TestClient(app)
    r = client.post("/api/auth/login", json={"username": "other", "password": "x"})
    assert r.status_code == 401
```

- [ ] **Step 2: 运行测试验证失败**

Run: `cd backend && python -m pytest tests/test_api_auth.py -v`
Expected: FAIL — login returns 200 with "not implemented" message

- [ ] **Step 3: 实现 schemas/__init__.py 和 schemas/auth.py**

```python
# backend/app/schemas/__init__.py
"""Pydantic schemas."""
```

```python
# backend/app/schemas/auth.py
"""Auth schemas."""
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds
```

- [ ] **Step 4: 实现 api/auth.py**

```python
# backend/app/api/auth.py
"""Authentication endpoints."""
from datetime import timedelta

from fastapi import APIRouter, HTTPException, status

from app.api.deps import SettingsDep
from app.config import get_settings
from app.core.auth import create_access_token
from app.core.security import hash_password, verify_password
from app.schemas.auth import LoginRequest, TokenResponse

router = APIRouter()


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, settings: SettingsDep) -> TokenResponse:
    """Authenticate and return a JWT."""
    # Allow admin password to be either plaintext or pre-hashed (dev convenience)
    stored = settings.admin_password
    ok = body.username == settings.admin_username and (
        verify_password(body.password, stored) or body.password == stored
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )

    expires = timedelta(minutes=settings.jwt_expire_minutes)
    token = create_access_token({"sub": body.username}, expires_delta=expires)
    return TokenResponse(access_token=token, expires_in=int(expires.total_seconds()))
```

- [ ] **Step 5: 运行测试验证通过**

Run: `cd backend && python -m pytest tests/test_api_auth.py -v`
Expected: 3 passed

- [ ] **Step 6: Commit**

```bash
git add backend/app/api/auth.py backend/app/schemas/ backend/tests/test_api_auth.py
git commit -m "feat(backend): implement /api/auth/login with JWT"
```

---

## Task 14: Indicators API

**Files:**
- Modify: `backend/app/api/indicators.py`
- Create: `backend/app/schemas/indicator.py`
- Create: `backend/tests/test_api_indicators.py`

- [ ] **Step 1: 写失败测试**

```python
# backend/tests/test_api_indicators.py
"""Tests for /api/indicators endpoints."""
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.auth import create_access_token
from app.db import get_engine, get_session_factory
from app.models import Base, DataSource, Indicator, SeriesMetadata, TimeSeries
from app.seed import seed_data_sources


@pytest.fixture(scope="module")
def client():
    """Spin up a fresh in-memory app for this module."""
    import os

    os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    from importlib import reload

    # Reset engine singletons
    import app.db

    app.db._engine = None
    app.db._session_factory = None
    from app.config import get_settings

    if hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()

    from app.main import app

    # Create tables and seed
    engine = get_engine()
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        seed_data_sources(s)
        src = s.query(DataSource).first()
        ind = Indicator(code="X", name="Test Indicator", source_id=src.id, frequency="M", category="test", country="US")
        s.add(ind)
        s.commit()
        s.refresh(ind)
        sm = SeriesMetadata(indicator_id=ind.id, source_series_id="X", frequency="M")
        s.add(sm)
        s.commit()
        s.refresh(sm)
        s.add(TimeSeries(series_id=sm.id, timestamp=datetime(2024, 1, 1, tzinfo=UTC), value=Decimal("100.0")))
        s.add(TimeSeries(series_id=sm.id, timestamp=datetime(2024, 2, 1, tzinfo=UTC), value=Decimal("101.5")))
        s.commit()

    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth_headers():
    import os

    os.environ.setdefault("ADMIN_USERNAME", "admin")
    os.environ.setdefault("ADMIN_PASSWORD", "test")
    os.environ.setdefault("JWT_SECRET", "a" * 32)
    token = create_access_token({"sub": "admin"})
    return {"Authorization": f"Bearer {token}"}


def test_list_indicators_unauthenticated(client):
    r = client.get("/api/indicators")
    assert r.status_code == 401


def test_list_indicators(client, auth_headers):
    r = client.get("/api/indicators", headers=auth_headers)
    assert r.status_code == 200
    data = r.json()
    assert "items" in data
    assert any(i["code"] == "X" for i in data["items"])


def test_list_indicators_with_filters(client, auth_headers):
    r = client.get(
        "/api/indicators",
        params={"country": "US", "category": "test"},
        headers=auth_headers,
    )
    assert r.status_code == 200
    items = r.json()["items"]
    assert all(i["country"] == "US" for i in items)


def test_indicator_detail(client, auth_headers):
    r = client.get("/api/indicators/X", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["code"] == "X"


def test_indicator_detail_not_found(client, auth_headers):
    r = client.get("/api/indicators/NOPE", headers=auth_headers)
    assert r.status_code == 404


def test_indicator_series(client, auth_headers):
    r = client.get(
        "/api/indicators/X/series",
        params={"start": "2024-01-01", "end": "2024-02-28"},
        headers=auth_headers,
    )
    assert r.status_code == 200
    data = r.json()
    assert data["code"] == "X"
    assert len(data["observations"]) == 2
    assert data["observations"][0]["value"] == 100.0
```

- [ ] **Step 2: 实现 schemas/indicator.py**

```python
# backend/app/schemas/indicator.py
"""Indicator schemas."""
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel


class IndicatorOut(BaseModel):
    id: int
    code: str
    name: str
    source_id: int
    frequency: str
    unit: str | None = None
    category: str | None = None
    country: str | None = None
    description: str | None = None
    tags: dict[str, Any] | None = None
    first_observed: date | None = None
    last_observed: date | None = None

    model_config = {"from_attributes": True}


class IndicatorListResponse(BaseModel):
    items: list[IndicatorOut]
    total: int
    page: int
    page_size: int


class ObservationOut(BaseModel):
    timestamp: datetime
    value: Decimal | None


class SeriesResponse(BaseModel):
    code: str
    observations: list[ObservationOut]
```

- [ ] **Step 3: 实现 api/indicators.py**

```python
# backend/app/api/indicators.py
"""Indicator endpoints."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select

from app.api.deps import SessionDep, require_admin
from app.models import Indicator, SeriesMetadata, TimeSeries
from app.schemas.indicator import (
    IndicatorListResponse,
    IndicatorOut,
    ObservationOut,
    SeriesResponse,
)

router = APIRouter()


@router.get("", response_model=IndicatorListResponse)
def list_indicators(
    session: SessionDep,
    _user: str = Depends(require_admin),
    country: str | None = None,
    category: str | None = None,
    source_id: int | None = None,
    frequency: str | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
) -> IndicatorListResponse:
    """List indicators with optional filters and pagination."""
    stmt = select(Indicator)
    count_stmt = select(func.count()).select_from(Indicator)
    if country:
        stmt = stmt.where(Indicator.country == country)
        count_stmt = count_stmt.where(Indicator.country == country)
    if category:
        stmt = stmt.where(Indicator.category == category)
        count_stmt = count_stmt.where(Indicator.category == category)
    if source_id:
        stmt = stmt.where(Indicator.source_id == source_id)
        count_stmt = count_stmt.where(Indicator.source_id == source_id)
    if frequency:
        stmt = stmt.where(Indicator.frequency == frequency)
        count_stmt = count_stmt.where(Indicator.frequency == frequency)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(Indicator.name.ilike(like) | Indicator.code.ilike(like))
        count_stmt = count_stmt.where(Indicator.name.ilike(like) | Indicator.code.ilike(like))

    total = session.execute(count_stmt).scalar_one()
    stmt = stmt.order_by(Indicator.code).offset((page - 1) * page_size).limit(page_size)
    rows = session.execute(stmt).scalars().all()
    return IndicatorListResponse(
        items=[IndicatorOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{code}", response_model=IndicatorOut)
def get_indicator(
    code: str,
    session: SessionDep,
    _user: str = Depends(require_admin),
) -> IndicatorOut:
    ind = session.scalar(select(Indicator).where(Indicator.code == code))
    if ind is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    return IndicatorOut.model_validate(ind)


@router.get("/{code}/series", response_model=SeriesResponse)
def get_indicator_series(
    code: str,
    session: SessionDep,
    _user: str = Depends(require_admin),
    start: date | None = None,
    end: date | None = None,
) -> SeriesResponse:
    ind = session.scalar(select(Indicator).where(Indicator.code == code))
    if ind is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    stmt = (
        select(TimeSeries)
        .join(SeriesMetadata, TimeSeries.series_id == SeriesMetadata.id)
        .where(SeriesMetadata.indicator_id == ind.id)
        .order_by(TimeSeries.timestamp)
    )
    if start:
        stmt = stmt.where(TimeSeries.timestamp >= start)
    if end:
        stmt = stmt.where(TimeSeries.timestamp <= end)
    rows = session.execute(stmt).scalars().all()
    return SeriesResponse(
        code=code,
        observations=[ObservationOut(timestamp=r.timestamp, value=r.value) for r in rows],
    )
```

- [ ] **Step 4: 运行测试验证通过**

Run: `cd backend && python -m pytest tests/test_api_indicators.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/indicators.py backend/app/schemas/indicator.py backend/tests/test_api_indicators.py
git commit -m "feat(backend): implement indicators API with filters and series query"
```

---

## Task 15: Sources + Logs API + 手动同步触发

**Files:**
- Modify: `backend/app/api/sources.py`
- Modify: `backend/app/api/logs.py`
- Create: `backend/app/schemas/source.py`
- Create: `backend/app/schemas/log.py`
- Create: `backend/tests/test_api_sources.py`
- Create: `backend/tests/test_api_logs.py`

- [ ] **Step 1: 实现 schemas/source.py**

```python
# backend/app/schemas/source.py
"""Source schemas."""
from datetime import datetime

from pydantic import BaseModel


class SourceOut(BaseModel):
    id: int
    code: str
    name: str
    enabled: bool
    connector: str
    last_run_at: datetime | None = None
    last_status: str | None = None
    records_total: int | None = None

    model_config = {"from_attributes": True}


class SyncResponse(BaseModel):
    source: str
    status: str
    records: int = 0
    error: str | None = None
```

- [ ] **Step 2: 实现 schemas/log.py**

```python
# backend/app/schemas/log.py
"""Log schemas."""
from datetime import datetime

from pydantic import BaseModel


class LogOut(BaseModel):
    id: int
    source_id: int
    series_id: int | None = None
    started_at: datetime
    finished_at: datetime | None = None
    status: str
    records_fetched: int
    error_message: str | None = None

    model_config = {"from_attributes": True}


class LogListResponse(BaseModel):
    items: list[LogOut]
    total: int
    page: int
    page_size: int
```

- [ ] **Step 3: 实现 api/sources.py**

```python
# backend/app/api/sources.py
"""Sources endpoints."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select

from app.api.deps import SessionDep, require_admin
from app.models import DataSource, Indicator, IngestionLog, SeriesMetadata, TimeSeries
from app.schemas.source import SourceOut, SyncResponse
from app.tasks.ingestion import sync_source

router = APIRouter()


@router.get("", response_model=list[SourceOut])
def list_sources(
    session: SessionDep,
    _user: str = Depends(require_admin),
) -> list[SourceOut]:
    """List all sources with last-run status and record count."""
    sources = session.execute(select(DataSource).order_by(DataSource.code)).scalars().all()
    out: list[SourceOut] = []
    for src in sources:
        # last source-level log
        last = session.scalar(
            select(IngestionLog)
            .where(IngestionLog.source_id == src.id, IngestionLog.series_id.is_(None))
            .order_by(IngestionLog.started_at.desc())
            .limit(1)
        )
        # total time_series rows via indicator -> series_metadata join
        total = session.scalar(
            select(func.count())
            .select_from(TimeSeries)
            .join(SeriesMetadata, TimeSeries.series_id == SeriesMetadata.id)
            .join(Indicator, SeriesMetadata.indicator_id == Indicator.id)
            .where(Indicator.source_id == src.id)
        ) or 0
        out.append(
            SourceOut(
                id=src.id,
                code=src.code,
                name=src.name,
                enabled=src.enabled,
                connector=src.connector,
                last_run_at=last.started_at if last else None,
                last_status=last.status if last else None,
                records_total=total,
            )
        )
    return out


@router.post("/{code}/sync", response_model=SyncResponse)
def trigger_sync(
    code: str,
    session: SessionDep,
    _user: str = Depends(require_admin),
) -> SyncResponse:
    """Trigger immediate sync for a source. Runs synchronously for simplicity in Phase 1."""
    src = session.scalar(select(DataSource).where(DataSource.code == code))
    if src is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    if not src.enabled:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Source disabled")

    # Run inline (Phase 1). Future: enqueue Celery task.
    result = sync_source(code)
    return SyncResponse(**result)
```

- [ ] **Step 4: 实现 api/logs.py**

```python
# backend/app/api/logs.py
"""Ingestion log endpoints."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.api.deps import SessionDep, require_admin
from app.models import IngestionLog
from app.schemas.log import LogListResponse, LogOut

router = APIRouter()


@router.get("/logs", response_model=LogListResponse)
def list_logs(
    session: SessionDep,
    _user: str = Depends(require_admin),
    source_id: int | None = None,
    status_filter: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
) -> LogListResponse:
    stmt = select(IngestionLog)
    count_stmt = select(func.count()).select_from(IngestionLog)
    if source_id:
        stmt = stmt.where(IngestionLog.source_id == source_id)
        count_stmt = count_stmt.where(IngestionLog.source_id == source_id)
    if status_filter:
        stmt = stmt.where(IngestionLog.status == status_filter)
        count_stmt = count_stmt.where(IngestionLog.status == status_filter)

    total = session.execute(count_stmt).scalar_one()
    stmt = stmt.order_by(IngestionLog.started_at.desc()).offset((page - 1) * page_size).limit(page_size)
    rows = session.execute(stmt).scalars().all()
    return LogListResponse(
        items=[LogOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
```

- [ ] **Step 5: 写测试**

```python
# backend/tests/test_api_sources.py
"""Tests for /api/sources."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.auth import create_access_token
from app.db import get_engine
from app.models import Base
from app.seed import seed_data_sources


@pytest.fixture(scope="module")
def client():
    import os

    os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    import app.db

    app.db._engine = None
    app.db._session_factory = None
    from app.config import get_settings

    if hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()

    from app.main import app

    engine = get_engine()
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        seed_data_sources(s)

    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth_headers():
    import os

    os.environ.setdefault("JWT_SECRET", "a" * 32)
    os.environ.setdefault("ADMIN_USERNAME", "admin")
    os.environ.setdefault("ADMIN_PASSWORD", "test")
    token = create_access_token({"sub": "admin"})
    return {"Authorization": f"Bearer {token}"}


def test_list_sources(client, auth_headers):
    r = client.get("/api/sources", headers=auth_headers)
    assert r.status_code == 200
    codes = {s["code"] for s in r.json()}
    assert {"fred", "akshare", "yahoo"}.issubset(codes)


def test_list_sources_requires_auth(client):
    r = client.get("/api/sources")
    assert r.status_code == 401


def test_trigger_sync_unknown_returns_404(client, auth_headers):
    r = client.post("/api/sources/nope/sync", headers=auth_headers)
    assert r.status_code == 404
```

```python
# backend/tests/test_api_logs.py
"""Tests for /api/ingestion/logs."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.auth import create_access_token
from app.db import get_engine
from app.models import Base, DataSource, IngestionLog
from app.seed import seed_data_sources


@pytest.fixture(scope="module")
def client():
    import os
    from datetime import UTC, datetime

    os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    import app.db

    app.db._engine = None
    app.db._session_factory = None
    from app.config import get_settings

    if hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()

    from app.main import app

    engine = get_engine()
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        seed_data_sources(s)
        src = s.query(DataSource).first()
        s.add(
            IngestionLog(
                source_id=src.id,
                started_at=datetime(2024, 1, 1, tzinfo=UTC),
                finished_at=datetime(2024, 1, 1, tzinfo=UTC),
                status="success",
                records_fetched=42,
            )
        )
        s.commit()

    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth_headers():
    import os

    os.environ.setdefault("JWT_SECRET", "a" * 32)
    os.environ.setdefault("ADMIN_USERNAME", "admin")
    os.environ.setdefault("ADMIN_PASSWORD", "test")
    token = create_access_token({"sub": "admin"})
    return {"Authorization": f"Bearer {token}"}


def test_list_logs(client, auth_headers):
    r = client.get("/api/ingestion/logs", headers=auth_headers)
    assert r.status_code == 200
    data = r.json()
    assert data["total"] >= 1
    assert data["items"][0]["records_fetched"] == 42


def test_list_logs_requires_auth(client):
    r = client.get("/api/ingestion/logs")
    assert r.status_code == 401
```

- [ ] **Step 6: 运行测试验证通过**

Run: `cd backend && python -m pytest tests/test_api_sources.py tests/test_api_logs.py -v`
Expected: 5 passed

- [ ] **Step 7: Commit**

```bash
git add backend/app/api/sources.py backend/app/api/logs.py backend/app/schemas/source.py backend/app/schemas/log.py backend/tests/test_api_sources.py backend/tests/test_api_logs.py
git commit -m "feat(backend): implement sources and ingestion log endpoints with manual sync trigger"
```

---

## Task 16: 后端集成测试 + 全测试运行

**Files:**
- Modify: `backend/tests/conftest.py`
- Create: `backend/tests/test_integration.py`

- [ ] **Step 1: 增强 conftest.py**

```python
# backend/tests/conftest.py
"""Pytest fixtures."""
import os

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("JWT_SECRET", "a" * 32)
os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-pass")
os.environ.setdefault("FRED_API_KEY", "test-key")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

import pytest


@pytest.fixture(autouse=True)
def _reset_db_engine():
    """Reset DB engine singletons between tests for isolation."""
    import app.db

    app.db._engine = None
    app.db._session_factory = None
    yield
    app.db._engine = None
    app.db._session_factory = None


@pytest.fixture
def app_config():
    from app.config import get_settings

    if hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()
    return get_settings()
```

- [ ] **Step 2: 写集成测试(覆盖完整 ingestion 流程)**

```python
# backend/tests/test_integration.py
"""End-to-end integration tests using mocked connectors."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.connectors.base import BaseConnector, IndicatorDef, Observation
from app.models import Base, DataSource, Indicator, IngestionLog, SeriesMetadata, TimeSeries
from app.seed import seed_data_sources
from app.tasks.ingestion import sync_source


@pytest.fixture
def fresh_db(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    import app.db

    app.db._engine = None
    app.db._session_factory = None
    engine = app.db.get_engine()
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        seed_data_sources(s)
        yield s


def test_full_ingestion_flow_with_mocked_connector(fresh_db, monkeypatch):
    """Run sync_source with a stubbed connector and verify DB state."""
    from datetime import UTC, datetime
    from decimal import Decimal

    class StubConnector(BaseConnector):
        source_code = "akshare"

        def list_indicators(self):
            return [IndicatorDef("STUB", "STUB", "Stub Indicator", "M", "index", "test", "CN")]

        def fetch_series(self, series_id, start=None, end=None):
            return [
                Observation(series_id, datetime(2024, 1, 1, tzinfo=UTC), Decimal("1.0")),
                Observation(series_id, datetime(2024, 2, 1, tzinfo=UTC), Decimal("2.0")),
            ]

    # Patch DB session getter so ingestion uses our test session
    monkeypatch.setattr("app.tasks.ingestion.get_db_session", lambda: _CtxSession(fresh_db))
    monkeypatch.setattr(
        "app.tasks.ingestion.get_connector_class",
        lambda path: StubConnector,
    )

    result = sync_source("akshare")
    assert result["status"] == "success"

    indicators = fresh_db.query(Indicator).all()
    assert any(i.code == "STUB" for i in indicators)

    ts_rows = fresh_db.query(TimeSeries).all()
    assert len(ts_rows) == 2

    logs = fresh_db.query(IngestionLog).filter_by(status="success").all()
    assert len(logs) >= 2  # source-level + series-level


class _CtxSession:
    """Context manager wrapping an existing Session for use as get_db_session return."""

    def __init__(self, session: Session):
        self._session = session

    def __call__(self):
        return self

    def __enter__(self):
        return self._session

    def __exit__(self, *a):
        return False

    def close(self):
        pass  # owned by fixture
```

- [ ] **Step 3: 运行全测试套件**

Run: `cd backend && python -m pytest -v --tb=short`
Expected: 所有测试 PASS,覆盖率 ≥70%

- [ ] **Step 4: 跑覆盖率**

Run: `cd backend && python -m pytest --cov=app --cov-report=term-missing -q`
Expected: app 包覆盖率 ≥70%(目标 80%,Phase 1 接受 70%+)

- [ ] **Step 5: Commit**

```bash
git add backend/tests/conftest.py backend/tests/test_integration.py
git commit -m "test(backend): add end-to-end integration test and shared fixtures"
```

---

## Task 17: 前端脚手架(Vite + React + TS + Tailwind)

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/vite.config.ts`
- Create: `frontend/tsconfig.json`
- Create: `frontend/tsconfig.node.json`
- Create: `frontend/tailwind.config.ts`
- Create: `frontend/postcss.config.js`
- Create: `frontend/index.html`
- Create: `frontend/src/main.tsx`
- Create: `frontend/src/App.tsx`
- Create: `frontend/src/index.css`
- Create: `frontend/src/lib/utils.ts`
- Create: `frontend/.dockerignore`

- [ ] **Step 1: 创建 frontend/package.json**

```json
{
  "name": "marco-frontend",
  "version": "0.1.0",
  "private": true,
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc -b && vite build",
    "preview": "vite preview",
    "lint": "eslint . --ext ts,tsx",
    "typecheck": "tsc --noEmit"
  },
  "dependencies": {
    "react": "^18.3.1",
    "react-dom": "^18.3.1",
    "react-router-dom": "^6.26.2",
    "@tanstack/react-query": "^5.59.0",
    "@tanstack/react-table": "^8.20.5",
    "zustand": "^4.5.5",
    "axios": "^1.7.7",
    "echarts": "^5.5.1",
    "echarts-for-react": "^3.0.2",
    "date-fns": "^4.1.0",
    "clsx": "^2.1.1",
    "tailwind-merge": "^2.5.3",
    "lucide-react": "^0.446.0",
    "class-variance-authority": "^0.7.0"
  },
  "devDependencies": {
    "@types/react": "^18.3.10",
    "@types/react-dom": "^18.3.0",
    "@vitejs/plugin-react": "^4.3.2",
    "typescript": "^5.6.2",
    "vite": "^5.4.8",
    "tailwindcss": "^3.4.13",
    "postcss": "^8.4.47",
    "autoprefixer": "^10.4.20",
    "eslint": "^9.11.1",
    "@typescript-eslint/eslint-plugin": "^8.8.0",
    "@typescript-eslint/parser": "^8.8.0"
  }
}
```

- [ ] **Step 2: 创建 vite.config.ts**

```typescript
// frontend/vite.config.ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
```

- [ ] **Step 3: 创建 tsconfig.json**

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "useDefineForClassFields": true,
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "skipLibCheck": true,
    "moduleResolution": "bundler",
    "allowImportingTsExtensions": true,
    "resolveJsonModule": true,
    "isolatedModules": true,
    "moduleDetection": "force",
    "noEmit": true,
    "jsx": "react-jsx",
    "strict": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noFallthroughCasesInSwitch": true,
    "baseUrl": ".",
    "paths": { "@/*": ["./src/*"] }
  },
  "include": ["src"],
  "references": [{ "path": "./tsconfig.node.json" }]
}
```

- [ ] **Step 4: 创建 tsconfig.node.json**

```json
{
  "compilerOptions": {
    "composite": true,
    "skipLibCheck": true,
    "module": "ESNext",
    "moduleResolution": "bundler",
    "allowSyntheticDefaultImports": true,
    "strict": true
  },
  "include": ["vite.config.ts"]
}
```

- [ ] **Step 5: 创建 tailwind.config.ts**

```typescript
// frontend/tailwind.config.ts
import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
        primary: {
          DEFAULT: "hsl(var(--primary))",
          foreground: "hsl(var(--primary-foreground))",
        },
        muted: {
          DEFAULT: "hsl(var(--muted))",
          foreground: "hsl(var(--muted-foreground))",
        },
        border: "hsl(var(--border))",
      },
    },
  },
  plugins: [],
} satisfies Config;
```

- [ ] **Step 6: 创建 postcss.config.js**

```javascript
// frontend/postcss.config.js
export default {
  plugins: {
    tailwindcss: {},
    autoprefixer: {},
  },
};
```

- [ ] **Step 7: 创建 src/index.css**

```css
/* frontend/src/index.css */
@tailwind base;
@tailwind components;
@tailwind utilities;

:root {
  --background: 0 0% 100%;
  --foreground: 222.2 84% 4.9%;
  --primary: 222.2 47.4% 11.2%;
  --primary-foreground: 210 40% 98%;
  --muted: 210 40% 96.1%;
  --muted-foreground: 215.4 16.3% 46.9%;
  --border: 214.3 31.8% 91.4%;
}

.dark {
  --background: 222.2 84% 4.9%;
  --foreground: 210 40% 98%;
  --primary: 210 40% 98%;
  --primary-foreground: 222.2 47.4% 11.2%;
  --muted: 217.2 32.6% 17.5%;
  --muted-foreground: 215 20.2% 65.1%;
  --border: 217.2 32.6% 17.5%;
}

html, body, #root {
  height: 100%;
}

body {
  @apply bg-background text-foreground antialiased;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue",
    Arial, "PingFang SC", "Microsoft YaHei", sans-serif;
}
```

- [ ] **Step 8: 创建 index.html**

```html
<!-- frontend/index.html -->
<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Marco — 宏观数据</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

- [ ] **Step 9: 创建 src/lib/utils.ts**

```typescript
// frontend/src/lib/utils.ts
import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

export function formatNumber(n: number | null | undefined, digits = 2): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return n.toLocaleString("en-US", { maximumFractionDigits: digits });
}

export function formatDate(iso: string): string {
  const d = new Date(iso);
  return d.toISOString().split("T")[0];
}
```

- [ ] **Step 10: 创建 src/main.tsx**

```typescript
// frontend/src/main.tsx
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import "./index.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 60_000, retry: 1, refetchOnWindowFocus: false },
  },
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>
);
```

- [ ] **Step 11: 创建 src/App.tsx(最小可运行版本)**

```typescript
// frontend/src/App.tsx
export default function App() {
  return (
    <div className="p-8">
      <h1 className="text-2xl font-bold">Marco</h1>
      <p className="text-muted-foreground">Phase 1 scaffolding</p>
    </div>
  );
}
```

- [ ] **Step 12: 创建 .dockerignore**

```
node_modules
dist
.vite
```

- [ ] **Step 13: 安装依赖并启动开发服务器验证**

Run: `cd frontend && npm install`
Expected: 安装无致命错误

Run: `cd frontend && npm run build`
Expected: 构建成功(可能 small TypeScript warnings)

- [ ] **Step 14: Commit**

```bash
git add frontend/
git commit -m "feat(frontend): scaffold Vite+React+TS+Tailwind project"
```

---

## Task 18: Layout + Sidebar + Router

**Files:**
- Modify: `frontend/src/App.tsx`
- Create: `frontend/src/components/Layout.tsx`
- Create: `frontend/src/components/Sidebar.tsx`
- Create: `frontend/src/pages/Dashboard.tsx`
- Create: `frontend/src/pages/Indicators.tsx`
- Create: `frontend/src/pages/IndicatorDetail.tsx`
- Create: `frontend/src/pages/Sources.tsx`
- Create: `frontend/src/pages/Logs.tsx`
- Create: `frontend/src/pages/Login.tsx`

- [ ] **Step 1: 创建 Sidebar.tsx**

```typescript
// frontend/src/components/Sidebar.tsx
import { Link, useLocation } from "react-router-dom";
import { Activity, Database, LayoutDashboard, LineChart, ScrollText } from "lucide-react";
import { cn } from "@/lib/utils";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/indicators", label: "指标", icon: LineChart },
  { to: "/sources", label: "数据源", icon: Database },
  { to: "/logs", label: "任务日志", icon: ScrollText },
];

export function Sidebar() {
  const loc = useLocation();
  return (
    <aside className="w-56 border-r border-border bg-muted/30 h-screen p-4 flex flex-col gap-1">
      <div className="flex items-center gap-2 px-2 mb-6">
        <Activity className="w-6 h-6 text-primary" />
        <span className="font-semibold text-lg">Marco</span>
      </div>
      {NAV.map((n) => {
        const Icon = n.icon;
        const active = loc.pathname === n.to || loc.pathname.startsWith(n.to + "/");
        return (
          <Link
            key={n.to}
            to={n.to}
            className={cn(
              "flex items-center gap-3 px-3 py-2 rounded-md text-sm transition-colors",
              active ? "bg-primary text-primary-foreground" : "hover:bg-muted"
            )}
          >
            <Icon className="w-4 h-4" />
            {n.label}
          </Link>
        );
      })}
      <div className="mt-auto text-xs text-muted-foreground px-2">v0.1.0</div>
    </aside>
  );
}
```

- [ ] **Step 2: 创建 Layout.tsx**

```typescript
// frontend/src/components/Layout.tsx
import { Outlet } from "react-router-dom";
import { Sidebar } from "./Sidebar";

export function Layout() {
  return (
    <div className="flex h-screen">
      <Sidebar />
      <main className="flex-1 overflow-auto p-6">
        <Outlet />
      </main>
    </div>
  );
}
```

- [ ] **Step 3: 创建占位 pages**

```typescript
// frontend/src/pages/Dashboard.tsx
export default function Dashboard() {
  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">仪表盘</h1>
      <p className="text-muted-foreground">系统概况、最近同步、最近错误等(占位)</p>
    </div>
  );
}
```

```typescript
// frontend/src/pages/Indicators.tsx
export default function Indicators() {
  return <h1 className="text-2xl font-bold">指标列表(Task 19 实现)</h1>;
}
```

```typescript
// frontend/src/pages/IndicatorDetail.tsx
export default function IndicatorDetail() {
  return <h1 className="text-2xl font-bold">指标详情(Task 20 实现)</h1>;
}
```

```typescript
// frontend/src/pages/Sources.tsx
export default function Sources() {
  return <h1 className="text-2xl font-bold">数据源(Task 21 实现)</h1>;
}
```

```typescript
// frontend/src/pages/Logs.tsx
export default function Logs() {
  return <h1 className="text-2xl font-bold">任务日志(Task 22 实现)</h1>;
}
```

```typescript
// frontend/src/pages/Login.tsx
export default function Login() {
  return <h1 className="text-2xl font-bold">登录(Task 18 后续)</h1>;
}
```

- [ ] **Step 4: 改写 App.tsx**

```typescript
// frontend/src/App.tsx
import { Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "@/components/Layout";
import Dashboard from "@/pages/Dashboard";
import Indicators from "@/pages/Indicators";
import IndicatorDetail from "@/pages/IndicatorDetail";
import Sources from "@/pages/Sources";
import Logs from "@/pages/Logs";
import Login from "@/pages/Login";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<Layout />}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/indicators" element={<Indicators />} />
        <Route path="/indicators/:code" element={<IndicatorDetail />} />
        <Route path="/sources" element={<Sources />} />
        <Route path="/logs" element={<Logs />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
```

- [ ] **Step 5: 启动验证页面可访问**

Run: `cd frontend && npm run dev &` then `curl -s http://localhost:5173/ | head -5`
Expected: HTML 含 `<div id="root">` 等

- [ ] **Step 6: Commit**

```bash
git add frontend/src/
git commit -m "feat(frontend): add layout with sidebar navigation and route placeholders"
```

---

## Task 19: API 客户端 + Auth Store + Login 页

**Files:**
- Create: `frontend/src/types/api.ts`
- Create: `frontend/src/api/client.ts`
- Create: `frontend/src/api/auth.ts`
- Create: `frontend/src/api/indicators.ts`
- Create: `frontend/src/api/sources.ts`
- Create: `frontend/src/stores/auth.ts`
- Modify: `frontend/src/pages/Login.tsx`
- Modify: `frontend/src/App.tsx`

- [ ] **Step 1: 创建 types/api.ts**

```typescript
// frontend/src/types/api.ts
export interface Indicator {
  id: number;
  code: string;
  name: string;
  source_id: number;
  frequency: string;
  unit: string | null;
  category: string | null;
  country: string | null;
  description: string | null;
  tags: Record<string, unknown> | null;
  first_observed: string | null;
  last_observed: string | null;
}

export interface IndicatorListResponse {
  items: Indicator[];
  total: number;
  page: number;
  page_size: number;
}

export interface Observation {
  timestamp: string;
  value: number | null;
}

export interface SeriesResponse {
  code: string;
  observations: Observation[];
}

export interface Source {
  id: number;
  code: string;
  name: string;
  enabled: boolean;
  connector: string;
  last_run_at: string | null;
  last_status: string | null;
  records_total: number | null;
}

export interface LogEntry {
  id: number;
  source_id: number;
  series_id: number | null;
  started_at: string;
  finished_at: string | null;
  status: string;
  records_fetched: number;
  error_message: string | null;
}

export interface LogListResponse {
  items: LogEntry[];
  total: number;
  page: number;
  page_size: number;
}

export interface SyncResponse {
  source: string;
  status: string;
  records: number;
  error?: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}
```

- [ ] **Step 2: 创建 api/client.ts**

```typescript
// frontend/src/api/client.ts
import axios, { type AxiosInstance } from "axios";

export const BASE_URL = "/api";

export const apiClient: AxiosInstance = axios.create({
  baseURL: BASE_URL,
  headers: { "Content-Type": "application/json" },
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem("marco_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err.response?.status === 401) {
      localStorage.removeItem("marco_token");
      if (window.location.pathname !== "/login") {
        window.location.href = "/login";
      }
    }
    return Promise.reject(err);
  }
);
```

- [ ] **Step 3: 创建 api/auth.ts**

```typescript
// frontend/src/api/auth.ts
import { apiClient } from "./client";
import type { TokenResponse } from "@/types/api";

export async function login(username: string, password: string): Promise<TokenResponse> {
  const r = await apiClient.post<TokenResponse>("/auth/login", { username, password });
  return r.data;
}

export async function checkHealth(): Promise<boolean> {
  try {
    const r = await apiClient.get("/health");
    return r.data?.status === "ok";
  } catch {
    return false;
  }
}
```

- [ ] **Step 4: 创建 api/indicators.ts**

```typescript
// frontend/src/api/indicators.ts
import { apiClient } from "./client";
import type { IndicatorListResponse, SeriesResponse } from "@/types/api";

export interface IndicatorFilter {
  country?: string;
  category?: string;
  source_id?: number;
  frequency?: string;
  q?: string;
  page?: number;
  page_size?: number;
}

export async function listIndicators(filter: IndicatorFilter = {}): Promise<IndicatorListResponse> {
  const r = await apiClient.get<IndicatorListResponse>("/indicators", { params: filter });
  return r.data;
}

export async function getIndicator(code: string) {
  const r = await apiClient.get(`/indicators/${code}`);
  return r.data;
}

export async function getIndicatorSeries(
  code: string,
  opts: { start?: string; end?: string } = {}
): Promise<SeriesResponse> {
  const r = await apiClient.get<SeriesResponse>(`/indicators/${code}/series`, { params: opts });
  return r.data;
}
```

- [ ] **Step 5: 创建 api/sources.ts**

```typescript
// frontend/src/api/sources.ts
import { apiClient } from "./client";
import type { LogListResponse, Source, SyncResponse } from "@/types/api";

export async function listSources(): Promise<Source[]> {
  const r = await apiClient.get<Source[]>("/sources");
  return r.data;
}

export async function triggerSync(code: string): Promise<SyncResponse> {
  const r = await apiClient.post<SyncResponse>(`/sources/${code}/sync`);
  return r.data;
}

export async function listLogs(params: {
  source_id?: number;
  status_filter?: string;
  page?: number;
  page_size?: number;
} = {}): Promise<LogListResponse> {
  const r = await apiClient.get<LogListResponse>("/ingestion/logs", { params });
  return r.data;
}
```

- [ ] **Step 6: 创建 stores/auth.ts**

```typescript
// frontend/src/stores/auth.ts
import { create } from "zustand";

interface AuthState {
  token: string | null;
  username: string | null;
  setAuth: (token: string) => void;
  logout: () => void;
  isAuthenticated: () => boolean;
}

export const useAuth = create<AuthState>((set, get) => ({
  token: localStorage.getItem("marco_token"),
  username: localStorage.getItem("marco_username"),
  setAuth: (token: string) => {
    localStorage.setItem("marco_token", token);
    set({ token });
  },
  logout: () => {
    localStorage.removeItem("marco_token");
    localStorage.removeItem("marco_username");
    set({ token: null, username: null });
  },
  isAuthenticated: () => get().token !== null,
}));
```

- [ ] **Step 7: 实现 Login 页**

```typescript
// frontend/src/pages/Login.tsx
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { login } from "@/api/auth";
import { useAuth } from "@/stores/auth";

export default function Login() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();
  const setAuth = useAuth((s) => s.setAuth);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const r = await login(username, password);
      localStorage.setItem("marco_username", username);
      setAuth(r.access_token);
      navigate("/");
    } catch (err: unknown) {
      const e = err as { response?: { status?: number } };
      if (e.response?.status === 401) {
        setError("用户名或密码错误");
      } else {
        setError("登录失败,请检查后端是否运行");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-muted/30">
      <form
        onSubmit={onSubmit}
        className="bg-background border border-border rounded-lg p-8 w-96 shadow-sm"
      >
        <h1 className="text-2xl font-bold mb-6 text-center">Marco 登录</h1>
        {error && (
          <div className="mb-4 text-sm text-red-600 bg-red-50 border border-red-200 rounded p-2">
            {error}
          </div>
        )}
        <label className="block text-sm mb-1">用户名</label>
        <input
          className="w-full mb-4 px-3 py-2 border border-border rounded text-sm"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          autoFocus
        />
        <label className="block text-sm mb-1">密码</label>
        <input
          type="password"
          className="w-full mb-6 px-3 py-2 border border-border rounded text-sm"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <button
          type="submit"
          disabled={loading}
          className="w-full bg-primary text-primary-foreground rounded py-2 text-sm disabled:opacity-50"
        >
          {loading ? "登录中..." : "登录"}
        </button>
      </form>
    </div>
  );
}
```

- [ ] **Step 8: 验证 typecheck**

Run: `cd frontend && npm run typecheck`
Expected: 无错误

- [ ] **Step 9: Commit**

```bash
git add frontend/src/
git commit -m "feat(frontend): add api client, auth store, and login page"
```

---

## Task 20: 指标列表页

**Files:**
- Modify: `frontend/src/pages/Indicators.tsx`

- [ ] **Step 1: 实现 Indicators.tsx**

```typescript
// frontend/src/pages/Indicators.tsx
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { listIndicators, type IndicatorFilter } from "@/api/indicators";
import { cn } from "@/lib/utils";

const COUNTRY_OPTIONS = [
  { value: "", label: "全部国家" },
  { value: "US", label: "美国" },
  { value: "CN", label: "中国" },
  { value: "JP", label: "日本" },
  { value: "DE", label: "德国" },
  { value: "GB", label: "英国" },
  { value: "EU", label: "欧盟" },
];

const CATEGORY_OPTIONS = [
  { value: "", label: "全部类别" },
  { value: "rates", label: "利率" },
  { value: "yields", label: "国债收益率" },
  { value: "inflation", label: "通胀" },
  { value: "gdp", label: "GDP" },
  { value: "employment", label: "就业" },
  { value: "equity_index", label: "股指" },
  { value: "fx", label: "汇率" },
  { value: "commodity", label: "商品" },
  { value: "balance_sheet", label: "央行资产负债表" },
];

export default function Indicators() {
  const [filter, setFilter] = useState<IndicatorFilter>({ page: 1, page_size: 50 });
  const { data, isLoading } = useQuery({
    queryKey: ["indicators", filter],
    queryFn: () => listIndicators(filter),
  });

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">指标</h1>

      <div className="flex flex-wrap gap-3 mb-4">
        <input
          placeholder="搜索代码或名称..."
          className="px-3 py-1.5 border border-border rounded text-sm flex-1 min-w-48"
          value={filter.q ?? ""}
          onChange={(e) => setFilter((f) => ({ ...f, q: e.target.value, page: 1 }))}
        />
        <select
          className="px-3 py-1.5 border border-border rounded text-sm"
          value={filter.country ?? ""}
          onChange={(e) => setFilter((f) => ({ ...f, country: e.target.value || undefined, page: 1 }))}
        >
          {COUNTRY_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        <select
          className="px-3 py-1.5 border border-border rounded text-sm"
          value={filter.category ?? ""}
          onChange={(e) => setFilter((f) => ({ ...f, category: e.target.value || undefined, page: 1 }))}
        >
          {CATEGORY_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </div>

      {isLoading && <p className="text-muted-foreground">加载中...</p>}
      {data && (
        <>
          <p className="text-sm text-muted-foreground mb-2">
            共 {data.total} 个指标,第 {data.page} / {Math.ceil(data.total / data.page_size)} 页
          </p>
          <div className="border border-border rounded overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-muted/50 text-muted-foreground">
                <tr>
                  <th className="text-left px-3 py-2">代码</th>
                  <th className="text-left px-3 py-2">名称</th>
                  <th className="text-left px-3 py-2">国家</th>
                  <th className="text-left px-3 py-2">类别</th>
                  <th className="text-left px-3 py-2">频率</th>
                  <th className="text-left px-3 py-2">单位</th>
                  <th className="text-left px-3 py-2">最新数据</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((ind) => (
                  <tr key={ind.code} className="border-t border-border hover:bg-muted/30">
                    <td className="px-3 py-2 font-mono text-xs">
                      <Link to={`/indicators/${ind.code}`} className="text-primary underline">
                        {ind.code}
                      </Link>
                    </td>
                    <td className="px-3 py-2">{ind.name}</td>
                    <td className="px-3 py-2">{ind.country ?? "—"}</td>
                    <td className="px-3 py-2">{ind.category ?? "—"}</td>
                    <td className="px-3 py-2">{ind.frequency}</td>
                    <td className="px-3 py-2">{ind.unit ?? "—"}</td>
                    <td className="px-3 py-2 text-xs text-muted-foreground">
                      {ind.last_observed ?? "—"}
                    </td>
                  </tr>
                ))}
                {data.items.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-3 py-8 text-center text-muted-foreground">
                      没有匹配的指标
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="flex gap-2 mt-4 justify-center">
            <button
              disabled={filter.page === 1}
              onClick={() => setFilter((f) => ({ ...f, page: (f.page ?? 1) - 1 }))}
              className={cn(
                "px-3 py-1 text-sm border border-border rounded",
                filter.page === 1 ? "opacity-50" : "hover:bg-muted"
              )}
            >
              上一页
            </button>
            <span className="px-3 py-1 text-sm">{filter.page}</span>
            <button
              disabled={!data || filter.page! * data.page_size >= data.total}
              onClick={() => setFilter((f) => ({ ...f, page: (f.page ?? 1) + 1 }))}
              className={cn(
                "px-3 py-1 text-sm border border-border rounded",
                !data || filter.page! * data.page_size >= data.total ? "opacity-50" : "hover:bg-muted"
              )}
            >
              下一页
            </button>
          </div>
        </>
      )}
    </div>
  );
}
```

- [ ] **Step 2: typecheck**

Run: `cd frontend && npm run typecheck`
Expected: 无错误

- [ ] **Step 3: Commit**

```bash
git add frontend/src/pages/Indicators.tsx
git commit -m "feat(frontend): implement indicators list with search/filter/pagination"
```

---

## Task 21: 指标详情页 + ECharts 图表

**Files:**
- Create: `frontend/src/components/IndicatorChart.tsx`
- Modify: `frontend/src/pages/IndicatorDetail.tsx`

- [ ] **Step 1: 创建 IndicatorChart.tsx**

```typescript
// frontend/src/components/IndicatorChart.tsx
import { useMemo } from "react";
import ReactECharts from "echarts-for-react";
import type { Observation } from "@/types/api";

interface Props {
  observations: Observation[];
  height?: number;
}

export function IndicatorChart({ observations, height = 400 }: Props) {
  const option = useMemo(() => {
    const sorted = [...observations].sort(
      (a, b) => new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime()
    );
    return {
      tooltip: { trigger: "axis" },
      grid: { left: 60, right: 30, top: 20, bottom: 60 },
      xAxis: {
        type: "time",
        axisLabel: { fontSize: 11 },
      },
      yAxis: {
        type: "value",
        scale: true,
        axisLabel: { fontSize: 11 },
      },
      dataZoom: [
        { type: "inside", start: 0, end: 100 },
        { type: "slider", height: 20, bottom: 8 },
      ],
      series: [
        {
          type: "line",
          showSymbol: false,
          smooth: false,
          lineStyle: { width: 1.5 },
          data: sorted.map((o) => [o.timestamp, o.value]),
          connectNulls: false,
        },
      ],
    };
  }, [observations]);

  if (observations.length === 0) {
    return (
      <div className="text-center text-muted-foreground py-16 border border-border rounded">
        暂无数据
      </div>
    );
  }

  return <ReactECharts option={option} style={{ height }} notMerge />;
}
```

- [ ] **Step 2: 实现 IndicatorDetail.tsx**

```typescript
// frontend/src/pages/IndicatorDetail.tsx
import { useQuery } from "@tanstack/react-query";
import { useParams, Link } from "react-router-dom";
import { getIndicator, getIndicatorSeries } from "@/api/indicators";
import { IndicatorChart } from "@/components/IndicatorChart";

export default function IndicatorDetail() {
  const { code = "" } = useParams<{ code: string }>();
  const { data: indicator } = useQuery({
    queryKey: ["indicator", code],
    queryFn: () => getIndicator(code),
    enabled: !!code,
  });
  const { data: series, isLoading } = useQuery({
    queryKey: ["indicator-series", code],
    queryFn: () => getIndicatorSeries(code),
    enabled: !!code,
  });

  if (!indicator) {
    return <p className="text-muted-foreground">加载中...</p>;
  }

  const observations = series?.observations ?? [];
  const values = observations
    .map((o) => o.value)
    .filter((v): v is number => v !== null);
  const latest = values.length > 0 ? values[values.length - 1] : null;
  const first = values.length > 0 ? values[0] : null;
  const changePct = latest !== null && first !== null && first !== 0
    ? ((latest - first) / Math.abs(first)) * 100
    : null;

  return (
    <div>
      <div className="mb-4">
        <Link to="/indicators" className="text-sm text-muted-foreground hover:text-foreground">
          ← 返回列表
        </Link>
      </div>
      <div className="flex items-baseline justify-between mb-2">
        <h1 className="text-2xl font-bold">
          {indicator.name}{" "}
          <span className="font-mono text-base text-muted-foreground">({indicator.code})</span>
        </h1>
        <div className="flex gap-6 text-right">
          <div>
            <div className="text-xs text-muted-foreground">最新值</div>
            <div className="text-xl font-mono">{latest ?? "—"}</div>
          </div>
          <div>
            <div className="text-xs text-muted-foreground">区间涨跌</div>
            <div className="text-xl font-mono">
              {changePct === null ? "—" : `${changePct >= 0 ? "+" : ""}${changePct.toFixed(2)}%`}
            </div>
          </div>
        </div>
      </div>

      <div className="text-sm text-muted-foreground mb-4 flex gap-4">
        <span>国家: {indicator.country ?? "—"}</span>
        <span>类别: {indicator.category ?? "—"}</span>
        <span>频率: {indicator.frequency}</span>
        <span>单位: {indicator.unit ?? "—"}</span>
        <span>
          数据点: {observations.length}
        </span>
      </div>

      {indicator.description && (
        <p className="text-sm text-muted-foreground mb-4 max-w-3xl">{indicator.description}</p>
      )}

      <div className="border border-border rounded p-4 bg-background">
        {isLoading ? (
          <p className="text-muted-foreground">加载中...</p>
        ) : (
          <IndicatorChart observations={observations} />
        )}
      </div>
    </div>
  );
}
```

- [ ] **Step 3: typecheck**

Run: `cd frontend && npm run typecheck`
Expected: 无错误

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/IndicatorChart.tsx frontend/src/pages/IndicatorDetail.tsx
git commit -m "feat(frontend): add indicator detail page with ECharts visualization"
```

---

## Task 22: 数据源状态页 + 日志页

**Files:**
- Modify: `frontend/src/pages/Sources.tsx`
- Modify: `frontend/src/pages/Logs.tsx`

- [ ] **Step 1: 实现 Sources.tsx**

```typescript
// frontend/src/pages/Sources.tsx
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { listSources, triggerSync } from "@/api/sources";
import { cn } from "@/lib/utils";

export default function Sources() {
  const qc = useQueryClient();
  const { data: sources, isLoading } = useQuery({
    queryKey: ["sources"],
    queryFn: listSources,
  });

  const syncMutation = useMutation({
    mutationFn: (code: string) => triggerSync(code),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sources"] }),
  });

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">数据源</h1>
      {isLoading && <p className="text-muted-foreground">加载中...</p>}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {sources?.map((s) => {
          const syncResult = syncMutation.data &&
            (syncMutation.data as { source?: string }).source === s.code
            ? syncMutation.data
            : null;
          return (
            <div key={s.code} className="border border-border rounded p-4">
              <div className="flex items-center justify-between mb-2">
                <h2 className="font-semibold">{s.name}</h2>
                <span
                  className={cn(
                    "text-xs px-2 py-0.5 rounded",
                    s.enabled
                      ? "bg-green-100 text-green-700"
                      : "bg-gray-100 text-gray-500"
                  )}
                >
                  {s.enabled ? "启用" : "禁用"}
                </span>
              </div>
              <div className="text-xs font-mono text-muted-foreground mb-2">{s.code}</div>
              <dl className="text-sm space-y-1 mb-4">
                <div className="flex justify-between">
                  <dt className="text-muted-foreground">最后同步</dt>
                  <dd>{s.last_run_at ? new Date(s.last_run_at).toLocaleString() : "—"}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-muted-foreground">状态</dt>
                  <dd>{s.last_status ?? "—"}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-muted-foreground">数据点</dt>
                  <dd>{s.records_total ?? 0}</dd>
                </div>
              </dl>
              <button
                onClick={() => syncMutation.mutate(s.code)}
                disabled={syncMutation.isPending || !s.enabled}
                className="w-full bg-primary text-primary-foreground rounded py-1.5 text-sm disabled:opacity-50"
              >
                {syncMutation.isPending && syncMutation.variables === s.code
                  ? "同步中..."
                  : "立即同步"}
              </button>
              {syncResult && (
                <div className="mt-2 text-xs">
                  <span
                    className={cn(
                      syncResult.status === "success" ? "text-green-700" : "text-red-700"
                    )}
                  >
                    {syncResult.status === "success"
                      ? `成功,新增 ${syncResult.records} 条`
                      : `失败:${syncResult.error}`}
                  </span>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
```

- [ ] **Step 2: 实现 Logs.tsx**

```typescript
// frontend/src/pages/Logs.tsx
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { listSources, listLogs } from "@/api/sources";
import { cn } from "@/lib/utils";

export default function Logs() {
  const [sourceId, setSourceId] = useState<number | undefined>();
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [page, setPage] = useState(1);

  const { data: sources } = useQuery({ queryKey: ["sources"], queryFn: listSources });
  const { data, isLoading } = useQuery({
    queryKey: ["logs", sourceId, statusFilter, page],
    queryFn: () =>
      listLogs({
        source_id: sourceId,
        status_filter: statusFilter || undefined,
        page,
        page_size: 50,
      }),
  });

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">任务日志</h1>

      <div className="flex gap-3 mb-4">
        <select
          className="px-3 py-1.5 border border-border rounded text-sm"
          value={sourceId ?? ""}
          onChange={(e) => {
            setSourceId(e.target.value ? Number(e.target.value) : undefined);
            setPage(1);
          }}
        >
          <option value="">全部源</option>
          {sources?.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
        <select
          className="px-3 py-1.5 border border-border rounded text-sm"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
        >
          <option value="">全部状态</option>
          <option value="success">success</option>
          <option value="failed">failed</option>
        </select>
      </div>

      {isLoading && <p className="text-muted-foreground">加载中...</p>}
      {data && (
        <>
          <div className="border border-border rounded overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-muted/50 text-muted-foreground">
                <tr>
                  <th className="text-left px-3 py-2">开始</th>
                  <th className="text-left px-3 py-2">结束</th>
                  <th className="text-left px-3 py-2">源 ID</th>
                  <th className="text-left px-3 py-2">状态</th>
                  <th className="text-right px-3 py-2">记录</th>
                  <th className="text-left px-3 py-2">错误</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((l) => (
                  <tr key={l.id} className="border-t border-border">
                    <td className="px-3 py-2 text-xs">
                      {new Date(l.started_at).toLocaleString()}
                    </td>
                    <td className="px-3 py-2 text-xs">
                      {l.finished_at ? new Date(l.finished_at).toLocaleString() : "—"}
                    </td>
                    <td className="px-3 py-2">{l.source_id}</td>
                    <td className="px-3 py-2">
                      <span
                        className={cn(
                          "text-xs px-2 py-0.5 rounded",
                          l.status === "success"
                            ? "bg-green-100 text-green-700"
                            : l.status === "failed"
                              ? "bg-red-100 text-red-700"
                              : "bg-yellow-100 text-yellow-700"
                        )}
                      >
                        {l.status}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right font-mono">{l.records_fetched}</td>
                    <td className="px-3 py-2 text-xs text-red-600 max-w-md truncate">
                      {l.error_message ?? ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-sm text-muted-foreground mt-3">共 {data.total} 条</p>
        </>
      )}
    </div>
  );
}
```

- [ ] **Step 3: typecheck**

Run: `cd frontend && npm run typecheck`
Expected: 无错误

- [ ] **Step 4: Commit**

```bash
git add frontend/src/pages/Sources.tsx frontend/src/pages/Logs.tsx
git commit -m "feat(frontend): implement sources status page with manual sync and logs viewer"
```

---

## Task 23: Dashboard + 前端 Dockerfile

**Files:**
- Modify: `frontend/src/pages/Dashboard.tsx`
- Modify: `frontend/Dockerfile`
- Modify: `frontend/nginx.conf`

- [ ] **Step 1: 实现 Dashboard**

```typescript
// frontend/src/pages/Dashboard.tsx
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { listIndicators } from "@/api/indicators";
import { listSources } from "@/api/sources";

export default function Dashboard() {
  const { data: sources } = useQuery({ queryKey: ["sources"], queryFn: listSources });
  const { data: indicatorsMeta } = useQuery({
    queryKey: ["indicators", "meta"],
    queryFn: () => listIndicators({ page: 1, page_size: 1 }),
  });

  const successCount = sources?.filter((s) => s.last_status === "success").length ?? 0;
  const failedCount = sources?.filter((s) => s.last_status === "failed").length ?? 0;

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">仪表盘</h1>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-8">
        <StatCard label="指标总数" value={indicatorsMeta?.total ?? "—"} />
        <StatCard label="数据源" value={sources?.length ?? "—"} />
        <StatCard label="成功同步" value={successCount} tone="green" />
        <StatCard label="失败同步" value={failedCount} tone={failedCount > 0 ? "red" : undefined} />
      </div>

      <div className="mb-6">
        <h2 className="text-lg font-semibold mb-3">数据源状态</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {sources?.map((s) => (
            <Link
              key={s.code}
              to="/sources"
              className="border border-border rounded p-3 hover:bg-muted/30 transition-colors"
            >
              <div className="flex justify-between items-start mb-1">
                <span className="font-medium">{s.name}</span>
                <span
                  className={
                    s.last_status === "success"
                      ? "text-green-700 text-xs"
                      : s.last_status === "failed"
                        ? "text-red-700 text-xs"
                        : "text-muted-foreground text-xs"
                  }
                >
                  {s.last_status ?? "未同步"}
                </span>
              </div>
              <div className="text-xs text-muted-foreground">
                {s.records_total ?? 0} 条数据 ·{" "}
                {s.last_run_at ? new Date(s.last_run_at).toLocaleDateString() : "—"}
              </div>
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}

function StatCard({
  label,
  value,
  tone,
}: {
  label: string;
  value: number | string;
  tone?: "green" | "red";
}) {
  return (
    <div className="border border-border rounded p-4">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div
        className={
          "text-2xl font-bold " +
          (tone === "green" ? "text-green-700" : tone === "red" ? "text-red-700" : "")
        }
      >
        {value}
      </div>
    </div>
  );
}
```

- [ ] **Step 2: 改写 Dockerfile(multi-stage build)**

```dockerfile
# frontend/Dockerfile
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci --no-audit --no-fund || npm install --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

- [ ] **Step 3: 改写 nginx.conf(代理 API 到后端)**

```nginx
# frontend/nginx.conf
server {
    listen 80;
    server_name _;

    root /usr/share/nginx/html;
    index index.html;

    location /api/ {
        proxy_pass http://backend:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 300s;
    }

    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

- [ ] **Step 4: typecheck**

Run: `cd frontend && npm run typecheck`
Expected: 无错误

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/Dashboard.tsx frontend/Dockerfile frontend/nginx.conf
git commit -m "feat(frontend): implement dashboard and finalize nginx-served Dockerfile"
```

---

## Task 24: Makefile + 端到端验证 + README

**Files:**
- Create: `Makefile`
- Modify: `README.md`
- Modify: `backend/Dockerfile`(确保 CMD 不重复)

- [ ] **Step 1: 创建 Makefile**

```makefile
# Makefile
.PHONY: help dev build up down logs migrate seed test backend-test frontend-test typecheck lint

help:
	@echo "Marco — 宏观数据采集分析平台"
	@echo ""
	@echo "常用命令:"
	@echo "  make up          启动 docker-compose 全栈"
	@echo "  make down        停止"
	@echo "  make logs        跟随日志"
	@echo "  make migrate     运行 alembic 迁移"
	@echo "  make backend-test   运行后端测试"
	@echo "  make frontend-test  运行前端 typecheck + build"
	@echo "  make build       构建所有 Docker 镜像"

up:
	cd docker && docker compose up -d --build

down:
	cd docker && docker compose down

logs:
	cd docker && docker compose logs -f --tail=100

migrate:
	cd backend && docker compose -f ../docker/docker-compose.yml exec backend alembic upgrade head

seed:
	cd backend && docker compose -f ../docker/docker-compose.yml exec backend python -c "from app.seed import seed_data_sources; from app.db import get_engine; from sqlalchemy.orm import Session; s = Session(get_engine()); seed_data_sources(s); print('seeded')"

backend-test:
	cd backend && python -m pytest -v --cov=app --cov-report=term-missing

backend-test-fast:
	cd backend && python -m pytest -v -m "not integration"

frontend-test:
	cd frontend && npm run typecheck && npm run build

typecheck:
	cd frontend && npm run typecheck

lint:
	cd backend && ruff check app tests
	cd frontend && npm run lint

build:
	cd docker && docker compose build

clean:
	cd docker && docker compose down -v
	rm -rf backend/.pytest_cache backend/.ruff_cache backend/.mypy_cache frontend/node_modules frontend/dist
```

- [ ] **Step 2: 改写 README.md**

```markdown
# Marco — 宏观数据采集分析平台

本地部署的宏观经济研究平台,从多个权威源采集宏观指标,统一存储、可视化分析。

## 数据源(Phase 1)

| 源 | 覆盖 | 认证 |
|----|------|------|
| FRED | 全球宏观(美/欧/日/...) | 免费 API key |
| AKShare | 中国宏观/金融 | 无需 |
| Yahoo Finance | 全球市场(股/汇/商品) | 无需 |

## 快速开始

### 1. 准备环境

```bash
cp docker/.env.example docker/.env
# 编辑 docker/.env:
#   - 设置 ADMIN_PASSWORD
#   - 设置 JWT_SECRET(随机 32 字节)
#   - 设置 POSTGRES_PASSWORD
#   - 可选:填入 FRED_API_KEY(免费申请:https://fredaccount.stlouisfed.org/apikeys)
```

### 2. 启动

```bash
make up
```

服务:
- 前端: http://localhost:3000
- 后端 API: http://localhost:8000/api
- API 文档: http://localhost:8000/docs

### 3. 运行数据库迁移

```bash
make migrate
```

### 4. 触发首次同步

打开 http://localhost:3000,使用 `admin` + 你设的密码登录。
进入「数据源」页面,点击「立即同步」。
首次同步会回填 10 年历史数据(FRED 部分指标可能耗时较长)。

## 开发

### 后端

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest -v
```

### 前端

```bash
cd frontend
npm install
npm run dev    # http://localhost:5173
```

## 项目结构

详见 `docs/superpowers/specs/2026-07-20-macro-data-platform-design.md`。

## 后续阶段

- Phase 2: 中债登、Wind 等
- Phase 3: 中国官方源(统计局/发改委/央行/海关)
- Phase 4: 美国官方源(Fed/Treasury/BLS/BEA)
- Phase 5: 国际央行/组织(ECB/BoE/BoJ/IMF/World Bank)
- Phase 6: 高级分析(AI 摘要、相关性、异常检测)
```

- [ ] **Step 3: 启动整栈验证**

Run: `cd docker && docker compose build 2>&1 | tail -20`
Expected: 构建成功

Run: `cd docker && docker compose up -d 2>&1 | tail -20`
Expected: 所有服务 Up

Run: `sleep 10 && curl -s http://localhost:8000/api/health`
Expected: `{"status":"ok"}`

Run: `curl -s -X POST http://localhost:8000/api/auth/login -H "Content-Type: application/json" -d '{"username":"admin","password":"change_me_too"}'`
Expected: 返回 access_token(如果你按 .env 默认)

Run: `curl -s http://localhost:3000/ | head -5`
Expected: HTML 含 `<title>Marco`

- [ ] **Step 4: 触发实际 FRED 同步(端到端验证)**

Run: `curl -s -X POST http://localhost:8000/api/sources/fred/sync -H "Authorization: Bearer <token>"`
Expected: `{"source":"fred","status":"success","records":...}`

- [ ] **Step 5: 通过浏览器验证 UI**

打开 http://localhost:3000,登录,进入「数据源」确认 FRED/AKShare/Yahoo 均已同步;进入「指标」点击 CPIAUCSL 看到图表。

- [ ] **Step 6: 停止并清理(可选)**

Run: `cd docker && docker compose down` (保留卷)
或 `make clean` (清卷,慎用)

- [ ] **Step 7: Commit**

```bash
git add Makefile README.md
git commit -m "docs: finalize README and Makefile with end-to-end verification flow"
```

---

## 自检清单(实施完成后)

- [ ] `make backend-test` 全绿,覆盖率 ≥ 70%
- [ ] `make frontend-test` (typecheck + build) 通过
- [ ] `docker compose up` 一键启动无报错
- [ ] FRED / AKShare / Yahoo 三个源均能成功同步(无 key 时 FRED 应跳过)
- [ ] 前端可登录、可浏览指标列表、可查看时序图表、可触发手动同步
- [ ] 所有密码/API key 仅在 `docker/.env`(gitignored),代码中无硬编码
- [ ] Celery Beat 每日 06:00 UTC 自动同步
- [ ] 失败任务正确写入 ingestion_log 并能从前端查看
