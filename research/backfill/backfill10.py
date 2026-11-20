"""v10 回填：制造业周工时/失业持续期/劳动力总数 + 补参与率（全量历史）。"""
import sys
from datetime import date

sys.path.insert(0, "/home/muller/git/marco/backend")

from sqlalchemy import select

from app.connectors.fred import FREDConnector
from app.db import get_session_factory
from app.models import DataSource, Indicator
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

CODES = {
    "MFG_WEEKLY_HOURS": "AWHMAN",
    "UNEMP_DURATION": "UEMPMEAN",
    "LABOR_FORCE": "CLF16OV",
    "LFPR": "CIVPART",
}

session = get_session_factory()()
src = session.scalar(select(DataSource).where(DataSource.code == "fred"))
conn = FREDConnector(api_key=src.api_key) if getattr(src, "api_key", None) else None
if conn is None or not conn.enabled:
    # 从环境兜底
    import os

    conn = FREDConnector(api_key=os.environ["FRED_API_KEY"])
register_indicators(session, src, conn.list_indicators())
session.commit()
for code, sid in CODES.items():
    ind = session.scalar(select(Indicator).where(Indicator.code == code))
    sm = _ensure_series_metadata(session, ind)
    session.commit()
    obs = conn.fetch_series(sid, start=date(1900, 1, 1), end=date.today())
    n = sync_series(session, sm, obs)
    session.commit()
    print(f"{code} ({sid}): {n} 条入库")
session.close()
