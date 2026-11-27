"""AKShare connector — Chinese macro + global market data (Sina/Eastmoney-sourced).

The functions here work from mainland China without VPN, since they proxy
through Chinese financial data providers instead of Yahoo Finance directly.
"""
import logging
import re
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from functools import lru_cache
from typing import Any

import akshare as ak
import pandas as pd

from app.connectors.base import BaseConnector, IndicatorDef, Observation

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Date parsing helpers
# ---------------------------------------------------------------------------
def _parse_month(s: str) -> datetime | None:
    m = re.search(r"(\d{4})\D+(\d{1,2})", s)
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    if mo < 1 or mo > 12:
        return None
    return datetime(y, mo, 1, tzinfo=UTC)


def _parse_quarter(s: str) -> datetime | None:
    m = re.search(r"(\d{4})\D+([1-4])", s)
    if not m:
        return None
    y, q = int(m.group(1)), int(m.group(2))
    mo = {1: 1, 2: 4, 3: 7, 4: 10}.get(q)
    if mo is None:
        return None
    return datetime(y, mo, 1, tzinfo=UTC)


def _parse_date(s: Any) -> datetime | None:
    if isinstance(s, datetime):
        return s.astimezone(UTC) if s.tzinfo else s.replace(tzinfo=UTC)
    if hasattr(s, "to_pydatetime"):
        return s.to_pydatetime().astimezone(UTC)
    try:
        return datetime.fromisoformat(str(s)).replace(tzinfo=UTC)
    except (ValueError, TypeError):
        return None


def _safe_decimal(v: Any) -> Decimal | None:
    if v is None or (isinstance(v, float) and v != v):  # NaN check
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f:
        return None
    return Decimal(str(f))


# ---------------------------------------------------------------------------
# Per-series adapters (China macro)
# ---------------------------------------------------------------------------
def _pmi_adapter(df: pd.DataFrame) -> list[Observation]:
    obs: list[Observation] = []
    for _, row in df.iterrows():
        if len(row) < 2:
            continue
        ts = _parse_month(str(row.iloc[0]))
        value = _safe_decimal(row.iloc[1])
        if ts is None or value is None:
            continue
        obs.append(Observation("CN_PMI_MANUFACTURING", ts, value))
    return obs


# ---------------------------------------------------------------------------
# US/EU index adapter (single-symbol Sina call)
# ---------------------------------------------------------------------------
def _make_us_index_adapter(series_id: str) -> Callable[[pd.DataFrame], list[Observation]]:
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("date"))
            value = _safe_decimal(row.get("close"))
            if ts is None or value is None:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


# ---------------------------------------------------------------------------
# bond_zh_us_rate adapter — shared call, returns CN+US yields
# ---------------------------------------------------------------------------
def _bond_adapter_factory(series_id: str, column: str) -> Callable[[pd.DataFrame], list[Observation]]:
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("日期"))
            value = _safe_decimal(row.get(column))
            if ts is None or value is None:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


# ---------------------------------------------------------------------------
# USD/CNY adapter — Bank of China sina feed
# ---------------------------------------------------------------------------
def _usdcny_adapter(series_id: str) -> Callable[[pd.DataFrame], list[Observation]]:
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("日期") or row.iloc[0])
            # BOC sina quotes are per 100 USD (e.g. 671.18 = 6.7118 CNY/USD);
            # prefer the PBOC central parity, fall back to the BOC conversion price.
            value = _safe_decimal(row.get("央行中间价")) or _safe_decimal(
                row.get("中行折算价") or row.get("最新价")
            )
            if value is not None:
                value = value / 100
            if ts is None or value is None:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


# ---------------------------------------------------------------------------
# jin10 adapter — covers macro_china_* functions with 商品/日期/今值 schema
# Used for: industrial production, exports, imports, trade balance, M2, PMI, FX reserves
# ---------------------------------------------------------------------------
def _boc_spot_adapter(series_id: str) -> Callable[[pd.DataFrame], list[Observation]]:
    """中行美元牌价市场价代理：现汇买卖中间价 = (汇买价 + 钞卖/汇卖价)/2（每百美元）。"""
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("日期") or row.iloc[0])
            buy = _safe_decimal(row.get("中行汇买价"))
            sell = _safe_decimal(row.get("中行钞卖价/汇卖价"))
            if ts is None or buy is None or sell is None or buy <= 0 or sell <= 0:
                continue
            obs.append(Observation(series_id, ts, (buy + sell) / 2 / 100))
        return obs

    return _adapter


def _make_jin10_adapter(series_id: str) -> Callable[[pd.DataFrame], list[Observation]]:
    """Adapter for akshare functions returning jin10 schema: 商品 | 日期 | 今值 | 预测值 | 前值."""
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("日期"))
            value = _safe_decimal(row.get("今值"))
            if ts is None or value is None:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


# ---------------------------------------------------------------------------
# East-money monthly table adapter — 月份("2008年03月份") | <value column>
# Shared by money supply (v26) and the v28 jin10→eastmoney migration family
# (CPI/PPI/IP/PMI/海关进出口), all of which use the same 东财月份 row key.
# ---------------------------------------------------------------------------
def _monthly_table_adapter(column: str, code: str):
    """东财月度宏观表适配器工厂：解析"YYYY年MM月份"行键，按列名取值。"""

    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_month(str(row.get("月份", "")))
            if ts is None:
                continue
            value = _safe_decimal(row.get(column))
            if value is None:
                continue
            obs.append(Observation(code, ts, value))
        return obs

    return _adapter


_money_supply_m1_adapter = _monthly_table_adapter("货币(M1)-同比增长", "CN_M1_YOY")
_money_supply_m2_adapter = _monthly_table_adapter("货币和准货币(M2)-同比增长", "CN_M2_YOY")

# v28：金十族 2025-08 集体停更，以下七条全部切东财表（时间戳口径同步从
# "发布日"改为"数据月 1 日"，与其余在活中国序列一致）。
_hgjck_export_adapter = _monthly_table_adapter("当月出口额-同比增长", "CN_EXPORTS_YOY_USD")
_hgjck_import_adapter = _monthly_table_adapter("当月进口额-同比增长", "CN_IMPORTS_YOY_USD")


def _trade_balance_adapter(df: pd.DataFrame) -> list[Observation]:
    """贸易差额（亿美元）= (当月出口额−当月进口额)，东财表金额单位为千美元。"""
    obs: list[Observation] = []
    for _, row in df.iterrows():
        ts = _parse_month(str(row.get("月份", "")))
        exp_v = _safe_decimal(row.get("当月出口额-金额"))
        imp_v = _safe_decimal(row.get("当月进口额-金额"))
        if ts is None or exp_v is None or imp_v is None:
            continue
        balance_yi = (float(exp_v) - float(imp_v)) / 1e5  # 千美元 → 亿美元
        obs.append(Observation("CN_TRADE_BALANCE_USD", ts, _safe_decimal(balance_yi)))
    return obs


def _pmi_nonman_adapter(df: pd.DataFrame) -> list[Observation]:
    """非制造业 PMI：与制造业共用东财 macro_china_pmi 表，取"非制造业-指数"列。"""
    obs: list[Observation] = []
    for _, row in df.iterrows():
        ts = _parse_month(str(row.get("月份", "")))
        value = _safe_decimal(row.get("非制造业-指数"))
        if ts is None or value is None:
            continue
        obs.append(Observation("CN_PMI_NON_MANUFACTURING", ts, value))
    return obs


def _gdp_em_adapter(df: pd.DataFrame) -> list[Observation]:
    """GDP 累计同比（季）：季度列形如"2026年第1-3季度"，惰性匹配取累计终点季。

    东财表是"第1-N季度"累计口径（与金十发布口径同为累计同比），时间戳
    归一到季度首日（1/4/7/10 月 1 日）。
    """
    q_month = {1: 1, 2: 4, 3: 7, 4: 10}
    obs: list[Observation] = []
    for _, row in df.iterrows():
        m = re.search(r"(\d{4})年.*?([1-4])季度", str(row.get("季度", "")))
        if not m:
            continue
        ts = datetime(int(m.group(1)), q_month[int(m.group(2))], 1, tzinfo=UTC)
        value = _safe_decimal(row.get("国内生产总值-同比增长"))
        if value is None:
            continue
        obs.append(Observation("CN_GDP_YOY", ts, value))
    return obs


def _urban_unemployment_adapter(df: pd.DataFrame) -> list[Observation]:
    """城镇调查失业率：长表 date("202610") | item | value，取"全国城镇调查失业率"。"""
    obs: list[Observation] = []
    for _, row in df.iterrows():
        if str(row.get("item", "")).strip() != "全国城镇调查失业率":
            continue
        m = re.fullmatch(r"(\d{4})(\d{2})", str(row.get("date", "")).strip())
        if not m:
            continue
        ts = datetime(int(m.group(1)), int(m.group(2)), 1, tzinfo=UTC)
        value = _safe_decimal(row.get("value"))
        if value is None:
            continue
        obs.append(Observation("CN_URBAN_UNEMPLOYMENT", ts, value))
    return obs


def _fx_gold_adapter(column: str, code: str):
    """央行外汇/黄金储备表适配器工厂：统计时间"2026.9"，按列取值。"""

    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            m = re.fullmatch(r"(\d{4})\.(\d{1,2})", str(row.get("统计时间", "")))
            if not m:
                continue
            ts = datetime(int(m.group(1)), int(m.group(2)), 1, tzinfo=UTC)
            value = _safe_decimal(row.get(column))
            if value is None:
                continue
            obs.append(Observation(code, ts, value))
        return obs

    return _adapter


_fx_reserves_adapter = _fx_gold_adapter("国家外汇储备", "CN_FX_RESERVES")
_gold_reserves_adapter = _fx_gold_adapter("黄金储备", "CN_GOLD_RESERVES")


def _cnbs_leverage_adapter(column: str, code: str):
    """CNBS 中国宏观杠杆率适配器工厂：年份"2024-12"为季度末，%GDP。"""

    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            m = re.fullmatch(r"(\d{4})-(0[369]|12)", str(row.get("年份", "")))
            if not m:
                continue
            ts = datetime(int(m.group(1)), int(m.group(2)), 1, tzinfo=UTC)
            value = _safe_decimal(row.get(column))
            if value is None:
                continue
            obs.append(Observation(code, ts, value))
        return obs

    return _adapter


