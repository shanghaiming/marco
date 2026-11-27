"""NbsArticlesConnector — 国家统计局「最新发布」文章解析（PMI 分项 / 房地产市场 / 工业企业利润）。

NBS EasyQuery 自 2026-05 起 403，但 www.stats.gov.cn/sj/zxfb/ 的月度文章是静态 HTML 表：
- 《X年X月中国采购经理指数运行情况》附表含最近 13 个月的制造业/非制造业全部分项，
  逐期文章并集可回溯到 2022-01；
- 《X年1—X月份全国房地产市场基本情况》表 1 给开发投资/新开工/销售面积/销售额/待售面积等
  累计绝对量与累计同比；
- 《X年1—X月份全国规模以上工业企业利润增长X%》标题本身即利润累计同比。
列表页 createPageHTML(67)，每页 15 条，最老到 2023-02；文章页有 WZWS JS 挑战，
首次由无头浏览器过挑战取 cookie 后交给 requests 复用（NBS_CHROME_PATH 可指定 chromium）。
"""
import glob
import io
import logging
import os
import re
import time
from datetime import UTC, date, datetime
from decimal import Decimal
from functools import lru_cache

import pandas as pd
import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from app.connectors.base import BaseConnector, IndicatorDef, Observation

logger = logging.getLogger(__name__)

_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"}
_LIST_URL = "https://www.stats.gov.cn/sj/zxfb/"

_PMI_TITLE = re.compile(r"^(\d{4})年(\d{1,2})月中国采购经理指数运行情况$")
_RE_TITLE = re.compile(r"^(\d{4})年1—(\d{1,2})月份全国房地产市场基本情况$")
_PROFIT_TITLE = re.compile(r"^(\d{4})年1—(\d{1,2})月份全国规模以上工业企业利润(?:增长|下降)([\d.]+)%")
_MONTH_LABEL = re.compile(r"(\d{4})年(\d{1,2})月")

# PMI 附表列名（去空白后）→ 代码；按表类（制造业 / 非制造业）分开映射。
_PMI_COLUMNS: dict[str, dict[str, str]] = {
    "mfg": {
        "生产": "CN_PMI_PRODUCTION",
        "新订单": "CN_PMI_NEW_ORDERS",
        "原材料库存": "CN_PMI_RAW_MATERIAL_INV",
        "从业人员": "CN_PMI_EMPLOYMENT",
        "供应商配送时间": "CN_PMI_SUPPLIER_DELIVERY",
        "新出口订单": "CN_PMI_NEW_EXPORT_ORDERS",
        "进口": "CN_PMI_IMPORTS",
        "采购量": "CN_PMI_PURCHASE_VOLUME",
        "主要原材料购进价格": "CN_PMI_INPUT_PRICE",
        "出厂价格": "CN_PMI_OUTPUT_PRICE",
        "产成品库存": "CN_PMI_FINISHED_GOODS_INV",
        "在手订单": "CN_PMI_BACKLOG_ORDERS",
        "生产经营活动预期": "CN_PMI_EXPECTATION",
    },
    "nmg": {
        "新订单": "CN_NMI_NEW_ORDERS",
        "投入品价格": "CN_NMI_INPUT_PRICE",
        "销售价格": "CN_NMI_SALES_PRICE",
        "从业人员": "CN_NMI_EMPLOYMENT",
        "业务活动预期": "CN_NMI_EXPECTATION",
        "新出口订单": "CN_NMI_NEW_EXPORT_ORDERS",
        "在手订单": "CN_NMI_BACKLOG_ORDERS",
        "存货": "CN_NMI_INVENTORY",
        "供应商配送时间": "CN_NMI_SUPPLIER_DELIVERY",
    },
}

