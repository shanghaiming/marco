"""MofConnector — 财政部国库司《X年X月财政收支情况》月度散文解析（2008+）。

财政部没有月度收支表，只有每月一篇散文（TRS 编辑器把数字拆进 <p><span>）。分项金额
（累计值，亿元）与累计同比用正则从正文抽；单月值由相邻累计差分得到（3-12 月；1-2 月合并发布）。
列表页静态分页（index.htm、index_1.htm…），文章 URL 形如 ./YYYYMM/tYYYYMMDD_NNNNNNN.htm。
"""
import logging
import re
import time
from datetime import UTC, date, datetime
from decimal import Decimal
from functools import lru_cache

import requests
from lxml import html as LH
from tenacity import retry, stop_after_attempt, wait_exponential

from app.connectors.base import BaseConnector, IndicatorDef, Observation

logger = logging.getLogger(__name__)

_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"}
_LIST_URL = "https://gks.mof.gov.cn/tongjishuju/"
_FW = str.maketrans("０１２３４５６７８９．％，", "0123456789.%,")

_TITLE_RE = re.compile(r"^(\d{4})年(\d{1,2})(?:-(\d{1,2}))?月(?:份)?(?:公共)?财政收支情况$")
# 季度/半年/全年文与月度文重复（同一累计口径），只作缺月时的兜底。
_FALLBACK_RE = re.compile(r"^(\d{4})年(一季度|上半年|前三季度|全年|)财政收支情况$")
_FALLBACK_MONTH = {"一季度": 3, "上半年": 6, "前三季度": 9, "": 12, "全年": 12}

_ITEMS: dict[str, tuple[str, ...]] = {
    "REVENUE": ("全国一般公共预算收入", "全国公共财政收入", "全国财政收入"),
    "TAX": ("税收收入",),
    "NONTAX": ("非税收入",),
    "VAT": ("国内增值税",),
    "EXCISE": ("国内消费税",),
    "CIT": ("企业所得税",),
    "IIT": ("个人所得税",),
    "IMPORT_TAX": ("进口货物增值税、消费税",),
    "TARIFF": ("关税",),
    "SPEND": ("全国一般公共预算支出", "全国公共财政支出", "全国财政支出"),
}

ParsedItem = tuple[Decimal, Decimal | None]  # (累计值 亿元, 累计同比 %)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8), reraise=True)
def _get(url: str) -> requests.Response:
    r = requests.get(url, headers=_UA, timeout=(15, 60))
    r.raise_for_status()
    r.encoding = "utf-8"
    return r


def _norm_text(raw: str) -> str:
    text = "".join(LH.fromstring(raw).xpath("//p//text()"))
    return re.sub(r"\s+", "", text.translate(_FW))


def _parse_items(text: str) -> dict[str, ParsedItem]:
    out: dict[str, ParsedItem] = {}
    for key, names in _ITEMS.items():
        for name in names:
            m = re.search(re.escape(name) + r"([\d,.]+)亿元[^。]{0,40}?(增长|下降)([\d.]+)%", text)
            if m:
                level = Decimal(m.group(1).replace(",", ""))
                yoy = Decimal(m.group(3)) * (1 if m.group(2) == "增长" else -1)
                out[key] = (level, yoy)
                break
    return out


@lru_cache(maxsize=1)
def _list_articles() -> tuple[tuple[date, str, int], ...]:
    """返回 (期间终止月, 文章 URL, 优先级)；优先级 0=月度文，1=季度/全年兜底文。"""
    found: dict[str, tuple[date, int]] = {}
    page = 0
    total_pages = 1
    while page < total_pages:
        name = "index.htm" if page == 0 else f"index_{page}.htm"
        r = _get(_LIST_URL + name)
        if page == 0:
            m = re.search(r"createPageHTML\((\d+),", r.text)
            total_pages = int(m.group(1)) if m else 1
        for ym, d, n, title in re.findall(r'href="\./(\d{6})/t(\d{8})_(\d+)\.htm"[^>]*>([^<]*)<', r.text):
            title = title.strip().translate(_FW)
            url = f"{_LIST_URL}{ym}/t{d}_{n}.htm"
            m = _TITLE_RE.match(title)
            if m:
                period = date(int(m.group(1)), int(m.group(3) or m.group(2)), 1)
                cand = (period, 0)
            else:
                m = _FALLBACK_RE.match(title)
                if not m:
                    continue
                cand = (date(int(m.group(1)), _FALLBACK_MONTH[m.group(2)], 1), 1)
            if url not in found:
                found[url] = cand
        page += 1
    # 同一期间月度文（prio 0）优先于季度/全年兜底文（prio 1）
    articles = sorted(((period, -prio, url) for url, (period, prio) in found.items()), reverse=True)
    chosen: dict[date, str] = {}
    for period, neg_prio, url in articles:
        if period not in chosen:
            chosen[period] = url
    return tuple((period, url, -neg_prio) for period, neg_prio, url in articles if chosen[period] == url)