_cnbs_hh_adapter = _cnbs_leverage_adapter("居民部门", "CN_LEVERAGE_HH")
_cnbs_corp_adapter = _cnbs_leverage_adapter("非金融企业部门", "CN_LEVERAGE_CORP")
_cnbs_gov_adapter = _cnbs_leverage_adapter("政府部门", "CN_LEVERAGE_GOV")
_cnbs_total_adapter = _cnbs_leverage_adapter("实体经济部门", "CN_LEVERAGE_TOTAL")

# v30 央行资产负债表（货币当局）：统计时间同为"2026.10"格式，复用 _fx_gold_adapter
_pbo_base_money_adapter = _fx_gold_adapter("储备货币", "CN_PBOC_BASE_MONEY")
_pbo_total_assets_adapter = _fx_gold_adapter("总资产", "CN_PBOC_TOTAL_ASSETS")
_pbo_fx_assets_adapter = _fx_gold_adapter("外汇", "CN_PBOC_FX_ASSETS")
_pbo_odc_claims_adapter = _fx_gold_adapter("对其他存款性公司债权", "CN_PBOC_ODC_CLAIMS")
_m2_level_adapter = _monthly_table_adapter("货币和准货币(M2)-数量(亿元)", "CN_M2_LEVEL")


# ---------------------------------------------------------------------------
# LPR adapter — eastmoney schema: TRADE_DATE | LPR1Y | LPR5Y
# ---------------------------------------------------------------------------
def _lpr_adapter(df: pd.DataFrame) -> list[Observation]:
    obs: list[Observation] = []
    for _, row in df.iterrows():
        ts = _parse_date(row.get("TRADE_DATE"))
        value = _safe_decimal(row.get("LPR1Y"))
        if ts is None or value is None:
            continue
        obs.append(Observation("CN_LPR_1Y", ts, value))
    return obs


def _shcomp_pe_adapter(df: pd.DataFrame) -> list[Observation]:
    """v34：上证综指 TTM 市盈率（乐咕乐股月频 2005 起）——股债性价比 ERP 原料。"""
    obs: list[Observation] = []
    for _, row in df.iterrows():
        ts = _parse_date(row.get("日期"))
        value = _safe_decimal(row.get("滚动市盈率"))
        if ts is None or value is None:
            continue
        obs.append(Observation("CN_SHCOMP_PE", ts, value))
    return obs


# ---------------------------------------------------------------------------
# v4 adapters — China credit / retail / real-estate cycle
# ---------------------------------------------------------------------------
def _shrzgm_adapter(df: pd.DataFrame) -> list[Observation]:
    """社会融资规模增量（月，亿元）：月份为 '202603' 六位数字。"""
    obs: list[Observation] = []
    for _, row in df.iterrows():
        m = re.fullmatch(r"(\d{4})(\d{2})", str(row.get("月份", "")))
        if not m:
            continue
        ts = datetime(int(m.group(1)), int(m.group(2)), 1, tzinfo=UTC)
        value = _safe_decimal(row.get("社会融资规模增量"))
        if value is None:
            continue
        obs.append(Observation("CN_SOCIAL_FINANCING", ts, value))
    return obs


# ---------------------------------------------------------------------------
# v18 adapters — China policy rate / household deposits / Shanghai Composite
# ---------------------------------------------------------------------------
def _policy_rate_adapter(df: pd.DataFrame) -> list[Observation]:
    """政策利率（1 年期）：2019-08 LPR 并轨前用贷款基准 RATE_1，之后用 LPR1Y。"""
    switch = datetime(2019, 8, 20, tzinfo=UTC)
    obs: list[Observation] = []
    for _, row in df.iterrows():
        ts = _parse_date(row.get("TRADE_DATE"))
        if ts is None:
            continue
        if ts >= switch:
            value = _safe_decimal(row.get("LPR1Y")) or _safe_decimal(row.get("RATE_1"))
        else:
            value = _safe_decimal(row.get("RATE_1"))
        if value is None:
            continue
        obs.append(Observation("CN_POLICY_RATE_1Y", ts, value))
    return obs


def _hh_deposit_adapter(df: pd.DataFrame) -> list[Observation]:
    """住户储蓄存款余额同比（月）：月份 '2026-03'，值 '7.22%'（东财仅近 30 月）。"""
    obs: list[Observation] = []
    for _, row in df.iterrows():
        m = re.fullmatch(r"(\d{4})-(\d{2})", str(row.get("月份", "")))
        if not m:
            continue
        ts = datetime(int(m.group(1)), int(m.group(2)), 1, tzinfo=UTC)
        raw = str(row.get("新增储蓄存款-同比", "")).replace("%", "").strip()
        try:
            value = _safe_decimal(raw)
        except Exception:
            value = None
        if value is None:
            continue
        obs.append(Observation("CN_HH_DEPOSIT_YOY", ts, value))
    return obs


def _shcomp_adapter(df: pd.DataFrame) -> list[Observation]:
    """上证综指（日，1990-12 起）：date | close。"""
    obs: list[Observation] = []
    for _, row in df.iterrows():
        ts = _parse_date(row.get("date"))
        value = _safe_decimal(row.get("close"))
        if ts is None or value is None:
            continue
        obs.append(Observation("CN_SHCOMP", ts, value))
    return obs


def _shcomp_volume_adapter(df: pd.DataFrame) -> list[Observation]:
    """上证综指成交量（日，1990-12 起）：date | volume（股）——量能体制原料。"""
    obs: list[Observation] = []
    for _, row in df.iterrows():
        ts = _parse_date(row.get("date"))
        value = _safe_decimal(row.get("volume"))
        if ts is None or value is None or value <= 0:
            continue
        obs.append(Observation("CN_SHCOMP_VOLUME", ts, value))
    return obs


def _index_close_adapter_factory(series_id: str):
    """新浪指数日线通用收盘价适配器（date | close）——cn_index_daily 通道现货腿。"""
    def adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("date"))
            value = _safe_decimal(row.get("close"))
            if ts is None or value is None or value <= 0:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return adapter


def _margin_adapter_factory(code: str, col: str):
    """全市场融资融券汇总（东财，2012-09 起日频）：融资余额/维持担保比例同表不同列。"""

    def adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("日期"))
            value = _safe_decimal(row.get(col))
            if ts is None or value is None or value <= 0:
                continue
            obs.append(Observation(code, ts, value))
        return obs

    return adapter


@lru_cache(maxsize=1)
def _fetch_bond_china_yield() -> pd.DataFrame:
    """中债收益率曲线（2006 起，按年分块抓取——接口对大区间返回空表）。"""
    frames = []
    for year in range(2006, datetime.now().year + 1):
        try:
            df = ak.bond_china_yield(
                start_date=f"{year}0101", end_date=f"{year}1231"
            )
            if df is not None and not df.empty:
                frames.append(df)
        except Exception:
            continue
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


@lru_cache(maxsize=1)
def _fetch_freight_index() -> pd.DataFrame:
    """航运运价指数表（金十，返回最近 5000 行倒序，2006-10 起）。"""
    try:
        df = ak.macro_china_freight_index()
        return df if df is not None and not df.empty else pd.DataFrame()
    except Exception:
        return pd.DataFrame()


def _credit_spread_adapter(df: pd.DataFrame) -> list[Observation]:
    """信用利差（日，%）：AAA 中短期票据 3Y − 国债 3Y = 信用风险偏好。"""
    aaa: dict = {}
    gov: dict = {}
    for _, row in df.iterrows():
        curve = row.get("曲线名称")
        ts = _parse_date(row.get("日期"))
        value = _safe_decimal(row.get("3年"))
        if ts is None or value is None:
            continue
        if "票据" in str(curve):
            aaa[ts] = value
        elif "国债" in str(curve):
            gov[ts] = value
    obs: list[Observation] = []
    for ts in sorted(set(aaa) & set(gov)):
        spread = aaa[ts] - gov[ts]
        if spread > 0:
            obs.append(Observation("CN_CREDIT_SPREAD", ts, spread))
    return obs


def _freight_adapter_factory(series_id: str, col: str):
    """航运运价指数（金十，2006-10 起 5000 行倒序）：截止日期 | BDI/BCI 列。"""
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("截止日期"))
            value = _safe_decimal(row.get(col))
            if ts is None or value is None or value <= 0:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


@lru_cache(maxsize=8)
def _fetch_foreign_hist(symbol: str) -> pd.DataFrame:
    """外盘期货主连日线（新浪，全量历史一次拉取）：date | close 列。"""
    try:
        df = ak.futures_foreign_hist(symbol=symbol)
        return df if df is not None and not df.empty else pd.DataFrame()
    except Exception:
        return pd.DataFrame()


@lru_cache(maxsize=1)
def _fetch_hog_spot() -> pd.DataFrame:
    """生猪现货周频指数表（2015-01 起，含指数/均线/成交均价）。"""
    try:
        df = ak.index_hog_spot_price()
        return df if df is not None and not df.empty else pd.DataFrame()
    except Exception:
        return pd.DataFrame()


def _hog_spot_adapter(df: pd.DataFrame) -> list[Observation]:
    """生猪成交均价（周，元/公斤）：日期 | 成交均价——猪周期/CPI 食品之王的温度计。"""
    obs: list[Observation] = []
    for _, row in df.iterrows():
        ts = _parse_date(row.get("日期"))
        value = _safe_decimal(row.get("成交均价"))
        if ts is None or value is None or value <= 0:
            continue
        obs.append(Observation("CN_HOG_SPOT", ts, value))
    return obs


@lru_cache(maxsize=1)
def _fetch_society_electricity() -> pd.DataFrame:
    """全社会用电量表（能源局，2003-12 起月频，含分项同比）。"""
    try:
        df = ak.macro_china_society_electricity()
        return df if df is not None and not df.empty else pd.DataFrame()
    except Exception:
        return pd.DataFrame()


def _electricity_yoy_adapter_factory(series_id: str, col: str):
    """用电量同比（月，%）：统计时间 'YYYY.MM' | 指定同比列。"""
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            raw = str(row.get("统计时间", ""))
            parts = raw.split(".")
            if len(parts) != 2:
                continue
            try:
                ts = datetime(int(parts[0]), int(parts[1]), 1)
            except ValueError:
                continue
            value = _safe_decimal(row.get(col))
            if value is None:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


def _foreign_hist_close_adapter(series_id: str):
    """外盘主连日线（新浪）：date | close（小写列名，区别于内盘的 日期|收盘价）。"""
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("date"))
            value = _safe_decimal(row.get("close"))
            if ts is None or value is None or value <= 0:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


