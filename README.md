# Marco — 宏观数据采集分析平台

本地部署的宏观经济研究平台。从多个权威源(央行、统计局、国际组织)采集宏观指标,统一存储、可视化分析。

## 状态

✅ **Phase 1 + Phase 2/3 大部分完成** — FastAPI + Celery + PostgreSQL/TimescaleDB + React 前端,11 个数据源接入(10 启用,1 因网络限制禁用)。

- 后端: **236 个测试通过,覆盖率 85%**
- 前端: TypeScript 严格模式 + Tailwind,ECharts 可视化,生产构建通过
- 安全: JWT 双 token(access 30min / refresh 30day)+ 按 IP 滑窗限流(Redis ZSET 带内存回退)+ 审计过的 admin 端点
- CI: GitHub Actions(ruff + mypy + pytest + frontend build + docker smoke)

## 数据源

| 源 | 类型 | 认证 | 状态 |
|----|------|------|------|
| **FRED** | 美国与全球宏观(利率、通胀、GDP、就业、国债收益率、汇率) | 免费 API key | ✅ 可用 |
| **AKShare** | 中国宏观(CPI/PPI/PMI/GDP)+ 美股股指/美中国债收益率 | 无需 | ✅ 可用 |
| **国家统计局(nbsc)** | 中国官方统计年鉴、月度数据 | 无需 | ✅ 可用 |
| **人民银行 PBoC** | LPR / MLF / RRR / SHIBOR | 无需 | ✅ 可用 |
| **ECB** | 欧元区利率、汇率、货币量(Data Portal) | 无需 | ✅ 可用 |
| **BoJ** | 日本央行时间序列(利率、汇率、货币) | 无需 | ✅ 可用 |
| **IMF SDMX** | 国际货币基金 - 大宗商品、宏观(ADR) | 无需 | ✅ 可用 |
| **World Bank WDI** | 世界银行 - 国家发展指标 | 无需 | ✅ 可用 |
| **BIS** | 国际清算银行 - 银行统计、信贷、利率 SDMX-JSON | 无需 | ✅ 可用 |
| **Derived** | 派生分析(收益率利差、实际利率、政策差) | 内部计算 | ✅ 可用 |
| **Yahoo Finance** | 全球市场(股指/外汇/商品/国债收益率) | 无需 | ⛔ **禁用** — Yahoo 对中国大陆 IP 返回 403。AKShare + FRED 已覆盖美股指数、美债/中国债、主要汇率,功能不损失。重新启用需要在非封锁地区部署或走 VPN。 |

## 技术栈

- **后端**: Python 3.11 · FastAPI · SQLAlchemy 2.0 · Pydantic v2 · Alembic · Celery · Celery Beat · Redis
- **数据库**: PostgreSQL 16 + TimescaleDB(hypertable,自动压缩冷数据)
- **前端**: React 18 · Vite 5 · TypeScript · TailwindCSS · TanStack Query · Zustand · Apache ECharts
- **认证**: JWT access + refresh token(`python-jose`)+ bcrypt(`passlib`)
- **限流**: Redis ZSET 滑窗(登录 10/min、刷新 30/min,默认),内存回退
- **HTTP 缓存**: ETag(304 short-circuit)+ `Cache-Control: private` + `Vary: Authorization`
- **部署**: 多阶段 Dockerfile(production 镜像不含 dev deps,非 root 跑)+ Docker Compose

## 快速开始

### 方式 A: Docker Compose 全栈

```bash
cp docker/.env.example docker/.env       # 然后修改密码与 JWT_SECRET
make docker-up
# 后端 http://localhost:8010  (Swagger at /docs)
# 前端 http://localhost:3000
# 默认账号:admin / 你在 .env 里设的 ADMIN_PASSWORD
```

支持 `PIP_INDEX_URL` / `NPM_REGISTRY` build args 切换国内镜像源(已在 docker-compose.yml 中设默认值)。

### 方式 B: 本地开发

```bash
# 1) 后端
make install
export DATABASE_URL="sqlite:///$(pwd)/dev.db"
export JWT_SECRET="$(python -c 'import secrets;print(secrets.token_urlsafe(48))')"
export ADMIN_USERNAME=admin ADMIN_PASSWORD=test-pass
export REDIS_URL="redis://localhost:6379/0"
export FRED_API_KEY=<your-key>
make dev                                  # uvicorn :8010

# 2) (可选) Celery worker + beat — 也可以通过 API 触发同步
make worker
make beat

# 3) 前端
make install-fe
make dev-fe                               # vite :5180
```

### 触发数据同步

```bash
# 通过 API(需先 login 拿 JWT)
make sync-fred                            # 拉取 FRED ~10 年数据
make sync-akshare                         # 拉取中国宏观

# 或直接 curl
TOKEN=$(curl -s -X POST localhost:8010/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"<your-pass>"}' \
  | jq -r .access_token)
curl -X POST localhost:8010/api/sources/fred/sync -H "Authorization: Bearer $TOKEN"

# 回填历史窗口(admin)
curl -X POST localhost:8010/api/sources/fred/backfill \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"start":"2015-01-01","end":"2024-12-31"}'
```

Celery Beat 错峰调度,每个源独立 cron 任务:

- FRED / ECB / BoJ / PBoC / nbsc / AKShare / Derived / IMF / BIS — 每天 09:00-09:30 UTC 错峰
- WorldBank — 每周一 09:15 UTC

## 测试

```bash
make test          # pytest,236 个测试
make coverage      # 覆盖率报告(当前 85%)
make typecheck     # 前端 tsc
```

