# 宏观数据采集分析平台 - 设计文档

**日期**: 2026-07-20
**阶段**: Phase 1 — 基础设施 + 三大聚合源接入
**状态**: 已确认

## 目标

构建一个本地部署的宏观经济研究平台,核心能力:
1. **数据采集**:从多个权威源(央行、统计局、海关、国际组织)抓取宏观指标
2. **存储**:时间序列数据库,支持十年级历史数据
3. **分析**:可视化 + 基础统计分析(同环比、相关性)
4. **使用**:个人研究 + 内部研究平台

## 范围(Phase 1)

### 包含
- 项目脚手架(monorepo,backend + frontend + DB)
- 数据库 schema(PostgreSQL + TimescaleDB)
- 采集框架(抽象基类 + 调度 + 重试 + 监控)
- 三个聚合源连接器:
  - **FRED** — 全球宏观(需 API key,免费即时申请)
  - **AKShare** — 中国金融/宏观(无需 key)
  - **Yahoo Finance** — 市场数据(股票/ETF/外汇/商品,无需 key)
- FastAPI 后端 + REST API
- React SPA 前端(列表 + 详情 + 源状态)
- Docker Compose 一键部署

### 不包含(后续阶段,各自独立 spec)
- 中国官方源(统计局/发改委/央行/海关/财政部)
- 美国官方源(Fed/Treasury/BLS/BEA/CFTC/EIA)
- 国际央行(ECB/BoE/BoJ/SNB/RBA)
- 国际组织(IMF/World Bank/BIS/OECD/Eurostat)
- 高级分析(AI 摘要/相关性矩阵/异常检测)
- 自定义指标公式、告警

## 整体架构

```
┌──────────────────────────────────────────────────────┐
│  React 18 + Vite + TypeScript (SPA)                  │
│  TailwindCSS + shadcn/ui + Apache ECharts            │
└────────────────────┬─────────────────────────────────┘
                     │ REST + JSON
┌────────────────────▼─────────────────────────────────┐
│  FastAPI Backend (Python 3.11)                        │
│  • REST API(indicators, series, sources, jobs)       │
│  • JWT auth(单用户)                                   │
│  • Pydantic v2 + SQLAlchemy 2.0                       │
└──────┬──────────────────────────┬─────────────────────┘
       │                          │
┌──────▼───────────┐     ┌────────▼───────────────────┐
│  Scheduler       │     │  PostgreSQL 16             │
│  Celery Beat     │     │  + TimescaleDB             │
│  + Redis         │     │  (hypertable on time_series)│
└──────┬───────────┘     └────────────────────────────┘
       │
┌──────▼─────────────────────────────────┐
│  Connector Framework                   │
│  BaseConnector(抽象基类)               │
│  ├── FREDConnector                     │
│  ├── AKShareConnector                  │
│  └── YahooConnector                    │
└──────┬─────────────────────────────────┘
       │
┌──────▼─────────────────────────────────┐
│  External APIs                         │
│  • FRED (api.stlouisfed.org)           │
│  • AKShare (Python lib)                │
│  • Yahoo Finance (query1.finance.yahoo)│
└────────────────────────────────────────┘
```

## 技术栈

| 层 | 选型 | 理由 |
|----|------|------|
| 后端框架 | FastAPI | 异步性能 + Pydantic 类型 + Python 数据生态 |
| ORM | SQLAlchemy 2.0 | 类型化,迁移友好 |
| 数据校验 | Pydantic v2 | 性能优秀,与 FastAPI 同源 |
| 数据库 | PostgreSQL 16 + TimescaleDB | 时序性能 + 关系数据兼得 |
| 迁移 | Alembic | SQLAlchemy 标准 |
| 任务队列 | Celery + Celery Beat | 调度 + 重试 + 水平扩展 |
| 缓存/消息 | Redis 7 | Celery broker + 后端缓存 |
| 前端框架 | React 18 + Vite + TypeScript | SPA,无需 SSR |
| UI 库 | TailwindCSS + shadcn/ui | 可定制、无审美负担 |
| 图表 | Apache ECharts | 时序/金融图表最强,中文友好 |
| 表格 | TanStack Table | 虚拟滚动 |
| 状态 | TanStack Query + Zustand | 服务端/客户端分离 |
| 部署 | Docker Compose | 一键启动 |

