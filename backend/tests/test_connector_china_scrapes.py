"""Tests for the v113/v114 China direct-source connectors (SAFE / MOF / NBS articles / Eastmoney datacenter)."""
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from app.connectors import eastmoney_dc as em
from app.connectors import mof as mof_module
from app.connectors import nbs_articles as nbs
from app.connectors import pboc_survey as pb
from app.connectors import safe as safe_module
from app.connectors.eastmoney_dc import EastmoneyDatacenterConnector
from app.connectors.mof import MofConnector
from app.connectors.nbs_articles import NbsArticlesConnector
from app.connectors.pboc_survey import PbocSurveyConnector
from app.connectors.safe import SafeConnector


def _clear_all_caches():
    for module in (safe_module, mof_module, nbs, em, pb):
        for obj in vars(module).values():
            if hasattr(obj, "cache_parameters") and hasattr(obj, "cache_clear"):
                obj.cache_clear()


@pytest.fixture(autouse=True)
def _clear_caches():
    _clear_all_caches()
    yield
    _clear_all_caches()


# ---------------------------------------------------------------------------
# SAFE
# ---------------------------------------------------------------------------
def _fake_safe_settle_table():
    labels = [
        "一、结汇", "(一）银行自身", "(二）银行代客", "1.经常项目", "2.资本与金融项目",
        "二、售汇", "(一）银行自身", "2.资本与金融项目", "三、差额", "四、远期结售汇签约额",
    ]
    df = pd.DataFrame(
        {
            "label": [safe_module._norm(x) for x in labels],
            "2025-10-01": [100.0, 1.0, 99.0, 60.0, 40.0, 80.0, 2.0, 30.0, 20.0, 15.0],
            "2025-11-01": [120.0, 1.0, 119.0, 70.0, 50.0, 140.0, 2.0, 60.0, -20.0, 18.0],
        }
    )
    return df


def _fake_safe_fc_table():
    labels = ["一、收入", "证券投资", "二、支出", "证券投资", "三、收支差额"]
    return pd.DataFrame(
        {
            "label": labels,
            "2025-10-01": [500.0, 50.0, 450.0, 40.0, 50.0],
            "2025-11-01": [520.0, 70.0, 540.0, 65.0, -20.0],
        }
    )


def test_safe_rows_disambiguate_duplicate_labels(monkeypatch):
    def fake_table(landing, sheet):
        return _fake_safe_settle_table() if "结售汇" in sheet or landing == safe_module._LANDING_SETTLE else _fake_safe_fc_table()

    monkeypatch.setattr(safe_module, "_fetch_table", fake_table)
    c = SafeConnector()
    settle = c.fetch_series("CN_SAFE_SETTLE_CAPITAL_USD")
    sales = c.fetch_series("CN_SAFE_SALES_CAPITAL_USD")
    assert [o.value for o in settle] == [Decimal("40.0"), Decimal("50.0")]
    assert [o.value for o in sales] == [Decimal("30.0"), Decimal("60.0")]
    assert c.fetch_series("CN_SAFE_NET_USD")[-1].value == Decimal("-20.0")
    assert [o.value for o in c.fetch_series("CN_SAFE_FC_SEC_IN_USD")] == [Decimal("50.0"), Decimal("70.0")]
    assert [o.value for o in c.fetch_series("CN_SAFE_FC_SEC_OUT_USD")] == [Decimal("40.0"), Decimal("65.0")]
    assert all(o.source_series_id == "CN_SAFE_SETTLE_CAPITAL_USD" for o in settle)
    assert c.fetch_series("NOPE") == []
    start = c.fetch_series("CN_SAFE_NET_USD", start=date(2025, 11, 1))
    assert [o.timestamp.month for o in start] == [11]


def test_safe_excel_serial_month():
    # Excel serial 40200 == 2010-01-22 (the SAFE file stores mid-month days for early columns)
    assert safe_module._month_of_serial(40200) == date(2010, 1, 1)
    assert safe_module._month_of_serial(46296) == date(2026, 10, 1)


def test_safe_catalog_matches_mapping():
    codes = {d.code for d in SafeConnector().list_indicators()}
    assert len(codes) == 11 and "CN_SAFE_NET_USD" in codes