def _futures_close_adapter(series_id: str):
    """期货主连日线（新浪）：日期 | 收盘价。"""
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("日期"))
            value = _safe_decimal(row.get("收盘价"))
            if ts is None or value is None or value <= 0:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


def _futures_oi_adapter(series_id: str):
    """期货主连日线（新浪）：日期 | 持仓量——配置/对冲盘的仓位维度。"""
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("日期"))
            value = _safe_decimal(row.get("持仓量"))
            if ts is None or value is None or value <= 0:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


def _retail_adapter(df: pd.DataFrame) -> list[Observation]:
    """社会消费品零售总额当月同比：月份为 '2008年02月份'。"""
    obs: list[Observation] = []
    for _, row in df.iterrows():
        ts = _parse_month(str(row.get("月份", "")))
        value = _safe_decimal(row.get("同比增长"))
        if ts is None or value is None:
            continue
        obs.append(Observation("CN_RETAIL_YOY", ts, value))
    return obs


def _realestate_adapter(df: pd.DataFrame) -> list[Observation]:
    """国房景气指数（月，1998 年起）。"""
    obs: list[Observation] = []
    for _, row in df.iterrows():
        ts = _parse_date(row.get("日期"))
        value = _safe_decimal(row.get("最新值"))
        if ts is None or value is None:
            continue
        obs.append(Observation("CN_REALESTATE_INDEX", ts, value))
    return obs


def _house_price_adapter(df: pd.DataFrame) -> list[Observation]:
    """70 城新房价格（北上两市，2011+）：同比指数均值−100 → 同比 %。"""
    by_month: dict[tuple[int, int], list[float]] = {}
    for _, row in df.iterrows():
        ts = _parse_date(row.get("日期"))
        v = row.get("新建商品住宅价格指数-同比")
        if ts is None or v is None:
            continue
        f = float(v) if _safe_decimal(v) is not None else None
        if f is None or f != f:
            continue
        by_month.setdefault((ts.year, ts.month), []).append(f)
    obs = [
        Observation("CN_HOUSE_PRICE_1C", datetime(y, mo, 1, tzinfo=UTC), Decimal(str(round(sum(vs) / len(vs) - 100.0, 3))))
        for (y, mo), vs in sorted(by_month.items())
    ]
    return obs


def _latest_value_adapter(series_id: str):
    """通用适配器：日期 + 最新值 两列 schema（金十/船运指数等）。"""
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("日期"))
            value = _safe_decimal(row.get("最新值"))
            if ts is None or value is None:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


def _shibor_adapter_factory(series_id: str):
    """SHIBOR（报告日 | 利率）schema。"""
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("报告日"))
            value = _safe_decimal(row.get("利率"))
            if ts is None or value is None:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


def _report_adapter_factory(series_id: str):
    """东财报告类 schema：商品 | 日期 | 今值 | 预测值 | 前值（PMI 等）。"""
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("日期"))
            value = _safe_decimal(row.get("今值"))
            if ts is None or value is None:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


# ---------------------------------------------------------------------------
# v112 — 中国数据缺口阶段一（回购利率/财政/信贷/CGPI/股市供需/航运/物流）
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _fetch_repo_rate() -> pd.DataFrame:
    """银行间回购定盘利率（CFETS，FR 2006 起、FDR 2017-05 起），按年分块抓取。

    repo_rate_hist 对跨年区间抛 KeyError('frValueMap')，单年窗口可用。"""
    frames = []
    for year in range(2006, datetime.now().year + 1):
        try:
            df = ak.repo_rate_hist(f"{year}0101", f"{year}1231")
            if df is not None and not df.empty:
                frames.append(df)
        except Exception:
            continue
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def _repo_adapter_factory(series_id: str, col: str):
    """repo_rate_hist schema：date | FR001..FDR014 列，日频 %。"""
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("date"))
            value = _safe_decimal(row.get(col))
            if ts is None or value is None:
                continue
            obs.append(Observation(series_id, ts, value))
        return obs

    return _adapter


def _boom_adapter(df: pd.DataFrame) -> list[Observation]:
    """企业景气 + 企业家信心（季度，同表两列，2005Q1 起）。"""
    obs: list[Observation] = []
    for _, row in df.iterrows():
        ts = _parse_quarter(str(row.get("季度", "")))
        if ts is None:
            continue
        boom = _safe_decimal(row.get("企业景气指数-指数"))
        conf = _safe_decimal(row.get("企业家信心指数-指数"))
        if boom is not None:
            obs.append(Observation("CN_ENTERPRISE_BOOM", ts, boom))
        if conf is not None:
            obs.append(Observation("CN_ENTREPRENEUR_CONFIDENCE", ts, conf))
    return obs


def _quarter_cum_adapter(codes: tuple[str, str], value_col: str, quarter_col: str):
    """年内累计季度表（'YYYY年第N季度' / 'YYYY年第N-M季度'）→ 单季值 + 单季同比。

    差分得单季值，再对上年同季算同比；codes = (水平值代码, 同比代码)。
    """
    level_code, yoy_code = codes

    def _adapter(df: pd.DataFrame) -> list[Observation]:
        cum: dict[tuple[int, int], Decimal] = {}
        for _, row in df.iterrows():
            m = re.search(r"(\d{4})年第(\d)(?:-(\d))?季度", str(row.get(quarter_col, "")))
            value = _safe_decimal(row.get(value_col))
            if m is None or value is None:
                continue
            q = int(m.group(3)) if m.group(3) else int(m.group(2))
            cum[(int(m.group(1)), q)] = value
        obs: list[Observation] = []
        q_month = {1: 1, 2: 4, 3: 7, 4: 10}
        for (y, q), v in sorted(cum.items()):
            single = v - cum[(y, q - 1)] if q > 1 and (y, q - 1) in cum else v
            ts = datetime(y, q_month[q], 1, tzinfo=UTC)
            obs.append(Observation(level_code, ts, single))
            prev = cum.get((y - 1, q))
            if yoy_code and prev and prev > 0:
                prev_single = prev - cum[(y - 1, q - 1)] if q > 1 and (y - 1, q - 1) in cum else prev
                yoy = (single / prev_single - 1) * 100
                obs.append(Observation(yoy_code, ts, yoy))
        return obs

    return _adapter


def _market_cap_sum_adapter(code: str, col_a: str, col_b: str):
    """沪深两市月度表（'数据日期' | 沪值 | 深值）→ 沪+深合计。"""
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_month(str(row.get("数据日期", "")))
            a = _safe_decimal(row.get(col_a))
            b = _safe_decimal(row.get(col_b))
            if ts is None or a is None or b is None:
                continue
            obs.append(Observation(code, ts, a + b))
        return obs

    return _adapter


def _buyback_monthly_adapter(df: pd.DataFrame) -> list[Observation]:
    """回购明细（股票级快照）→ 按'回购起始时间'月度聚合的新增回购计划数。"""
    by_month: dict[tuple[int, int], int] = {}
    for _, row in df.iterrows():
        raw = str(row.get("回购起始时间", ""))
        ts = _parse_date(raw.split("~")[0].strip())
        if ts is None:
            continue
        by_month[(ts.year, ts.month)] = by_month.get((ts.year, ts.month), 0) + 1
    return [
        Observation("CN_BUYBACK_ANNOUNCE", datetime(y, mo, 1, tzinfo=UTC), Decimal(n))
        for (y, mo), n in sorted(by_month.items())
    ]


def _au_delivery_adapter(df: pd.DataFrame) -> list[Observation]:
    """上金所多商品日报 → Au(T+D) 交收量（实物交割需求，千克）。"""
    obs: list[Observation] = []
    for _, row in df.iterrows():
        if str(row.get("商品", "")) != "Au(T+D)":
            continue
        ts = _parse_date(row.get("日期"))
        value = _safe_decimal(row.get("交收量"))
        if ts is None or value is None:
            continue
        obs.append(Observation("CN_SGE_DELIVERY", ts, value))
    return obs


def _cx_pmi_adapter(column: str, code: str):
    """财新 PMI（ccxe 云端，2014-04 起）：日期为月末，归一到月首日。"""
    def _adapter(df: pd.DataFrame) -> list[Observation]:
        obs: list[Observation] = []
        for _, row in df.iterrows():
            ts = _parse_date(row.get("日期"))
            value = _safe_decimal(row.get(column))
            if ts is None or value is None:
                continue
            obs.append(Observation(code, datetime(ts.year, ts.month, 1, tzinfo=UTC), value))
        return obs

    return _adapter


def _house_price_2c_adapter(df: pd.DataFrame) -> list[Observation]:
    """70 城二手房价（北上两市，2011+）：二手同比指数均值−100 → 同比 %。"""
    by_month: dict[tuple[int, int], list[float]] = {}
    for _, row in df.iterrows():
        ts = _parse_date(row.get("日期"))
        v = row.get("二手住宅价格指数-同比")
        if ts is None or v is None:
            continue
        f = float(v) if _safe_decimal(v) is not None else None
        if f is None or f != f:
            continue
        by_month.setdefault((ts.year, ts.month), []).append(f)
    return [
        Observation("CN_HOUSE_PRICE_2C", datetime(y, mo, 1, tzinfo=UTC), Decimal(str(round(sum(vs) / len(vs) - 100.0, 3))))
        for (y, mo), vs in sorted(by_month.items())
    ]


