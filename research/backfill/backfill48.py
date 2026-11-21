"""v48 回填：信用利差（AAA 中票 3Y − 国债 3Y，中债收益率曲线 2006 起日频）。"""
import sys
sys.path.insert(0, "/home/muller/git/marco/backend")
from datetime import date

from sqlalchemy import select

from app.connectors.akshare import AKShareConnector
from app.db import get_session_factory
from app.models import DataSource, Indicator
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

CODE = "CN_CREDIT_SPREAD"

session = get_session_factory()()
src_ak = session.scalar(select(DataSource).where(DataSource.code == "akshare"))
ak = AKShareConnector()
register_indicators(session, src_ak, ak.list_indicators())
session.commit()

ind = session.scalar(select(Indicator).where(Indicator.code == CODE))
sm = _ensure_series_metadata(session, ind)
session.commit()
obs = ak.fetch_series(CODE, start=date(2006, 1, 1), end=date.today())
n = sync_series(session, sm, obs)
session.commit()
last = max(obs, key=lambda o: o.timestamp)
print(f"{CODE}: 入库 {n} 条，最新 {last.timestamp.date()} = {last.value}")
session.close()
