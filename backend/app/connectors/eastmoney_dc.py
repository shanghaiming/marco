"""EastmoneyDatacenterConnector — 东方财富数据中心 JSON 报表 + 行情 K 线（akshare 未封装的中国序列）。

- USD/CNH 日线：push2his K 线（secid=133.USDCNH），2010-08 起；
- A 股 IPO 募资月度合计 / 家数：RPTA_APP_IPOAPPLY 按 LISTING_DATE 归月；
- 重要股东增减持月度金额：RPT_SHARE_HOLDER_INCREASE（无金额列，万股×元→亿元）按 END_DATE 归月；
- 地方政府债月度发行：RPT_BOND_LOCAL_GOVERNMENT 按 ISSUE_DATE 归月，按 BOND_NAME 区分专项/一般/再融资。
datacenter 分页上限 500（IPO 报表 5000），filter 为 SQL 风格字符串。
"""
import logging
import re
from datetime import UTC, date, datetime
from decimal import Decimal
from functools import lru_cache

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from app.connectors.base import BaseConnector, IndicatorDef, Observation

logger = logging.getLogger(__name__)

_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"}
_DC_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
_KLINE_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8), reraise=True)
def _get_json(url: str, params: dict) -> dict:
    r = requests.get(url, headers=_UA, params=params, timeout=(15, 60))
    r.raise_for_status()
    return r.json()


def _month_start(d: object) -> date | None:
    m = re.search(r"(\d{4})-(\d{2})", str(d))
    return date(int(m.group(1)), int(m.group(2)), 1) if m else None


def _dec(v: object) -> Decimal | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if f != f else Decimal(str(f))


@lru_cache(maxsize=16)
def _dc_rows(report: str, filt: str, sort: str, page_size: int) -> tuple[dict, ...]:
    rows: list[dict] = []
    page = 1
    while True:
        js = _get_json(
            _DC_URL,
            {
                "reportName": report,
                "columns": "ALL",
                "filter": filt,
                "sortColumns": sort,
                "sortTypes": "-1",
                "pageSize": str(page_size),
                "pageNumber": str(page),
                "source": "WEB",
                "client": "WEB",
            },
        )
        result = js.get("result") or {}
        data = result.get("data") or []
        rows.extend(data)
        if page >= int(result.get("pages") or 1) or not data:
            break
        page += 1
    return tuple(rows)


def _date_filter(col: str, start: date | None, end: date | None) -> str:
    lo = (start or date(1990, 1, 1)).isoformat()
    hi = (end or date.today()).isoformat()
    return f'({col}>=\'{lo}\')({col}<=\'{hi}\')'


@lru_cache(maxsize=4)
def _usdcnh(start: date, end: date) -> list[Observation]:
    js = _get_json(
        _KLINE_URL,
        {
            "secid": "133.USDCNH",
            "klt": "101",
            "fqt": "1",
            "beg": start.strftime("%Y%m%d"),
            "end": end.strftime("%Y%m%d"),
            "fields1": "f1,f2,f3,f4,f5,f6",
            "fields2": "f51,f52,f53,f54,f55,f56,f57",
        },
    )
    obs: list[Observation] = []
    for line in ((js.get("data") or {}).get("klines") or []):
        parts = line.split(",")
        value = _dec(parts[2]) if len(parts) > 2 else None
        if value is None:
            continue
        ts = datetime.strptime(parts[0], "%Y-%m-%d").replace(tzinfo=UTC)
        obs.append(Observation("CN_USDCNH", ts, value))
    return obs


def _sum_by_month(rows: tuple[dict, ...], date_col: str, amount_fn) -> dict[date, Decimal]:
    out: dict[date, Decimal] = {}
    for r in rows:
        m = _month_start(r.get(date_col))
        amount = amount_fn(r)
        if m is None or amount is None:
            continue
        out[m] = out.get(m, Decimal(0)) + amount
    return out


def _count_by_month(rows: tuple[dict, ...], date_col: str) -> dict[date, Decimal]:
    return _sum_by_month(rows, date_col, lambda r: Decimal(1))


def _holder_amount(direction: str):
    def fn(r: dict) -> Decimal | None:
        if str(r.get("DIRECTION", "")).strip() != direction:
            return None
        num = _dec(r.get("CHANGE_NUM"))  # 万股
        price = _dec(r.get("CLOSE_PRICE"))
        if num is None or price is None or num <= 0:
            return None
        return Decimal(str(round(float(num * price) / 1e4, 4)))  # 万股×元=万元 → 亿元

    return fn


def _bond_amount(kind: str):
    def fn(r: dict) -> Decimal | None:
        name = str(r.get("BOND_NAME", ""))
        is_special = "专项" in name
        is_refi = "再融资" in name
        if kind == "special" and not (is_special and not is_refi):
            return None
        if kind == "special_refi" and not (is_special and is_refi):
            return None
        if kind == "general" and (is_special or is_refi):
            return None
        return _dec(r.get("ISSUE_SCALE"))

    return fn