# ---------------------------------------------------------------------------
# Catalog + mapping
# ---------------------------------------------------------------------------
_CATALOG = [
    # China macro
    IndicatorDef("CN_CPI_YOY", "CN_CPI_YOY", "中国CPI同比", "M", "%", "inflation", "CN"),
    IndicatorDef("CN_PPI_YOY", "CN_PPI_YOY", "中国PPI同比", "M", "%", "inflation", "CN"),
    IndicatorDef(
        "CN_PMI_MANUFACTURING",
        "CN_PMI_MANUFACTURING",
        "制造业PMI",
        "M",
        "index",
        "survey",
        "CN",
    ),
    IndicatorDef("CN_GDP_YOY", "CN_GDP_YOY", "中国GDP同比", "Q", "%", "gdp", "CN"),
    # China macro — extended (via jin10/eastmoney scrapes of official releases)
    IndicatorDef("CN_IP_YOY", "CN_IP_YOY", "工业增加值同比", "M", "%", "activity", "CN"),
    IndicatorDef("CN_EXPORTS_YOY_USD", "CN_EXPORTS_YOY_USD", "出口同比（美元计价）", "M", "%", "trade", "CN"),
    IndicatorDef("CN_IMPORTS_YOY_USD", "CN_IMPORTS_YOY_USD", "进口同比（美元计价）", "M", "%", "trade", "CN"),
    IndicatorDef("CN_TRADE_BALANCE_USD", "CN_TRADE_BALANCE_USD", "贸易差额（亿美元）", "M", "100m_usd", "trade", "CN"),
    IndicatorDef("CN_M2_YOY", "CN_M2_YOY", "M2货币供应同比", "M", "%", "monetary", "CN"),
    IndicatorDef(
        "CN_M1_YOY",
        "CN_M1_YOY",
        "M1货币供应同比",
        "M",
        "%",
        "monetary",
        "CN",
        description="资金活化度（现金+活期）；M1−M2 剪刀差是经典中国领先指标。东财货币供应表，2008 起。",
    ),
    IndicatorDef(
        "CN_PMI_NON_MANUFACTURING",
        "CN_PMI_NON_MANUFACTURING",
        "非制造业PMI",
        "M",
        "index",
        "survey",
        "CN",
    ),
    IndicatorDef("CN_FX_RESERVES", "CN_FX_RESERVES", "外汇储备", "M", "bn_usd", "fx", "CN"),
    IndicatorDef("CN_LPR_1Y", "CN_LPR_1Y", "贷款市场报价利率 LPR 1Y", "D", "%", "rates", "CN"),
    # v4 — 中国信用/消费/地产周期
    IndicatorDef("CN_SOCIAL_FINANCING", "CN_SOCIAL_FINANCING", "社会融资规模增量", "M", "100M CNY", "credit", "CN",
                 description="中国信贷脉冲之母：社融 TTM/名义 GDP 领先 PPI 与全球工业 6-9 个月。"),
    IndicatorDef("CN_RETAIL_YOY", "CN_RETAIL_YOY", "社会消费品零售总额同比", "M", "%", "consumer", "CN"),
    IndicatorDef("CN_GOLD_RESERVES", "CN_GOLD_RESERVES", "央行黄金储备（万盎司）", "M", "moz", "reserves", "CN",
                 description="1978 年起月度（早期年度）。v28 起新入库——此前结论\"央行购金无免费源\"由本表翻案。"),
    IndicatorDef("CN_URBAN_UNEMPLOYMENT", "CN_URBAN_UNEMPLOYMENT", "城镇调查失业率", "M", "%", "labor", "CN",
                 description="2018 年起月度。中国劳动市场唯一月频序列，Sahm 式规则的原料。"),
    IndicatorDef("CN_LEVERAGE_HH", "CN_LEVERAGE_HH", "居民部门杠杆率", "Q", "%gdp", "credit", "CN",
                 description="CNBS 口径，2005-Q1 起季度。居民杠杆周期=房价周期（Mian-Sufi 中国版原料）。上游约滞后一年。"),
    IndicatorDef("CN_LEVERAGE_CORP", "CN_LEVERAGE_CORP", "非金融企业杠杆率", "Q", "%gdp", "credit", "CN",
                 description="CNBS 口径，2005-Q1 起季度。"),
    IndicatorDef("CN_LEVERAGE_GOV", "CN_LEVERAGE_GOV", "政府部门杠杆率", "Q", "%gdp", "credit", "CN",
                 description="CNBS 口径，2005-Q1 起季度（含中央+地方）。"),
    IndicatorDef("CN_LEVERAGE_TOTAL", "CN_LEVERAGE_TOTAL", "实体经济部门总杠杆率", "Q", "%gdp", "credit", "CN",
                 description="CNBS 口径（居民+企业+政府），2005-Q1 起季度。"),
    # v30 — 央行资产负债表（基础货币/扩表缩表/外汇占款/再贷款投放）
    IndicatorDef("CN_PBOC_BASE_MONEY", "CN_PBOC_BASE_MONEY", "储备货币（基础货币）", "M", "100m_cny", "monetary", "CN",
                 description="货币当局资产负债表负债端储备货币，1997 年起月度——货币乘数分母。"),
    IndicatorDef("CN_PBOC_TOTAL_ASSETS", "CN_PBOC_TOTAL_ASSETS", "央行总资产", "M", "100m_cny", "monetary", "CN",
                 description="货币当局总资产（亿元）：扩表/缩表周期的总闸门，1997 年起月度。"),
    IndicatorDef("CN_PBOC_FX_ASSETS", "CN_PBOC_FX_ASSETS", "央行外汇占款", "M", "100m_cny", "monetary", "CN",
                 description="国外资产中外汇项（亿元）：2014 前基础货币投放主渠道，被动投放时代的遗产。"),
    IndicatorDef("CN_PBOC_ODC_CLAIMS", "CN_PBOC_ODC_CLAIMS", "央行对其他存款性公司债权", "M", "100m_cny", "monetary", "CN",
                 description="MLF/PSL/再贷款等主动投放（亿元）：外汇占款退潮后的投放主渠道。"),
    IndicatorDef("CN_M2_LEVEL", "CN_M2_LEVEL", "M2 货币供应量（亿元）", "M", "100m_cny", "monetary", "CN",
                 description="广义货币存量水平——货币乘数 = M2/储备货币 的分子，2008 起。"),
    IndicatorDef("CN_SHCOMP_PE", "CN_SHCOMP_PE", "上证综指市盈率（TTM）", "M", "ratio", "equity_index", "CN",
                 description="乐咕乐股月频 2005-04 起。股债性价比 ERP = E/P − 10Y 国债 的原料。"),
    IndicatorDef("CN_REALESTATE_INDEX", "CN_REALESTATE_INDEX", "国房景气指数", "M", "index", "housing", "CN",
                 description="1998 年起房地产开发综合景气度——地产长周期的官方温度计。"),
    IndicatorDef("CN_HOUSE_PRICE_1C", "CN_HOUSE_PRICE_1C", "一线城市新房价格同比（北上均值）", "M", "%", "housing", "CN",
                 description="70 城调查中北京+上海新建商品住宅同比均值，2011 年起。"),
    # v18 — 中国政策利率/居民存款/股市
    IndicatorDef("CN_POLICY_RATE_1Y", "CN_POLICY_RATE_1Y", "1年期政策利率（基准/LPR）", "D", "%", "policy", "CN",
                 description="1991 年起 1 年期贷款基准利率，2019-08 LPR 并轨后接 LPR——中国 35 年政策利率周期。"),
    IndicatorDef("CN_HH_DEPOSIT_YOY", "CN_HH_DEPOSIT_YOY", "住户储蓄存款余额同比", "M", "%", "monetary", "CN",
                 description="居民预防性储蓄监控（东财源仅近 30 月，短窗参考）。"),
    IndicatorDef("CN_SHCOMP", "CN_SHCOMP", "上证综指", "D", "index", "equity_index", "CN",
                 description="1990-12 起，中国股市主代理。"),
    IndicatorDef("CN_SHCOMP_VOLUME", "CN_SHCOMP_VOLUME", "上证综指成交量", "D", "shares", "equity_index", "CN",
                 description="1990-12 起日频（股）：天量见顶/地量见底的情绪温度计——量价背离与量能体制原料。"),
    # v43 — 两融杠杆体制
    IndicatorDef("CN_MARGIN_BALANCE", "CN_MARGIN_BALANCE", "融资余额（全市场）", "D", "100m_cny", "sentiment", "CN",
                 description="2012-09 起日频（亿元）：杠杆资金情绪主表——杠杆堆积/撤退与强平风险监控。"),
    IndicatorDef("CN_MARGIN_MAINT", "CN_MARGIN_MAINT", "两融平均维持担保比例", "D", "%", "sentiment", "CN",
                 description="2012-09 起日频：越低越贴近预警线/强平——系统性去杠杆压力计。"),
    # v45 — 中国能源指数
    IndicatorDef("CN_ENERGY_INDEX", "CN_ENERGY_INDEX", "中国能源指数（生意社）", "D", "index", "commodities", "CN",
                 description="2011-12 起周更：煤油气能源综合价格——成本冲击与再通胀的国产温度计。"),
    # v46 — 螺纹钢主连（建筑周期温度计）
    IndicatorDef("CN_REBAR_CLOSE", "CN_REBAR_CLOSE", "螺纹钢主连收盘价", "D", "cny_per_ton", "commodities", "CN",
                 description="2010 起日频（元/吨）：地产/基建需求最灵敏的商品温度计——建筑周期寒暑表。"),
    # v47 — 沪深300 与股指期货主连（基差=机构对冲情绪）
    IndicatorDef("CN_CSI300", "CN_CSI300", "沪深300指数", "D", "index", "equity_index", "CN",
                 description="2002 起日频：A 股机构定价基准指数——IF 股指期货基差的现货腿。"),
    IndicatorDef("CN_IF_CLOSE", "CN_IF_CLOSE", "沪深300股指期货主连", "D", "index", "sentiment", "CN",
                 description="2017-01 起日频（新浪主连）：IF 与现货的基差=机构对冲需求/贴水情绪温度计。"),
    # v48 — 信用利差
    IndicatorDef("CN_CREDIT_SPREAD", "CN_CREDIT_SPREAD", "信用利差（AAA 中票 3Y − 国债 3Y）", "D", "%", "credit", "CN",
                 description="2006 起日频（百分点）：信用风险偏好温度计——利差急扩=risk-off、极致压缩=信用泡沫。"),
    # v49 — 全球航运运价（金十 freight_index 表）
    IndicatorDef("GL_BDI", "GL_BDI", "波罗的海干散货指数 BDI", "D", "index", "commodities", "GL",
                 description="2006-10 起日频：全球干散货贸易温度计——铁矿石/煤/粮运价的综合，全球周期最老牌领先指标。"),
    IndicatorDef("GL_BCI", "GL_BCI", "波罗的海好望角型运价指数 BCI", "D", "index", "commodities", "GL",
                 description="2006-10 起日频：Capesize 大船运价——铁矿石/煤炭贸易的专属脉搏（中国建筑周期海上倒影）。"),
    # v50 — 人民币中间价压力（市场价腿）
    IndicatorDef("CN_USDCNY_SPOT", "CN_USDCNY_SPOT", "美元兑人民币市场价（中行牌价中间）", "D", "cny_per_usd", "fx", "CN",
                 description="2010 起日频：现汇买卖中间价——与央行中间价之差 = 贬值压力/逆周期因子影子。"),
    # v51 — 沪金溢价双腿（上海金 vs COMEX 金×汇率折算）
    IndicatorDef("CN_GOLD_CLOSE", "CN_GOLD_CLOSE", "沪金主力连续收盘价", "D", "cny_per_gram", "commodities", "CN",
                 description="2010 起日频（元/克，新浪主连 AU0）：国内金价——对 COMEX×汇率折算价的溢价 = 资本管制/避险需求温度计。"),
    IndicatorDef("GL_GOLD_COMEX", "GL_GOLD_COMEX", "COMEX黄金主力连续收盘价", "D", "usd_per_oz", "commodities", "GL",
                 description="2016-11 起日频（美元/盎司，外盘主连 GC）：国际金价——沪金溢价的国际腿。"),
    IndicatorDef("GL_SILVER_COMEX", "GL_SILVER_COMEX", "COMEX白银主力连续收盘价", "D", "usd_per_oz", "commodities", "GL",
                 description="2016-11 起日频（美元/盎司，外盘主连 SI）：国际银价——金银比（避险 vs 工业的相对定价）的银腿。"),
    # v53 — 猪周期
    IndicatorDef("CN_HOG_SPOT", "CN_HOG_SPOT", "生猪现货成交均价", "W", "cny_per_kg", "commodities", "CN",
                 description="2015-01 起周频（元/公斤）：猪价=CPI 食品之王——能繁去化与猪周期（2019 非瘟超级周期、2023-26 磨底深亏）的温度计。"),
    # v55 — 全社会用电量（克强指数成分）
    IndicatorDef("CN_ELECTRICITY_YOY", "CN_ELECTRICITY_YOY", "全社会用电量同比", "M", "%", "activity", "CN",
                 description="2003-12 起月频：克强指数成分——用电量不会说谎的实体经济硬温度计。"),
    IndicatorDef("CN_ELECTRICITY_SEC2_YOY", "CN_ELECTRICITY_SEC2_YOY", "第二产业用电量同比", "M", "%", "activity", "CN",
                 description="2003-12 起月频：工业用电=工业活动最硬的 proxies（比 PMI 更少主观）。"),
    # v56 — 国债期货（债市微观结构：价格=久期需求、持仓=配置盘仓位）
    IndicatorDef("CN_T_FUTURES_CLOSE", "CN_T_FUTURES_CLOSE", "10年期国债期货主连收盘价", "D", "cny", "rates", "CN",
                 description="2017-01 起日频（新浪主连 T0）：债市价格温度计——与现券 10Y 收益率互为镜像，动量即债牛/债熊体制。"),
    IndicatorDef("CN_T_FUTURES_OI", "CN_T_FUTURES_OI", "10年期国债期货主连持仓量", "D", "contracts", "rates", "CN",
                 description="2017-01 起日频（手）：T 持仓=配置/对冲盘真实仓位——增仓上行的债牛才配仓、减仓上行是空头回补。"),
    # v57 — 饲料成本腿（豆粕/玉米主连：养殖利润链 = 猪价 ÷ 饲料价）
    IndicatorDef("CN_SOYBMEAL_CLOSE", "CN_SOYBMEAL_CLOSE", "豆粕主连收盘价", "D", "cny_per_ton", "commodities", "CN",
                 description="2010-01 起日频（元/吨，新浪主连 M0）：蛋白饲料之王——生猪养殖成本的主成分，大豆 85% 靠进口=贸易与汇率敞口。"),
    IndicatorDef("CN_CORN_CLOSE", "CN_CORN_CLOSE", "玉米主连收盘价", "D", "cny_per_ton", "commodities", "CN",
                 description="2010-01 起日频（元/吨，新浪主连 C0）：能量饲料之王——猪粮比（猪价÷玉米价）的分母，发改委盈亏预警线的官方口径。"),
    # v59 — 大小盘轮动（创业板指：与沪深300 之比 = 价值/成长相对钟）
    IndicatorDef("CN_CHINEXT", "CN_CHINEXT", "创业板指数", "D", "index", "equity_index", "CN",
                 description="2010-06 起日频（新浪）：小盘成长代理——与沪深300 之比 = A 股大小盘风格轮动钟（流动性/风险偏好/制度周期的三重表达）。"),
    # v68 — 中盘腿（中证500：补全大/中/小三档风格谱系，中盘=周期股含量最高档）
    IndicatorDef("CN_CSI500", "CN_CSI500", "中证500指数", "D", "index", "equity_index", "CN",
                 description="2005-01 起日频（新浪 sh000905）：中盘周期股代理——剔除沪深300 后市值前 500，与沪深300 之比 = 周期/蓝筹相对钟，补全大/中/小三档风格谱系。"),
    # v60 — 铜博士双圈（价格 + 持仓微观结构，v56 四象限方法移植）
    IndicatorDef("CN_CU_CLOSE", "CN_CU_CLOSE", "沪铜主连收盘价", "D", "cny_per_ton", "commodities", "CN",
                 description="2010-01 起日频（元/吨，新浪主连 CU0）：铜博士——全球需求+中国信贷+金融属性三合一的宏观风向标，配合持仓量做微观结构四象限。"),
    IndicatorDef("CN_CU_OI", "CN_CU_OI", "沪铜主连持仓量", "D", "contracts", "commodities", "CN",
                 description="2010-01 起日频（手，新浪主连 CU0）：沪铜持仓——增仓=新增趋势资金入场，减仓上行=逼空/空头回补（v56 四象限方法移植到铜）。"),
    # v61 — 沪银双圈（价格 + 持仓，2026 逼空崩塌微观结构第一现场）
    IndicatorDef("CN_AG_CLOSE", "CN_AG_CLOSE", "沪银主连收盘价", "D", "cny_per_kg", "commodities", "CN",
                 description="2012-05 起日频（元/千克，新浪主连 AG0）：贵金属高 beta 腿——金银比的分子端弹性，2024-26 逼空与崩塌的现场。"),
    IndicatorDef("CN_AG_OI", "CN_AG_OI", "沪银主连持仓量", "D", "contracts", "commodities", "CN",
                 description="2012-05 起日频（手，新浪主连 AG0）：沪银持仓——逼空（减仓暴涨）与投机顶（增仓滞涨）的显微镜。"),
    # v112 — 中国数据缺口阶段一：资金面/调查/财政/信贷/价格/股市供需/地产/物流
    IndicatorDef("CN_REPO_FR001", "CN_REPO_FR001", "回购定盘利率 FR001", "D", "%", "rates", "CN",
                 description="2006-01 起日频（外汇交易中心）：银行间隔夜回购定盘——资金面最灵敏的短腿，税期/跨月/跨年扰动的第一现场。"),
    IndicatorDef("CN_REPO_FR007", "CN_REPO_FR007", "回购定盘利率 FR007", "D", "%", "rates", "CN",
                 description="2006-01 起日频：全市场 7 天回购定盘（含非银）——与 OMO 7 天逆回购利率之差=资金面松紧；FR007−FDR007=非银融资溢价。"),
    IndicatorDef("CN_REPO_FDR001", "CN_REPO_FDR001", "存款类机构质押式回购 DR001", "D", "%", "rates", "CN",
                 description="2017-05 起日频：剔除非银的存款类机构隔夜利率（FDR001 定盘）——央行流动性投放的真实操作目标。"),
    IndicatorDef("CN_REPO_FDR007", "CN_REPO_FDR007", "存款类机构质押式回购 DR007", "D", "%", "rates", "CN",
                 description="2017-05 起日频：DR007（FDR007 定盘）=央行公开市场操作锚——成交制资金面真锚，此前库里只有报价制的 Shibor。"),
    IndicatorDef("CN_CONSUMER_CONFIDENCE", "CN_CONSUMER_CONFIDENCE", "消费者信心指数", "M", "index", "consumer", "CN",
                 description="2007-01 起月度（统计局，100=中性）：家庭部门信心主表——2022-04 由 113.2 跳水至 86.7 后未再回到 100 上方。"),
    IndicatorDef("CN_ENTERPRISE_BOOM", "CN_ENTERPRISE_BOOM", "企业景气指数", "Q", "index", "survey", "CN",
                 description="2005Q1 起季度（统计局，100=荣枯线）：企业综合经营状况扩散指数——官方季度景气调查。"),
    IndicatorDef("CN_ENTREPRENEUR_CONFIDENCE", "CN_ENTREPRENEUR_CONFIDENCE", "企业家信心指数", "Q", "index", "survey", "CN",
                 description="2005Q1 起季度（统计局，2021Q3 后停发）：企业家对行业景气的主观判断——与 CN_ENTERPRISE_BOOM 同表。"),
    IndicatorDef("CN_FISCAL_REVENUE", "CN_FISCAL_REVENUE", "公共财政收入当月值", "M", "100m_cny", "fiscal", "CN",
                 description="2008-01 起月度（亿元）：全国财政收入当月值——财政脉冲的分子腿。"),
    IndicatorDef("CN_FISCAL_REVENUE_YOY", "CN_FISCAL_REVENUE_YOY", "公共财政收入当月同比", "M", "%", "fiscal", "CN",
                 description="2008-01 起月度：财政收入当月同比——名义增长的高频代理（1-2 月受基数与退税扰动大）。"),
    IndicatorDef("CN_NATIONAL_TAX_Q", "CN_NATIONAL_TAX_Q", "税收收入单季", "Q", "100m_cny", "fiscal", "CN",
                 description="2005Q1 起季度（亿元，税务局累计值差分）：单季税收——与 PPI/M1 互相验证的名义温度计。"),
    IndicatorDef("CN_NATIONAL_TAX_Q_YOY", "CN_NATIONAL_TAX_Q_YOY", "税收收入单季同比", "Q", "%", "fiscal", "CN",
                 description="2006Q1 起季度：单季税收同比——2024 四个季度全负，2026 转正。"),
    IndicatorDef("CN_NEW_LOANS", "CN_NEW_LOANS", "新增人民币贷款当月值", "M", "100m_cny", "credit", "CN",
                 description="2008-01 起月度（亿元）：金融机构新增人民币贷款——社融的最大成分，社融源 2026-04 停更后的信贷主表。"),
    IndicatorDef("CN_WB_DEPOSITS_NEW", "CN_WB_DEPOSITS_NEW", "本外币存款当月新增", "M", "100m_cny", "credit", "CN",
                 description="2008-01 起月度（亿元）：本外币存款当月新增——存款搬家/回表的流量计。"),
    IndicatorDef("CN_M0_ABS", "CN_M0_ABS", "M0 流通中现金（亿元）", "M", "100m_cny", "monetary", "CN",
                 description="2008-01 起月度：流通中现金存量（春节前后季节性剧烈）。"),
    IndicatorDef("CN_M0_YOY", "CN_M0_YOY", "M0 同比", "M", "%", "monetary", "CN",
                 description="2008-01 起月度：现金投放同比——2020-02 峰值 10.9%，2024-02 起持续两位数（2026-01 春节错位除外）。"),
    IndicatorDef("CN_CPI_MOM", "CN_CPI_MOM", "CPI 环比", "M", "%", "inflation", "CN",
                 description="2008-01 起月度：全国 CPI 当月环比——不受翘尾干扰的通胀动能。"),
    IndicatorDef("CN_GDP_NOMINAL_Q", "CN_GDP_NOMINAL_Q", "名义 GDP 单季（亿元）", "Q", "100m_cny", "gdp", "CN",
                 description="2006Q1 起季度（东财累计值差分）：单季名义 GDP——信贷脉冲/财政/税收的公共分母。"),
    IndicatorDef("CN_CGPI", "CN_CGPI", "企业商品价格指数 CGPI 总指数", "M", "index", "inflation", "CN",
                 description="2005-01 起月度（央行，上期=100 的同比指数）：企业商品价格——央行视角的出厂价。"),
    IndicatorDef("CN_CGPI_YOY", "CN_CGPI_YOY", "CGPI 总指数同比", "M", "%", "inflation", "CN",
                 description="2005-01 起月度：CGPI 总指数同比——与 PPI 同口径互证，2026-10 为 6.6%（煤油电 +20.5%、矿产品 −8.2%）。"),
    IndicatorDef("CN_CGPI_MINING", "CN_CGPI_MINING", "CGPI 矿产品指数", "M", "index", "inflation", "CN",
                 description="2005-01 起月度：矿产品分项——上游采掘价格，与沪铜/铁矿互相验证。"),
    IndicatorDef("CN_AGRIPRODUCT_200", "CN_AGRIPRODUCT_200", "农产品批发价格200指数", "D", "index", "commodities", "CN",
                 description="2005-09 起日频（农业部）：农产品批发价格 200 指数——CPI 食品分项的日频先行。"),
    IndicatorDef("CN_VEGETABLE_BASKET_200", "CN_VEGETABLE_BASKET_200", "菜篮子产品批发价格200指数", "D", "index", "commodities", "CN",
                 description="2005-09 起日频：菜篮子批发价格 200 指数——菜价是 CPI 食品的第二大波动源。"),
    IndicatorDef("CN_BPI", "CN_BPI", "生意社大宗商品价格指数 BPI", "D", "index", "commodities", "CN",
                 description="2011-12 起日频：生意社大宗现货价格综合指数——与 CN_ENERGY_INDEX（能源分项）构成总/分结构。"),
    IndicatorDef("CN_STOCK_MCAP", "CN_STOCK_MCAP", "沪深两市总市值合计", "M", "100m_cny", "equity_index", "CN",
                 description="2008-01 起月度（亿元，全国股票交易统计表）：沪深市价总值合计——中国版巴菲特指标（总市值/名义 GDP）的分子。"),
    IndicatorDef("CN_STOCK_TURNOVER", "CN_STOCK_TURNOVER", "沪深两市成交金额合计", "M", "100m_cny", "sentiment", "CN",
                 description="2008-01 起月度（亿元）：沪深成交金额月度合计——全市场换手热度的月频版。"),
    IndicatorDef("CN_BUYBACK_ANNOUNCE", "CN_BUYBACK_ANNOUNCE", "A股回购计划月度新增数", "M", "count", "sentiment", "CN",
                 description="2005-06 起月度（东财回购明细按回购起始时间归月）：当月起始的回购计划数——产业资本增持的温度计（快照表，近月会回溯上修）。"),
    IndicatorDef("CN_SGE_DELIVERY", "CN_SGE_DELIVERY", "上金所黄金(T+D)交收量", "D", "kg", "commodities", "CN",
                 description="2014-09 起日频（千克，上金所日报）：Au(T+D) 实物交收量——国内实物金需求的日频代理（接口最新约滞后两周）。"),
    IndicatorDef("CN_HOUSE_PRICE_2C", "CN_HOUSE_PRICE_2C", "一线城市二手房价同比（北上均值）", "M", "%", "housing", "CN",
                 description="2011-01 起月度（70 城调查，北京+上海二手住宅同比均值−100）：二手房不受限价干扰，与新房同比之差=政策压制的影子。"),
    IndicatorDef("GL_BCTI", "GL_BCTI", "成品油轮运价指数 BCTI", "D", "index", "commodities", "GL",
                 description="2006-10 起日频（金十航贸指数表）：成品油海运运价——炼厂利润与油品贸易流的观察腿。"),
    IndicatorDef("GL_BDTI", "GL_BDTI", "原油轮运价指数 BDTI", "D", "index", "commodities", "GL",
                 description="2006-10 起日频（金十航贸指数表）：原油海运运价——原油贸易流量与运距的温度计。"),
    IndicatorDef("CN_LPI", "CN_LPI", "物流业景气指数 LPI", "M", "index", "activity", "CN",
                 description="2013-07 起月度（中物联，50=荣枯线）：物流业景气扩散指数——实物工作量的景气读数。"),
    # v114 — 财新 PMI（金十旧源 2025-09 停更，改走 ccxe 云端）
    IndicatorDef("CN_CX_PMI_MFG", "CN_CX_PMI_MFG", "财新制造业PMI", "M", "index", "survey", "CN",
                 description="2014-04 起月度（财新/标普，50=荣枯线）：偏中小民企与出口链的制造业景气——与官方 PMI 之差=规模/所有制分化。"),
    IndicatorDef("CN_CX_PMI_SER", "CN_CX_PMI_SER", "财新服务业PMI", "M", "index", "survey", "CN",
                 description="2014-04 起月度：财新服务业景气——服务业民间口径。"),
    IndicatorDef("CN_CX_PMI_COM", "CN_CX_PMI_COM", "财新综合PMI", "M", "index", "survey", "CN",
                 description="2014-04 起月度：制造业+服务业加权综合产出。"),
    # US equity indices (Sina-sourced — works in CN without VPN)
    IndicatorDef("US_SPX", "US_SPX", "标普500指数", "D", "index", "equity_index", "US"),
    IndicatorDef("US_IXIC", "US_IXIC", "纳斯达克综合指数", "D", "index", "equity_index", "US"),
    IndicatorDef("US_DJI", "US_DJI", "道琼斯工业指数", "D", "index", "equity_index", "US"),
    IndicatorDef("US_NDX", "US_NDX", "纳斯达克100指数", "D", "index", "equity_index", "US"),
    # Treasury yields (Sina-sourced)
    IndicatorDef("US_YIELD_2Y", "US_YIELD_2Y", "美国国债收益率 2Y（新浪）", "D", "%", "yields", "US"),
    IndicatorDef("US_YIELD_10Y", "US_YIELD_10Y", "美国国债收益率 10Y（新浪）", "D", "%", "yields", "US"),
    IndicatorDef("US_YIELD_30Y", "US_YIELD_30Y", "美国国债收益率 30Y（新浪）", "D", "%", "yields", "US"),
    IndicatorDef("CN_YIELD_10Y", "CN_YIELD_10Y", "中债国债到期收益率 10Y（新浪）", "D", "%", "yields", "CN"),
    # v6 — 中国曲线 + 全球贸易时钟
    IndicatorDef("CN_YIELD_2Y", "CN_YIELD_2Y", "中债国债到期收益率 2Y", "D", "%", "yields", "CN",
                 description="2Y 反映资金面与政策预期，与 10Y 之差即中国版曲线时钟。"),
    IndicatorDef("CN_10Y_2Y_SPREAD", "CN_10Y_2Y_SPREAD", "中国国债 10Y−2Y 利差", "D", "%", "yield_curve", "CN",
                 description="中国版收益率曲线：利差走阔=增长预期修复，倒挂=信用收缩。"),
    IndicatorDef("BDI", "BDI", "波罗的海干散货指数 BDI", "D", "index", "trade", "GL",
                 description="1988 年起日频干散货运价——全球贸易与工业的航海温度计，不含金融投机成分。"),
    IndicatorDef("CN_SHIBOR_1W", "CN_SHIBOR_1W", "SHIBOR 1 周（上海银行间同业拆放）", "D", "%", "rates", "CN",
                 description="2006 年起日频——中国资金面松紧的高频仪表，DR007 的同期限参照。"),
    IndicatorDef("CN_SHIBOR_3M", "CN_SHIBOR_3M", "SHIBOR 3 个月", "D", "%", "rates", "CN",
                 description="中期资金预期：对政策利率路径与流动性预期定价。"),
    # v8 — 美国调查类 PMI（东财源，2025-09 后停更，标注）
    IndicatorDef("US_ISM_PMI", "US_ISM_PMI", "美国 ISM 制造业 PMI", "M", "index", "sentiment", "US",
                 description="1970 年起月度。<45=深度收缩（衰退经典阈值）；东财通道 2025-09 后停更。"),
    IndicatorDef("US_ISM_NON_PMI", "US_ISM_NON_PMI", "美国 ISM 非制造业 PMI", "M", "index", "sentiment", "US",
                 description="1997 年起月度。服务业占美国 GDP 八成——非制造业破 50 比制造业更罕见也更严重。"),
    # FX
    IndicatorDef("USDCNY", "USDCNY", "美元/人民币 中间价", "D", "CNY", "fx", "CN"),
]