测试环境自动禁用限流(`RATELIMIT_DISABLED=1`,见 `conftest.py`),使用 in-memory sqlite。

## 主要 API

### 认证

| 路径 | 方法 | 鉴权 | 限流 | 说明 |
|------|------|------|------|------|
| `/api/auth/login` | POST | — | 10/min | 颁发 access + refresh token |
| `/api/auth/refresh` | POST | refresh token | 30/min | 刷新两个 token(refresh 必须是 refresh 类型,access token 会被拒) |
| `/api/auth/whoami` | GET | 用户 | — | 当前用户信息 |

### 数据

| 路径 | 方法 | 鉴权 | 说明 |
|------|------|------|------|
| `/api/indicators` | GET | 用户 | 指标列表(category/country/source_id/q 过滤,`X-Total-Count` header,`Cache-Control: private`) |
| `/api/indicators/{code}` | GET | 用户 | 指标详情 |
| `/api/indicators/{code}/series` | GET | 用户 | 时间序列(start/end/limit,带 ETag + 304 short-circuit) |
| `/api/sources` | GET | 用户 | 数据源列表(含健康状态字段:`last_success_at`/`failure_count`/`last_error_message`) |
| `/api/sources/{code}/logs` | GET | 用户 | 同步日志 |
| `/api/sources/{code}/sync` | POST | 管理员 | 触发默认窗口同步(最近 N 天) |
| `/api/sources/{code}/backfill` | POST | 管理员 | 异步回填(返回 `task_id` + 202,实际跑在 Celery;最多 10 年,start ≤ end) |
| `/health` | GET | — | 健康检查 |
| `/docs` | GET | — | Swagger UI |

完整 OpenAPI 在 `/openapi.json`。

## 项目结构

```
marco/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI 工厂 + lifespan(seed data sources)
│   │   ├── config.py            # Pydantic Settings(env + .env)
│   │   ├── db.py                # engine / session / Redis 客户端单例
│   │   ├── api/                 # routers: auth, indicators, sources, deps
│   │   ├── connectors/          # BaseConnector + 11 个具体实现
│   │   ├── core/
│   │   │   ├── auth.py          # JWT access/refresh + 类型区分
│   │   │   ├── ratelimit.py     # IP 滑窗 (Redis ZSET + 内存回退)
│   │   │   └── security.py      # bcrypt 密码哈希
│   │   ├── models/              # SQLAlchemy: source/indicator/series/log
│   │   ├── schemas/             # Pydantic 请求/响应 DTO
│   │   └── tasks/
│   │       ├── celery_app.py    # Beat schedule (错峰同步)
│   │       └── ingestion.py     # sync_source + 健康字段维护
│   ├── alembic/                 # 迁移脚本(001 初始 + 002 健康字段)
│   ├── tests/                   # 215 个 pytest 测试
│   ├── Dockerfile               # 多阶段(builder → 非 root runtime)
│   └── pyproject.toml
├── frontend/
│   ├── src/
│   │   ├── App.tsx              # 路由 + 守卫
│   │   ├── components/          # Layout, PageHeader, Sparkline
│   │   ├── pages/
│   │   │   ├── Login, Dashboard
│   │   │   ├── Indicators       # 分页 + X-Total-Count + 筛选
│   │   │   ├── IndicatorDetail  # ECharts + delta vs prev observation
│   │   │   └── Sources          # 健康徽章 + admin 回填 UI
│   │   ├── lib/
│   │   │   ├── api.ts           # axios + 401 自动 refresh(去重)
│   │   │   ├── auth.ts          # zustand
│   │   │   ├── hooks.ts         # TanStack Query
│   │   │   └── types.ts
│   │   └── index.css            # Tailwind + 设计 tokens
│   ├── Dockerfile               # node → nginx 多阶段
│   └── nginx.conf               # SPA + /api 代理
├── docker/
│   ├── docker-compose.yml       # 6 个服务
│   └── init-db.sql              # TimescaleDB 扩展
├── .github/workflows/ci.yml     # ruff + mypy + pytest + frontend + docker
├── docs/superpowers/            # 设计文档 + 实现计划
└── Makefile
```

## 配置参考

`.env` 关键项(完整见 `docker/.env.example`):

```dotenv
# 基础
DATABASE_URL=postgresql+psycopg://marco:marco@db:5432/marco
REDIS_URL=redis://redis:6379/0
JWT_SECRET=<至少 32 字节>

# 认证
ADMIN_USERNAME=admin
ADMIN_PASSWORD=<强密码>
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=30
JWT_REFRESH_EXPIRE_DAYS=30

# 限流
LOGIN_RATE_LIMIT=10/minute
REFRESH_RATE_LIMIT=30/minute
TRUSTED_PROXIES=127.0.0.1,::1       # 仅这些 IP 的 X-Forwarded-For 被信任

# CORS
CORS_ORIGINS=http://localhost:5180,http://localhost:3000

# 源 API
FRED_API_KEY=<你的 key>
```

## 文档

- [设计文档](docs/superpowers/specs/2026-07-20-macro-data-platform-design.md)
- [Phase 1 实现计划](docs/superpowers/plans/2026-07-20-macro-data-platform-phase1.md)

## 后续阶段(规划)

- **OECD**: SDMX-ML 解析或按数据集逐个接入(暂缓,SDMX 3.0 JSON 端点不稳)
- **Phase 4**: 各国完整国债收益率曲线、通胀互换、衍生品指标
- **Phase 5**: 自定义看板、跨指标相关性分析、预警规则、邮件报告

## License

私有项目。
