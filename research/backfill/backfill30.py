"""v30 回填：央行资产负债表四条 + M2 存量水平。

全部为全新序列（无旧观测），直接整段入库。
"""
import sys
sys.path.insert(0, "/home/muller/git/marco/backend")
from datetime import date

from sqlalchemy import select

from app.connectors.akshare import AKShareConnector
from app.db import get_session_factory
from app.models import DataSource, Indicator
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

CODES = [
    "CN_PBOC_BASE_MONEY",
    "CN_PBOC_TOTAL_ASSETS",
    "CN_PBOC_FX_ASSETS",
    "CN_PBOC_ODC_CLAIMS",
    "CN_M2_LEVEL",
]

session = get_session_factory()()
src_ak = session.scalar(select(DataSource).where(DataSource.code == "akshare"))
ak = AKShareConnector()
register_indicators(session, src_ak, ak.list_indicators())
session.commit()

for code in CODES:
    ind = session.scalar(select(Indicator).where(Indicator.code == code))
    if ind is None:
        print(f"{code}: 指标未注册，跳过")
        continue
    sm = _ensure_series_metadata(session, ind)
    session.commit()
    obs = ak.fetch_series(code, start=date(1990, 1, 1), end=date.today())
    n = sync_series(session, sm, obs)
    session.commit()
    last = max(obs, key=lambda o: o.timestamp) if obs else None
    print(f"{code}: 入库 {n} 条，最新 {last.timestamp.date()} = {last.value}" if last else f"{code}: 空")
session.close()