# 房地产表 1 行名（去空白、全角括号归一）→ [(代码, 取同比 yoy / 绝对量 level)]
_RE_ROWS: dict[str, list[tuple[str, str]]] = {
    "房地产开发投资(亿元)": [("CN_RE_INVEST_CUM_YOY", "yoy")],
    "房屋新开工面积(万平方米)": [("CN_RE_STARTS_CUM_YOY", "yoy")],
    "新建商品房销售面积(万平方米)": [("CN_RE_SALES_AREA_CUM_YOY", "yoy")],
    "新建商品房销售额(亿元)": [("CN_RE_SALES_VALUE_CUM_YOY", "yoy")],
    # 2024 年前口径叫「商品房销售面积/销售额」（含非新建），同一代码续接
    "商品房销售面积(万平方米)": [("CN_RE_SALES_AREA_CUM_YOY", "yoy")],
    "商品房销售额(亿元)": [("CN_RE_SALES_VALUE_CUM_YOY", "yoy")],
    "商品房待售面积(万平方米)": [("CN_RE_UNSOLD_AREA_CUM_YOY", "yoy"), ("CN_RE_UNSOLD_AREA", "level")],
    "房地产开发企业本年到位资金(亿元)": [("CN_RE_FUNDING_CUM_YOY", "yoy")],
    "个人按揭贷款(亿元)": [("CN_RE_MORTGAGE_CUM_YOY", "yoy")],
    "二手房交易网签面积(万平方米)": [("CN_RE_SECONDHAND_AREA_CUM_YOY", "yoy")],
}


def _norm(s: object) -> str:
    return re.sub(r"\s+", "", str(s)).replace("（", "(").replace("）", ")")


def _to_decimal(v: object) -> Decimal | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f:
        return None
    return Decimal(str(f))


_session = requests.Session()
_session.headers.update(_UA)
_challenge_marker = "Please enable JavaScript and refresh the page"


def _bootstrap_cookies(url: str) -> None:
    """NBS 文章页由 WZWS JS 挑战把关：用无头浏览器过一次挑战，把 cookie 交给 requests 复用。"""
    from playwright.sync_api import sync_playwright

    candidates = [os.environ.get("NBS_CHROME_PATH", "")] + sorted(
        glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")), reverse=True
    )
    with sync_playwright() as p:
        browser = None
        for path in filter(None, candidates):
            try:
                browser = p.chromium.launch(executable_path=path, headless=True, args=["--no-sandbox"])
                break
            except Exception:
                continue
        if browser is None:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        ctx = browser.new_context(user_agent=_UA["User-Agent"])
        page = ctx.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_function("document.title.length > 5", timeout=30000)
        for c in ctx.cookies():
            _session.cookies.set(c["name"], c["value"], domain=c["domain"])
        browser.close()


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8), reraise=True)
def _get(url: str) -> requests.Response:
    r = _session.get(url, timeout=(15, 60))
    r.raise_for_status()
    r.encoding = r.apparent_encoding
    if "<title>" not in r.text and _challenge_marker in r.text:
        logger.info("NBS WAF challenge on %s; bootstrapping cookies via headless browser", url)
        _bootstrap_cookies(url)
        r = _session.get(url, timeout=(15, 60))
        r.raise_for_status()
        r.encoding = r.apparent_encoding
        if _challenge_marker in r.text:
            raise RuntimeError(f"NBS WAF challenge unsolved: {url}")
    time.sleep(0.3)
    return r


@lru_cache(maxsize=4)
def _list_articles(max_pages: int) -> tuple[tuple[date, str, str], ...]:
    """扫描列表页，返回 (期间终止月, 文章 URL, 类型) ，类型 ∈ pmi / re / profit。"""
    found: dict[str, tuple[date, str]] = {}
    page = 0
    total_pages = 1
    while page < min(total_pages, max_pages):
        name = "" if page == 0 else f"index_{page}.html"
        r = _get(_LIST_URL + name)
        if page == 0:
            m = re.search(r"createPageHTML\((\d+),", r.text)
            total_pages = int(m.group(1)) if m else 1
        for rel, title in re.findall(r'href="(\./\d{6}/t\d{8}_\d+\.html)"[^>]*>\s*([^<]{6,120}?)\s*<', r.text):
            title = _norm(title)
            url = _LIST_URL + rel[2:]
            m = _PMI_TITLE.match(title)
            if m:
                found.setdefault(url, (date(int(m.group(1)), int(m.group(2)), 1), "pmi"))
                continue
            m = _RE_TITLE.match(title)
            if m:
                found.setdefault(url, (date(int(m.group(1)), int(m.group(2)), 1), "re"))
                continue
            m = _PROFIT_TITLE.match(title)
            if m:
                found.setdefault(url, (date(int(m.group(1)), int(m.group(2)), 1), "profit"))
        page += 1
    return tuple((period, url, kind) for url, (period, kind) in found.items())


