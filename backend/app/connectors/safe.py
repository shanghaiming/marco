"""SafeConnector — 国家外汇管理局 银行结售汇 + 银行代客涉外收付款（月度）。

SAFE 不按月发 HTML 表，而是在两个落地页各挂一份「时间序列」Excel（宽表：行=项目、
列=月份），每月整文件更新一次；文件 URL 含哈希且每月变，必须从落地页解析。
"""
import io
import logging
import re
from datetime import UTC, date, datetime
from decimal import Decimal
from functools import lru_cache

import pandas as pd
import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from app.connectors.base import BaseConnector, IndicatorDef, Observation

logger = logging.getLogger(__name__)

_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"}
_LANDING_SETTLE = "https://www.safe.gov.cn/safe/2023/0215/22329.html"
_LANDING_FC = "https://www.safe.gov.cn/safe/2018/0419/8806.html"
_EXCEL_SERIAL_EPOCH = date(1899, 12, 30)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8), reraise=True)
def _get(url: str) -> requests.Response:
    r = requests.get(url, headers=_UA, timeout=(15, 120))
    r.raise_for_status()
    r.encoding = "utf-8"
    return r


def _norm(label: object) -> str:
    return re.sub(r"\s+", "", str(label)).replace("（", "(").replace("）", ")")


def _to_decimal(v: object) -> Decimal | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f:
        return None
    return Decimal(str(round(f, 4)))


def _latest_file_url(landing: str) -> str:
    """落地页里同一天挂多份历史文件；取路径日期最新的那份。"""
    r = _get(landing)
    links = re.findall(r'href="([^"]*safe/file/file/(\d{8})/[^"]+?\.(?:xlsx|xls))"', r.text)
    if not links:
        raise RuntimeError(f"SAFE landing page has no time-series file: {landing}")
    path, _ = max(links, key=lambda t: t[1])
    return "https://www.safe.gov.cn" + path if path.startswith("/") else path


def _load_wide_table(url: str, sheet: str) -> pd.DataFrame:
    resp = _get(url)
    engine = "openpyxl" if url.endswith(".xlsx") else "xlrd"
    df = pd.read_excel(io.BytesIO(resp.content), sheet_name=sheet, header=None, engine=engine)
    header = df.iloc[3, 2:]
    months: list[date] = []
    for v in header:
        if hasattr(v, "year") and not pd.isna(v):
            months.append(date(v.year, v.month, 1))
        else:
            try:
                serial = float(v)
            except (TypeError, ValueError):
                months.append(None)
                continue
            months.append(None if serial != serial else _month_of_serial(serial))
    keep = [i for i, m in enumerate(months) if m is not None]
    body = df.iloc[4:, :].reset_index(drop=True)
    out = pd.DataFrame(
        {
            str(months[i]): pd.to_numeric(body.iloc[:, 2 + i], errors="coerce")
            for i in keep
        }
    )
    out.insert(0, "label", body.iloc[:, 0].map(_norm))
    return out


def _month_of_serial(serial: float) -> date:
    d = _EXCEL_SERIAL_EPOCH + pd.Timedelta(days=int(serial))
    return date(d.year, d.month, 1)


@lru_cache(maxsize=2)
def _fetch_table(landing: str, sheet: str) -> pd.DataFrame:
    return _load_wide_table(_latest_file_url(landing), sheet)


def _row_index(df: pd.DataFrame, label: str, start: int = 0) -> int:
    hits = df.index[df["label"] == label].tolist()
    hits = [h for h in hits if h >= start]
    if not hits:
        raise KeyError(f"SAFE row not found: {label} (from {start})")
    return hits[0]


def _settle_rows() -> dict[str, pd.Series]:
    df = _fetch_table(_LANDING_SETTLE, "以美元计价（月度）")
    i_settle = _row_index(df, "一、结汇")
    i_sales = _row_index(df, "二、售汇")
    return {
        "CN_SAFE_SETTLE_USD": df.loc[i_settle],
        "CN_SAFE_SETTLE_CAPITAL_USD": df.loc[_row_index(df, "2.资本与金融项目", i_settle)],
        "CN_SAFE_SALES_USD": df.loc[i_sales],
        "CN_SAFE_SALES_CAPITAL_USD": df.loc[_row_index(df, "2.资本与金融项目", i_sales)],
        "CN_SAFE_NET_USD": df.loc[_row_index(df, "三、差额")],
        "CN_SAFE_FORWARD_USD": df.loc[_row_index(df, "四、远期结售汇签约额")],
    }


def _fc_rows() -> dict[str, pd.Series]:
    df = _fetch_table(_LANDING_FC, "以美元计值（月度）")
    i_in = _row_index(df, "一、收入")
    i_out = _row_index(df, "二、支出")
    return {
        "CN_SAFE_FC_RECEIPTS_USD": df.loc[i_in],
        "CN_SAFE_FC_SEC_IN_USD": df.loc[_row_index(df, "证券投资", i_in)],
        "CN_SAFE_FC_PAYMENTS_USD": df.loc[i_out],
        "CN_SAFE_FC_SEC_OUT_USD": df.loc[_row_index(df, "证券投资", i_out)],
        "CN_SAFE_FC_NET_USD": df.loc[_row_index(df, "三、收支差额")],
   }


