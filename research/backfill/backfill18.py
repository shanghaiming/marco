"""v18 回填：CN_POLICY_RATE_1Y / CN_HH_DEPOSIT_YOY / CN_SHCOMP / CN_RRR_LARGE_BANKS 全量。"""
import sys
sys.path.insert(0, "/home/muller/git/marco/backend")
from datetime import date

from sqlalchemy import select

from app.connectors.akshare import AKShareConnector
from app.connectors.pboc import PbocConnector
from app.db import get_session_factory
from app.models import DataSource, Indicator
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

session = get_session_factory()()

src_ak = session.scalar(select(DataSource).where(DataSource.code == "akshare"))
ak = AKShareConnector()
register_indicators(session, src_ak, ak.list_indicators())
session.commit()

src_pb = session.scalar(select(DataSource).where(DataSource.code == "pboc"))
pb = PbocConnector()
register_indicators(session, src_pb, pb.list_indicators())
session.commit()

jobs = [
    (ak, ("CN_POLICY_RATE_1Y", "CN_HH_DEPOSIT_YOY", "CN_SHCOMP")),
    (pb, ("CN_RRR_LARGE_BANKS",)),
]
for conn, codes in jobs:
    for code in codes:
        ind = session.scalar(select(Indicator).where(Indicator.code == code))
        if ind is None:
            print(f"{code}: 指标未注册，跳过")
            continue
        sm = _ensure_series_metadata(session, ind)
        session.commit()
        obs = conn.fetch_series(code, start=date(1990, 1, 1), end=date.today())
        n = sync_series(session, sm, obs)
        session.commit()
        print(f"{code}: {n} 条入库")
session.close()
