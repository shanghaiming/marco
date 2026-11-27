"""v114 阶段二回填：直连源——东财数据中心（CNH/IPO/增减持/地方债）、统计局最新发布文章（PMI 分项/房地产/工业利润）、
akshare 新接入的财新 PMI 三条。

用法：cd backend && env -u ALL_PROXY [/tmp/marco_run.sh] .venv/bin/python3 ../research/backfill/backfill114.py
幂等 upsert；NBS 全量扫描约 4 分钟（WZWS 挑战首次需无头浏览器过一下，chromium 路径可用 NBS_CHROME_PATH 指定）。
"""
import sys
sys.path.insert(0, "/home/muller/git/marco/backend")
from datetime import date

from sqlalchemy import select

from app.connectors.akshare import AKShareConnector
from app.connectors.eastmoney_dc import EastmoneyDatacenterConnector
from app.connectors.nbs_articles import NbsArticlesConnector
from app.db import get_session_factory
from app.main import seed_data_sources
from app.models import DataSource, Indicator
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

AKSHARE_NEW = ["CN_CX_PMI_MFG", "CN_CX_PMI_SER", "CN_CX_PMI_COM"]
SOURCES = {"em": EastmoneyDatacenterConnector(), "nbs": NbsArticlesConnector()}

session = get_session_factory()()
print("seeded sources:", seed_data_sources(session), flush=True)

ak_src = session.scalar(select(DataSource).where(DataSource.code == "akshare"))
ak = AKShareConnector()
register_indicators(session, ak_src, ak.list_indicators())
session.commit()
for code in AKSHARE_NEW:
    ind = session.scalar(select(Indicator).where(Indicator.code == code))
    sm = _ensure_series_metadata(session, ind)
    session.commit()
    obs = ak.fetch_series(code, start=date(2000, 1, 1), end=date.today())
    n = sync_series(session, sm, obs)
    session.commit()
    print(f"{code:28s} 入库 {n:4d}/{len(obs):4d}  {obs[0].timestamp.date()} → {obs[-1].timestamp.date()}  最新 {obs[-1].value}", flush=True)

for code, connector in SOURCES.items():
    src = session.scalar(select(DataSource).where(DataSource.code == code))
    register_indicators(session, src, connector.list_indicators())
    session.commit()
    for d in connector.list_indicators():
        ind = session.scalar(select(Indicator).where(Indicator.code == d.code))
        sm = _ensure_series_metadata(session, ind)
        session.commit()
        obs = connector.fetch_series(d.code, start=date(2000, 1, 1), end=date.today())
        n = sync_series(session, sm, obs)
        session.commit()
        print(f"{d.code:28s} 入库 {n:4d}/{len(obs):4d}  {obs[0].timestamp.date() if obs else '-'} → {obs[-1].timestamp.date() if obs else '-'}  最新 {obs[-1].value if obs else '-'}", flush=True)
session.close()
print("DONE")
