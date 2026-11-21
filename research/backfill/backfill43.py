"""v43 回填：两融杠杆（东财全市场汇总表，2012-09 起日频）。融资余额 + 维持担保比例两条新序列。"""
import sys
sys.path.insert(0, "/home/muller/git/marco/backend")
from datetime import date

from sqlalchemy import select

from app.connectors.akshare import AKShareConnector
from app.db import get_session_factory
from app.models import DataSource, Indicator
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

CODES = ["CN_MARGIN_BALANCE", "CN_MARGIN_MAINT"]

session = get_session_factory()()
src_ak = session.scalar(select(DataSource).where(DataSource.code == "akshare"))
ak = AKShareConnector()
register_indicators(session, src_ak, ak.list_indicators())
session.commit()

for CODE in CODES:
    ind = session.scalar(select(Indicator).where(Indicator.code == CODE))
    sm = _ensure_series_metadata(session, ind)
    session.commit()
    obs = ak.fetch_series(CODE, start=date(2012, 9, 1), end=date.today())
    n = sync_series(session, sm, obs)
    session.commit()
    last = max(obs, key=lambda o: o.timestamp)
    print(f"{CODE}: 入库 {n} 条，最新 {last.timestamp.date()} = {last.value}")
session.close()
