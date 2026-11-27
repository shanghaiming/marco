"""v112 阶段一回填：中国数据缺口第一批 31 条 akshare 序列 + statsgov 死源清理。

新增（全部实测可用，2026-11-27 探针验证）：
- 资金面：repo_rate_hist 按年分块（跨年区间报 KeyError），FR001/FR007（2006+）、FDR001/FDR007（2017-05+）
- 调查：消费者信心（xfzxx）、企业景气+企业家信心（enterprise_boom）
- 财政：公共财政收入当月/同比（czsr）、税收单季+同比（national_tax_receipts 累计差分）
- 信贷：新增人民币贷款（new_financial_credit）、本外币存款当月新增（wbck）
  （whxd 外汇贷款单位不可核实，未接入；HRCI 2011-08 后停更，未接入）
- 复活 statsgov 死壳概念：M0 水平/同比（money_supply 表）、CPI 环比（cpi 表）、
  名义 GDP 单季（gdp 表累计差分）
- 价格：CGPI 总/同比/矿产品（qyspjg）、农产品200/菜篮子200（日频）、生意社 BPI
- 股市：沪深市值/成交额合计（stock_market_cap）、回购月度新增（stock_repurchase_em）、
  上金所 Au(T+D) 交收量（au_report）
- 地产：一线二手房价同比（new_house_price 北上二手）
- 航运：HRCI/BCTI/BDTI（freight_index 同表新列）
- 物流：LPI（lpi_index）

statsgov 清理：nbsc 包从未发布 PyPI，源 disabled 且 14 条指标全零行，
删除 indicator/series_metadata/data_source 记录（connector 与 main.py 注册已一并移除）。
"""
import sys
sys.path.insert(0, "/home/muller/git/marco/backend")
from datetime import date

from sqlalchemy import select

from app.connectors.akshare import AKShareConnector
from app.db import get_session_factory
from app.models import DataSource, Indicator, SeriesMetadata, TimeSeries
from app.tasks.ingestion import _ensure_series_metadata, register_indicators, sync_series

NEW_SERIES = [
    "CN_REPO_FR001", "CN_REPO_FR007", "CN_REPO_FDR001", "CN_REPO_FDR007",
    "CN_CONSUMER_CONFIDENCE", "CN_ENTERPRISE_BOOM", "CN_ENTREPRENEUR_CONFIDENCE",
    "CN_FISCAL_REVENUE", "CN_FISCAL_REVENUE_YOY", "CN_NATIONAL_TAX_Q", "CN_NATIONAL_TAX_Q_YOY",
    "CN_NEW_LOANS", "CN_WB_DEPOSITS_NEW",
    "CN_M0_ABS", "CN_M0_YOY", "CN_CPI_MOM", "CN_GDP_NOMINAL_Q",
    "CN_CGPI", "CN_CGPI_YOY", "CN_CGPI_MINING",
    "CN_AGRIPRODUCT_200", "CN_VEGETABLE_BASKET_200", "CN_BPI",
    "CN_STOCK_MCAP", "CN_STOCK_TURNOVER", "CN_BUYBACK_ANNOUNCE", "CN_SGE_DELIVERY",
    "CN_HOUSE_PRICE_2C",
    "GL_BCTI", "GL_BDTI",
    "CN_LPI",
]

session = get_session_factory()()

# --- 1) statsgov 死源清理 ---------------------------------------------------
gov = session.scalar(select(DataSource).where(DataSource.code == "statsgov"))
if gov is not None:
    inds = session.scalars(select(Indicator).where(Indicator.source_id == gov.id)).all()
    ind_ids = [ind.id for ind in inds]
    sm_ids = list(
        session.scalars(select(SeriesMetadata.id).where(SeriesMetadata.indicator_id.in_(ind_ids)))
    )
    n = (
        session.query(TimeSeries)
        .filter(TimeSeries.series_id.in_(sm_ids))
        .delete(synchronize_session=False)
    )
    session.query(SeriesMetadata).filter(SeriesMetadata.indicator_id.in_(ind_ids)).delete(synchronize_session=False)
    for ind in inds:
        session.delete(ind)
    session.delete(gov)
    session.commit()
    print(f"statsgov 已删除：{len(inds)} 指标 / {len(sm_ids)} 元数据 / time_series {n} 行")
else:
    print("statsgov 源不存在，跳过清理")

# --- 2) 注册 akshare 目录 ---------------------------------------------------
src_ak = session.scalar(select(DataSource).where(DataSource.code == "akshare"))
ak = AKShareConnector()
register_indicators(session, src_ak, ak.list_indicators())
session.commit()

# --- 3) 回填新序列 ----------------------------------------------------------
for code in NEW_SERIES:
    ind = session.scalar(select(Indicator).where(Indicator.code == code))
    if ind is None:
        print(f"{code}: 指标未注册，跳过")
        continue
    sm = _ensure_series_metadata(session, ind)
    session.commit()
    try:
        obs = ak.fetch_series(code, start=date(1970, 1, 1), end=date.today())
    except Exception as exc:
        print(f"{code}: 抓取失败 {type(exc).__name__}: {str(exc)[:100]}")
        continue
    if not obs:
        print(f"{code}: 空结果")
        continue
    n = sync_series(session, sm, obs)
    session.commit()
    latest = max(obs, key=lambda o: o.timestamp)
    print(
        f"{code}: 入库 {n} 条，{min(o.timestamp for o in obs).date()} → "
        f"{latest.timestamp.date()} = {latest.value}"
    )
session.close()
print("DONE")