@lru_cache(maxsize=1024)
def _article_tables(url: str) -> tuple[pd.DataFrame, ...]:
    r = _get(url)
    return tuple(pd.read_html(io.StringIO(r.text)))


def _parse_pmi(url: str) -> dict[str, dict[date, Decimal]]:
    """PMI 附表 → {代码: {月首日: 值}}。附表 0-3 为制造业/非制造业，4-7 为综合 PMI 重复表，按表头识别。"""
    out: dict[str, dict[date, Decimal]] = {}
    seen: set[tuple[str, date]] = set()
    for tbl in _article_tables(url):
        names_by_col: dict[int, str] = {}
        body_start = len(tbl)
        for ridx, row in tbl.iterrows():
            if _MONTH_LABEL.search(str(row.iloc[0])):
                body_start = ridx
                break
            for c, v in row.items():
                name = _norm(v)
                if name and not name.startswith("单位") and name != "nan":
                    names_by_col[int(c)] = name  # 两行表头：下行分项名覆盖上行的 PMI 总名
        all_names = set(names_by_col.values())
        # 制造业表以 生产/PMI（主表）或 采购量/出厂价格（分项表）识别；非制造业以 商务活动/投入品价格 识别；
        # 非制造业分项表（新出口订单/在手订单/存货/配送时间）无独有名，靠「有存货、无采购量」判定。
        if {"生产", "PMI", "采购量", "出厂价格"} & all_names:
            kind = "mfg"
        elif {"商务活动", "投入品价格"} & all_names or ("存货" in all_names and "采购量" not in all_names):
            kind = "nmg"
        else:
            continue
        col_map = {c: _PMI_COLUMNS[kind][n] for c, n in names_by_col.items() if n in _PMI_COLUMNS[kind]}
        for _ridx, row in tbl.iloc[body_start:].iterrows():
            m = _MONTH_LABEL.search(str(row.iloc[0]))
            if not m:
                continue
            ts = date(int(m.group(1)), int(m.group(2)), 1)
            for c, code in col_map.items():
                value = _to_decimal(row.iloc[c])
                if value is None or (code, ts) in seen:
                    continue
                seen.add((code, ts))
                out.setdefault(code, {})[ts] = value
    return out


def _parse_real_estate(url: str) -> dict[str, tuple[Decimal, Decimal | None]]:
    tbl_out: dict[str, tuple[Decimal, Decimal | None]] = {}
    for tbl in _article_tables(url):
        labels = [(_norm(v), i) for i, v in tbl.iloc[:, 0].items()]
        hit = next((i for lab, i in labels if lab == "房地产开发投资(亿元)"), None)
        if hit is None:
            continue
        base_rows = {k.split("(")[0]: v for k, v in _RE_ROWS.items()}
        for lab, i in labels:
            for code, which in base_rows.get(lab.split("(")[0], []):
                value = _to_decimal(tbl.iloc[i, 2 if which == "yoy" else 1])
                if value is not None:
                    tbl_out[code] = (value, None)
        break
    return tbl_out


@lru_cache(maxsize=1024)
def _title(url: str) -> str:
    text = _get(url).text
    return _norm(text.split("<title>")[1].split("</title>")[0])


def _parse_profit(url: str) -> dict[str, tuple[Decimal, Decimal | None]]:
    title = _title(url)
    m = _PROFIT_TITLE.search(title)
    if not m:
        return {}
    sign = Decimal(-1) if "下降" in title else Decimal(1)
    return {"CN_NBS_IP_PROFIT_CUM_YOY": (Decimal(m.group(3)) * sign, None)}


