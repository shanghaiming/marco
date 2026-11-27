"""PbocSurveyConnector — 中国人民银行季度问卷调查（城镇储户 / 银行家 / 企业家）PDF 解析。

三份季度报告同在 pbc.gov.cn 栏目 116227（2015 年前为「综述」HTML 正文，之后为 PDF 附件，每份 4-6 页）。当前季各指数
在正文散文里（“贷款总体需求指数为 55.5%”），附件表只给最近 13 季且银行家/企业家表的列头在
文本抽取时错位——因此以散文为准、按报告逐季回溯；储户只收 2013Q4 起的「报告」（之前的「综述」是净值口径，不可比），
附件表（单行、列序固定）只用来补漏。
"""
import io
import logging
import re
from datetime import UTC, date, datetime
from decimal import Decimal
from functools import lru_cache

import pdfplumber
import requests
from lxml import html as LH
from tenacity import retry, stop_after_attempt, wait_exponential

from app.connectors.base import BaseConnector, IndicatorDef, Observation

logger = logging.getLogger(__name__)

_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"}
_BASE = "http://www.pbc.gov.cn"
_LIST = _BASE + "/diaochatongjisi/116219/116227/index.html"
_PAGE = _BASE + "/diaochatongjisi/116219/116227/11874-{n}.html"
_ARTICLE_RE = re.compile(r'href="(/diaochatongjisi/116219/116227/[^"]+/index\.html)"[^>]*>([^<]*)<')
_TITLE_RE = re.compile(r"^(?:人民银行发布)?(\d{4})年第?([1-4一二三四])季度(?:全国)?(城镇储户|银行家|企业家)问卷调查(报告|综述)$")
_QUARTER = {"一": 1, "二": 2, "三": 3, "四": 4, "1": 1, "2": 2, "3": 3, "4": 4}