# ---------------------------------------------------------------------------
# MOF
# ---------------------------------------------------------------------------
def test_mof_parse_modern_prose():
    text = (
        "1-10月，全国一般公共预算收入195671亿元，同比增长4.9%。其中，税收收入162622亿元，同比增长6.0%；"
        "非税收入33049亿元，同比下降0.2%。1.国内增值税61996亿元，同比增长5.3%。2.国内消费税13917亿元，同比下降3.3%。"
        "6．个人所得税16428亿元，同比增长22.9%。7.进口货物增值税、消费税16988亿元，同比增长13.2%；关税1916亿元，同比下降1.9%。"
        "全国一般公共预算支出228042亿元，同比增长1.0%。"
    )
    items = mof_module._parse_items(mof_module._norm_text(f"<html><body><p>{text}</p></body></html>".replace("1-10月", "1—10月")))
    assert items["REVENUE"] == (Decimal("195671"), Decimal("4.9"))
    assert items["IIT"] == (Decimal("16428"), Decimal("22.9"))
    assert items["NONTAX"] == (Decimal("33049"), Decimal("-0.2"))
    assert items["IMPORT_TAX"] == (Decimal("16988"), Decimal("13.2"))
    assert items["TARIFF"] == (Decimal("1916"), Decimal("-1.9"))
    assert items["SPEND"] == (Decimal("228042"), Decimal("1.0"))


def test_mof_parse_old_fullwidth_prose():
    text = (
        "<p>１－２月累计，全国公共财政收入２２４２６亿元，比去年同期增加１５０８亿元，增长７．２％。</p>"
        "<p>５．个人所得税１３５６亿元，同比减少５４亿元，下降３．８％。</p>"
    )
    items = mof_module._parse_items(mof_module._norm_text(text))
    assert items["REVENUE"] == (Decimal("22426"), Decimal("7.2"))
    assert items["IIT"] == (Decimal("1356"), Decimal("-3.8"))


def test_mof_single_month_and_yoy():
    table = {
        date(2025, 2, 1): {"IIT": (Decimal(3000), Decimal("1"))},
        date(2025, 3, 1): {"IIT": (Decimal(4500), Decimal("5"))},
        date(2025, 4, 1): {"IIT": (Decimal(6000), Decimal("6"))},
        date(2026, 2, 1): {"IIT": (Decimal(3300), Decimal("10"))},
        date(2026, 3, 1): {"IIT": (Decimal(5000), Decimal("11"))},
        date(2026, 4, 1): {"IIT": (Decimal(6600), Decimal("10"))},
    }
    assert mof_module._single_month(table, date(2026, 2, 1), "IIT") is None
    assert mof_module._single_month(table, date(2026, 3, 1), "IIT") == Decimal(1700)
    month = mof_module._build_series(table, "CN_MOF_IIT_MONTH")
    assert [(o.timestamp.year, o.timestamp.month, o.value) for o in month] == [(2025, 3, Decimal(1500)), (2025, 4, Decimal(1500)), (2026, 3, Decimal(1700)), (2026, 4, Decimal(1600))]
    yoy = mof_module._build_series(table, "CN_MOF_IIT_MONTH_YOY")
    assert [(o.timestamp.year, o.timestamp.month, o.value) for o in yoy] == [(2026, 3, Decimal("13.33")), (2026, 4, Decimal("6.67"))]
    cum = mof_module._build_series(table, "CN_MOF_IIT_CUM_YOY")
    assert cum[-1].value == Decimal("10") and cum[-1].timestamp.month == 4


def test_mof_title_regexes():
    for title, period in [
        ("2026年10月财政收支情况", date(2026, 10, 1)),
        ("2026年10月份财政收支情况", date(2026, 10, 1)),
        ("2026年1-2月财政收支情况", date(2026, 2, 1)),
        ("2013年1-2月公共财政收支情况", date(2013, 2, 1)),
    ]:
        m = mof_module._TITLE_RE.match(title)
        assert m, title
        assert date(int(m.group(1)), int(m.group(3) or m.group(2)), 1) == period
    assert mof_module._TITLE_RE.match("2026年一季度财政收支情况") is None
    assert mof_module._FALLBACK_RE.match("2016年财政收支情况").group(2) == ""
    assert mof_module._FALLBACK_RE.match("2026年前三季度财政收支情况").group(2) == "前三季度"


