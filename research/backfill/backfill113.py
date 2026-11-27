"""v113 阶段三回填：爬虫级官方源——外汇局结售汇/涉外收付款（SAFE Excel）、财政部月度财政收支（散文解析）、
央行季度问卷调查（储户/银行家/企业家 PDF 解析，全档案约 180 份报告 ≈ 3 分钟）。

用法：cd backend && env -u ALL_PROXY /tmp/marco_run.sh .venv/bin/python3 ../research/backfill/backfill113.py
幂等 upsert（已存在的 (series_id, timestamp) 不覆盖），可重复运行。
"""
import sys
sys.path.insert(0, "/home/muller/git/marco/backend")
from datetime import date

from sqlalchemy import select

from app.connectors.mof import MofConnector
from app.connectors.pboc_survey import PbocSurveyConnector
from app.connectors.safe import SafeConnector
from app.db import get_session_factory
from app.main import seed_data_sources
from app.models import DataSource, Indicator
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

SOURCES = {"safe": SafeConnector(), "mof": MofConnector(), "pboc_survey": PbocSurveyConnector()}

session = get_session_factory()()
print("seeded sources:", seed_data_sources(session))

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
        print(f"{d.code:28s} 入库 {n:4d}/{len(obs):4d}  {obs[0].timestamp.date() if obs else '-'} → {obs[-1].timestamp.date() if obs else '-'}  最新 {obs[-1].value if obs else '-'}")
session.close()
print("DONE")