_CATALOG = [
    IndicatorDef("CN_USDCNH", "CN_USDCNH", "美元兑离岸人民币 CNH", "D", "cny_per_usd", "fx", "CN",
                 description="2010-08 起日频（东财 K 线 133.USDCNH）：离岸市场价——与在岸中间价之差=贬值预期/资本管制压力的市场读数。"),
    IndicatorDef("CN_IPO_FUNDS_MONTHLY", "CN_IPO_FUNDS_MONTHLY", "A股IPO募资总额（月度，亿元）", "M", "100m_cny", "equity_micro", "CN",
                 description="按上市日归月的 IPO 募资合计（东财 RPTA_APP_IPOAPPLY，TOTAL_RAISE_FUNDS 亿元）——一级市场抽血速度。"),
    IndicatorDef("CN_IPO_COUNT_MONTHLY", "CN_IPO_COUNT_MONTHLY", "A股IPO上市家数（月度）", "M", "count", "equity_micro", "CN",
                 description="按上市日归月的 IPO 家数——发行节奏（IPO 暂停/提速是政策态度温度计）。"),
    IndicatorDef("CN_HOLDER_NET_BUY_MONTHLY", "CN_HOLDER_NET_BUY_MONTHLY", "重要股东净增持（月度，亿元）", "M", "100m_cny", "sentiment", "CN",
                 description="东财 RPT_SHARE_HOLDER_INCREASE 按 END_DATE 归月：Σ增持(万股×收盘价) − Σ减持——产业资本买卖的净额（无官方金额列，为近似值）。"),
    IndicatorDef("CN_HOLDER_BUY_MONTHLY", "CN_HOLDER_BUY_MONTHLY", "重要股东增持金额（月度，亿元）", "M", "100m_cny", "sentiment", "CN",
                 description="同表增持方向合计（近似值：变动股数×公告日收盘价）。"),
    IndicatorDef("CN_HOLDER_SELL_MONTHLY", "CN_HOLDER_SELL_MONTHLY", "重要股东减持金额（月度，亿元）", "M", "100m_cny", "sentiment", "CN",
                 description="同表减持方向合计（近似值）——减持潮是高点的产业资本投票。"),
    IndicatorDef("CN_LGSB_SPECIAL_MONTHLY", "CN_LGSB_SPECIAL_MONTHLY", "新增专项债发行（月度，亿元）", "M", "100m_cny", "fiscal", "CN",
                 description="东财 RPT_BOND_LOCAL_GOVERNMENT 按 ISSUE_DATE 归月，债券简称含「专项」且不含「再融资」——增量财政刺激的官方进度条。"),
    IndicatorDef("CN_LGSB_SPECIAL_REFI_MONTHLY", "CN_LGSB_SPECIAL_REFI_MONTHLY", "再融资专项债发行（月度，亿元）", "M", "100m_cny", "fiscal", "CN",
                 description="简称含「再融资专项」——借新还旧的专项债，不形成新增支出。"),
    IndicatorDef("CN_LGSB_GENERAL_MONTHLY", "CN_LGSB_GENERAL_MONTHLY", "一般债券发行（月度，亿元）", "M", "100m_cny", "fiscal", "CN",
                 description="简称不含「专项」「再融资」的地方一般债。"),
]


class EastmoneyDatacenterConnector(BaseConnector):
    source_code = "em"

    def fetch_series(self, series_id: str, start: date | None = None, end: date | None = None) -> list[Observation]:
        if series_id not in {d.code for d in _CATALOG}:
            return []
        # 事件日过滤 + 按月聚合；起始月若被 start 截断会由末尾的 start 过滤剔除
        agg_lo = start or date(1990, 1, 1)
        hi = end or date.today()
        by_month: dict[date, Decimal] = {}
        if series_id == "CN_USDCNH":
            obs = _usdcnh(agg_lo, hi)
        elif series_id in ("CN_IPO_FUNDS_MONTHLY", "CN_IPO_COUNT_MONTHLY"):
            rows = _dc_rows("RPTA_APP_IPOAPPLY", _date_filter("LISTING_DATE", agg_lo, hi), "LISTING_DATE", 5000)
            if series_id == "CN_IPO_FUNDS_MONTHLY":
                by_month = _sum_by_month(rows, "LISTING_DATE", lambda r: _dec(r.get("TOTAL_RAISE_FUNDS")))
            else:
                by_month = _count_by_month(rows, "LISTING_DATE")
            obs = []
        elif series_id.startswith("CN_HOLDER_"):
            rows = _dc_rows("RPT_SHARE_HOLDER_INCREASE", _date_filter("END_DATE", agg_lo, hi), "END_DATE", 500)
            buy = _sum_by_month(rows, "END_DATE", _holder_amount("增持"))
            sell = _sum_by_month(rows, "END_DATE", _holder_amount("减持"))
            if series_id == "CN_HOLDER_BUY_MONTHLY":
                by_month = buy
            elif series_id == "CN_HOLDER_SELL_MONTHLY":
                by_month = sell
            else:
                by_month = {m: buy.get(m, Decimal(0)) - sell.get(m, Decimal(0)) for m in set(buy) | set(sell)}
            obs = []
        elif series_id.startswith("CN_LGSB_"):
            rows = _dc_rows("RPT_BOND_LOCAL_GOVERNMENT", _date_filter("ISSUE_DATE", agg_lo, hi), "ISSUE_DATE", 500)
            kind = {"CN_LGSB_SPECIAL_MONTHLY": "special", "CN_LGSB_SPECIAL_REFI_MONTHLY": "special_refi"}.get(series_id, "general")
            by_month = _sum_by_month(rows, "ISSUE_DATE", _bond_amount(kind))
            obs = []
        else:
            return []
        if by_month:
            obs = [Observation(series_id, datetime(m.year, m.month, 1, tzinfo=UTC), v) for m, v in sorted(by_month.items())]
        if start:
            obs = [o for o in obs if o.timestamp.date() >= start]
        if end:
            obs = [o for o in obs if o.timestamp.date() <= end]
        return obs

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)