def test_mof_unknown_code_and_empty():
    assert MofConnector().fetch_series("NOPE") == []


# ---------------------------------------------------------------------------
# NBS articles
# ---------------------------------------------------------------------------
def _pmi_tables():
    t_mfg1 = pd.DataFrame(
        [
            ["单位：%"] * 7,
            [None, "PMI", None, None, None, None, None],
            [None, "PMI", "生产", "新订单", "原材料 库存", "从业人员", "供应商 配送时间"],
            ["2025年10月", 49.0, 49.7, 48.8, 47.3, 48.3, 50.0],
            ["2025年11月", 49.2, 50.0, 49.2, 47.3, 48.4, 50.1],
        ]
    )
    t_mfg2 = pd.DataFrame(
        [
            ["单位：%"] * 5,
            [None, "新出口 订单", "进口", "采购量", "出厂 价格"],
            ["2025年10月", 45.9, 46.8, 49.0, 47.5],
            ["2025年11月", 47.6, 47.0, 49.5, 48.2],
        ]
    )
    t_nmg1 = pd.DataFrame(
        [
            ["单位：%"] * 7,
            [None, "商务活动", "新订单", "投入品 价格", "销售价格", "从业人员", "业务活动 预期"],
            ["2025年10月", 50.1, 46.0, 49.4, 47.8, 45.2, 56.1],
        ]
    )
    t_nmg2 = pd.DataFrame(
        [
            ["单位：%"] * 5,
            [None, "新出口订单", "在手订单", "存货", "供应商配送时间"],
            ["2025年10月", 46.2, 43.6, 46.0, 50.9],
        ]
    )
    return (t_mfg1, t_mfg2, t_nmg1, t_nmg2)


def test_nbs_parse_pmi_tables(monkeypatch):
    monkeypatch.setattr(nbs, "_article_tables", lambda url: _pmi_tables())
    out = nbs._parse_pmi("https://x/pmi.html")
    assert out["CN_PMI_PRODUCTION"][date(2025, 11, 1)] == Decimal("50.0")
    assert out["CN_PMI_SUPPLIER_DELIVERY"][date(2025, 10, 1)] == Decimal("50.0")
    assert out["CN_PMI_NEW_EXPORT_ORDERS"][date(2025, 11, 1)] == Decimal("47.6")
    assert out["CN_PMI_OUTPUT_PRICE"][date(2025, 10, 1)] == Decimal("47.5")
    assert out["CN_NMI_NEW_ORDERS"][date(2025, 10, 1)] == Decimal("46.0")
    assert out["CN_NMI_BACKLOG_ORDERS"][date(2025, 10, 1)] == Decimal("43.6")
    assert out["CN_NMI_INVENTORY"][date(2025, 10, 1)] == Decimal("46.0")
    assert "CN_PMI_BACKLOG_ORDERS" not in out  # 制造业在手订单列不在本例附表


def test_nbs_parse_real_estate(monkeypatch):
    tbl = pd.DataFrame(
        [
            ["指标", "绝对量", "同比增长（%）"],
            ["房地产开发投资（亿元）", 57215, -21.6],
            ["其中：住宅", 44102, -21.4],
            ["新建商品房销售面积（万平方米）", 61358, -13.7],
            ["商品房待售面积（万平方米）", 74412, -1.7],
            ["房地产开发企业本年到位资金（亿元）", 61530, -21.9],
            ["个人按揭贷款", 8414, -22.1],
        ]
    )
    monkeypatch.setattr(nbs, "_article_tables", lambda url: (tbl,))
    out = nbs._parse_real_estate("https://x/re.html")
    assert out["CN_RE_INVEST_CUM_YOY"][0] == Decimal("-21.6")
    assert out["CN_RE_UNSOLD_AREA"][0] == Decimal("74412.0")
    assert out["CN_RE_UNSOLD_AREA_CUM_YOY"][0] == Decimal("-1.7")
    assert out["CN_RE_MORTGAGE_CUM_YOY"][0] == Decimal("-22.1")
    assert "CN_RE_SALES_VALUE_CUM_YOY" not in out


