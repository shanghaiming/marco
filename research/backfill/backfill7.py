"""v7 定向回填：SLOOS/STL_FSI/BROAD_DOLLAR + 修复 EM_HY_OAS/IG_BBB_OAS + QUALITY_SPREAD。"""
import sys
sys.path.insert(0, "/home/muller/git/marco/backend")
from datetime import date

from sqlalchemy import select

from app.connectors.derived import DerivedConnector
from app.connectors.fred import FREDConnector
from app.config import get_settings
from app.db import get_session_factory
from app.tasks.ingestion import _instantiate, get_connector_class
from app.models import DataSource, Indicator, SeriesMetadata
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

TARGETS_FRED = [
    ("DRTSCILM", "SLOOS_TIGHTENING"),
    ("STLFSI4", "STL_FSI"),
    ("DTWEXBGS", "BROAD_DOLLAR"),
    ("BAMLEMHBHYCRPIOAS", "EM_HY_OAS"),
    ("BAMLC0A4CBBB", "IG_BBB_OAS"),
]

session = get_session_factory()()
fred_src = session.scalar(select(DataSource).where(DataSource.code == "fred"))
conn = _instantiate(get_connector_class(fred_src.connector), fred_src)
defs = conn.list_indicators()
register_indicators(session, fred_src, defs)
session.commit()

for src_id, code in TARGETS_FRED:
    ind = session.scalar(select(Indicator).where(Indicator.code == code))
    if ind is None:
        print(f"{code}: 指标未注册！")
        continue
    sm = _ensure_series_metadata(session, ind)
    session.commit()
    obs = conn.fetch_series(src_id, start=date(1990, 1, 1), end=date.today())
    n = sync_series(session, sm, obs)
    session.commit()
    print(f"{code}: {n} 条入库")

# derived QUALITY_SPREAD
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
