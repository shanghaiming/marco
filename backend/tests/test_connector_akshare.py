"""Tests for AKShare connector."""
from datetime import UTC, datetime
from decimal import Decimal

import pandas as pd

from app.connectors.akshare import AKShareConnector, _fetch_bond_zh_us_rate


def test_source_code():
    assert AKShareConnector.source_code == "akshare"


def test_enabled_without_key():
    c = AKShareConnector()
    assert c.enabled is True


def test_list_indicators_has_china_macro():
    c = AKShareConnector()
    codes = {i.code for i in c.list_indicators()}
    assert "CN_CPI_YOY" in codes
    assert "CN_PPI_YOY" in codes
    assert "CN_PMI_MANUFACTURING" in codes
    assert "CN_GDP_YOY" in codes


def test_list_indicators_has_global_via_sina():
    """AKShare covers US indices, US yields, CN yields, USD/CNY via Sina."""
    c = AKShareConnector()
    codes = {i.code for i in c.list_indicators()}
    assert {"US_SPX", "US_IXIC", "US_DJI", "US_NDX"} <= codes
    assert {"US_YIELD_2Y", "US_YIELD_10Y", "US_YIELD_30Y"} <= codes
    assert "CN_YIELD_10Y" in codes
    assert "USDCNY" in codes


def test_fetch_cn_cpi_yoy_normalizes(monkeypatch):
    """CPI YoY uses eastmoney schema (v28): 月份 | 全国-同比增长."""
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "月份": ["2024年01月份", "2024年02月份", "坏行"],
            "全国-同比增长": ["0.9", "0.7", None],
        }
    )
    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_cpi", lambda: fake_df)
    obs = c.fetch_series("CN_CPI_YOY")
    assert [(o.timestamp.month, o.value) for o in obs] == [
        (1, Decimal("0.9")),
        (2, Decimal("0.7")),
    ]


def test_fetch_unknown_series_returns_empty():
    c = AKShareConnector()
    obs = c.fetch_series("UNKNOWN_CODE")
    assert obs == []


def test_fetch_handles_missing_columns(monkeypatch):
    c = AKShareConnector()
    fake_df = pd.DataFrame({"wrong_column": ["x"]})
    monkeypatch.setattr(
        "app.connectors.akshare.ak.macro_china_cpi",
        lambda: fake_df,
    )
    obs = c.fetch_series("CN_CPI_YOY")
    assert obs == []


def test_fetch_us_index_via_sina(monkeypatch):
    """US_SPX should be fetched via ak.index_us_stock_sina(symbol='.INX')."""
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "date": [datetime(2024, 1, 2, tzinfo=UTC), datetime(2024, 1, 3, tzinfo=UTC)],
            "open": [4500.0, 4550.0],
            "high": [4550.0, 4600.0],
            "low": [4480.0, 4540.0],
            "close": [4520.5, 4590.25],
            "volume": [100, 200],
            "amount": [0, 0],
        }
    )
    monkeypatch.setattr(
        "app.connectors.akshare.ak.index_us_stock_sina",
        lambda symbol: fake_df,
    )
    obs = c.fetch_series("US_SPX")
    assert len(obs) == 2
    assert obs[0].source_series_id == "US_SPX"
    assert obs[0].value == Decimal("4520.5")
    assert obs[1].value == Decimal("4590.25")


def test_fetch_us_yield_via_bond_zh_us_rate(monkeypatch):
    """US_YIELD_10Y pulls from the shared bond_zh_us_rate call."""
    _fetch_bond_zh_us_rate.cache_clear()
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "日期": [datetime(2024, 1, 2, tzinfo=UTC), datetime(2024, 1, 3, tzinfo=UTC)],
            "中国国债收益率2年": [2.1, 2.15],
            "中国国债收益率10年": [2.5, 2.55],
            "美国国债收益率2年": [4.0, 4.05],
            "美国国债收益率10年": [3.95, 4.0],
            "美国国债收益率30年": [4.2, 4.25],
        }
    )
    monkeypatch.setattr(
        "app.connectors.akshare.ak.bond_zh_us_rate",
        lambda start_date: fake_df,
    )
    obs = c.fetch_series("US_YIELD_10Y")
    assert len(obs) == 2
    assert obs[0].value == Decimal("3.95")
    _fetch_bond_zh_us_rate.cache_clear()


def test_fetch_bond_uses_cache(monkeypatch):
    """bond_zh_us_rate is called once even across multiple yield indicators."""
    _fetch_bond_zh_us_rate.cache_clear()
    c = AKShareConnector()
    call_count = {"n": 0}

    def _fake(start_date):
        call_count["n"] += 1
        return pd.DataFrame(
            {
                "日期": [datetime(2024, 1, 2, tzinfo=UTC)],
                "中国国债收益率10年": [2.5],
                "美国国债收益率10年": [3.95],
                "美国国债收益率30年": [4.2],
            }
        )

    monkeypatch.setattr("app.connectors.akshare.ak.bond_zh_us_rate", _fake)
    c.fetch_series("US_YIELD_10Y")
    c.fetch_series("CN_YIELD_10Y")
    c.fetch_series("US_YIELD_30Y")
    assert call_count["n"] == 1  # cached
    _fetch_bond_zh_us_rate.cache_clear()