def test_nbs_titles_and_profit(monkeypatch):
    assert nbs._PMI_TITLE.match("2026年10月中国采购经理指数运行情况").group(2) == "10"
    assert nbs._RE_TITLE.match("2026年1—10月份全国房地产市场基本情况").group(2) == "10"
    assert nbs._RE_TITLE.match("2026年10月份全国房地产市场基本情况") is None
    monkeypatch.setattr(nbs, "_title", lambda url: "2026年1—10月份全国规模以上工业企业利润增长16.0%-国家统计局")
    assert nbs._parse_profit("https://x")["CN_NBS_IP_PROFIT_CUM_YOY"][0] == Decimal("16.0")
    monkeypatch.setattr(nbs, "_title", lambda url: "2026年1—10月份全国规模以上工业企业利润下降3.5%-国家统计局")
    assert nbs._parse_profit("https://x")["CN_NBS_IP_PROFIT_CUM_YOY"][0] == Decimal("-3.5")


def test_nbs_fetch_series_filters_and_unknown(monkeypatch):
    c = NbsArticlesConnector()
    assert c.fetch_series("NOPE") == []
    monkeypatch.setattr(
        nbs, "_monthly",
        lambda max_pages: {"CN_PMI_NEW_ORDERS": {date(2025, 1, 1): Decimal(48.0), date(2026, 1, 1): Decimal(49.0)}},
    )
    obs = c.fetch_series("CN_PMI_NEW_ORDERS", start=date(2025, 6, 1))
    assert [o.timestamp.year for o in obs] == [2026]
    assert obs[0].source_series_id == "CN_PMI_NEW_ORDERS"


# ---------------------------------------------------------------------------
# Eastmoney datacenter
# ---------------------------------------------------------------------------
def test_em_month_aggregations():
    rows = (
        {"END_DATE": "2026-10-05", "DIRECTION": "增持", "CHANGE_NUM": 100.0, "CLOSE_PRICE": 10.0},  # 1 亿
        {"END_DATE": "2026-10-20", "DIRECTION": "减持", "CHANGE_NUM": 50.0, "CLOSE_PRICE": 20.0},  # 1 亿
        {"END_DATE": "2026-10-21", "DIRECTION": "减持", "CHANGE_NUM": 50.0, "CLOSE_PRICE": None},  # 无价→跳过
        {"END_DATE": "2026-11-03", "DIRECTION": "增持", "CHANGE_NUM": 200.0, "CLOSE_PRICE": 5.0},  # 1 亿
    )
    buy = em._sum_by_month(rows, "END_DATE", em._holder_amount("增持"))
    sell = em._sum_by_month(rows, "END_DATE", em._holder_amount("减持"))
    assert buy == {date(2026, 10, 1): Decimal("0.1"), date(2026, 11, 1): Decimal("0.1")}
    assert sell == {date(2026, 10, 1): Decimal("0.1")}
    bonds = (
        {"ISSUE_DATE": "2026-10-10", "BOND_NAME": "2026年XX省专项债券(一期)", "ISSUE_SCALE": 300.0},
        {"ISSUE_DATE": "2026-10-12", "BOND_NAME": "2026年XX省再融资专项债券(二期)", "ISSUE_SCALE": 100.0},
        {"ISSUE_DATE": "2026-10-15", "BOND_NAME": "2026年XX省一般债券(三期)", "ISSUE_SCALE": 50.0},
    )
    assert em._sum_by_month(bonds, "ISSUE_DATE", em._bond_amount("special")) == {date(2026, 10, 1): Decimal("300.0")}
    assert em._sum_by_month(bonds, "ISSUE_DATE", em._bond_amount("special_refi")) == {date(2026, 10, 1): Decimal("100.0")}
    assert em._sum_by_month(bonds, "ISSUE_DATE", em._bond_amount("general")) == {date(2026, 10, 1): Decimal("50.0")}
    assert em._count_by_month(bonds, "ISSUE_DATE") == {date(2026, 10, 1): Decimal(3)}


