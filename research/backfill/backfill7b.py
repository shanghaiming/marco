import sys
sys.path.insert(0, "/home/muller/git/marco/backend")
from sqlalchemy import select

from app.connectors.derived import DerivedConnector
from app.db import get_session_factory
from app.models import DataSource, Indicator
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

session = get_session_factory()()
der_src = session.scalar(select(DataSource).where(DataSource.code == "derived"))
dconn = DerivedConnector()
register_indicators(session, der_src, dconn.list_indicators())
session.commit()
ind = session.scalar(select(Indicator).where(Indicator.code == "QUALITY_SPREAD"))
sm = _ensure_series_metadata(session, ind)
session.commit()
obs = dconn.fetch_series("QUALITY_SPREAD")
n = sync_series(session, sm, obs)
session.commit()
print(f"QUALITY_SPREAD: {n} 条入库")
session.close()