# ---------------------------------------------------------------------------
# Extended CN macro indicators (eastmoney tables, v28 migration)
# ---------------------------------------------------------------------------


def test_list_indicators_has_extended_cn_macro():
    c = AKShareConnector()
    codes = {i.code for i in c.list_indicators()}
    assert {
        "CN_IP_YOY",
        "CN_EXPORTS_YOY_USD",
        "CN_IMPORTS_YOY_USD",
        "CN_TRADE_BALANCE_USD",
        "CN_M2_YOY",
        "CN_PMI_NON_MANUFACTURING",
        "CN_FX_RESERVES",
        "CN_LPR_1Y",
    } <= codes


def test_fetch_cn_ip_yoy_via_gyzjz(monkeypatch):
    """CN_IP_YOY pulls from eastmoney macro_china_gyzjz (工业增加值指数, v28)."""
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "月份": ["2026年09月份", "2026年10月份", "坏行"],
            "同比增长": ["5.5", "4.8", None],
            "累计增长": ["5.3", "5.3", None],
        }
    )
    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_gyzjz", lambda: fake_df)
    obs = c.fetch_series("CN_IP_YOY")
    assert [(o.timestamp.month, o.value) for o in obs] == [(9, Decimal("5.5")), (10, Decimal("4.8"))]
    assert obs[0].source_series_id == "CN_IP_YOY"


def test_fetch_cn_hgjck_exports_imports_balance(monkeypatch):
    """v28：出口/进口/贸易差额共用 cached 海关进出口表（金十源 2025-08 停更）。"""
    from app.connectors.akshare import _fetch_hgjck

    _fetch_hgjck.cache_clear()
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "月份": ["2026年09月份", "2026年10月份"],
            "当月出口额-金额": [4.472448e8, 4.123303e8],
            "当月进口额-金额": [3.139349e8, 3.070530e8],
            "当月出口额-同比增长": ["36.3", "35.2"],
            "当月进口额-同比增长": ["31.1", "41.6"],
        }
    )
    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_hgjck", lambda: fake_df)
    obs = c.fetch_series("CN_EXPORTS_YOY_USD")
    assert [(o.timestamp.month, o.value) for o in obs] == [(9, Decimal("36.3")), (10, Decimal("35.2"))]
    obs = c.fetch_series("CN_IMPORTS_YOY_USD")
    assert [(o.timestamp.month, o.value) for o in obs] == [(9, Decimal("31.1")), (10, Decimal("41.6"))]
    # 贸易差额 = (出口−进口) 千美元 → 亿美元；表按月降序，obs[1] 是 10 月
    bal = c.fetch_series("CN_TRADE_BALANCE_USD")
    assert len(bal) == 2
    expected_oct = (4.123303e8 - 3.070530e8) / 1e5
    assert abs(float(bal[1].value) - expected_oct) < 0.01
    _fetch_hgjck.cache_clear()


def test_fetch_hgjck_uses_cache(monkeypatch):
    """海关表跨三条序列只拉一次。"""
    from app.connectors.akshare import _fetch_hgjck

    _fetch_hgjck.cache_clear()
    c = AKShareConnector()
    calls = {"n": 0}

    def _fake():
        calls["n"] += 1
        return pd.DataFrame(
            {
                "月份": ["2026年10月份"],
                "当月出口额-金额": [4.1e8],
                "当月进口额-金额": [3.1e8],
                "当月出口额-同比增长": ["35.2"],
                "当月进口额-同比增长": ["41.6"],
            }
        )

    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_hgjck", _fake)
    c.fetch_series("CN_EXPORTS_YOY_USD")
    c.fetch_series("CN_IMPORTS_YOY_USD")
    c.fetch_series("CN_TRADE_BALANCE_USD")
    assert calls["n"] == 1  # cached
    _fetch_hgjck.cache_clear()


def test_fetch_cn_lpr_1y_via_eastmoney(monkeypatch):
    """CN_LPR_1Y uses eastmoney schema with TRADE_DATE and LPR1Y columns."""
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "TRADE_DATE": [
                datetime(2024, 1, 22, tzinfo=UTC),
                datetime(2024, 2, 20, tzinfo=UTC),
            ],
            "LPR1Y": [3.45, 3.45],
            "LPR5Y": [3.95, 3.95],
        }
    )
    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_lpr", lambda: fake_df)
    obs = c.fetch_series("CN_LPR_1Y")
    assert len(obs) == 2
    assert obs[0].value == Decimal("3.45")
    assert obs[0].timestamp == datetime(2024, 1, 22, tzinfo=UTC)


