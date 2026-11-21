"""v38 回填：IMF PCPS 铜价/金价全史（1992-01 起 418 月，拉长现有 2017+ 短史）。"""
import sys
sys.path.insert(0, "/home/muller/git/marco/backend")
from datetime import date

from sqlalchemy import select

from app.connectors.imf import ImfConnector
from app.db import get_session_factory
from app.models import DataSource, Indicator
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

CODES = {"IMF_COPPER": "PCPS:PCOPP", "IMF_GOLD": "PCPS:PGOLD"}

session = get_session_factory()()
src_imf = session.scalar(select(DataSource).where(DataSource.code == "imf"))
imf = ImfConnector()
register_indicators(session, src_imf, imf.list_indicators())
session.commit()

for code, sid in CODES.items():
    ind = session.scalar(select(Indicator).where(Indicator.code == code))
    sm = _ensure_series_metadata(session, ind)
    session.commit()
    obs = imf.fetch_series(sid, start=date(1992, 1, 1), end=date.today())
    n = sync_series(session, sm, obs)
    session.commit()
    last = max(obs, key=lambda o: o.timestamp)
    print(f"{code}: 入库 {n} 条，最新 {last.timestamp.date()} = {last.value}")
session.close()
