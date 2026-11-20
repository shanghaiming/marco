"""v26 回填：CN_M2_YOY 切换到东财 money_supply 源后的全量回填。

金十 macro_china_m2_yearly 停更于 2025-08；东财 macro_china_money_supply
（央行口径）覆盖 2008-01 起且仍在更新。此脚本拉全量入库，与库内旧金十
观测按 (indicator, timestamp) 去重合并。
"""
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

for code in ("CN_M2_YOY",):
    ind = session.scalar(select(Indicator).where(Indicator.code == code))
    if ind is None:
        print(f"{code}: 指标未注册，跳过")
        continue
    sm = _ensure_series_metadata(session, ind)
    session.commit()
    obs = ak.fetch_series(code, start=date(1990, 1, 1), end=date.today())
    print(f"{code}: 接口返回 {len(obs)} 条，"
          f"范围 {min(o.timestamp for o in obs).date()} → {max(o.timestamp for o in obs).date()}")
    n = sync_series(session, sm, obs)
    session.commit()
    print(f"{code}: 新增/更新 {n} 条入库")
session.close()