# 报告类型 → [(代码, 正则片段)]；正则片段后接 `指数?为\s*([\d.]+)%`（散文被压成一行后匹配）
_PROSE: dict[str, list[tuple[str, str]]] = {
    "城镇储户": [
        ("CN_PB_HH_INCOME_FEEL", r"收入感受指数"),
        ("CN_PB_HH_INCOME_CONF", r"收入信心指数"),
        ("CN_PB_HH_EMPLOY_FEEL", r"就业感受指数"),
        ("CN_PB_HH_EMPLOY_EXPECT", r"就业预期指数"),
        ("CN_PB_HH_PRICE_EXPECT", r"物价预期指数"),
        ("CN_PB_HH_PRICE_SAT", r"物价满意指数"),
    ],
    "银行家": [
        ("CN_PB_BK_MACRO_HEAT", r"银行家宏观经济热度指数"),
        ("CN_PB_BK_CLIMATE", r"银行业景气指数"),
        ("CN_PB_BK_PROFIT", r"银行盈利指数"),
        ("CN_PB_BK_LOAN_DEMAND", r"贷款总体需求指数"),
        ("CN_PB_BK_POLICY_FEEL", r"货币政策感受指数"),
    ],
    "企业家": [
        ("CN_PB_ENT_MACRO_HEAT", r"企业家宏观经济热度指数"),
        ("CN_PB_ENT_CONF", r"企业家信心指数"),
        ("CN_PB_ENT_SALES_PRICE_FEEL", r"产品销售价格感受指数"),
        ("CN_PB_ENT_RAW_PRICE_FEEL", r"原材料购进价格感受指数"),
        ("CN_PB_ENT_EXPORT_ORDERS", r"出口订单指数"),
        ("CN_PB_ENT_DOMESTIC_ORDERS", r"国内订单指数"),
        ("CN_PB_ENT_CASH_TURNOVER", r"资金周转指数"),
        ("CN_PB_ENT_COLLECTION", r"销货款回笼指数"),
        ("CN_PB_ENT_BOOM", r"经营景气指数"),
        ("CN_PB_ENT_PROFIT", r"(?<!银行)盈利指数"),
    ],
}
# 旧版报告的别名：仅在正名都没匹配到时启用（避免「制造业贷款需求指数」冒充总体需求）
_PROSE_FALLBACK: dict[str, list[tuple[str, str]]] = {
    # 2010 年前的综述只报「贷款需求指数」总指数；排除分行业同名指数
    "银行家": [("CN_PB_BK_LOAN_DEMAND", r"(?<!制造业)(?<!基础设施)(?<!批发零售业)(?<!大型企业)(?<!中型企业)(?<!小微型企业)(?<!农业)贷款需求指数")],
}
_PROSE_FALLBACK_BLOCK = {"CN_PB_BK_LOAN_DEMAND": ("CN_PB_BK_LOAN_DEMAND",)}
# 储户意愿占比（散文句式「倾向于“更多储蓄”的居民占 62.9%」）
_HH_SHARE: list[tuple[str, str]] = [
    ("CN_PB_HH_SAVE_SHARE", r"倾向于[“\"]更多储蓄[”\"]的居民占"),
    ("CN_PB_HH_CONSUME_SHARE", r"倾向于[“\"]更多消费[”\"]的居民占"),
    ("CN_PB_HH_INVEST_SHARE", r"倾向于[“\"]更多投资[”\"]的居民占"),
]
# 储户附件表列序（2022 版起固定）：物价预期 / 收入感受 / 收入信心 / 就业感受 / 就业预期
_HH_TABLE_COLS = [
    "CN_PB_HH_PRICE_EXPECT", "CN_PB_HH_INCOME_FEEL", "CN_PB_HH_INCOME_CONF", "CN_PB_HH_EMPLOY_FEEL", "CN_PB_HH_EMPLOY_EXPECT",
]
_TABLE_ROW_RE = re.compile(r"^(\d{4})\.Q([1-4])\s+((?:[\d.]+\s+){4}[\d.]+)\s*$", re.MULTILINE)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8), reraise=True)
def _get(url: str) -> requests.Response:
    r = requests.get(url, headers=_UA, timeout=(15, 120))
    r.raise_for_status()
    r.encoding = "utf-8"
    return r


def _dec(s: str) -> Decimal:
    return Decimal(s)


def _quarter_start(year: int, q: int) -> date:
    return date(year, 3 * q - 2, 1)


@lru_cache(maxsize=2)
def _list_reports(max_pages: int) -> tuple[tuple[date, str, str, str], ...]:
    """(季度首日, 报告类型, 文章 URL, 标题)，按季度倒序。"""
    found: dict[str, tuple[date, str, str]] = {}
    for n in range(1, max_pages + 1):
        try:
            html = _get(_LIST if n == 1 else _PAGE.format(n=n)).text
        except Exception as exc:
            logger.warning("PBOC survey listing page %s failed: %s", n, exc)
            break
        links = _ARTICLE_RE.findall(html)
        if not links:
            break
        for href, title in links:
            m = _TITLE_RE.match(re.sub(r"\s+", "", title))
            # 储户 2013Q4 前的「综述」用的是净值口径（收入感受 11.3 vs 现行扩散指数 46），
            # 与现行序列不可比，只收「报告」；银行家/企业家指数口径一贯，综述照收。
            if m and m.group(3) == "城镇储户" and m.group(4) == "综述":
                m = None
            if m:
                found.setdefault(href, (_quarter_start(int(m.group(1)), _QUARTER[m.group(2)]), m.group(3), title.strip()))
    return tuple((period, kind, _BASE + href, title) for href, (period, kind, title) in found.items())


@lru_cache(maxsize=512)
def _report_text(url: str) -> str:
    """文章页 → PDF 附件 → 全文（压成单行，散文断行不影响正则）。"""
    html = _get(url).text
    pdfs = re.findall(r'href="([^"]+\.pdf)"', html)
    if pdfs:
        pdf_url = _BASE + pdfs[0] if pdfs[0].startswith("/") else pdfs[0]
        content = _get(pdf_url).content
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            text = "\n".join((page.extract_text() or "") for page in pdf.pages)
    else:
        # 2015 年前的「综述」是 HTML 正文
        text = "\n".join(LH.fromstring(html).xpath("//p//text()"))
    return text