@lru_cache(maxsize=256)
def _parse_article(url: str) -> dict[str, ParsedItem]:
    return _parse_items(_norm_text(_get(url).text))


@lru_cache(maxsize=4)
def _monthly_table(since: date) -> dict[date, dict[str, ParsedItem]]:
    """逐月累计表：{期间终止月: {项目: (累计值, 同比)}}，只抓 since 之后的文章。"""
    table: dict[date, dict[str, ParsedItem]] = {}
    for period, url, _prio in _list_articles():
        if period < since:
            continue
        try:
            table[period] = _parse_article(url)
        except Exception as exc:  # 单篇失败不拖垮整表
            logger.warning("MOF article %s failed: %s", url, exc)
        time.sleep(0.15)
    return table


def _single_month(table: dict[date, dict[str, ParsedItem]], period: date, key: str) -> Decimal | None:
    """3-12 月单月值 = 本期累计 − 上月累计（1-2 月合并发布，1/2 月无单月）。"""
    if period.month < 3:
        return None
    prev_month = period.month - 1
    prev = table.get(date(period.year, prev_month, 1))
    cur = table.get(period)
    if not prev or not cur or key not in prev or key not in cur:
        return None
    return cur[key][0] - prev[key][0]


def _build_series(table: dict[date, dict[str, ParsedItem]], code: str) -> list[Observation]:
    parts = code.removeprefix("CN_MOF_")
    obs: list[Observation] = []
    for period in sorted(table):
        items = table[period]
        ts = datetime(period.year, period.month, 1, tzinfo=UTC)
        if parts.endswith("_MONTH_YOY"):
            key = parts[: -len("_MONTH_YOY")]
            cur = _single_month(table, period, key)
            base = _single_month(table, date(period.year - 1, period.month, 1), key)
            if cur is not None and base:
                obs.append(Observation(code, ts, Decimal(str(round(float(cur / base - 1) * 100, 2)))))
        elif parts.endswith("_MONTH"):
            cur = _single_month(table, period, parts[: -len("_MONTH")])
            if cur is not None:
                obs.append(Observation(code, ts, cur))
        elif parts.endswith("_CUM_YOY"):
            item = items.get(parts[: -len("_CUM_YOY")])
            if item and item[1] is not None:
                obs.append(Observation(code, ts, item[1]))
        elif parts.endswith("_CUM"):
            item = items.get(parts[: -len("_CUM")])
            if item:
                obs.append(Observation(code, ts, item[0]))
    return obs