@lru_cache(maxsize=1)
def _all_rows() -> dict[str, pd.Series]:
    rows = _settle_rows()
    rows.update(_fc_rows())
    return rows


# 结售汇 = 银行与客户之间的人民币/外币买卖；差额 > 0 = 客户净卖外汇（贬值压力的镜像）。
_CATALOG = [
    IndicatorDef("CN_SAFE_SETTLE_USD", "CN_SAFE_SETTLE_USD", "银行结汇（亿美元，当月）", "M", "100m_usd", "fx", "CN",
                 description="2010-01 起月度（外汇局时间序列表）：银行代客+自身结汇合计——企业与居民把外币换成人民币的规模。"),
    IndicatorDef("CN_SAFE_SETTLE_CAPITAL_USD", "CN_SAFE_SETTLE_CAPITAL_USD", "资本与金融项目结汇（亿美元，当月）", "M", "100m_usd", "fx", "CN",
                 description="2010-01 起月度：结汇中的资本与金融项目（直接投资/证券投资等）——跨境资本流入换汇的官方口径。"),
    IndicatorDef("CN_SAFE_SALES_USD", "CN_SAFE_SALES_USD", "银行售汇（亿美元，当月）", "M", "100m_usd", "fx", "CN",
                 description="2010-01 起月度：银行代客+自身售汇合计——企业与居民买外汇的规模（换汇出境/购汇还款）。"),
    IndicatorDef("CN_SAFE_SALES_CAPITAL_USD", "CN_SAFE_SALES_CAPITAL_USD", "资本与金融项目售汇（亿美元，当月）", "M", "100m_usd", "fx", "CN",
                 description="2010-01 起月度：售汇中的资本与金融项目——资本外流的换汇口径（2015-16 与 2022-23 两轮外流的第一现场）。"),
    IndicatorDef("CN_SAFE_NET_USD", "CN_SAFE_NET_USD", "银行结售汇差额（亿美元，当月）", "M", "100m_usd", "fx", "CN",
                 description="2010-01 起月度：结汇−售汇。正值=客户净供给外汇（升值压力），负值=净购汇（贬值压力）——中间价逆周期因子影子的官方镜像。"),
    IndicatorDef("CN_SAFE_FORWARD_USD", "CN_SAFE_FORWARD_USD", "远期结售汇签约额（亿美元，当月）", "M", "100m_usd", "fx", "CN",
                 description="2010-01 起月度：远期结售汇当月签约——企业汇率套保需求，急升=贬值预期升温。"),
    IndicatorDef("CN_SAFE_FC_RECEIPTS_USD", "CN_SAFE_FC_RECEIPTS_USD", "银行代客涉外收入（亿美元，当月）", "M", "100m_usd", "fx", "CN",
                 description="2010-02 起月度（外汇局涉外收付款表）：代客涉外收款总额。"),
    IndicatorDef("CN_SAFE_FC_PAYMENTS_USD", "CN_SAFE_FC_PAYMENTS_USD", "银行代客涉外支出（亿美元，当月）", "M", "100m_usd", "fx", "CN",
                 description="2010-02 起月度：代客涉外付款总额。"),
    IndicatorDef("CN_SAFE_FC_NET_USD", "CN_SAFE_FC_NET_USD", "银行代客涉外收付款差额（亿美元，当月）", "M", "100m_usd", "fx", "CN",
                 description="2010-02 起月度：涉外收入−支出。跨境资金流动的官方口径（含限额下免申报），与结售汇差额共同刻画资金流向。"),
    IndicatorDef("CN_SAFE_FC_SEC_IN_USD", "CN_SAFE_FC_SEC_IN_USD", "证券投资涉外流入（亿美元，当月）", "M", "100m_usd", "fx", "CN",
                 description="2010-02 起月度：涉外收入中的证券投资分项——外资买 A 股/债券的官方流量口径。"),
    IndicatorDef("CN_SAFE_FC_SEC_OUT_USD", "CN_SAFE_FC_SEC_OUT_USD", "证券投资涉外流出（亿美元，当月）", "M", "100m_usd", "fx", "CN",
                 description="2010-02 起月度：涉外支出中的证券投资分项——境内资金买海外证券的流量口径。"),
]


def _to_observations(code: str, row: pd.Series) -> list[Observation]:
    obs: list[Observation] = []
    for col, v in row.items():
        if col == "label":
            continue
        value = _to_decimal(v)
        if value is None:
            continue
        ts = datetime.strptime(str(col)[:10], "%Y-%m-%d").replace(tzinfo=UTC)
        obs.append(Observation(code, ts, value))
    return obs


class SafeConnector(BaseConnector):
    source_code = "safe"

    def fetch_series(self, series_id: str, start: date | None = None, end: date | None = None) -> list[Observation]:
        if series_id not in {d.code for d in _CATALOG}:
            return []
        obs = _to_observations(series_id, _all_rows()[series_id])
        if start:
            obs = [o for o in obs if o.timestamp.date() >= start]
        if end:
            obs = [o for o in obs if o.timestamp.date() <= end]
        return obs

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)