def test_fetch_cn_money_supply_m2_m1(monkeypatch):
    """M2/M1 走东财 money_supply 表（金十源 2025-08 停更，v26 审计切换）。"""
    import pandas as pd

    c = AKShareConnector()
    fake_df = pd.DataFrame({
        "月份": ["2026年09月份", "2026年10月份", "坏行"],
        "货币和准货币(M2)-同比增长": ["7.2", "7.1", None],
        "货币(M1)-同比增长": ["3.2", "4.4", None],
    })
    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_money_supply", lambda: fake_df)
    obs = c.fetch_series("CN_M2_YOY")
    assert [(o.timestamp.month, o.value) for o in obs] == [(9, Decimal("7.2")), (10, Decimal("7.1"))]
    obs1 = c.fetch_series("CN_M1_YOY")
    assert [(o.timestamp.month, o.value) for o in obs1] == [(9, Decimal("3.2")), (10, Decimal("4.4"))]


def test_fetch_cn_fx_and_gold_reserves(monkeypatch):
    """v28：外储/黄金储备共用 cached 央行储备表（统计时间"2026.9"格式）。"""
    from app.connectors.akshare import _fetch_fx_gold

    _fetch_fx_gold.cache_clear()
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "统计时间": ["2026.9", "2026.10"],
            "黄金储备": [7747.0, 7830.0],
            "国家外汇储备": [34002.51, 34051.78],
        }
    )
    monkeypatch.setattr(
        "app.connectors.akshare.ak.macro_china_foreign_exchange_gold", lambda: fake_df
    )
    obs = c.fetch_series("CN_FX_RESERVES")
    assert [(o.timestamp.month, o.value) for o in obs] == [
        (9, Decimal("34002.51")),
        (10, Decimal("34051.78")),
    ]
    gold = c.fetch_series("CN_GOLD_RESERVES")
    assert [(o.timestamp.month, o.value) for o in gold] == [(9, Decimal("7747.0")), (10, Decimal("7830.0"))]
    _fetch_fx_gold.cache_clear()


def test_fetch_cn_pmi_non_manufacturing(monkeypatch):
    """v28：非制造业 PMI 改走东财 macro_china_pmi 表的"非制造业-指数"列。"""
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "月份": ["2026年09月份", "2026年10月份"],
            "制造业-指数": [50.1, 49.3],
            "制造业-同比增长": [0.2, -1.6],
            "非制造业-指数": [50.2, 49.7],
            "非制造业-同比增长": [-0.8, -1.0],
        }
    )
    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_pmi", lambda: fake_df)
    obs = c.fetch_series("CN_PMI_NON_MANUFACTURING")
    assert [(o.timestamp.month, o.value) for o in obs] == [(9, Decimal("50.2")), (10, Decimal("49.7"))]


def test_fetch_cn_gdp_yoy_quarterly_cumulative(monkeypatch):
    """v28：GDP 同比改走东财 macro_china_gdp 累计季表，时间戳归一季首日。"""
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "季度": ["2026年第1-3季度", "2026年第1-2季度", "2026年第1季度", "坏行"],
            "国内生产总值-同比增长": [4.6, 4.7, 5.0, None],
        }
    )
    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_gdp", lambda: fake_df)
    obs = c.fetch_series("CN_GDP_YOY")
    assert [(o.timestamp.month, o.value) for o in obs] == [
        (7, Decimal("4.6")),  # 1-3 季度累计 → Q3 → 7 月 1 日
        (4, Decimal("4.7")),
        (1, Decimal("5.0")),
    ]


def test_fetch_cn_urban_unemployment_filters_item(monkeypatch):
    """v28 新序列：城镇调查失业率——长表过滤 item（带尾随空格）+ "202610" 日期。"""
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "date": ["202610", "202610", "202609"],
            "item": [
                "全国城镇调查失业率 ",  # 东财源 item 带尾随空格
                "全国城镇本地户籍劳动力失业率 ",
                "全国城镇调查失业率 ",
            ],
            "value": ["5.1", "5.2", "5.0"],
        }
    )
    monkeypatch.setattr(
        "app.connectors.akshare.ak.macro_china_urban_unemployment", lambda: fake_df
    )
    obs = c.fetch_series("CN_URBAN_UNEMPLOYMENT")
    assert [(o.timestamp.year, o.timestamp.month, o.value) for o in obs] == [
        (2026, 10, Decimal("5.1")),
        (2026, 9, Decimal("5.0")),
    ]


