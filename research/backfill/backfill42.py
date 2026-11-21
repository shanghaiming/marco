"""v42 回填：上证综指成交量（新浪指数日线 volume 列，1990-12 起日频）。全新序列。"""
import sys
sys.path.insert(0, "/home/muller/git/marco/backend")
from datetime import date

from sqlalchemy import select

from app.connectors.akshare import AKShareConnector
from app.db import get_session_factory
from app.models import DataSource, Indicator
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

CODE = "CN_SHCOMP_VOLUME"

session = get_session_factory()()
src_ak = session.scalar(select(DataSource).where(DataSource.code == "akshare"))
ak = AKShareConnector()
register_indicators(session, src_ak, ak.list_indicators())
session.commit()

ind = session.scalar(select(Indicator).where(Indicator.code == CODE))
sm = _ensure_series_metadata(session, ind)
session.commit()
obs = ak.fetch_series(CODE, start=date(1990, 12, 1), end=date.today())
n = sync_series(session, sm, obs)
session.commit()
last = max(obs, key=lambda o: o.timestamp)
print(f"{CODE}: 入库 {n} 条，最新 {last.timestamp.date()} = {last.value}")
session.close()