def test_em_fetch_series_monthly_from_mock(monkeypatch):
    c = EastmoneyDatacenterConnector()
    assert c.fetch_series("NOPE") == []
    monkeypatch.setattr(
        em, "_dc_rows",
        lambda report, filt, sort, page_size: (
            {"LISTING_DATE": "2026-10-10", "TOTAL_RAISE_FUNDS": 12.5},
            {"LISTING_DATE": "2026-10-28", "TOTAL_RAISE_FUNDS": 7.5},
            {"LISTING_DATE": "2026-09-02", "TOTAL_RAISE_FUNDS": 80.0},
        ),
    )
    obs = c.fetch_series("CN_IPO_FUNDS_MONTHLY", start=date(2026, 10, 1))
    assert [(o.timestamp.date(), o.value) for o in obs] == [(date(2026, 10, 1), Decimal("20.0"))]
    assert [o.value for o in c.fetch_series("CN_IPO_COUNT_MONTHLY")] == [Decimal(1), Decimal(2)]


def test_em_date_filter():
    assert em._date_filter("X", date(2026, 1, 2), date(2026, 3, 4)) == "(X>='2026-01-02')(X<='2026-03-04')"
    assert em._month_start("2026-10-05 00:00:00") == date(2026, 10, 1)
    assert em._month_start(None) is None


# ---------------------------------------------------------------------------
# PBOC quarterly surveys (PDF prose / appendix table)
# ---------------------------------------------------------------------------
from app.connectors import pboc_survey as pb  # noqa: E402
from app.connectors.pboc_survey import PbocSurveyConnector  # noqa: E402


def test_pboc_title_variants():
    for title, expect in [
        ("2025年第四季度城镇储户问卷调查报告", (2025, 4, "城镇储户", "报告")),
        ("2015年第4季度企业家问卷调查报告", (2015, 4, "企业家", "报告")),
        ("2006年1季度全国城镇储户问卷调查综述", (2006, 1, "城镇储户", "综述")),
        ("人民银行发布2005年第4季度全国银行家问卷调查报告", (2005, 4, "银行家", "报告")),
        ("2003年三季度全国城镇储户问卷调查综述", (2003, 3, "城镇储户", "综述")),
    ]:
        m = pb._TITLE_RE.match(title)
        assert m, title
        assert (int(m.group(1)), pb._QUARTER[m.group(2)], m.group(3), m.group(4)) == expect, title
    assert pb._TITLE_RE.match("2025年第四季度企业家宏观经济热度指数") is None


_HH_2025Q4 = (
    "本季收入感受指数为46.1%，比上季下降\n0.4 个百分点。收入信心指\n数为45.8%，比上季下降0.2个百分点。\n"
    "本季就业感受指数为 29.2%，比上季上\n升3.4个百分点。就业预期指数为42.2%，比上季上升0.2\n个百分点。\n"
    "对下季度，物价预期指数为57.1%，与上季持平。\n"
    "倾向于“更多消费”的居民占 22.5%，\n比上季高3.3个百分点；倾向于“更多储蓄”\n的居民占 62.9%；倾向于“更多投资”的居民占 14.6%。"
)
_BK_2025Q4 = (
    "银行业景气指数为64.7%，比上季\n上升 0.4 个百分点。银行盈利指数为\n58.4%，比上季降低2.0个百分点。\n"
    "贷款总体需求指数为 55.5%，比上季\n上升 2.2 个百分点。制造业贷款需求指数为57.4%；\n货币政策感受指数为 68.0%，比上季\n"
    "上升 1.0 个百分点。银行家宏观经济热度指数为\n33.6%，比上季上升。\n"
)
_ENT_2025Q4 = (
    "企业家宏观经济热度指数为 26.7%，比上季\n上升。\n产品销售价格感受指数为 46.6%，原材料购进价格感受指数为 54.7%。\n"
    "出口订单指数为44.8%，比上季下降1.6个百分点；国内订单指数为47.6%。\n"
    "资金周转指数为 60.3%，销货款回笼指数为63.7%。\n经营景气指数为50.5%，盈利指数为 53.5%。"
)


