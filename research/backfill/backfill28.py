"""v28 回填：金十死族（2025-08 停更）九条序列全面切东财源。

关键口径修正：金十戳是"发布日"（数据月+1，如 2025-08-09=7 月 CPI），
东财表戳是"数据月 1 日"。若只追加，拼接缝前后的月份会在月度粒度上
双戳重复。故对每条序列先删除 ts >= 东财最早戳 的旧金十观测，再整段
入库东财全量——金十独有的更早历史（CPI 1986-2007 等）原样保留，
口径跳变只发生在各序列东财起点处（文档已注记）。

附带两条新序列：CN_URBAN_UNEMPLOYMENT（城镇调查失业率，2018+）、
CN_GOLD_RESERVES（央行黄金储备，1978+）。
"""
import sys
sys.path.insert(0, "/home/muller/git/marco/backend")
from datetime import date

from sqlalchemy import select

from app.connectors.akshare import AKShareConnector
from app.db import get_session_factory
from app.models import DataSource, Indicator, TimeSeries
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

# (code, 东财起点之前的安全删除线=东财最早戳)
SERIES = [
    "CN_CPI_YOY",            # macro_china_cpi          2008-01
    "CN_PPI_YOY",            # macro_china_ppi          2006-01
    "CN_IP_YOY",             # macro_china_gyzjz        2008-02
    "CN_PMI_NON_MANUFACTURING",  # macro_china_pmi      2008-01
    "CN_EXPORTS_YOY_USD",    # macro_china_hgjck        2008-01
    "CN_IMPORTS_YOY_USD",    # macro_china_hgjck        2008-01
    "CN_TRADE_BALANCE_USD",  # macro_china_hgjck        2008-01
    "CN_GDP_YOY",            # macro_china_gdp          2006-Q1
    "CN_FX_RESERVES",        # macro_china_foreign_exchange_gold 1978-12
]
NEW_SERIES = ["CN_URBAN_UNEMPLOYMENT", "CN_GOLD_RESERVES"]

session = get_session_factory()()
src_ak = session.scalar(select(DataSource).where(DataSource.code == "akshare"))
ak = AKShareConnector()
register_indicators(session, src_ak, ak.list_indicators())
session.commit()

for code in SERIES:
    ind = session.scalar(select(Indicator).where(Indicator.code == code))
    if ind is None:
        print(f"{code}: 指标未注册，跳过")
        continue
    sm = _ensure_series_metadata(session, ind)
    session.commit()
    obs = ak.fetch_series(code, start=date(1970, 1, 1), end=date.today())
    if not obs:
        print(f"{code}: 东财接口返回空，跳过（不删除旧数据）")
        continue
    em_min = min(o.timestamp for o in obs)
    # 删除发布日戳的旧金十观测，避免月度双戳
    deleted = (
        session.query(TimeSeries)
        .filter(TimeSeries.series_id == sm.id, TimeSeries.timestamp >= em_min)
        .delete()
    )
    n = sync_series(session, sm, obs)
    session.commit()
    print(
        f"{code}: 删旧 {deleted} 条（ts>={em_min.date()}），"
        f"入库 {n} 条，最新 {max(o.timestamp for o in obs).date()} = "
        f"{max(obs, key=lambda o: o.timestamp).value}"
    )

for code in NEW_SERIES:
    ind = session.scalar(select(Indicator).where(Indicator.code == code))
    if ind is None:
        print(f"{code}: 指标未注册，跳过")
        continue
    sm = _ensure_series_metadata(session, ind)
    session.commit()
    obs = ak.fetch_series(code, start=date(1970, 1, 1), end=date.today())
    n = sync_series(session, sm, obs)
    session.commit()
    print(
        f"{code}: 新序列入库 {n} 条，"
        f"{min(o.timestamp for o in obs).date()} → {max(o.timestamp for o in obs).date()}"
    )
session.close()
