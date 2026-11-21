"""v47 回填：沪深300（sh000300 新浪指数日线 2002 起）+ IF 股指期货主连（2017-01 起）。"""
import sys
sys.path.insert(0, "/home/muller/git/marco/backend")
from datetime import date

from sqlalchemy import select

from app.connectors.akshare import AKShareConnector
from app.db import get_session_factory
from app.models import DataSource, Indicator
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

CODES = {
    "CN_CSI300": date(2002, 1, 1),
    "CN_IF_CLOSE": date(2017, 1, 1),
}

session = get_session_factory()()
src_ak = session.scalar(select(DataSource).where(DataSource.code == "akshare"))
ak = AKShareConnector()
register_indicators(session, src_ak, ak.list_indicators())
session.commit()

for code, start in CODES.items():
    ind = session.scalar(select(Indicator).where(Indicator.code == code))
    sm = _ensure_series_metadata(session, ind)
    session.commit()
    obs = ak.fetch_series(code, start=start, end=date.today())
    n = sync_series(session, sm, obs)
    session.commit()
    last = max(obs, key=lambda o: o.timestamp)
    print(f"{code}: 入库 {n} 条，最新 {last.timestamp.date()} = {last.value}")
session.close()