def test_fetch_cnbs_leverage_quarterly(monkeypatch):
    """v29：居民/企业/政府/实体杠杆率共用 cached CNBS 季度表（年份"2024-12"）。"""
    from app.connectors.akshare import _fetch_cnbs

    _fetch_cnbs.cache_clear()
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "年份": ["2024-12", "2024-09", "2025-03", "坏行"],
            "居民部门": [61.4, 61.6, 62.0, None],
            "非金融企业部门": [168.4, 169.9, 170.1, None],
            "政府部门": [60.8, 58.7, 61.5, None],
            "实体经济部门": [290.6, 290.2, 293.6, None],
        }
    )
    monkeypatch.setattr("app.connectors.akshare.ak.macro_cnbs", lambda: fake_df)
    obs = c.fetch_series("CN_LEVERAGE_HH")
    assert [(o.timestamp.year, o.timestamp.month, o.value) for o in obs] == [
        (2024, 12, Decimal("61.4")),
        (2024, 9, Decimal("61.6")),
        (2025, 3, Decimal("62.0")),
    ]
    gov = c.fetch_series("CN_LEVERAGE_GOV")
    assert gov[0].value == Decimal("60.8")
    total = c.fetch_series("CN_LEVERAGE_TOTAL")
    assert total[0].value == Decimal("290.6")
    _fetch_cnbs.cache_clear()


def test_fetch_pbo_central_bank_balance(monkeypatch):
    """v30：央行资产负债表四条共用 cached 调用（统计时间"2026.10"格式，复用 fx_gold 适配器）。"""
    from app.connectors.akshare import _fetch_pbo_cbs

    _fetch_pbo_cbs.cache_clear()
    c = AKShareConnector()
    calls = {"n": 0}

    def _fake():
        calls["n"] += 1
        return pd.DataFrame(
            {
                "统计时间": ["2026.10", "2026.9", "坏行"],
                "储备货币": [404438.28, 412998.19, None],
                "总资产": [513769.19, 505003.29, None],
                "外汇": [217216.39, 217236.41, None],
                "对其他存款性公司债权": [224278.93, 218268.10, None],
            }
        )

    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_central_bank_balance", _fake)
    obs = c.fetch_series("CN_PBOC_BASE_MONEY")
    assert [(o.timestamp.year, o.timestamp.month, o.value) for o in obs] == [
        (2026, 10, Decimal("404438.28")),
        (2026, 9, Decimal("412998.19")),
    ]
    claims = c.fetch_series("CN_PBOC_ODC_CLAIMS")
    assert claims[0].value == Decimal("224278.93")
    fx = c.fetch_series("CN_PBOC_FX_ASSETS")
    assert fx[0].value == Decimal("217216.39")
    total = c.fetch_series("CN_PBOC_TOTAL_ASSETS")
    assert total[0].value == Decimal("513769.19")
    assert calls["n"] == 1  # cached
    _fetch_pbo_cbs.cache_clear()


def test_fetch_cn_m2_level(monkeypatch):
    """v30：M2 存量水平走东财货币供应表"数量(亿元)"列（与 M2 同比同表不同列）。"""
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "月份": ["2026年09月份", "2026年10月份", "坏行"],
            "货币和准货币(M2)-数量(亿元)": [3596289.70, 3590550.61, None],
            "货币和准货币(M2)-同比增长": ["7.2", "7.1", None],
        }
    )
    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_money_supply", lambda: fake_df)
    obs = c.fetch_series("CN_M2_LEVEL")
    assert [(o.timestamp.month, o.value) for o in obs] == [
        (9, Decimal("3596289.70")),
        (10, Decimal("3590550.61")),
    ]


def test_fetch_cn_shcomp_pe(monkeypatch):
    """v34：上证 TTM 市盈率走乐咕乐股月频表（滚动市盈率列）。"""
    from datetime import date

    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "日期": [date(2026, 10, 30), date(2026, 11, 20), "坏行"],
            "滚动市盈率": [12.17, 12.74, None],
            "静态市盈率": [13.21, 13.29, None],
        }
    )
    monkeypatch.setattr("app.connectors.akshare.ak.stock_index_pe_lg", lambda: fake_df)
    obs = c.fetch_series("CN_SHCOMP_PE")
    assert [(o.timestamp.month, o.value) for o in obs] == [
        (10, Decimal("12.17")),
        (11, Decimal("12.74")),
    ]


def test_fetch_cn_shcomp_volume(monkeypatch):
    """v42：上证成交量复用新浪指数日线的 volume 列（坏行/零量剔除）。"""
    from datetime import date

    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "date": [date(2026, 11, 19), date(2026, 11, 20), date(2026, 11, 21), "坏行"],
            "close": [3000.0, 3010.0, 3005.0, None],
            "volume": [48000000000, 49971172700, 0, None],
        }
    )
    monkeypatch.setattr("app.connectors.akshare.ak.stock_zh_index_daily", lambda symbol: fake_df)
    obs = c.fetch_series("CN_SHCOMP_VOLUME")
    assert [(o.timestamp.day, o.value) for o in obs] == [
        (19, Decimal("48000000000")),
        (20, Decimal("49971172700")),
    ]


