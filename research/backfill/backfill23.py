"""回填 HY_OAS / IG_BBB_OAS 全史（FRED BAML 序列 1996/2002 起）。"""
from datetime import date

from sqlalchemy import select

from app.connectors.fred import FREDConnector
from app.db import get_session_factory

def get_db_session():
    return get_session_factory()()
from app.models import DataSource, Indicator
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

session = get_db_session()
from app.config import get_settings
conn = FREDConnector(api_key=get_settings().fred_api_key)
defs = conn.list_indicators()
src = session.scalar(select(DataSource).where(DataSource.code == "fred"))
register_indicators(session, src, defs)
session.commit()

dmap = {d.code: d for d in defs}
for code in ("HY_OAS", "IG_BBB_OAS"):
    ind = session.scalar(select(Indicator).where(Indicator.code == code))
    if ind is None or code not in dmap:
        print(code, "目录无定义")
        continue
    sm = _ensure_series_metadata(session, ind)
    session.commit()
    sid = dmap[code].source_series_id
    obs = conn.fetch_series(sid, start=date(1990, 1, 1))
    n = sync_series(session, sm, obs)
    session.commit()
    print(code, "→", sid, "插入", n, "条")
session.close()