def _parse_prose(kind: str, text: str) -> dict[str, Decimal]:
    flat = re.sub(r"\s+", "", text)
    out: dict[str, Decimal] = {}
    for code, fragment in _PROSE[kind]:
        m = re.search(fragment + r"为\s*([\d.]+)%", flat)
        if m:
            out[code] = _dec(m.group(1))
    for code, fragment in _PROSE_FALLBACK.get(kind, []):
        if not any(c in out for c in _PROSE_FALLBACK_BLOCK[code]) and re.search(fragment + r"为\s*([\d.]+)%", flat):
            out[code] = _dec(re.search(fragment + r"为\s*([\d.]+)%", flat).group(1))
    if kind == "城镇储户":
        for code, fragment in _HH_SHARE:
            m = re.search(fragment + r"\s*([\d.]+)%", flat)
            if m:
                out[code] = _dec(m.group(1))
    return out


def _parse_hh_table(text: str) -> dict[str, dict[date, Decimal]]:
    """储户附件表（单行 '2022.Q4 62.8 43.8 44.4 33.1 43.0'）→ {代码: {季: 值}}。"""
    out: dict[str, dict[date, Decimal]] = {}
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    for m in _TABLE_ROW_RE.finditer("\n".join(lines)):
        year, q = int(m.group(1)), int(m.group(2))
        values = m.group(3).split()
        if len(values) != len(_HH_TABLE_COLS):
            continue
        for code, v in zip(_HH_TABLE_COLS, values):
            out.setdefault(code, {})[_quarter_start(year, q)] = _dec(v)
    return out


@lru_cache(maxsize=2)
def _all_reports(max_pages: int) -> dict[str, dict[date, Decimal]]:
    """{代码: {季: 值}}：散文按报告逐季取值；储户附件表只回填散文没有的季。"""
    series: dict[str, dict[date, Decimal]] = {}
    table: dict[str, dict[date, Decimal]] = {}
    for period, kind, url, _title in sorted(_list_reports(max_pages)):
        try:
            text = _report_text(url)
        except Exception as exc:
            logger.warning("PBOC survey report %s failed: %s", url, exc)
            continue
        for code, value in _parse_prose(kind, text).items():
            series.setdefault(code, {})[period] = value
        if kind == "城镇储户":
            for code, by_q in _parse_hh_table(text).items():
                table.setdefault(code, {}).update(by_q)
    for code, by_q in table.items():
        for period, value in by_q.items():
            series.setdefault(code, {}).setdefault(period, value)
    return series


def _d(code: str, name: str, desc: str) -> IndicatorDef:
    return IndicatorDef(code, code, name, "Q", "%", "survey", "CN", description=desc)