def test_fetch_cn_margin(monkeypatch):
    """v43：两融汇总表（东财）——融资余额与维持担保比例同表不同列，缓存只拉一次。"""
    from datetime import date

    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "日期": [date(2015, 6, 12), date(2026, 11, 19), "坏行"],
            "融资余额": [22730.0, 21927.3, None],
            "平均维持担保比例": [185.0, 247.7, None],
        }
    )
    calls = {"n": 0}

    def fake_fetch():
        calls["n"] += 1
        return fake_df

    monkeypatch.setattr("app.connectors.akshare.ak.stock_margin_account_info", fake_fetch)
    obs_b = c.fetch_series("CN_MARGIN_BALANCE")
    obs_m = c.fetch_series("CN_MARGIN_MAINT")
    assert [(o.timestamp.year, o.value) for o in obs_b] == [
        (2015, Decimal("22730.0")),
        (2026, Decimal("21927.3")),
    ]
    assert [(o.timestamp.year, o.value) for o in obs_m] == [
        (2015, Decimal("185.0")),
        (2026, Decimal("247.7")),
    ]
    assert calls["n"] == 1  # cached
    from app.connectors.akshare import _fetch_margin_account
    _fetch_margin_account.cache_clear()


def test_fetch_cn_energy_index(monkeypatch):
    """v45：中国能源指数走金十 日期/最新值 schema（复用 latest_value 适配器）。"""
    from datetime import date

    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "日期": [date(2011, 12, 5), date(2026, 11, 20), "坏行"],
            "最新值": [1003, 1139, None],
            "涨跌幅": [-0.8, -0.697, None],
        }
    )
    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_energy_index", lambda: fake_df)
    obs = c.fetch_series("CN_ENERGY_INDEX")
    assert [(o.timestamp.year, o.value) for o in obs] == [
        (2011, Decimal("1003")),
        (2026, Decimal("1139")),
    ]


def test_fetch_cn_rebar_close(monkeypatch):
    """v46：螺纹钢主连走新浪期货日线 schema（日期/收盘价），坏行与非正值过滤。"""
    from datetime import date

    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "日期": [date(2010, 1, 4), date(2026, 11, 20), None, "2026-11-19"],
            "收盘价": [4406, 2999, 3000, 0],
        }
    )

    calls = {}

    def fake_futures_main_sina(symbol, start_date, end_date):
        calls["args"] = (symbol, start_date, end_date)
        return fake_df

    monkeypatch.setattr(
        "app.connectors.akshare.ak.futures_main_sina", fake_futures_main_sina
    )
    obs = c.fetch_series("CN_REBAR_CLOSE", start=date(2010, 1, 1), end=date(2026, 11, 21))
    assert calls["args"] == ("RB0", "20100101", "20261121")
    assert [(o.timestamp.year, o.value) for o in obs] == [
        (2010, Decimal("4406")),
        (2026, Decimal("2999")),
    ]


def test_fetch_cn_csi300_and_if(monkeypatch):
    """v47：沪深300（新浪指数 date/close）与 IF 主连（日期/收盘价）双通道取数。"""
    from datetime import date

    c = AKShareConnector()
    idx_df = pd.DataFrame(
        {"date": [date(2002, 1, 4), date(2026, 11, 20), "坏行"],
         "close": [1317.5, 3954.6, None]}
    )
    if_df = pd.DataFrame(
        {"日期": [date(2017, 1, 17), date(2026, 11, 20), "坏行"],
         "收盘价": [3389.0, 3869.0, -1]}
    )
    monkeypatch.setattr("app.connectors.akshare.ak.stock_zh_index_daily", lambda symbol: idx_df)
    calls = {}
    monkeypatch.setattr(
        "app.connectors.akshare.ak.futures_main_sina",
        lambda symbol, start_date, end_date: (calls.__setitem__("args", (symbol, start_date, end_date)), if_df)[1],
    )
    obs_idx = c.fetch_series("CN_CSI300")
    assert [(o.timestamp.year, o.value) for o in obs_idx] == [
        (2002, Decimal("1317.5")),
        (2026, Decimal("3954.6")),
    ]
    obs_if = c.fetch_series("CN_IF_CLOSE", start=date(2017, 1, 1), end=date(2026, 11, 21))
    assert calls["args"] == ("IF0", "20170101", "20261121")
    assert [(o.timestamp.year, o.value) for o in obs_if] == [
        (2017, Decimal("3389")),
        (2026, Decimal("3869")),
    ]


def test_fetch_cn_ag_futures(monkeypatch):
    """v61：沪银双腿——收盘价与持仓量（futures_main_sina AG0）。"""
    from datetime import date

    c = AKShareConnector()
    ag_df = pd.DataFrame(
        {"日期": [date(2012, 5, 10), date(2026, 11, 20), "坏行"],
         "收盘价": [6038.0, 10038.0, None],
         "持仓量": [180000, 300636, -1]}
    )
    calls = []

    def fake_futures(symbol, start_date, end_date):
        calls.append((symbol, start_date, end_date))
        return ag_df

    monkeypatch.setattr("app.connectors.akshare.ak.futures_main_sina", fake_futures)
    obs_px = c.fetch_series("CN_AG_CLOSE", start=date(2012, 5, 1), end=date(2026, 11, 21))
    assert calls[0] == ("AG0", "20120501", "20261121")
    assert [(o.timestamp.year, o.value) for o in obs_px] == [
        (2012, Decimal("6038")),
        (2026, Decimal("10038")),
    ]
    obs_oi = c.fetch_series("CN_AG_OI", start=date(2012, 5, 1), end=date(2026, 11, 21))
    assert calls[1] == ("AG0", "20120501", "20261121")
    assert [(o.timestamp.year, o.value) for o in obs_oi] == [
        (2012, Decimal("180000")),
        (2026, Decimal("300636")),
    ]


