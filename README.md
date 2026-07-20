# Marco — 宏观数据采集分析平台

本地部署的宏观经济研究平台。从多个权威源(央行、统计局、海关、国际组织)采集宏观指标,统一存储、可视化分析。

## 状态

✅ **Phase 1 完成** — FastAPI + Celery + PostgreSQL/TimescaleDB + React 前端,3 个数据源接入并跑通端到端。

- 后端: 45 个测试通过,覆盖率 81%
- 前端: TypeScript 严格模式,生产构建通过
- 实测: FRED 同步 28,518 条观测(20 指标);AKShare 同步 119 条(4 指标)

详见 [设计文档](docs/superpowers/specs/2026-07-20-macro-data-platform-design.md) 与 [实现计划](docs/superpowers/plans/2026-07-20-macro-data-platform-phase1.md)。

## 数据源

| 源 | 类型 | 认证 | 状态 |
|----|------|------|------|
| **FRED** | 美国与全球宏观(利率、通胀、GDP、就业、国债收益率、汇率) | 免费 API key | ✅ 可用 |
| **AKShare** | 中国宏观(CPI/PPI/PMI/GDP) | 无需 | ✅ 可用 |
| **Yahoo Finance** | 全球市场(股指/外汇/商品/国债收益率) | 无需 | ⚠️ 直连 API 被 Yahoo 风控(403/429),后续切换到 `yfinance` 库或加 crumb/cookie |

后续阶段加入:中国官方(统计局/发改委/央行/海关)、美国官方(Fed/Treasury/BLS/BEA)、国际央行/组织(ECB/BoE/BoJ/IMF/World Bank)等。

## 技术栈

- **后端**: Python 3.11 · FastAPI · SQLAlchemy 2.0 · Pydantic v2 · Alembic · Celery · Celery Beat · Redis
- **数据库**: PostgreSQL 16 + TimescaleDB(hypertable)
- **前端**: React 18 · Vite 5 · TypeScript · TailwindCSS · TanStack Query · Zustand · Apache ECharts
- **认证**: JWT(`python-jose`) + bcrypt(`passlib`)
- **部署**: Docker Compose(db / redis / backend / worker / beat / frontend)

## 快速开始

### 方式 A: Docker Compose 全栈

```bash
cp docker/.env docker/.env       # 然后修改密码与 JWT_SECRET
make docker-up
# 后端 http://localhost:8010  (Swagger at /docs)
# 前端 http://localhost:3000
# 默认账号:admin / 你在 .env 里设的 ADMIN_PASSWORD
```

### 方式 B: 本地开发

```bash
# 1) 后端
make install
export DATABASE_URL="sqlite:///$(pwd)/dev.db"
export JWT_SECRET="$(python -c 'import secrets;print(secrets.token_urlsafe(48))')"
export ADMIN_USERNAME=admin ADMIN_PASSWORD=test-pass
export REDIS_URL="redis://localhost:6379/0"
export FRED_API_KEY=218ef66142f13bd15b4d3dfb166faaf9   # 你自己的 key
make dev                                              # uvicorn :8010

# 2) (可选) Celery worker + beat — 也可以通过 API 触发同步
make worker
make beat

# 3) 前端
make install-fe
make dev-fe                                           # vite :5180
```

### 触发数据同步

```bash
# 通过 API(需先 login 拿 JWT)
make sync-fred                                        # 拉取 FRED ~10 年数据
make sync-akshare                                     # 拉取中国宏观

# 或直接 curl
TOKEN=$(curl -s -X POST localhost:8010/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"test-pass"}' \
  | jq -r .access_token)
curl -X POST localhost:8010/api/sources/fred/sync -H "Authorization: Bearer $TOKEN"
```

Celery Beat 每天 06:00 UTC 自动跑 `sync_all_sources`,可通过 `.env` / `app/tasks/celery_app.py` 调整。

## 测试

```bash
make test          # pytest,45 个测试
make coverage      # 覆盖率报告(当前 81%)
make typecheck     # 前端 tsc
```

## 主要 API

| 路径 | 方法 | 鉴权 | 说明 |
|------|------|------|------|
| `/api/auth/login` | POST | — | JWT 登录 |
| `/api/auth/whoami` | GET | 用户 | 当前用户信息 |
| `/api/indicators` | GET | 用户 | 指标列表(category/country/source_id/q 过滤) |
| `/api/indicators/{code}` | GET | 用户 | 指标详情 |
| `/api/indicators/{code}/series` | GET | 用户 | 时间序列(start/end/limit) |
| `/api/sources` | GET | 用户 | 数据源列表 |
| `/api/sources/{code}/logs` | GET | 用户 | 同步日志 |
| `/api/sources/{code}/sync` | POST | 管理员 | 手动触发同步 |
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
│   │   ├── db.py                # engine / session factory 单例
│   │   ├── api/                 # routers:auth, indicators, sources, deps
│   │   ├── connectors/          # BaseConnector + fred/akshare/yahoo
│   │   ├── core/                # auth(JWT) + security(bcrypt)
│   │   ├── models/              # SQLAlchemy: source/indicator/series/log
│   │   ├── schemas/             # Pydantic 请求/响应 DTO
│   │   └── tasks/               # Celery beat + ingestion 逻辑
│   ├── tests/                   # 45 个 pytest 测试
│   └── pyproject.toml
├── frontend/
│   ├── src/
│   │   ├── App.tsx              # 路由 + 守卫
│   │   ├── components/          # Layout, PageHeader, Sparkline
│   │   ├── pages/               # Login, Dashboard, Indicators, IndicatorDetail, Sources
│   │   ├── lib/                 # api(axios), auth(zustand), hooks(tanstack), types, format
│   │   └── index.css            # Tailwind + 设计 tokens
│   ├── Dockerfile               # node → nginx 多阶段
│   └── nginx.conf               # SPA + /api 代理
├── docker/
│   ├── docker-compose.yml       # 6 个服务
│   └── init-db.sql              # TimescaleDB 扩展
├── docs/
│   └── superpowers/             # 设计文档 + 实现计划
└── Makefile
```

## 文档

- [设计文档](docs/superpowers/specs/2026-07-20-macro-data-platform-design.md)
- [Phase 1 实现计划](docs/superpowers/plans/2026-07-20-macro-data-platform-phase1.md)

## 后续阶段(规划)

- **Phase 2**: 中国官方源(统计局/发改委/央行/海关)、美国官方(Fed/Treasury/BLS/BEA)
- **Phase 3**: 国际央行/组织(ECB/BoE/BoJ/IMF/World Bank)
- **Phase 4**: 各国国债收益率曲线、通胀互换、衍生品指标
- **Phase 5**: 自定义看板、跨指标相关性分析、预警规则、邮件报告

## License

私有项目。