# Each series maps to either:
#   ("simple", fetcher_name, adapter)                — call fetcher(), pass df to adapter
#   ("sina_index", symbol, adapter)                  — call index_us_stock_sina(symbol=...)
#   ("bond_zh_us_rate", None, adapter)               — shared call, cache via lru_cache
#   ("hgjck", None, adapter)                          — shared 海关进出口 call, cached
#   ("fx_gold", None, adapter)                        — shared 央行储备 call, cached
#   ("usdcny", None, adapter)                        — call currency_boc_sina(symbol="美元")
#   ("repo_rate", None, adapter)                     — CFETS 回购定盘利率，按年分块 cached
_SERIES_MAPPING: dict[str, tuple[str, str | None, Callable[..., list[Observation]]]] = {
    # v28 数据修复第二波：金十源 2025-08 集体停更，九条序列全部切东财表。
    # 时间戳口径从金十"发布日"（数据月+1）统一为东财"数据月 1 日"。
    "CN_CPI_YOY": ("simple", "macro_china_cpi", _monthly_table_adapter("全国-同比增长", "CN_CPI_YOY")),
    "CN_PPI_YOY": ("simple", "macro_china_ppi", _monthly_table_adapter("当月同比增长", "CN_PPI_YOY")),
    "CN_PMI_MANUFACTURING": ("simple", "macro_china_pmi", _pmi_adapter),
    "CN_GDP_YOY": ("simple", "macro_china_gdp", _gdp_em_adapter),
    "CN_IP_YOY": ("simple", "macro_china_gyzjz", _monthly_table_adapter("同比增长", "CN_IP_YOY")),
    "CN_EXPORTS_YOY_USD": ("hgjck", None, _hgjck_export_adapter),
    "CN_IMPORTS_YOY_USD": ("hgjck", None, _hgjck_import_adapter),
    "CN_TRADE_BALANCE_USD": ("hgjck", None, _trade_balance_adapter),
    # v26 数据新鲜度审计：金十 macro_china_m2_yearly 已停更（2025-08），
    # M2 与 M1 一同改走东财 macro_china_money_supply（央行口径，2008+，仍在更新）。
    "CN_M2_YOY": ("simple", "macro_china_money_supply", _money_supply_m2_adapter),
    "CN_M1_YOY": ("simple", "macro_china_money_supply", _money_supply_m1_adapter),
    "CN_PMI_NON_MANUFACTURING": ("simple", "macro_china_pmi", _pmi_nonman_adapter),
    "CN_FX_RESERVES": ("fx_gold", None, _fx_reserves_adapter),
    "CN_GOLD_RESERVES": ("fx_gold", None, _gold_reserves_adapter),
    # v29 中国杠杆率族（CNBS 季度，上游约滞后一年——结构性研究用）
    "CN_LEVERAGE_HH": ("cnbs", None, _cnbs_hh_adapter),
    "CN_LEVERAGE_CORP": ("cnbs", None, _cnbs_corp_adapter),
    "CN_LEVERAGE_GOV": ("cnbs", None, _cnbs_gov_adapter),
    "CN_LEVERAGE_TOTAL": ("cnbs", None, _cnbs_total_adapter),
    # v30 — 央行资产负债表四条共用 cached 调用；M2 水平与 M2 同比同表
    "CN_PBOC_BASE_MONEY": ("pbo_cbs", None, _pbo_base_money_adapter),
    "CN_PBOC_TOTAL_ASSETS": ("pbo_cbs", None, _pbo_total_assets_adapter),
    "CN_PBOC_FX_ASSETS": ("pbo_cbs", None, _pbo_fx_assets_adapter),
    "CN_PBOC_ODC_CLAIMS": ("pbo_cbs", None, _pbo_odc_claims_adapter),
    "CN_M2_LEVEL": ("simple", "macro_china_money_supply", _m2_level_adapter),
    "CN_SHCOMP_PE": ("simple", "stock_index_pe_lg", _shcomp_pe_adapter),
    "CN_URBAN_UNEMPLOYMENT": ("simple", "macro_china_urban_unemployment", _urban_unemployment_adapter),
    "CN_LPR_1Y": ("simple", "macro_china_lpr", _lpr_adapter),
    "CN_SOCIAL_FINANCING": ("simple", "macro_china_shrzgm", _shrzgm_adapter),
    "CN_RETAIL_YOY": ("simple", "macro_china_consumer_goods_retail", _retail_adapter),
    "CN_REALESTATE_INDEX": ("simple", "macro_china_real_estate", _realestate_adapter),
    "CN_HOUSE_PRICE_1C": ("simple", "macro_china_new_house_price", _house_price_adapter),
    "US_SPX": ("sina_index", ".INX", _make_us_index_adapter("US_SPX")),
    "US_IXIC": ("sina_index", ".IXIC", _make_us_index_adapter("US_IXIC")),
    "US_DJI": ("sina_index", ".DJI", _make_us_index_adapter("US_DJI")),
    "US_NDX": ("sina_index", ".NDX", _make_us_index_adapter("US_NDX")),
    "US_YIELD_2Y": ("bond_zh_us_rate", None, _bond_adapter_factory("US_YIELD_2Y", "美国国债收益率2年")),
    "US_YIELD_10Y": ("bond_zh_us_rate", None, _bond_adapter_factory("US_YIELD_10Y", "美国国债收益率10年")),
    "US_YIELD_30Y": ("bond_zh_us_rate", None, _bond_adapter_factory("US_YIELD_30Y", "美国国债收益率30年")),
    "CN_YIELD_10Y": ("bond_zh_us_rate", None, _bond_adapter_factory("CN_YIELD_10Y", "中国国债收益率10年")),
    "CN_YIELD_2Y": ("bond_zh_us_rate", None, _bond_adapter_factory("CN_YIELD_2Y", "中国国债收益率2年")),
    "CN_10Y_2Y_SPREAD": ("bond_zh_us_rate", None, _bond_adapter_factory("CN_10Y_2Y_SPREAD", "中国国债收益率10年-2年")),
    "BDI": ("simple", "macro_shipping_bdi", _latest_value_adapter("BDI")),
    "CN_SHIBOR_1W": ("shibor", "1周", _shibor_adapter_factory("CN_SHIBOR_1W")),
    "CN_SHIBOR_3M": ("shibor", "3月", _shibor_adapter_factory("CN_SHIBOR_3M")),
    # v8 — 美国 ISM PMI（东财报告 schema）
    "US_ISM_PMI": ("simple", "macro_usa_ism_pmi", _report_adapter_factory("US_ISM_PMI")),
    "US_ISM_NON_PMI": ("simple", "macro_usa_ism_non_pmi", _report_adapter_factory("US_ISM_NON_PMI")),
    "USDCNY": ("usdcny", None, _usdcny_adapter("USDCNY")),
    # v18 — 中国政策传导族
    "CN_POLICY_RATE_1Y": ("simple", "macro_china_lpr", _policy_rate_adapter),
    "CN_HH_DEPOSIT_YOY": ("simple", "macro_rmb_deposit", _hh_deposit_adapter),
    "CN_SHCOMP": ("cn_index_daily", "sh000001", _shcomp_adapter),
    "CN_SHCOMP_VOLUME": ("cn_index_daily", "sh000001", _shcomp_volume_adapter),
    # v43 — 两融杠杆（东财汇总表两条序列同源）
    "CN_MARGIN_BALANCE": ("margin_account", None, _margin_adapter_factory("CN_MARGIN_BALANCE", "融资余额")),
    "CN_MARGIN_MAINT": ("margin_account", None, _margin_adapter_factory("CN_MARGIN_MAINT", "平均维持担保比例")),
    # v45 — 中国能源指数（金十 日期/最新值 schema，复用 latest_value 适配器）
    "CN_ENERGY_INDEX": ("simple", "macro_china_energy_index", _latest_value_adapter("CN_ENERGY_INDEX")),
    # v46 — 螺纹钢主连（新浪期货日线）
    "CN_REBAR_CLOSE": ("futures_main_sina", "RB0", _futures_close_adapter("CN_REBAR_CLOSE")),
    # v47 — 沪深300（新浪指数日线）与 IF 股指期货主连（基差双腿）
    "CN_CSI300": ("cn_index_daily", "sh000300", _index_close_adapter_factory("CN_CSI300")),
    "CN_IF_CLOSE": ("futures_main_sina", "IF0", _futures_close_adapter("CN_IF_CLOSE")),
    # v48 — 信用利差（中债收益率曲线 AAA 中票 3Y − 国债 3Y）
    "CN_CREDIT_SPREAD": ("bond_china_yield", None, _credit_spread_adapter),
    # v49 — 全球航运运价（金十同表多列）
    "GL_BDI": ("freight_index", None, _freight_adapter_factory("GL_BDI", "波罗的海综合运价指数BDI")),
    "GL_BCI": ("freight_index", None, _freight_adapter_factory("GL_BCI", "波罗的海好望角型船运价指数BCI")),
    # v50 — 市场价腿（与 CN_USDCNY 的央行中间价同源同表）
    "CN_USDCNY_SPOT": ("usdcny", "美元", _boc_spot_adapter("CN_USDCNY_SPOT")),
    # v51 — 沪金溢价双腿
    "CN_GOLD_CLOSE": ("futures_main_sina", "AU0", _futures_close_adapter("CN_GOLD_CLOSE")),
    "GL_GOLD_COMEX": ("foreign_hist", "GC", _foreign_hist_close_adapter("GL_GOLD_COMEX")),
    "GL_SILVER_COMEX": ("foreign_hist", "SI", _foreign_hist_close_adapter("GL_SILVER_COMEX")),
    # v53 — 猪周期
    "CN_HOG_SPOT": ("hog_spot", None, _hog_spot_adapter),
    # v55 — 全社会用电量（克强指数成分）
    "CN_ELECTRICITY_YOY": ("electricity", None, _electricity_yoy_adapter_factory("CN_ELECTRICITY_YOY", "全社会用电量同比")),
    "CN_ELECTRICITY_SEC2_YOY": ("electricity", None, _electricity_yoy_adapter_factory("CN_ELECTRICITY_SEC2_YOY", "第二产业用电量同比")),
    "CN_T_FUTURES_CLOSE": ("futures_main_sina", "T0", _futures_close_adapter("CN_T_FUTURES_CLOSE")),
    "CN_T_FUTURES_OI": ("futures_main_sina", "T0", _futures_oi_adapter("CN_T_FUTURES_OI")),
    "CN_SOYBMEAL_CLOSE": ("futures_main_sina", "M0", _futures_close_adapter("CN_SOYBMEAL_CLOSE")),
    "CN_CORN_CLOSE": ("futures_main_sina", "C0", _futures_close_adapter("CN_CORN_CLOSE")),
    "CN_CHINEXT": ("cn_index_daily", "sz399006", _index_close_adapter_factory("CN_CHINEXT")),
    "CN_CSI500": ("cn_index_daily", "sh000905", _index_close_adapter_factory("CN_CSI500")),
    "CN_CU_CLOSE": ("futures_main_sina", "CU0", _futures_close_adapter("CN_CU_CLOSE")),
    "CN_CU_OI": ("futures_main_sina", "CU0", _futures_oi_adapter("CN_CU_OI")),
    "CN_AG_CLOSE": ("futures_main_sina", "AG0", _futures_close_adapter("CN_AG_CLOSE")),
    "CN_AG_OI": ("futures_main_sina", "AG0", _futures_oi_adapter("CN_AG_OI")),
    # v112 — 中国数据缺口阶段一
    "CN_REPO_FR001": ("repo_rate", None, _repo_adapter_factory("CN_REPO_FR001", "FR001")),
    "CN_REPO_FR007": ("repo_rate", None, _repo_adapter_factory("CN_REPO_FR007", "FR007")),
    "CN_REPO_FDR001": ("repo_rate", None, _repo_adapter_factory("CN_REPO_FDR001", "FDR001")),
    "CN_REPO_FDR007": ("repo_rate", None, _repo_adapter_factory("CN_REPO_FDR007", "FDR007")),
    "CN_CONSUMER_CONFIDENCE": ("simple", "macro_china_xfzxx", _monthly_table_adapter("消费者信心指数-指数值", "CN_CONSUMER_CONFIDENCE")),
    "CN_ENTERPRISE_BOOM": ("simple", "macro_china_enterprise_boom_index", _boom_adapter),
    "CN_ENTREPRENEUR_CONFIDENCE": ("simple", "macro_china_enterprise_boom_index", _boom_adapter),
    "CN_FISCAL_REVENUE": ("simple", "macro_china_czsr", _monthly_table_adapter("当月", "CN_FISCAL_REVENUE")),
    "CN_FISCAL_REVENUE_YOY": ("simple", "macro_china_czsr", _monthly_table_adapter("当月-同比增长", "CN_FISCAL_REVENUE_YOY")),
    "CN_NATIONAL_TAX_Q": ("simple", "macro_china_national_tax_receipts", _quarter_cum_adapter(("CN_NATIONAL_TAX_Q", "CN_NATIONAL_TAX_Q_YOY"), "税收收入合计", "季度")),
    "CN_NATIONAL_TAX_Q_YOY": ("simple", "macro_china_national_tax_receipts", _quarter_cum_adapter(("CN_NATIONAL_TAX_Q", "CN_NATIONAL_TAX_Q_YOY"), "税收收入合计", "季度")),
    "CN_NEW_LOANS": ("simple", "macro_china_new_financial_credit", _monthly_table_adapter("当月", "CN_NEW_LOANS")),
    "CN_WB_DEPOSITS_NEW": ("simple", "macro_china_wbck", _monthly_table_adapter("当月", "CN_WB_DEPOSITS_NEW")),
    "CN_M0_ABS": ("simple", "macro_china_money_supply", _monthly_table_adapter("流通中的现金(M0)-数量(亿元)", "CN_M0_ABS")),
    "CN_M0_YOY": ("simple", "macro_china_money_supply", _monthly_table_adapter("流通中的现金(M0)-同比增长", "CN_M0_YOY")),
    "CN_CPI_MOM": ("simple", "macro_china_cpi", _monthly_table_adapter("全国-环比增长", "CN_CPI_MOM")),
    "CN_GDP_NOMINAL_Q": ("simple", "macro_china_gdp", _quarter_cum_adapter(("CN_GDP_NOMINAL_Q", ""), "国内生产总值-绝对值", "季度")),
    "CN_CGPI": ("simple", "macro_china_qyspjg", _monthly_table_adapter("总指数-指数值", "CN_CGPI")),
    "CN_CGPI_YOY": ("simple", "macro_china_qyspjg", _monthly_table_adapter("总指数-同比增长", "CN_CGPI_YOY")),
    "CN_CGPI_MINING": ("simple", "macro_china_qyspjg", _monthly_table_adapter("矿产品-指数值", "CN_CGPI_MINING")),
    "CN_AGRIPRODUCT_200": ("simple", "macro_china_agricultural_product", _latest_value_adapter("CN_AGRIPRODUCT_200")),
    "CN_VEGETABLE_BASKET_200": ("simple", "macro_china_vegetable_basket", _latest_value_adapter("CN_VEGETABLE_BASKET_200")),
    "CN_BPI": ("simple", "macro_china_commodity_price_index", _latest_value_adapter("CN_BPI")),
    "CN_STOCK_MCAP": ("simple", "macro_china_stock_market_cap", _market_cap_sum_adapter("CN_STOCK_MCAP", "市价总值-上海", "市价总值-深圳")),
    "CN_STOCK_TURNOVER": ("simple", "macro_china_stock_market_cap", _market_cap_sum_adapter("CN_STOCK_TURNOVER", "成交金额-上海", "成交金额-深圳")),
    "CN_BUYBACK_ANNOUNCE": ("simple", "stock_repurchase_em", _buyback_monthly_adapter),
    "CN_SGE_DELIVERY": ("simple", "macro_china_au_report", _au_delivery_adapter),
    "CN_HOUSE_PRICE_2C": ("simple", "macro_china_new_house_price", _house_price_2c_adapter),
    "GL_BCTI": ("freight_index", None, _freight_adapter_factory("GL_BCTI", "油轮运价指数成品油运价指数BCTI")),
    "GL_BDTI": ("freight_index", None, _freight_adapter_factory("GL_BDTI", "油轮运价指数原油运价指数BDTI")),
    "CN_LPI": ("simple", "macro_china_lpi_index", _latest_value_adapter("CN_LPI")),
    # v114 — 财新 PMI（ccxe）
    "CN_CX_PMI_MFG": ("simple", "index_pmi_man_cx", _cx_pmi_adapter("制造业PMI", "CN_CX_PMI_MFG")),
    "CN_CX_PMI_SER": ("simple", "index_pmi_ser_cx", _cx_pmi_adapter("服务业PMI", "CN_CX_PMI_SER")),
    "CN_CX_PMI_COM": ("simple", "index_pmi_com_cx", _cx_pmi_adapter("综合PMI", "CN_CX_PMI_COM")),
}