def test_fetch_cn_cu_futures(monkeypatch):
    """v60：铜博士双腿——收盘价与持仓量（futures_main_sina CU0）。"""
    from datetime import date

    c = AKShareConnector()
    cu_df = pd.DataFrame(
        {"日期": [date(2010, 1, 4), date(2026, 11, 20), "坏行"],
         "收盘价": [59990.0, 92400.0, None],
         "持仓量": [250000, 216667, -1]}
    )
    calls = []

    def fake_futures(symbol, start_date, end_date):
        calls.append((symbol, start_date, end_date))
        return cu_df

    monkeypatch.setattr("app.connectors.akshare.ak.futures_main_sina", fake_futures)
    obs_px = c.fetch_series("CN_CU_CLOSE", start=date(2010, 1, 1), end=date(2026, 11, 21))
    assert calls[0] == ("CU0", "20100101", "20261121")
    assert [(o.timestamp.year, o.value) for o in obs_px] == [
        (2010, Decimal("59990")),
        (2026, Decimal("92400")),
    ]
    obs_oi = c.fetch_series("CN_CU_OI", start=date(2010, 1, 1), end=date(2026, 11, 21))
    assert calls[1] == ("CU0", "20100101", "20261121")
    assert [(o.timestamp.year, o.value) for o in obs_oi] == [
        (2010, Decimal("250000")),
        (2026, Decimal("216667")),
    ]


def test_fetch_cn_chinext(monkeypatch):
    """v59：创业板指（新浪指数 date/close，sz399006）大小盘轮动分母腿。"""
    from datetime import date

    c = AKShareConnector()
    idx_df = pd.DataFrame(
        {"date": [date(2010, 6, 1), date(2026, 11, 20), "坏行"],
         "close": [986.02, 2212.13, None]}
    )
    calls = []
    monkeypatch.setattr(
        "app.connectors.akshare.ak.stock_zh_index_daily",
        lambda symbol: (calls.append(symbol), idx_df)[1],
    )
    obs = c.fetch_series("CN_CHINEXT")
    assert calls == ["sz399006"]
    assert [(o.timestamp.year, o.value) for o in obs] == [
        (2010, Decimal("986.02")),
        (2026, Decimal("2212.13")),
    ]


def test_fetch_cn_csi500(monkeypatch):
    """v68：中证500（新浪指数 date/close，sh000905）中盘周期腿。"""
    from datetime import date

    c = AKShareConnector()
    idx_df = pd.DataFrame(
        {"date": [date(2005, 1, 4), date(2026, 11, 20), "坏行"],
         "close": [986.927, 6006.08, None]}
    )
    calls = []
    monkeypatch.setattr(
        "app.connectors.akshare.ak.stock_zh_index_daily",
        lambda symbol: (calls.append(symbol), idx_df)[1],
    )
    obs = c.fetch_series("CN_CSI500")
    assert calls == ["sh000905"]
    assert [(o.timestamp.year, o.value) for o in obs] == [
        (2005, Decimal("986.927")),
        (2026, Decimal("6006.08")),
    ]


def test_fetch_cn_t_futures(monkeypatch):
    """v56：国债期货 T0 双腿——收盘价（日期|收盘价）与持仓量（日期|持仓量）。"""
    from datetime import date

    c = AKShareConnector()
    t_df = pd.DataFrame(
        {"日期": [date(2017, 1, 17), date(2026, 11, 20), "坏行", date(2026, 11, 19)],
         "收盘价": [94.75, 110.075, 100.0, 0],
         "持仓量": [65000, 210000, 0, 208000]}
    )
    calls = {}

    def fake_futures(symbol, start_date, end_date):
        calls.setdefault("args", []).append((symbol, start_date, end_date))
        return t_df

    monkeypatch.setattr("app.connectors.akshare.ak.futures_main_sina", fake_futures)
    obs_close = c.fetch_series("CN_T_FUTURES_CLOSE", start=date(2017, 1, 1), end=date(2026, 11, 21))
    obs_oi = c.fetch_series("CN_T_FUTURES_OI", start=date(2017, 1, 1), end=date(2026, 11, 21))
    assert calls["args"][0] == ("T0", "20170101", "20261121")
    # 收盘价腿：坏行与 0 值被过滤
    assert [(o.timestamp.year, o.value) for o in obs_close] == [
        (2017, Decimal("94.75")),
        (2026, Decimal("110.075")),
    ]
    # 持仓量腿：同样按列名取数，0 值过滤
    assert [(o.timestamp.year, o.value) for o in obs_oi] == [
        (2017, Decimal("65000")),
        (2026, Decimal("210000")),
        (2026, Decimal("208000")),
    ]