_HH = "人民银行城镇储户问卷调查（50 城 2 万户，扩散指数/占比，%）："
_BK = "人民银行银行家问卷调查（全国银行家，扩散指数，50=荣枯线）："
_ENT = "人民银行企业家问卷调查（5000 户企业，扩散指数，50=荣枯线）："
_CATALOG = [
    _d("CN_PB_HH_INCOME_FEEL", "城镇储户：当期收入感受指数", _HH + "当季收入感受，档案 2013Q4 起（附件表回填至 2010Q4）。"),
    _d("CN_PB_HH_INCOME_CONF", "城镇储户：收入信心指数", _HH + "下季收入信心——消费的领先读数。"),
    _d("CN_PB_HH_EMPLOY_FEEL", "城镇储户：当期就业感受指数", _HH + "当季就业感受。"),
    _d("CN_PB_HH_EMPLOY_EXPECT", "城镇储户：就业预期指数", _HH + "下季就业预期。"),
    _d("CN_PB_HH_PRICE_EXPECT", "城镇储户：物价预期指数", _HH + "下季物价预期——通胀预期的官方调查版。"),
    _d("CN_PB_HH_PRICE_SAT", "城镇储户：物价满意指数", _HH + "当季物价满意度（近年报告不再披露，有值即取）。"),
    _d("CN_PB_HH_SAVE_SHARE", "城镇储户：倾向“更多储蓄”占比", _HH + "更多储蓄意愿占比——预防性储蓄的官方季度读数。"),
    _d("CN_PB_HH_CONSUME_SHARE", "城镇储户：倾向“更多消费”占比", _HH + "更多消费意愿占比。"),
    _d("CN_PB_HH_INVEST_SHARE", "城镇储户：倾向“更多投资”占比", _HH + "更多投资意愿占比（储蓄+消费+投资≈100）。"),
    _d("CN_PB_BK_MACRO_HEAT", "银行家：宏观经济热度指数", _BK + "档案 2011Q1 起（2012 年缺）。"),
    _d("CN_PB_BK_CLIMATE", "银行家：银行业景气指数", _BK + "银行总体经营状况。"),
    _d("CN_PB_BK_PROFIT", "银行家：银行盈利指数", _BK + "本季盈利环比。"),
    _d("CN_PB_BK_LOAN_DEMAND", "银行家：贷款总体需求指数", _BK + "信贷需求的官方调查版（与新增贷款互证）。"),
    _d("CN_PB_BK_POLICY_FEEL", "银行家：货币政策感受指数", _BK + "银行家感受的松紧——央行政策的接收端读数。"),
    _d("CN_PB_ENT_MACRO_HEAT", "企业家：宏观经济热度指数", _ENT + "档案 2008Q1 起——最长的官方景气调查。"),
    _d("CN_PB_ENT_CONF", "企业家：企业家信心指数", _ENT + "早期报告披露，有值即取。"),
    _d("CN_PB_ENT_SALES_PRICE_FEEL", "企业家：产品销售价格感受指数", _ENT + "出厂价感受——PPI 的调查先行。"),
    _d("CN_PB_ENT_RAW_PRICE_FEEL", "企业家：原材料购进价格感受指数", _ENT + "购进价感受，与销售价之差=利润挤压。"),
    _d("CN_PB_ENT_EXPORT_ORDERS", "企业家：出口订单指数", _ENT + "出口订单感受（50=持平）。"),
    _d("CN_PB_ENT_DOMESTIC_ORDERS", "企业家：国内订单指数", _ENT + "国内订单感受（50=持平）。"),
    _d("CN_PB_ENT_CASH_TURNOVER", "企业家：资金周转指数", _ENT + "企业资金周转状况。"),
    _d("CN_PB_ENT_COLLECTION", "企业家：销货款回笼指数", _ENT + "回款状况——应收账款压力的镜像。"),
    _d("CN_PB_ENT_BOOM", "企业家：经营景气指数", _ENT + "企业总体经营状况。"),
    _d("CN_PB_ENT_PROFIT", "企业家：盈利指数", _ENT + "本季盈利环比。"),
]


class PbocSurveyConnector(BaseConnector):
    source_code = "pboc_survey"

    def fetch_series(self, series_id: str, start: date | None = None, end: date | None = None) -> list[Observation]:
        if series_id not in {d.code for d in _CATALOG}:
            return []
        # 增量同步只扫首页（20 条≈近 7 个季度）；回填扫全档案
        max_pages = 30 if (start is None or start < date(2024, 1, 1)) else 1
        by_q = _all_reports(max_pages).get(series_id, {})
        obs = [
            Observation(series_id, datetime(ts.year, ts.month, 1, tzinfo=UTC), value)
            for ts, value in sorted(by_q.items())
        ]
        if start:
            obs = [o for o in obs if o.timestamp.date() >= start]
        if end:
            obs = [o for o in obs if o.timestamp.date() <= end]
        return obs

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)
