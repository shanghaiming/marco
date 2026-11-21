"""v51 回填：沪金溢价双腿——CN_GOLD_CLOSE（AU0 主连，元/克）+ GL_GOLD_COMEX（GC 主连，美元/盎司）。"""
import sys
sys.path.insert(0, "/home/muller/git/marco/backend")
from datetime import date

from sqlalchemy import select

from app.connectors.akshare import AKShareConnector
from app.db import get_session_factory
from app.models import DataSource, Indicator
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

session = get_session_factory()()
src_ak = session.scalar(select(DataSource).where(DataSource.code == "akshare"))
ak = AKShareConnector()
register_indicators(session, src_ak, ak.list_indicators())
session.commit()

for code in ("CN_GOLD_CLOSE", "GL_GOLD_COMEX"):
    ind = session.scalar(select(Indicator).where(Indicator.code == code))
    sm = _ensure_series_metadata(session, ind)
    session.commit()
    obs = ak.fetch_series(code, start=date(2010, 1, 1), end=date.today())
    n = sync_series(session, sm, obs)
    session.commit()
    last = max(obs, key=lambda o: o.timestamp)
    print(f"{code}: 入库 {n} 条，最新 {last.timestamp.date()} = {last.value}")
session.close()