def test_fetch_cn_feed_legs(monkeypatch):
    """v57：饲料双腿——豆粕 M0 与玉米 C0（futures_main_sina 同通道按 symbol 取数）。"""
    from datetime import date

    c = AKShareConnector()
    df = pd.DataFrame(
        {"日期": [date(2010, 1, 4), date(2026, 11, 20), "坏行"],
         "收盘价": [2800.0, 3071.0, 0]}
    )
    calls = []

    def fake_futures(symbol, start_date, end_date):
        calls.append(symbol)
        return df

    monkeypatch.setattr("app.connectors.akshare.ak.futures_main_sina", fake_futures)
    obs_m = c.fetch_series("CN_SOYBMEAL_CLOSE", start=date(2010, 1, 1), end=date(2026, 11, 21))
    obs_c = c.fetch_series("CN_CORN_CLOSE", start=date(2010, 1, 1), end=date(2026, 11, 21))
    assert calls == ["M0", "C0"]
    assert [(o.timestamp.year, o.value) for o in obs_m] == [
        (2010, Decimal("2800")),
        (2026, Decimal("3071")),
    ]
    assert [(o.timestamp.year, o.value) for o in obs_c] == [
        (2010, Decimal("2800")),
        (2026, Decimal("3071")),
    ]


def test_fetch_cn_credit_spread(monkeypatch):
    """v48：信用利差 = AAA 中票 3Y − 国债 3Y（中债曲线同表双曲线，lru_cache 跨年块单次抓取）。"""
    from datetime import date

    from app.connectors.akshare import _fetch_bond_china_yield

    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "曲线名称": ["中债中短期票据收益率曲线(AAA)", "中债国债收益率曲线"] * 3,
            "日期": [date(2018, 1, 2), date(2018, 1, 2),
                   date(2020, 11, 20), date(2020, 11, 20),
                   "坏行", None],
            "3年": [5.2778, 3.7778, 3.95, 3.15, None, 2.0],
        }
    )
    calls = {"n": 0}

    def fake_yield(start_date, end_date):
        calls["n"] += 1
        return fake_df

    monkeypatch.setattr("app.connectors.akshare.ak.bond_china_yield", fake_yield)
    obs = c.fetch_series("CN_CREDIT_SPREAD")
    obs2 = c.fetch_series("CN_CREDIT_SPREAD")
    assert calls["n"] == 21  # 2006-2026 每年一块；第二次 fetch_series 走缓存不再抓
    got = [(o.timestamp.year, o.timestamp.month, round(float(o.value), 4)) for o in obs]
    assert got == [(2018, 1, 1.5), (2020, 11, 0.8)]  # 同日双曲线求差、坏行剔除、跨年块去重
    assert len(obs2) == len(obs)
    _fetch_bond_china_yield.cache_clear()


def test_fetch_gl_freight(monkeypatch):
    """v49：BDI/BCI 同表多列（金十 freight_index），坏行与倒序共用一次抓取。"""
    from datetime import date

    from app.connectors.akshare import _fetch_freight_index

    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "截止日期": [date(2026, 11, 19), date(2006, 10, 2), "坏行"],
            "波罗的海综合运价指数BDI": [2901.0, 3956.0, None],
            "波罗的海好望角型船运价指数BCI": [4514.0, 5133.0, -1],
        }
    )
    calls = {"n": 0}

    def fake_freight():
        calls["n"] += 1
        return fake_df

    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_freight_index", fake_freight)
    obs_bdi = c.fetch_series("GL_BDI")
    obs_bci = c.fetch_series("GL_BCI")
    assert calls["n"] == 1  # lru_cache：两序列共用一次抓取
    assert [(o.timestamp.year, o.value) for o in obs_bdi] == [
        (2026, Decimal("2901")),
        (2006, Decimal("3956")),
    ]
    assert [(o.timestamp.year, o.value) for o in obs_bci] == [
        (2026, Decimal("4514")),
        (2006, Decimal("5133")),
    ]
    _fetch_freight_index.cache_clear()


def test_fetch_cn_usdcny_spot(monkeypatch):
    """v50：市场价腿 = (中行汇买价 + 钞卖/汇卖价)/2 / 100，坏行剔除。"""
    from datetime import date

    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "日期": [date(2010, 1, 4), date(2026, 11, 21), "坏行"],
            "中行汇买价": [681.33, 666.23, None],
            "中行钞卖价/汇卖价": [684.07, 669.04, 670.0],
        }
    )
    monkeypatch.setattr(
        "app.connectors.akshare.ak.currency_boc_sina",
        lambda symbol, start_date, end_date: fake_df,
    )
    obs = c.fetch_series("CN_USDCNY_SPOT", start=date(2010, 1, 1), end=date(2026, 11, 21))
    got = [(o.timestamp.year, round(float(o.value), 4)) for o in obs]
    assert got == [(2010, 6.827), (2026, 6.6764)]


