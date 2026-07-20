# Marco — 宏观数据采集分析平台

本地部署的宏观经济研究平台。从多个权威源(央行、统计局、海关、国际组织)采集宏观指标,统一存储、可视化分析。

## 状态

🚧 Phase 1 基础设施开发中 — 详见 [设计文档](docs/superpowers/specs/2026-07-20-macro-data-platform-design.md)

## 数据源(Phase 1)

| 源 | 类型 | 认证 |
|----|------|------|
| FRED | 全球宏观(美/欧/日等) | 免费 API key |
| AKShare | 中国宏观/金融 | 无需 |
| Yahoo Finance | 全球市场(股/汇/商品) | 无需 |

后续阶段加入中国官方(统计局/发改委/央行/海关)、美国官方(Fed/Treasury/BLS/BEA)、国际央行/组织(ECB/BoE/IMF 等)。

## 技术栈

- **后端**: Python 3.11 · FastAPI · SQLAlchemy 2.0 · Pydantic v2 · Celery · Redis
- **数据库**: PostgreSQL 16 + TimescaleDB
- **前端**: React 18 · Vite · TypeScript · TailwindCSS · shadcn/ui · Apache ECharts
- **部署**: Docker Compose

## 快速开始

(待 Phase 1 完成)

```bash
cp docker/.env.example docker/.env
# 编辑 .env,填入 FRED_API_KEY(可选)和密码
docker compose -f docker/docker-compose.yml up -d
# 访问 http://localhost:3000
```

## 文档

- [设计文档](docs/superpowers/specs/2026-07-20-macro-data-platform-design.md)