@lru_cache(maxsize=2)
def _monthly(max_pages: int) -> dict[str, dict[date, Decimal]]:
    """{代码: {期间: 值}}——PMI 分项逐期并集，房地产/利润取各期文章。"""
    series: dict[str, dict[date, Decimal]] = {}
    for period, url, kind in _list_articles(max_pages):
        try:
            if kind == "pmi":
                for code, by_month in _parse_pmi(url).items():
                    series.setdefault(code, {}).update(by_month)
            elif kind == "re":
                for code, (value, _yoy) in _parse_real_estate(url).items():
                    series.setdefault(code, {})[period] = value
            elif kind == "profit":
                for code, (value, _yoy) in _parse_profit(url).items():
                    series.setdefault(code, {})[period] = value
        except Exception as exc:
            logger.warning("NBS article %s failed: %s", url, exc)
    return series


def _d(code: str, name: str, unit: str, freq: str, category: str, desc: str) -> IndicatorDef:
    return IndicatorDef(code, code, name, freq, unit, category, "CN", description=desc)


_PMI_DESC = "2020-12 起月度（统计局 PMI 附表逐期并集，50=荣枯线；综合值见 CN_PMI_MANUFACTURING / CN_PMI_NON_MANUFACTURING）："
_CATALOG = [
    _d("CN_PMI_PRODUCTION", "制造业PMI：生产", "index", "M", "survey", _PMI_DESC + "生产分项。"),
    _d("CN_PMI_NEW_ORDERS", "制造业PMI：新订单", "index", "M", "survey", _PMI_DESC + "新订单——需求侧核心分项，与新出口订单之差=内需订单。"),
    _d("CN_PMI_NEW_EXPORT_ORDERS", "制造业PMI：新出口订单", "index", "M", "survey", _PMI_DESC + "出口订单——海关出口同比的先行调查版。"),
    _d("CN_PMI_RAW_MATERIAL_INV", "制造业PMI：原材料库存", "index", "M", "survey", _PMI_DESC + "原材料库存——补库/去库周期的调查读数。"),
    _d("CN_PMI_FINISHED_GOODS_INV", "制造业PMI：产成品库存", "index", "M", "survey", _PMI_DESC + "产成品库存——被动累库=需求弱，主动去库=接近周期底。"),
    _d("CN_PMI_EMPLOYMENT", "制造业PMI：从业人员", "index", "M", "survey", _PMI_DESC + "从业人员——就业压力的制造业读数。"),
    _d("CN_PMI_SUPPLIER_DELIVERY", "制造业PMI：供应商配送时间", "index", "M", "survey", _PMI_DESC + "配送时间（逆指标：变慢=供应链紧张）。"),
    _d("CN_PMI_IMPORTS", "制造业PMI：进口", "index", "M", "survey", _PMI_DESC + "进口分项——内需与加工贸易的进口读数。"),
    _d("CN_PMI_PURCHASE_VOLUME", "制造业PMI：采购量", "index", "M", "survey", _PMI_DESC + "采购量——企业补库意愿。"),
    _d("CN_PMI_INPUT_PRICE", "制造业PMI：主要原材料购进价格", "index", "M", "survey", _PMI_DESC + "购进价格——PPI 的调查先行版。"),
    _d("CN_PMI_OUTPUT_PRICE", "制造业PMI：出厂价格", "index", "M", "survey", _PMI_DESC + "出厂价格——购进−出厂剪刀差=利润挤压。"),
    _d("CN_PMI_BACKLOG_ORDERS", "制造业PMI：在手订单", "index", "M", "survey", _PMI_DESC + "在手订单——交付周期与需求积压。"),
    _d("CN_PMI_EXPECTATION", "制造业PMI：生产经营活动预期", "index", "M", "survey", _PMI_DESC + "经营活动预期——企业前瞻。"),
    _d("CN_NMI_NEW_ORDERS", "非制造业PMI：新订单", "index", "M", "survey", _PMI_DESC + "非制造业新订单（建筑/服务需求）。"),
    _d("CN_NMI_NEW_EXPORT_ORDERS", "非制造业PMI：新出口订单", "index", "M", "survey", _PMI_DESC + "非制造业新出口订单。"),
    _d("CN_NMI_INPUT_PRICE", "非制造业PMI：投入品价格", "index", "M", "survey", _PMI_DESC + "非制造业投入品价格。"),
    _d("CN_NMI_SALES_PRICE", "非制造业PMI：销售价格", "index", "M", "survey", _PMI_DESC + "非制造业销售价格——服务业通胀的调查读数。"),
    _d("CN_NMI_EMPLOYMENT", "非制造业PMI：从业人员", "index", "M", "survey", _PMI_DESC + "非制造业从业人员——服务业就业压力。"),
    _d("CN_NMI_BACKLOG_ORDERS", "非制造业PMI：在手订单", "index", "M", "survey", _PMI_DESC + "非制造业在手订单。"),
    _d("CN_NMI_INVENTORY", "非制造业PMI：存货", "index", "M", "survey", _PMI_DESC + "非制造业存货。"),
    _d("CN_NMI_SUPPLIER_DELIVERY", "非制造业PMI：供应商配送时间", "index", "M", "survey", _PMI_DESC + "非制造业配送时间（逆指标）。"),
    _d("CN_NMI_EXPECTATION", "非制造业PMI：业务活动预期", "index", "M", "survey", _PMI_DESC + "非制造业业务活动预期。"),
    _d("CN_RE_INVEST_CUM_YOY", "房地产开发投资累计同比", "%", "M", "housing",
       "2023-03 起月度（统计局《全国房地产市场基本情况》表 1，累计同比，1-2 月合并）：地产投资——建筑周期需求侧的官方读数。"),
    _d("CN_RE_STARTS_CUM_YOY", "房屋新开工面积累计同比", "%", "M", "housing",
       "2023-02 起月度：新开工——地产链最领先的官方量（螺纹钢/玻璃需求的上游）。"),
    _d("CN_RE_SALES_AREA_CUM_YOY", "新建商品房销售面积累计同比", "%", "M", "housing",
       "2023-02 起月度：销售面积——地产销售面积的官方口径。"),
    _d("CN_RE_SALES_VALUE_CUM_YOY", "新建商品房销售额累计同比", "%", "M", "housing",
       "2023-02 起月度：销售额——量×价，与销售面积之差=均价变化。"),
    _d("CN_RE_UNSOLD_AREA_CUM_YOY", "商品房待售面积同比", "%", "M", "housing",
       "2023-02 起月度：待售面积同比——库存去化/累积的官方读数。"),
    _d("CN_RE_UNSOLD_AREA", "商品房待售面积（万平方米，期末）", "10k_sqm", "M", "housing",
       "2023-02 起月度：待售面积存量——地产库存的官方绝对量。"),
    _d("CN_RE_FUNDING_CUM_YOY", "房地产开发企业到位资金累计同比", "%", "M", "housing",
       "2023-02 起月度：本年到位资金——开发商现金流（销售回款+贷款+自筹）。"),
    _d("CN_RE_MORTGAGE_CUM_YOY", "个人按揭贷款累计同比", "%", "M", "housing",
       "2023-02 起月度：到位资金中的个人按揭贷款——居民加杠杆买房的官方读数。"),
    _d("CN_RE_SECONDHAND_AREA_CUM_YOY", "二手房交易网签面积累计同比", "%", "M", "housing",
       "2023-02 起月度：二手房网签面积——二手成交活跃度（新房/二手分化）。"),
    _d("CN_NBS_IP_PROFIT_CUM_YOY", "规模以上工业企业利润累计同比", "%", "M", "activity",
       "2022-02 起月度（统计局月度发布标题，累计同比，1-2 月合并）：工业利润——企业盈利周期的官方读数。"),
]


class NbsArticlesConnector(BaseConnector):
    source_code = "nbs"

    def fetch_series(self, series_id: str, start: date | None = None, end: date | None = None) -> list[Observation]:
        if series_id not in {d.code for d in _CATALOG}:
            return []
        # 列表每页 15 条≈1 个月；增量同步扫 4 页足够，回填扫全量（67 页）
        max_pages = 80 if (start is None or start < date(2023, 1, 1)) else 4
        by_month = _monthly(max_pages).get(series_id, {})
        obs = [
            Observation(series_id, datetime(ts.year, ts.month, 1, tzinfo=UTC), value)
            for ts, value in sorted(by_month.items())
        ]
        if start:
            obs = [o for o in obs if o.timestamp.date() >= start]
        if end:
            obs = [o for o in obs if o.timestamp.date() <= end]
        return obs

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)