def test_fetch_gold_legs(monkeypatch):
    """v51/v52：沪金 AU0（内盘主连 日期|收盘价）与 COMEX GC/SI（外盘主连 date|close，按 symbol 缓存）。"""
    from datetime import date

    from app.connectors.akshare import _fetch_foreign_hist

    c = AKShareConnector()
    fake_au = pd.DataFrame(
        {
            "日期": [date(2010, 1, 4), date(2026, 11, 20), "坏行"],
            "收盘价": [245.96, 768.56, None],
        }
    )
    fake_gc = pd.DataFrame(
        {
            "date": [date(2016, 11, 21), date(2026, 11, 20), "坏行"],
            "close": [1210.5, 3538.5, -1],
        }
    )
    fake_si = pd.DataFrame(
        {
            "date": [date(2016, 11, 21), date(2026, 11, 20)],
            "close": [16.5, 41.55],
        }
    )
    calls = {"n": 0}
    table = {"GC": fake_gc, "SI": fake_si}

    def fake_foreign(symbol):
        calls["n"] += 1
        return table[symbol]

    monkeypatch.setattr(
        "app.connectors.akshare.ak.futures_main_sina",
        lambda symbol, start_date, end_date: fake_au,
    )
    monkeypatch.setattr("app.connectors.akshare.ak.futures_foreign_hist", fake_foreign)
    obs_au = c.fetch_series("CN_GOLD_CLOSE", start=date(2010, 1, 1), end=date(2026, 11, 21))
    obs_gc = c.fetch_series("GL_GOLD_COMEX")
    obs_si = c.fetch_series("GL_SILVER_COMEX")
    obs_gc2 = c.fetch_series("GL_GOLD_COMEX")
    assert calls["n"] == 2  # lru_cache：GC/SI 各抓一次，重复请求走缓存
    assert [(o.timestamp.year, float(o.value)) for o in obs_au] == [
        (2010, 245.96),
        (2026, 768.56),
    ]
    assert [(o.timestamp.year, float(o.value)) for o in obs_gc] == [
        (2016, 1210.5),
        (2026, 3538.5),
    ]
    assert [(o.timestamp.year, float(o.value)) for o in obs_si] == [
        (2016, 16.5),
        (2026, 41.55),
    ]
    assert len(obs_gc2) == len(obs_gc)
    _fetch_foreign_hist.cache_clear()


def test_fetch_cn_hog_spot(monkeypatch):
    """v53：生猪现货周频成交均价（元/公斤），坏行与零值剔除。"""
    from datetime import date

    from app.connectors.akshare import _fetch_hog_spot

    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "日期": [date(2015, 1, 5), date(2026, 11, 16), "坏行"],
            "指数": [92.88, 59.42, 60.0],
            "成交均价": [13.49, 8.63, None],
        }
    )
    monkeypatch.setattr("app.connectors.akshare.ak.index_hog_spot_price", lambda: fake_df)
    obs = c.fetch_series("CN_HOG_SPOT")
    got = [(o.timestamp.year, float(o.value)) for o in obs]
    assert got == [(2015, 13.49), (2026, 8.63)]
    _fetch_hog_spot.cache_clear()


def test_fetch_cn_electricity(monkeypatch):
    """v55：全社会/二产用电量同比（'YYYY.MM' 统计时间 + 同比列，共享一次抓取）。"""
    from app.connectors.akshare import _fetch_society_electricity

    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "统计时间": ["2003.12", "2026.8", "坏行", "2026"],
            "全社会用电量同比": [15.29, 4.3, None, 5.0],
            "第二产业用电量同比": [16.6, 4.4, -9.0, 5.0],
        }
    )
    calls = {"n": 0}

    def fake_elec():
        calls["n"] += 1
        return fake_df

    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_society_electricity", fake_elec)
    obs_all = c.fetch_series("CN_ELECTRICITY_YOY")
    obs_s2 = c.fetch_series("CN_ELECTRICITY_SEC2_YOY")
    assert calls["n"] == 1  # lru_cache 共享
    assert [(o.timestamp.year, o.timestamp.month, float(o.value)) for o in obs_all] == [
        (2003, 12, 15.29),
        (2026, 8, 4.3),
    ]
    assert [(o.timestamp.year, o.timestamp.month, float(o.value)) for o in obs_s2] == [
        (2003, 12, 16.6),
        (2026, 8, 4.4),
    ]
    _fetch_society_electricity.cache_clear()


def test_fetch_extended_unknown_returns_empty():
    """Unknown series still returns empty list."""
    c = AKShareConnector()
    assert c.fetch_series("CN_FOO_BAR") == []