# 2008-08 起官网在线存档；2013-03 之前为「公共财政收入」旧口径与全角数字，解析器已兼容。
_CATALOG = [
    IndicatorDef("CN_MOF_REVENUE_CUM", "CN_MOF_REVENUE_CUM", "全国一般公共预算收入（年初累计，亿元）", "M", "100m_cny", "fiscal", "CN",
                 description="财政部月度《财政收支情况》正文抽取（累计值）：1-2 月合并发布，全年文兜底 12 月。"),
    IndicatorDef("CN_MOF_REVENUE_CUM_YOY", "CN_MOF_REVENUE_CUM_YOY", "全国一般公共预算收入累计同比", "M", "%", "fiscal", "CN",
                 description="正文「同比增长 X%」原值（累计口径），下降记负。"),
    IndicatorDef("CN_MOF_REVENUE_MONTH", "CN_MOF_REVENUE_MONTH", "全国一般公共预算收入（单月，亿元）", "M", "100m_cny", "fiscal", "CN",
                 description="相邻累计差分得到的单月值（3-12 月有值；1-2 月合并发布无单月）。"),
    IndicatorDef("CN_MOF_REVENUE_MONTH_YOY", "CN_MOF_REVENUE_MONTH_YOY", "全国一般公共预算收入单月同比", "M", "%", "fiscal", "CN",
                 description="单月值对上年同月差分比（3-12 月）。"),
    IndicatorDef("CN_MOF_TAX_CUM_YOY", "CN_MOF_TAX_CUM_YOY", "税收收入累计同比", "M", "%", "fiscal", "CN",
                 description="正文税收收入累计同比——与 CN_NATIONAL_TAX_Q_YOY（税务局季度）互证。"),
    IndicatorDef("CN_MOF_NONTAX_CUM_YOY", "CN_MOF_NONTAX_CUM_YOY", "非税收入累计同比", "M", "%", "fiscal", "CN",
                 description="非税收入（罚没/行政收费/国有资源有偿使用等）累计同比——税收乏力时的「非税冲量」温度计。"),
    IndicatorDef("CN_MOF_VAT_CUM_YOY", "CN_MOF_VAT_CUM_YOY", "国内增值税累计同比", "M", "%", "fiscal", "CN",
                 description="国内增值税累计同比——消费与工业活动的税基镜像。"),
    IndicatorDef("CN_MOF_EXCISE_CUM_YOY", "CN_MOF_EXCISE_CUM_YOY", "国内消费税累计同比", "M", "%", "fiscal", "CN",
                 description="国内消费税累计同比（烟酒油车为主）。"),
    IndicatorDef("CN_MOF_CIT_CUM_YOY", "CN_MOF_CIT_CUM_YOY", "企业所得税累计同比", "M", "%", "fiscal", "CN",
                 description="企业所得税累计同比——企业利润的税务口径。"),
    IndicatorDef("CN_MOF_IIT_CUM", "CN_MOF_IIT_CUM", "个人所得税（年初累计，亿元）", "M", "100m_cny", "fiscal", "CN",
                 description="正文抽取的个人所得税累计值——此前库内无任何个税序列。"),
    IndicatorDef("CN_MOF_IIT_CUM_YOY", "CN_MOF_IIT_CUM_YOY", "个人所得税累计同比", "M", "%", "fiscal", "CN",
                 description="个人所得税累计同比——居民收入与年终奖入库节奏的税务口径。"),
    IndicatorDef("CN_MOF_IIT_MONTH", "CN_MOF_IIT_MONTH", "个人所得税（单月，亿元）", "M", "100m_cny", "fiscal", "CN",
                 description="累计差分得到的单月个税（3-12 月）：就业/薪酬与资本利得入库的月度脉搏。"),
    IndicatorDef("CN_MOF_IIT_MONTH_YOY", "CN_MOF_IIT_MONTH_YOY", "个人所得税单月同比", "M", "%", "fiscal", "CN",
                 description="单月个税对上年同月的增速（3-12 月）。"),
    IndicatorDef("CN_MOF_IMPORT_TAX_CUM_YOY", "CN_MOF_IMPORT_TAX_CUM_YOY", "进口货物增值税、消费税累计同比", "M", "%", "fiscal", "CN",
                 description="进口环节税累计同比——与海关进口同比互证的进口税基。"),
    IndicatorDef("CN_MOF_TARIFF_CUM_YOY", "CN_MOF_TARIFF_CUM_YOY", "关税累计同比", "M", "%", "fiscal", "CN",
                 description="关税累计同比——贸易摩擦与降税的直接财政读数。"),
    IndicatorDef("CN_MOF_SPEND_CUM", "CN_MOF_SPEND_CUM", "全国一般公共预算支出（年初累计，亿元）", "M", "100m_cny", "fiscal", "CN",
                 description="正文抽取的支出累计值——财政脉冲的支出腿。"),
    IndicatorDef("CN_MOF_SPEND_CUM_YOY", "CN_MOF_SPEND_CUM_YOY", "全国一般公共预算支出累计同比", "M", "%", "fiscal", "CN",
                 description="支出累计同比，下降记负。"),
    IndicatorDef("CN_MOF_SPEND_MONTH", "CN_MOF_SPEND_MONTH", "全国一般公共预算支出（单月，亿元）", "M", "100m_cny", "fiscal", "CN",
                 description="相邻累计差分得到的单月支出（3-12 月；12 月常为财政支出「突击花钱」峰）。"),
]


class MofConnector(BaseConnector):
    source_code = "mof"

    def fetch_series(self, series_id: str, start: date | None = None, end: date | None = None) -> list[Observation]:
        if series_id not in {d.code for d in _CATALOG}:
            return []
        since = date(2008, 1, 1)
        if start:
            # 差分需要上月与上年同月，向前多取 13 个月
            y, m = start.year, start.month - 13
            while m <= 0:
                y, m = y - 1, m + 12
            since = date(max(y, 2008), m, 1)
        table = _monthly_table(since)
        obs = _build_series(table, series_id)
        if start:
            obs = [o for o in obs if o.timestamp.date() >= start]
        if end:
            obs = [o for o in obs if o.timestamp.date() <= end]
        return obs

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)