@lru_cache(maxsize=1)
def _fetch_bond_zh_us_rate() -> pd.DataFrame:
    """Cached call — bond_zh_us_rate is one DataFrame with all CN+US yields."""
    return ak.bond_zh_us_rate(start_date="2000-01-01")


@lru_cache(maxsize=1)
def _fetch_hgjck() -> pd.DataFrame:
    """Cached call — 海关进出口表同时供出口/进口/贸易差额三条序列。"""
    return ak.macro_china_hgjck()


@lru_cache(maxsize=1)
def _fetch_fx_gold() -> pd.DataFrame:
    """Cached call — 央行储备表同时供外汇储备/黄金储备两条序列。"""
    return ak.macro_china_foreign_exchange_gold()


@lru_cache(maxsize=1)
def _fetch_cnbs() -> pd.DataFrame:
    """Cached call — CNBS 杠杆率表同时供居民/企业/政府/实体四条序列。"""
    return ak.macro_cnbs()


@lru_cache(maxsize=1)
def _fetch_pbo_cbs() -> pd.DataFrame:
    """Cached call — 货币当局资产负债表同时供储备货币/总资产/外汇/对其他存款性公司债权。"""
    return ak.macro_china_central_bank_balance()


@lru_cache(maxsize=1)
def _fetch_margin_account() -> pd.DataFrame:
    """Cached call — 两融汇总表同时供融资余额/维持担保比例。"""
    return ak.stock_margin_account_info()