## 数据库 Schema

### 元数据表(标准 Postgres)

```sql
-- 数据源
data_source (
    id           SERIAL PK,
    code         TEXT UNIQUE,         -- 'fred', 'akshare', 'yahoo'
    name         TEXT,
    connector    TEXT,                -- 'app.connectors.fred.FREDConnector'
    base_url     TEXT,
    api_key_env  TEXT,                -- 'FRED_API_KEY'
    enabled      BOOLEAN DEFAULT true,
    created_at   TIMESTAMPTZ
)

-- 指标定义(每个指标对应一组时序)
indicator (
    id           SERIAL PK,
    code         TEXT UNIQUE,         -- 'CPIAUCSL', 'fed_funds_rate'
    name         TEXT,
    source_id    INT REFERENCES data_source(id),
    frequency    TEXT,                -- 'D','W','M','Q','A'
    unit         TEXT,                -- '%', 'USD', 'index'
    category     TEXT,                -- 'rates','inflation','gdp','market'
    country      TEXT,                -- 'US','CN','DE','JP'
    description  TEXT,
    tags         JSONB,               -- 自由标签
    first_observed DATE,
    last_observed DATE,
    created_at   TIMESTAMPTZ
)

-- 单序列元数据(同一 indicator 可能有多个 source 序列)
series_metadata (
    id                SERIAL PK,
    indicator_id      INT REFERENCES indicator(id),
    source_series_id  TEXT,           -- 源系统内的 ID
    frequency         TEXT,
    units             TEXT,
    observation_start DATE,
    observation_end   DATE,
    last_synced_at    TIMESTAMPTZ,
    UNIQUE(indicator_id, source_series_id)
)
```

### 时序表(TimescaleDB hypertable)

```sql
-- ⭐ 核心时序表
time_series (
    series_id    INT REFERENCES series_metadata(id),
    timestamp    TIMESTAMPTZ NOT NULL,
    value        NUMERIC(28, 10),
    PRIMARY KEY (series_id, timestamp)
)
-- SELECT create_hypertable('time_series', 'timestamp', chunk_time_interval => INTERVAL '7 days');
```

### 运维表

```sql
-- 采集任务历史
ingestion_log (
    id              BIGSERIAL PK,
    source_id       INT,
    series_id       INT,
    started_at      TIMESTAMPTZ,
    finished_at     TIMESTAMPTZ,
    status          TEXT,            -- 'success','failed','running'
    records_fetched INT,
    error_message   TEXT
)

-- 发布日历(下次发布时间,从源同步)
release_calendar (
    id              SERIAL PK,
    indicator_id    INT,
    next_release_at TIMESTAMPTZ,
    source_url      TEXT
)
```

### 索引

- `time_series (series_id, timestamp DESC)` — 主查询路径
- `indicator (code)`, `indicator (country, category)` — 筛选
- `series_metadata (indicator_id)` — 关联查询

## 连接器框架

### 抽象基类

```python
class BaseConnector(ABC):
    source_code: str  # 'fred', 'akshare', 'yahoo'

    @abstractmethod
    async def fetch_series(self, series_id: str, start: date, end: date) -> list[Observation]:
        """抓取单个时序的原始观测值。"""

    @abstractmethod
    async def list_indicators(self) -> list[IndicatorDef]:
        """列出该源提供的所有指标(用于注册到 indicator 表)。"""

    @abstractmethod
    def normalize(self, raw: Any) -> Observation:
        """把源返回的数据规范化为 Observation(series_id, timestamp, value)。"""
```

### 实现类