def test_pboc_prose_household():
    out = pb._parse_prose("城镇储户", _HH_2025Q4)
    assert out["CN_PB_HH_INCOME_FEEL"] == Decimal("46.1")
    assert out["CN_PB_HH_INCOME_CONF"] == Decimal("45.8")
    assert out["CN_PB_HH_EMPLOY_FEEL"] == Decimal("29.2")
    assert out["CN_PB_HH_EMPLOY_EXPECT"] == Decimal("42.2")
    assert out["CN_PB_HH_PRICE_EXPECT"] == Decimal("57.1")
    assert out["CN_PB_HH_SAVE_SHARE"] == Decimal("62.9")
    assert out["CN_PB_HH_CONSUME_SHARE"] == Decimal("22.5")
    assert out["CN_PB_HH_INVEST_SHARE"] == Decimal("14.6")
    assert "CN_PB_HH_PRICE_SAT" not in out


def test_pboc_prose_banker():
    out = pb._parse_prose("银行家", _BK_2025Q4)
    assert out == {
        "CN_PB_BK_MACRO_HEAT": Decimal("33.6"),
        "CN_PB_BK_CLIMATE": Decimal("64.7"),
        "CN_PB_BK_PROFIT": Decimal("58.4"),
        "CN_PB_BK_LOAN_DEMAND": Decimal("55.5"),
        "CN_PB_BK_POLICY_FEEL": Decimal("68.0"),
    }
    old = pb._parse_prose("银行家", "贷款需求指数为 65.0%，比上季提高。银行业景气指数为64.0%")
    assert old["CN_PB_BK_LOAN_DEMAND"] == Decimal("65.0") and old["CN_PB_BK_CLIMATE"] == Decimal("64.0")
    # 只有分行业需求指数时不得冒充总体需求
    assert "CN_PB_BK_LOAN_DEMAND" not in pb._parse_prose("银行家", "制造业贷款需求指数为57.4%，基础设施贷款需求指数为60.1%")


def test_pboc_prose_entrepreneur():
    out = pb._parse_prose("企业家", _ENT_2025Q4)
    assert out["CN_PB_ENT_MACRO_HEAT"] == Decimal("26.7")
    assert out["CN_PB_ENT_SALES_PRICE_FEEL"] == Decimal("46.6")
    assert out["CN_PB_ENT_RAW_PRICE_FEEL"] == Decimal("54.7")
    assert out["CN_PB_ENT_EXPORT_ORDERS"] == Decimal("44.8")
    assert out["CN_PB_ENT_DOMESTIC_ORDERS"] == Decimal("47.6")
    assert out["CN_PB_ENT_CASH_TURNOVER"] == Decimal("60.3")
    assert out["CN_PB_ENT_COLLECTION"] == Decimal("63.7")
    assert out["CN_PB_ENT_BOOM"] == Decimal("50.5")
    assert out["CN_PB_ENT_PROFIT"] == Decimal("53.5")
    assert "CN_PB_ENT_CONF" not in out


def test_pboc_household_appendix_table():
    text = (
        "附件：城镇储户问卷调查指数表\n单位：%\n物价预期指数 收入感受指数\n2022.Q4 62.8 43.8 44.4 33.1 43.0\n"
        "2023.Q1 58.6 50.7 49.9 39.9 52.3\n2023.Q2 57.7   49.7 48.5 37.6 48.7 \n注：本表数值保留一位小数。\n"
    )
    tbl = pb._parse_hh_table(text)
    assert tbl["CN_PB_HH_PRICE_EXPECT"] == {date(2022, 10, 1): Decimal("62.8"), date(2023, 1, 1): Decimal("58.6"), date(2023, 4, 1): Decimal("57.7")}
    assert tbl["CN_PB_HH_EMPLOY_EXPECT"][date(2023, 1, 1)] == Decimal("52.3")
    assert len(tbl) == 5


def test_pboc_fetch_filters(monkeypatch):
    c = PbocSurveyConnector()
    assert c.fetch_series("NOPE") == []
    monkeypatch.setattr(pb, "_all_reports", lambda max_pages: {"CN_PB_HH_SAVE_SHARE": {date(2024, 1, 1): Decimal(61), date(2025, 1, 1): Decimal(62)}})
    obs = c.fetch_series("CN_PB_HH_SAVE_SHARE", start=date(2024, 7, 1))
    assert [(o.timestamp.date(), o.value) for o in obs] == [(date(2025, 1, 1), Decimal(62))]
    assert obs[0].source_series_id == "CN_PB_HH_SAVE_SHARE"