class AKShareConnector(BaseConnector):
    """Connector for AKShare — Chinese macro + global market data via Sina/Eastmoney."""

    source_code = "akshare"

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        if series_id not in _SERIES_MAPPING:
            return []
        kind, payload, adapter = _SERIES_MAPPING[series_id]

        try:
            if kind == "simple":
                fetcher = getattr(ak, payload, None)
                if fetcher is None:
                    return []
                df = fetcher()
            elif kind == "sina_index":
                df = ak.index_us_stock_sina(symbol=payload)
            elif kind == "bond_zh_us_rate":
                df = _fetch_bond_zh_us_rate()
            elif kind == "hgjck":
                df = _fetch_hgjck()
            elif kind == "fx_gold":
                df = _fetch_fx_gold()
            elif kind == "cnbs":
                df = _fetch_cnbs()
            elif kind == "pbo_cbs":
                df = _fetch_pbo_cbs()
            elif kind == "margin_account":
                df = _fetch_margin_account()
            elif kind == "bond_china_yield":
                df = _fetch_bond_china_yield()
            elif kind == "freight_index":
                df = _fetch_freight_index()
            elif kind == "repo_rate":
                df = _fetch_repo_rate()
            elif kind == "foreign_hist":
                df = _fetch_foreign_hist(payload or "")
            elif kind == "hog_spot":
                df = _fetch_hog_spot()
            elif kind == "electricity":
                df = _fetch_society_electricity()
            elif kind == "futures_main_sina":
                end_str = (end or date.today()).strftime("%Y%m%d")
                start_str = (start or date(2010, 1, 1)).strftime("%Y%m%d")
                df = ak.futures_main_sina(
                    symbol=payload, start_date=start_str, end_date=end_str
                )
            elif kind == "shibor":
                df = ak.rate_interbank(
                    market="上海银行同业拆借市场", symbol="Shibor人民币", indicator=payload
                )
            elif kind == "usdcny":
                end_str = (end or date.today()).strftime("%Y%m%d")
                start_str = (start or date(2000, 1, 1)).strftime("%Y%m%d")
                df = ak.currency_boc_sina(symbol="美元", start_date=start_str, end_date=end_str)
            elif kind == "cn_index_daily":
                df = ak.stock_zh_index_daily(symbol=payload)
            else:
                return []
        except Exception as exc:
            raise RuntimeError(f"AKShare {kind}({payload}) failed: {exc}") from exc

        if df is None or df.empty:
            return []

        obs = adapter(df) if kind != "usdcny" else adapter(df)
        # 混合码适配器（如同表多列的企业景气/企业家信心、季度累计差分的
        # 税收水平/同比）一次产出多个 code 的观测；sync_series 按 series_meta
        # 落库、不看 code，必须在此按请求的 series_id 过滤，否则写串。
        obs = [o for o in obs if o.source_series_id == series_id]
        if start:
            obs = [o for o in obs if o.timestamp.date() >= start]
        if end:
            obs = [o for o in obs if o.timestamp.date() <= end]
        return obs

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)