| 连接器 | 数据来源 | 认证 | 主要指标 |
|--------|---------|------|---------|
| FREDConnector | `api.stlouisfed.org/fred/series/observations` | API key(query param) | Fed Funds Rate、CPI、PCE、GDP、Treasury yields |
| AKShareConnector | `akshare` Python 库(底层是东方财富/同花顺) | 无需 | 中国 CPI/PPI/PMI/GDP、Shibor、汇率、A股指数 |
| YahooConnector | `query1.finance.yahoo.com/v8/finance/chart` | 无需 | SPX、NDX、DJI、HSI、N225、DAX、USDCNY、Gold、Oil |

### 采集流程

```
1. Celery Beat 触发 → ingestion_task(source_code)
2. 加载 connector → list_indicators() 拿到所有 series
3. 对每个 series:
   a. 查 series_metadata.last_synced_at
   b. fetch_series(series, last_synced, today)
   c. normalize → list[Observation]
   d. 批量 UPSERT 到 time_series
   e. 更新 series_metadata.last_synced_at
   f. 写入 ingestion_log
4. 异常 → 重试(3 次,指数退避)→ 失败写入 ingestion_log
```

### 调度策略

| 频率 | 任务 |
|------|------|
| 每天 06:00 UTC | 全源增量同步 |
| 每周一 08:00 UTC | 周频指标 |
| 每月 1 号 10:00 UTC | 月频指标 |
| 手动触发 | 通过 API 立即跑某个 source/series |

## REST API

| Method | Path | 功能 |
|--------|------|------|
| POST | `/api/auth/login` | 登录,返回 JWT |
| GET | `/api/indicators` | 列表(?country=US&category=inflation&page=1) |
| GET | `/api/indicators/{code}` | 单指标详情 |
| GET | `/api/indicators/{code}/series` | 时序数据(?start=2020-01-01&end=2024-12-31) |
| GET | `/api/sources` | 数据源状态(最后同步时间/记录数) |
| POST | `/api/sources/{code}/sync` | 手动触发同步 |
| GET | `/api/ingestion/logs` | 采集日志 |
| GET | `/api/health` | 健康检查 |

## 前端 UI

### 页面结构

```
Sidebar
├── 仪表盘(dashboard)
├── 指标浏览(indicators)
│   ├── 列表页:搜索 + 筛选(国家/类别/频率/源)
│   └── 详情页:ECharts 折线图 + 元数据 + 同环比
├── 数据源(sources)
│   └── 各源状态:最后同步时间、记录数、错误日志
├── 任务日志(logs)
│   └── ingestion_log 表的可视化
└── 设置(settings)
    └── 单用户密码修改
```

### 关键组件
- `IndicatorChart` — ECharts 折线图,支持缩放、双轴、同环比
- `IndicatorTable` — TanStack Table 虚拟滚动
- `SourceCard` — 单源状态卡
- `JobTimeline` — 任务执行历史时间线

## 项目结构

```
marco/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                  # FastAPI 入口
│   │   ├── config.py                # Pydantic Settings
│   │   ├── db.py                    # SQLAlchemy session
│   │   ├── api/
│   │   │   ├── auth.py
│   │   │   ├── indicators.py
│   │   │   ├── sources.py
│   │   │   └── logs.py
│   │   ├── models/                  # SQLAlchemy
│   │   │   ├── source.py
│   │   │   ├── indicator.py
│   │   │   ├── series.py
│   │   │   └── log.py
│   │   ├── schemas/                 # Pydantic
│   │   ├── connectors/
│   │   │   ├── base.py
│   │   │   ├── fred.py
│   │   │   ├── akshare.py
│   │   │   └── yahoo.py
│   │   ├── tasks/                   # Celery
│   │   │   ├── celery_app.py
│   │   │   ├── beat_schedule.py
│   │   │   └── ingestion.py
│   │   └── core/
│   │       ├── auth.py
│   │       └── security.py
│   ├── alembic/
│   ├── tests/
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── main.tsx
│   │   ├── pages/
│   │   │   ├── Dashboard.tsx
│   │   │   ├── Indicators.tsx
│   │   │   ├── IndicatorDetail.tsx
│   │   │   ├── Sources.tsx
│   │   │   └── Logs.tsx
│   │   ├── components/
│   │   │   ├── Layout.tsx
│   │   │   ├── Sidebar.tsx
│   │   │   ├── IndicatorChart.tsx
│   │   │   └── ui/                  # shadcn primitives
│   │   ├── api/
│   │   │   └── client.ts
│   │   └── stores/
│   │       └── auth.ts
│   ├── package.json
│   ├── vite.config.ts
│   ├── tailwind.config.ts
│   └── Dockerfile
├── docker/
│   ├── docker-compose.yml
│   ├── init-db.sql                  # TimescaleDB 扩展
│   └── .env.example
├── docs/
│   └── superpowers/specs/           # 本文档所在
├── .gitignore
├── Makefile                         # 常用命令
└── README.md
```

## 部署

### Docker Compose 服务

| 服务 | 镜像 | 端口 |
|------|------|------|
| db | `timescale/timescaledb:2.14.2-pg16` | 5432 |
| redis | `redis:7-alpine` | 6379 |
| backend | 自建 | 8000 |
| worker | 自建(Celery worker) | — |
| beat | 自建(Celery beat) | — |
| frontend | 自建(nginx serving Vite build) | 3000 |

### 环境变量(.env)

```
# Database
POSTGRES_USER=marco
POSTGRES_PASSWORD=<change-me>
POSTGRES_DB=marco
DATABASE_URL=postgresql+psycopg://marco:xxx@db:5432/marco

# Redis
REDIS_URL=redis://redis:6379/0

# Auth
JWT_SECRET=<random-32-bytes>
ADMIN_USERNAME=admin
ADMIN_PASSWORD=<change-me>

# Source API keys
FRED_API_KEY=                        # 可空,空时跳过 FRED
# AKShare/Yahoo 无需 key

# Ingestion
DEFAULT_HISTORY_YEARS=10
```

## 安全

- 单用户,JWT 认证
- 密码 bcrypt 哈希
- 所有 SQL 参数化(SQLAlchemy)
- API key 仅存环境变量,不进代码/DB
- 错误信息不泄露堆栈到前端
- 内部部署,不暴露公网

## 测试策略

- **后端单元测试**:pytest,覆盖率 ≥80%
  - 连接器 normalize 函数(用真实样本数据 fixtures)
  - API 路由
  - 任务调度逻辑
- **前端**:
  - 关键组件 IndicatorChart 渲染测试
  - API client 单测
- **集成测试**:
  - testcontainers 起 Postgres+TimescaleDB
  - 完整流程:启动 → 触发同步 → 查询数据
- **E2E**:暂不做(Phase 1 范围外)

## 工作量预估

| 任务 | 人日 |
|------|------|
| 项目脚手架 + Docker | 1 |
| DB schema + 迁移 + TimescaleDB 配置 | 1 |
| 连接器框架 + FRED 实现 | 2 |
| AKShare + Yahoo 连接器 | 1.5 |
| Celery 调度 + 任务 | 1 |
| FastAPI 路由 + auth | 1.5 |
| 前端脚手架 + 路由 + Layout | 1 |
| 前端:指标列表 + 详情 + 图表 | 2 |
| 前端:源状态 + 日志 | 1 |
| 测试 | 2 |
| 文档 + README | 0.5 |
| **总计** | **~15 人日 ≈ 3 周** |

## 前置依赖

- Docker + Docker Compose 已安装
- FRED API key(https://fredaccount.stlouisfed.org/apikeys,免费即时申请)
  - 若不申请,FRED 连接器自动禁用,其他源正常工作

## 成功标准

1. `docker compose up` 一键启动所有服务
2. 三个连接器均能成功采集(无 key 时 FRED 跳过)
3. 前端能浏览指标列表、查看时序图表
4. 调度系统能按计划自动同步
5. 失败任务能重试 + 记录到 ingestion_log
