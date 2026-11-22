"""Think-tank analysis engine: turns raw time series into analyst insight.

Design notes
------------
Everything is computed from the DB in one pass (``build_insights``), with a
per-code series cache so dozens of rules don't re-query the same data. Rules
degrade gracefully — a missing/disabled indicator simply drops that signal or
row; the page always renders.

The 中文 labels and the rule thresholds encode standard macro-desk heuristics:
curve inversion as recession lead, PMI 50 line, CPI/PPI scissors, policy-rate
divergence as FX pressure, VIX/OAS as risk appetite, real-rate restrictiveness.

v2 absorbs the standalone dashboard / correlation / alert pages into one
analyst workbench: key charts (ChartSpec), a daily-change correlation matrix,
a recession scorecard, cross-asset ratios, and a per-domain narrative.
"""
from __future__ import annotations

import math
import threading
import time
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis import stats
from app.analysis.regime import CRISIS, STAGFLATION, build_regime_state
from app.analysis.series import load_full_series, load_spx_full
from app.models import Indicator, SeriesMetadata, TimeSeries
from app.schemas.insights import (
    ChartSpec,
    ChartSeries,
    CorrMatrix,
    InsightsPayload,
    Mover,
    RatioRow,
    Scorecard,
    ScorecardRule,
    Signal,
    ThermometerRow,
)

# How much history the engine loads per series (daily series → ~8 years).
_HISTORY = 2200

# 中文标签 — the think tank speaks Chinese; codes stay English as IDs.
LABELS: dict[str, str] = {
    "DGS2": "美债2Y", "DGS10": "美债10Y", "DGS30": "美债30Y",
    "US_2Y10Y_SPREAD": "2Y-10Y利差", "US_10Y_3M_SPREAD": "3M-10Y利差",
    "DFII10": "美10Y实际利率", "US_10Y_REAL": "美10Y实际利率",
    "T10YIE": "10年盈亏平衡通胀",
    "CPILFESL": "美国核心CPI", "PCEPILFE": "美国核心PCE",
    "UNRATE": "美国失业率", "PAYEMS": "美国非农就业",
    "FEDFUNDS": "美国政策利率", "DFF": "美国政策利率", "BIS_FED_POLICY": "美联储政策利率",
    "WALCL": "美联储总资产",
    "VIX": "VIX恐慌指数", "HY_OAS": "美高收益债利差", "IG_BBB_OAS": "美BBB利差",
    "WTI": "WTI原油", "BRENT": "布伦特原油",
    "US_SPX": "标普500", "US_NDX": "纳指100", "US_DJI": "道琼斯",
    "USDCNY": "美元/人民币", "BIS_CN_NEER": "人民币名义有效汇率",
    "DE_10Y": "德债10Y", "JP_10Y": "日债10Y", "EURUSD": "欧元/美元",
    "USDJPY": "美元/日元",
    "EA_HICP_YOY": "欧元区HICP", "ECB_MRO": "欧央行政策利率", "BIS_ECB_POLICY": "欧央行政策利率",
    "BOJ_CALL_RATE": "日央行政策利率", "BIS_BOJ_POLICY": "日央行政策利率",
    "CN_CPI_YOY": "中国CPI同比", "CN_PPI_YOY": "中国PPI同比",
    "CN_PMI_MANUFACTURING": "制造业PMI", "CN_PMI_NON_MANUFACTURING": "非制造业PMI",
    "CN_GDP_YOY": "中国GDP同比", "CN_M2_YOY": "中国M2同比",
    "CN_LPR_1Y": "LPR 1Y", "BIS_PBOC_POLICY": "中国政策利率",
    "CN_GOV_YIELD_10Y": "中债10Y", "CN_GOV_YIELD_1Y": "中债1Y",
    "CN_SHIBOR_1M": "SHIBOR 1M", "CN_SHIBOR_ON": "SHIBOR隔夜",
    "CN_RRR_LARGE_BANKS": "大型机构存款准备金率",
    "CN_EXPORTS_YOY_USD": "中国出口同比", "CN_TRADE_BALANCE_USD": "中国贸易顺差",
    "US_DE_10Y_SPREAD": "美德10Y利差", "FED_ECB_DIFF": "美欧政策利率差",
    "IMF_GOLD": "黄金", "IMF_COPPER": "铜",
}

# Watchlist for movers / extremes scanning (daily-ish, market-priced series).
_MOVERS_WATCHLIST = [
    "US_SPX", "US_NDX", "US_DJI", "DGS2", "DGS10", "DGS30", "US_2Y10Y_SPREAD",
    "DFII10", "T10YIE", "VIX", "HY_OAS", "WTI", "BRENT", "USDCNY", "EURUSD",
    "USDJPY", "DE_10Y", "JP_10Y", "CN_GOV_YIELD_10Y", "CN_GOV_YIELD_1Y",
    "CN_SHIBOR_ON", "CN_SHIBOR_1M", "IMF_GOLD", "IMF_COPPER",
    "GB_10Y", "WALCL",
]


class _SeriesCache:
    """Loads (dates, values) per indicator code once per build."""

    def __init__(self, session: Session, limit: int = _HISTORY):
        self._session = session
        self._limit = limit
        # None entries cache "series absent / all-NULL" so repeat lookups of a
        # missing code don't re-query (and never hand back a truthy ([], [])).
        self._data: dict[str, tuple[list[datetime], list[float]] | None] = {}

    def get(self, code: str) -> tuple[list[datetime], list[float]] | None:
        if code in self._data:
            return self._data[code]
        row = self._session.execute(
            select(TimeSeries.timestamp, TimeSeries.value)
            .join(SeriesMetadata, SeriesMetadata.id == TimeSeries.series_id)
            .join(Indicator, Indicator.id == SeriesMetadata.indicator_id)
            .where(Indicator.code == code)
            .order_by(TimeSeries.timestamp.desc())
            .limit(self._limit)
        ).all()
        row = list(reversed(row))  # ascending for the stats primitives
        dates = [r[0] for r in row]
        values = [float(r[1]) for r in row if r[1] is not None]
        if len(values) != len(row):  # defensive: drop rows with NULL values
            dates = [r[0] for r in row if r[1] is not None]
        got = (dates, values) if values else None
        self._data[code] = got
        return got

    def values(self, code: str) -> list[float]:
        got = self.get(code)
        return got[1] if got else []

    def stale_days(self, code: str) -> int | None:
        got = self.get(code)
        if not got or not got[0]:
            return None
        last_ts = got[0][-1]
        if last_ts.tzinfo is None:
            last_ts = last_ts.replace(tzinfo=UTC)
        return (datetime.now(UTC) - last_ts).days

    def label(self, code: str) -> str:
        return LABELS.get(code, code)


def _fmt(v: float | None, digits: int = 2, suffix: str = "") -> str:
    if v is None:
        return "—"
    return f"{v:+.{digits}f}{suffix}" if suffix in ("%", "pp") else f"{v:.{digits}f}{suffix}"


def _fmt_signed(v: float | None, digits: int = 2, suffix: str = "") -> str:
    if v is None:
        return "—"
    return f"{v:+.{digits}f}{suffix}"


# ---------------------------------------------------------------------------
# Sections
# ---------------------------------------------------------------------------
def _movers(cache: _SeriesCache) -> tuple[list[Mover], list[Mover]]:
    scored: list[tuple[float, Mover]] = []
    for code in _MOVERS_WATCHLIST:
        values = cache.values(code)
        if len(values) < 30:
            continue
        sig5 = stats.sigma_move(values, n=5, lookback=252)
        if sig5 is None:
            continue
        m = Mover(
            code=code,
            label=cache.label(code),
            latest=values[-1],
            chg_1d=stats.change(values, 1),
            chg_5d=stats.change(values, 5),
            chg_20d=stats.change(values, 20),
            pct_5d=stats.pct_change(values, 5),
            sigma_5d=sig5,
            spark=values[-60:],
        )
        scored.append((sig5, m))
    scored.sort(key=lambda t: t[0], reverse=True)
    return [m for _, m in scored[:6]], [m for _, m in reversed(scored[-6:])]


_THERMOMETER: list[tuple[str, str, str, str]] = [
    # code, group, unit, display label override (empty → LABELS)
    ("US_2Y10Y_SPREAD", "收益率曲线", "pp", ""),
    ("DFII10", "利率", "%", ""),
    ("DGS10", "利率", "%", ""),
    ("CN_GOV_YIELD_10Y", "利率", "%", ""),
    ("T10YIE", "通胀", "%", "盈亏平衡通胀(美)"),
    ("CPILFESL", "通胀", "%", "美国核心CPI(同比)"),
    ("CN_CPI_YOY", "通胀", "%", "中国CPI(同比)"),
    ("CN_PPI_YOY", "通胀", "%", "中国PPI(同比)"),
    ("EA_HICP_YOY", "通胀", "%", "欧元区HICP(同比)"),
    ("UNRATE", "就业", "%", "美国失业率"),
    ("CN_PMI_MANUFACTURING", "景气", "", ""),
    ("CN_M2_YOY", "流动性", "%", "中国M2(同比)"),
    ("CN_SHIBOR_1M", "流动性", "%", ""),
    ("VIX", "风险", "", ""),
    ("HY_OAS", "风险", "pp", ""),
    ("WTI", "商品", "$", ""),
    ("IMF_GOLD", "商品", "$", "黄金"),
    ("USDCNY", "汇率", "CNY", ""),
    ("BIS_CN_NEER", "汇率", "", "人民币NEER"),
    ("US_SPX", "权益", "", "标普500"),
]


def _thermometer(cache: _SeriesCache) -> list[ThermometerRow]:
    rows = []
    for code, group, unit, override in _THERMOMETER:
        values = cache.values(code)
        if len(values) < 30:
            continue
        window = values[-2600:]  # percentile over ~10y of dailies / full monthly hist
        pct = stats.percentile_rank(window)
        # trend over ~3 months: 63 obs for daily series, 6 for monthly
        trend_window = 63 if len(values) > 300 else 6
        drift = stats.slope(values, trend_window)
        rows.append(
            ThermometerRow(
                code=code,
                label=override or cache.label(code),
                group=group,
                latest=values[-1],
                unit=unit,
                percentile=round(pct * 100, 1) if pct is not None else None,
                lo=min(window),
                hi=max(window),
                stale_days=cache.stale_days(code),
                spark=values[-90:],
                trend=0 if drift is None else (1 if drift > 0 else -1),
            )
        )
    return rows


def _signals(cache: _SeriesCache) -> list[Signal]:
    out: list[Signal] = []

    def v(code: str) -> list[float]:
        return cache.values(code)

    # --- 收益率曲线 ------------------------------------------------------
    s2 = v("US_2Y10Y_SPREAD")
    if len(s2) > 60:
        spread = s2[-1]
        inverted_days = sum(1 for x in s2[-252:] if x < 0)
        if spread < 0:
            out.append(Signal(
                id="curve_2s10s", severity="critical", refs=["US_2Y10Y_SPREAD"],
                title=f"美债 2Y-10Y 曲线倒挂 {_fmt(spread)}pp",
                detail=f"近一年约 {inverted_days} 个交易日处于倒挂。历史上曲线倒挂领先美国衰退 6–18 个月，"
                       "但解除倒挂（再度转正）往往才是衰退临近的信号。",
            ))
        elif spread < 0.25:
            was_inv = any(x < 0 for x in s2[-252:])
            out.append(Signal(
                id="curve_2s10s", severity="warn", refs=["US_2Y10Y_SPREAD"],
                title=f"美债曲线趋平（2Y-10Y 仅 {_fmt(spread)}pp）" + ("，且刚走出倒挂" if was_inv else ""),
                detail="曲线倒挂后重新转正（『牛市变陡』）在历史上常出现在衰退前夕——关注银行体系信贷增速。",
            ))
        else:
            out.append(Signal(
                id="curve_2s10s", severity="info", refs=["US_2Y10Y_SPREAD"],
                title=f"美债曲线形态健康（2Y-10Y +{_fmt(spread)}pp）",
                detail="期限利差为正且未见趋平压力，货币政策对长端的压制有限。",
            ))

    s3 = v("US_10Y_3M_SPREAD")
    if s3 and s3[-1] < 0:
        out.append(Signal(
            id="curve_3m10y", severity="warn", refs=["US_10Y_3M_SPREAD"],
            title=f"3M-10Y 曲线亦倒挂（{_fmt(s3[-1])}pp）",
            detail="美联储更关注的 3M-10Y 口径同样倒挂，两口径共振时衰退信号更强。",
        ))

    # --- 中国景气（PMI 荣枯线） -----------------------------------------
    pmi = v("CN_PMI_MANUFACTURING")
    if len(pmi) > 6:
        p = pmi[-1]
        drift = stats.slope(pmi, 6)
        arrow = "回升" if (drift or 0) > 0 else "回落"
        if p < 49.5:
            sev = "warn"
            txt = f"制造业处于收缩区间，且近月{arrow}，内需动能偏弱，关注逆周期政策加码。"
        elif p < 50.5:
            sev = "warn"
            txt = f"制造业在荣枯线附近徘徊（近月{arrow}），扩张动能不稳固。"
        else:
            sev = "info"
            txt = f"制造业处于扩张区间（近月{arrow}），生产端景气延续。"
        out.append(Signal(id="cn_pmi", severity=sev, refs=["CN_PMI_MANUFACTURING"],
                          title=f"制造业 PMI {p:.1f}", detail=txt))

    # --- 通胀动能 ---------------------------------------------------------
    core = v("CPILFESL")
    yoy = stats.yoy_from_index(core)
    if yoy is not None:
        mom3 = None
        if len(core) >= 4 and core[-4] != 0:
            mom3 = ((core[-1] / core[-4] - 1) * 100) * 4  # 3m annualized ≈ ×4
        be = v("T10YIE")
        anchor = be[-1] if be else None
        if yoy > 3.0 or (mom3 or 0) > yoy + 1.0:
            sev = "warn"
            txt = f"核心CPI同比 {yoy:.1f}%（3个月年化 {_fmt(mom3, 1, '%')}），环比动能仍高于同比，通胀粘性强。"
        elif yoy > 2.5:
            sev = "warn"
            txt = f"核心CPI同比 {yoy:.1f}%，仍高于 2% 目标；市场定价的10年盈亏平衡通胀为 {_fmt(anchor, 1, '%')}。"
        else:
            sev = "info"
            txt = f"核心CPI同比 {yoy:.1f}%，向目标回落；10年盈亏平衡通胀 {_fmt(anchor, 1, '%')}。"
        out.append(Signal(id="us_core_cpi", severity=sev, refs=["CPILFESL", "T10YIE"],
                          title=f"美国核心通胀 {yoy:.1f}%", detail=txt))

    cn_cpi = v("CN_CPI_YOY")
    cn_ppi = v("CN_PPI_YOY")
    if cn_cpi and cn_ppi:
        scissors = cn_ppi[-1] - cn_cpi[-1]
        if scissors > 1.0:
            sev, txt = "warn", f"PPI 高于 CPI {scissors:.1f}pp，上游成本压力向下游传导，挤压中下游利润。"
        elif scissors < -1.0:
            sev, txt = "info", f"PPI 低于 CPI {abs(scissors):.1f}pp，工业品通缩、下游利润率改善。"
        else:
            sev, txt = "info", "CPI 与 PPI 剪刀差收敛，上下游价格联动平稳。"
        out.append(Signal(id="cn_scissors", severity=sev, refs=["CN_CPI_YOY", "CN_PPI_YOY"],
                          title=f"中国 CPI-PPI 剪刀差 {_fmt_signed(scissors, 1, 'pp')}", detail=txt))

    # --- 实际利率与政策 ---------------------------------------------------
    dfii = v("DFII10") or v("US_10Y_REAL")
    if dfii:
        r = dfii[-1]
        if r > 2.0:
            sev, txt = "warn", f"10Y 实际利率 {r:.2f}%，处于限制性区间，对估值与黄金持续施压。"
        elif r < 0:
            sev, txt = "info", f"10Y 实际利率 {r:.2f}%，实际融资成本为负，金融条件宽松。"
        else:
            sev, txt = "info", f"10Y 实际利率 {r:.2f}%，政策立场大体中性。"
        out.append(Signal(id="us_real_rate", severity=sev, refs=["DFII10"],
                          title=f"美国 10Y 实际利率 {r:.2f}%", detail=txt))

    fed = v("BIS_FED_POLICY") or v("FEDFUNDS")
    pboc_p = v("BIS_PBOC_POLICY")
    if fed and pboc_p:
        diff = fed[-1] - pboc_p[-1]
        cny = v("USDCNY")
        cny_pct = stats.percentile_rank(cny[-1300:]) if cny else None
        tail = ""
        if cny_pct is not None and cny_pct > 0.8 and diff > 1.0:
            tail = f"人民币汇率处于近年高位（{_fmt(cny_pct * 100, 0)}% 分位），利差压力已在汇率上体现。"
        out.append(Signal(
            id="policy_divergence", severity="warn" if diff > 2.0 else "info",
            refs=["BIS_FED_POLICY", "BIS_PBOC_POLICY", "USDCNY"],
            title=f"中美政策利率差 {_fmt_signed(diff, 1, 'pp')}（美-中）",
            detail=f"利差倒挂幅度 {abs(diff):.1f}pp，制约中国货币宽松空间并施加贬值压力。{tail}",
        ))

    rrr = v("CN_RRR_LARGE_BANKS")
    if len(rrr) > 2:
        r_chg = rrr[-1] - rrr[-2]
        if r_chg != 0:
            direction = "降准" if r_chg < 0 else "升准"
            out.append(Signal(
                id="cn_rrr", severity="info", refs=["CN_RRR_LARGE_BANKS", "CN_LPR_1Y"],
                title=f"最新一次{direction}：准备金率 → {rrr[-1]:.2f}%",
                detail=f"{'释放长期流动性，宽货币信号明确' if r_chg < 0 else '收紧银行体系流动性'}；"
                       f"当前 LPR 1Y {(v('CN_LPR_1Y') or [float('nan')])[-1]:.2f}%。",
            ))

    # --- 风险情绪 ---------------------------------------------------------
    vix = v("VIX")
    if vix:
        pct = stats.percentile_rank(vix[-2600:])
        level = vix[-1]
        if pct is not None and pct > 0.8:
            sev, txt = "critical", f"VIX 处于历史 {pct * 100:.0f}% 分位，恐慌情绪主导，警惕跨资产去杠杆与流动性冲击。"
        elif pct is not None and pct > 0.6:
            sev, txt = "warn", f"VIX {level:.1f}，高于常态区间（历史 {pct * 100:.0f}% 分位），风险偏好收缩。"
        else:
            sev, txt = "info", f"VIX {level:.1f}，处于常态区间，风险偏好平稳。"
        out.append(Signal(id="vix", severity=sev, refs=["VIX"], title=f"VIX {level:.1f}", detail=txt))

    hy = v("HY_OAS")
    if len(hy) > 60:
        sig = stats.sigma_move(hy, n=20, lookback=504)
        if sig is not None and sig > 1.5:
            out.append(Signal(
                id="credit_stress", severity="warn", refs=["HY_OAS"],
                title=f"高收益债利差快速走阔（20日 {sig:.1f}σ）",
                detail=f"OAS {hy[-1]:.0f}pp。信用利差领先股票市场定价衰退风险，走阔初期常被权益端忽视。",
            ))

    # --- 商品 / 汇率 / 权益 ----------------------------------------------
    wti = v("WTI") or v("BRENT")
    if wti:
        sig = stats.sigma_move(wti, n=20, lookback=504)
        yoy_oil = stats.yoy_from_index(wti)
        if sig is not None and abs(sig) > 1.5:
            direction = "大涨" if sig > 0 else "大跌"
            impact = "推升通胀预期、利好能源股" if sig > 0 else "缓解通胀压力、预示需求走弱"
            out.append(Signal(
                id="oil", severity="warn", refs=["WTI", "T10YIE"],
                title=f"原油 20 日 {direction}（{sig:.1f}σ，同比 {_fmt_signed(yoy_oil, 0, '%')}）",
                detail=f"当前 {wti[-1]:.0f} 美元/桶。能源价格{direction}通常{impact}。",
            ))

    spx = v("US_SPX")
    if len(spx) > 60:
        gap = stats.sma_gap_pct(spx, 200)
        pos = stats.extreme_position(spx, 260)
        if gap is not None:
            if gap > 0 and pos is not None and pos > 0.95:
                sev, txt = "info", f"指数较 200 日均线 +{gap:.1f}%，且贴近 52 周高点，趋势强劲。"
            elif gap < 0:
                sev, txt = "warn", f"指数跌破 200 日均线（{gap:.1f}%），中长期趋势转弱。"
            else:
                sev, txt = "info", f"指数较 200 日均线 {gap:+.1f}%，趋势中性偏多。"
            out.append(Signal(id="spx_trend", severity=sev, refs=["US_SPX"],
                              title=f"标普500 趋势（52周区间位置 {_fmt((pos or 0) * 100, 0, '%')}）", detail=txt))

    shibor = v("CN_SHIBOR_1M")
    if len(shibor) > 252:
        med = stats.mean(shibor[-252:])
        cur = shibor[-1]
        if med and abs(cur - med) / med > 0.15:
            direction = "偏紧" if cur > med else "偏松"
            out.append(Signal(
                id="cn_liquidity", severity="warn" if cur > med else "info", refs=["CN_SHIBOR_1M"],
                title=f"银行间资金面{direction}（SHIBOR 1M {cur:.2f}%）",
                detail=f"较一年均值 {med:.2f}% 偏离 {(cur - med) / med * 100:+.0f}%，关注央行公开市场投放节奏。",
            ))

    # --- 52 周极值扫描 -----------------------------------------------------
    hits = []
    for code in _MOVERS_WATCHLIST:
        values = v(code)
        if len(values) < 60:
            continue
        if stats.is_new_extreme(values, 252, high=True):
            hits.append(f"{cache.label(code)} 52周新高（{values[-1]:.2f}）")
        elif stats.is_new_extreme(values, 252, high=False):
            hits.append(f"{cache.label(code)} 52周新低（{values[-1]:.2f}）")
    if hits:
        out.append(Signal(
            id="extremes", severity="info", refs=[],
            title=f"{len(hits)} 个关键序列处于 52 周极值",
            detail="；".join(hits[:8]) + ("…" if len(hits) > 8 else ""),
        ))

    # 排序：critical → warn → info，同级按标题
    order = {"critical": 0, "warn": 1, "info": 2}
    out.sort(key=lambda s: (order.get(s.severity, 3), s.title))
    return out


# ---------------------------------------------------------------------------
# Cross-series alignment helpers (v2: charts / correlation / ratios)
# ---------------------------------------------------------------------------

def _as_date(d) -> date:
    return d.date() if isinstance(d, datetime) else d


def _level_map(cache: _SeriesCache, code: str) -> dict[date, float]:
    """{date: level} for a series — duplicate dates keep the last value."""
    got = cache.get(code)
    if not got:
        return {}
    dates, values = got
    return {_as_date(d): v for d, v in zip(dates, values)}


def _aligned(cache: _SeriesCache, *codes: str) -> tuple[list[date], dict[str, list[float]]]:
    """Inner-join several series on exact date. Missing series → empty result."""
    maps = {c: _level_map(cache, c) for c in codes}
    if not maps or any(not m for m in maps.values()):
        return [], {}
    common = set.intersection(*(set(m) for m in maps.values()))
    dates = sorted(common)
    return dates, {c: [maps[c][d] for d in dates] for c in codes}


def _month_map(cache: _SeriesCache, code: str) -> dict[tuple[int, int], float]:
    """{(year, month): level-of-month-end} — joins daily and monthly series."""
    got = cache.get(code)
    if not got:
        return {}
    dates, values = got
    out: dict[tuple[int, int], float] = {}
    for d, v in zip(dates, values):
        dd = _as_date(d)
        out[(dd.year, dd.month)] = v  # ascending input → last value in month wins
    return out


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 3:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    vx = sum((x - mx) ** 2 for x in xs)
    vy = sum((y - my) ** 2 for y in ys)
    if vx <= 0 or vy <= 0:
        return None
    return cov / math.sqrt(vx * vy)


# ---------------------------------------------------------------------------
# Key charts (absorbs the old dashboards page)
# ---------------------------------------------------------------------------

def _line_chart(
    cache: _SeriesCache, chart_id: str, title: str, unit: str,
    specs: list[tuple[str, str]], points: int,
    ref_line: float | None = None, note: str | None = None,
) -> ChartSpec | None:
    available = [(c, l) for c, l in specs if cache.get(c)]
    if len(available) < 2:  # a single line needs no shared axis logic — skip
        return None
    codes = [c for c, _ in available]
    dates, cols = _aligned(cache, *codes)
    if len(dates) < 10:
        return None
    dates = dates[-points:]
    return ChartSpec(
        id=chart_id, title=title, unit=unit, ref_line=ref_line, note=note,
        dates=[d.isoformat() for d in dates],
        series=[ChartSeries(code=c, label=l, values=cols[c][-points:]) for c, l in available],
    )


def _charts(cache: _SeriesCache) -> list[ChartSpec]:
    out: list[ChartSpec] = []

    c = _line_chart(
        cache, "curve", "美债收益率曲线（期限利差）", "pp",
        [("US_2Y10Y_SPREAD", "2Y-10Y"), ("US_10Y_3M_SPREAD", "3M-10Y")],
        500, ref_line=0.0,
        note="零轴以下为倒挂；倒挂后重新转正（牛市变陡）历史上常出现在衰退前夕",
    )
    if c:
        out.append(c)

    c = _line_chart(
        cache, "us10y", "美债 10Y 拆解：名义 = 实际 + 盈亏平衡通胀", "%",
        [("DGS10", "名义利率"), ("DFII10", "实际利率"), ("T10YIE", "盈亏平衡通胀")],
        500,
    )
    if c:
        out.append(c)

    # single-series PMI chart (no alignment partner needed)
    pmi = cache.get("CN_PMI_MANUFACTURING")
    if pmi:
        dates, values = pmi
        take = min(36, len(values))
        out.append(ChartSpec(
            id="cn_pmi", title="中国制造业 PMI（荣枯线 50）", unit="",
            ref_line=50.0, note="50 以上扩张、以下收缩",
            dates=[_as_date(d).isoformat() for d in dates[-take:]],
            series=[ChartSeries(code="CN_PMI_MANUFACTURING", label="制造业PMI",
                                values=values[-take:])],
        ))

    # 中美 10Y 利差 — derived from date-aligned dailies
    dates, cols = _aligned(cache, "CN_GOV_YIELD_10Y", "DGS10")
    if len(dates) >= 60:
        take = min(500, len(dates))
        spread = [round(a - b, 3)
                  for a, b in zip(cols["CN_GOV_YIELD_10Y"][-take:], cols["DGS10"][-take:])]
        out.append(ChartSpec(
            id="cn_us_10y", title="中美 10Y 国债利差（中国 − 美国）", unit="pp",
            ref_line=0.0, note="倒挂越深，人民币贬值与资本流出压力越大",
            dates=[d.isoformat() for d in dates[-take:]],
            series=[ChartSeries(code="CN_US_10Y_SPREAD", label="中国10Y − 美国10Y",
                                values=spread)],
        ))
    return out


# ---------------------------------------------------------------------------
# Correlation matrix (absorbs the old correlation page)
# ---------------------------------------------------------------------------

_CORR_CODES: list[tuple[str, str]] = [
    ("US_SPX", "标普500"), ("DGS2", "美债2Y"), ("DGS10", "美债10Y"),
    ("US_2Y10Y_SPREAD", "2Y10Y利差"), ("DFII10", "实际利率"), ("T10YIE", "盈亏平衡"),
    ("VIX", "VIX"), ("HY_OAS", "高收益利差"), ("WTI", "WTI原油"),
    ("USDCNY", "美元/人民币"), ("CN_GOV_YIELD_10Y", "中债10Y"),
]
_CORR_LOOKBACK = 504    # ~2y of trading days
_CORR_MIN_OVERLAP = 60  # below this the pair reads as "insufficient data"


def _correlation(cache: _SeriesCache) -> CorrMatrix | None:
    changes: dict[str, dict[date, float]] = {}
    labels: dict[str, str] = {}
    for code, label in _CORR_CODES:
        m = _level_map(cache, code)
        if len(m) < _CORR_MIN_OVERLAP + 1:
            continue
        keys = sorted(m)[-(_CORR_LOOKBACK + 1):]
        chg: dict[date, float] = {}
        for prev, cur in zip(keys, keys[1:]):
            if m[prev]:
                chg[cur] = m[cur] / m[prev] - 1.0
        changes[code] = chg
        labels[code] = label

    codes = [c for c, _ in _CORR_CODES if c in changes]
    if len(codes) < 4:
        return None

    matrix: list[list[float | None]] = []
    for a in codes:
        row: list[float | None] = []
        for b in codes:
            if a == b:
                row.append(1.0)
                continue
            common = sorted(changes[a].keys() & changes[b].keys())
            if len(common) < _CORR_MIN_OVERLAP:
                row.append(None)
                continue
            r = _pearson([changes[a][k] for k in common],
                         [changes[b][k] for k in common])
            row.append(round(r, 2) if r is not None else None)
        matrix.append(row)

    return CorrMatrix(
        codes=codes,
        labels=[labels[c] for c in codes],
        window=f"近 2 年日变动百分比的 Pearson 相关（重叠 ≥{_CORR_MIN_OVERLAP} 日）",
        matrix=matrix,
    )


# ---------------------------------------------------------------------------
# Recession / risk scorecard
# ---------------------------------------------------------------------------

def _scorecard(cache: _SeriesCache) -> Scorecard | None:
    rules: list[ScorecardRule] = []

    def v(code: str) -> list[float]:
        return cache.values(code)

    s2 = v("US_2Y10Y_SPREAD")
    if s2:
        rules.append(ScorecardRule(
            id="curve_2s10s", label="2Y-10Y 曲线倒挂", current=f"{s2[-1]:+.2f}pp",
            detail="深度比长度重要：<−1.5pp 历史衰退 100%（沃尔克期）；久而不深=预期驱动→软着陆（2022-25 验证）",
            triggered=s2[-1] < 0, severity="critical" if s2[-1] < -1.5 else "warn",
        ))

    s3 = v("US_10Y_3M_SPREAD")
    if s3:
        rules.append(ScorecardRule(
            id="curve_3m10y", label="3M-10Y 曲线倒挂", current=f"{s3[-1]:+.2f}pp",
            detail="美联储更关注的口径；与 2Y10Y 共振时信号更强",
            triggered=s3[-1] < 0, severity="warn",
        ))

    hy = v("HY_OAS")
    if len(hy) > 120:
        p = stats.percentile_rank(hy[-1300:])
        rules.append(ScorecardRule(
            id="credit_oas", label="高收益债利差高位",
            current=f"{hy[-1]:.0f}pp（{p * 100:.0f}%分位）" if p is not None else f"{hy[-1]:.0f}pp",
            detail="信用利差走阔领先股票定价衰退风险",
            triggered=(p or 0) > 0.8, severity="warn",
        ))

    spx = v("US_SPX")
    gap = stats.sma_gap_pct(spx, 200) if len(spx) > 210 else None
    if gap is not None:
        rules.append(ScorecardRule(
            id="spx_200dma", label="标普500 跌破 200 日均线", current=f"{gap:+.1f}%",
            detail="中长期趋势转弱的经典确认",
            triggered=gap < 0, severity="warn",
        ))

    pmi = v("CN_PMI_MANUFACTURING")
    if pmi:
        rules.append(ScorecardRule(
            id="cn_pmi", label="中国制造业 PMI 收缩", current=f"{pmi[-1]:.1f}",
            detail="50 以下为收缩区间，映射全球需求",
            triggered=pmi[-1] < 50, severity="warn",
        ))

    vix = v("VIX")
    if len(vix) > 120:
        p = stats.percentile_rank(vix[-1300:])
        rules.append(ScorecardRule(
            id="vix_high", label="VIX 处于历史高位",
            current=f"{vix[-1]:.1f}（{p * 100:.0f}%分位）" if p is not None else f"{vix[-1]:.1f}",
            detail="恐慌情绪主导，警惕跨资产去杠杆",
            triggered=(p or 0) > 0.8, severity="warn",
        ))

    yoy = stats.yoy_from_index(v("CPILFESL"))
    if yoy is not None:
        rules.append(ScorecardRule(
            id="core_cpi", label="美国核心 CPI > 3%", current=f"{yoy:.1f}%",
            detail="通胀粘性迫使政策保持限制性",
            triggered=yoy > 3.0, severity="warn",
        ))

    dates, cols = _aligned(cache, "CN_GOV_YIELD_10Y", "DGS10")
    if dates:
        sp = cols["CN_GOV_YIELD_10Y"][-1] - cols["DGS10"][-1]
        rules.append(ScorecardRule(
            id="cn_us_spread", label="中美 10Y 利差深度倒挂", current=f"{sp:+.2f}pp",
            detail="倒挂加深人民币贬值与资本流出压力",
            triggered=sp < -1.5, severity="warn",
        ))

    # ---- v7/v8 研究规则（检验 7.0/8.0 长样本结论） ----
    qs = v("QUALITY_SPREAD")
    if qs:
        rules.append(ScorecardRule(
            id="quality_spread", label="信用质量利差（BAA−AAA）走阔",
            current=f"{qs[-1]:+.2f}pp",
            detail=">0.55pp=低评级相对定价崩（12 月衰退 28% vs 7%）；BAA 高但质量利差低时衰退率 0%",
            triggered=qs[-1] > 0.55, severity="critical",
        ))

    sloos = v("SLOOS")
    if sloos:
        cur = sloos[-1]
        rules.append(ScorecardRule(
            id="sloos_tightening", label="SLOOS 银行净紧缩", current=f"{cur:.0f}%",
            detail="信贷标准骤紧：>30%→4 季内衰退 48%、>50%→73%（2020 外生冲击例外）",
            triggered=cur > 30, severity="critical" if cur > 50 else "warn",
        ))

    ism = v("US_ISM_PMI")
    if ism:
        rules.append(ScorecardRule(
            id="us_ism", label="美国 ISM 制造业深度收缩", current=f"{ism[-1]:.1f}",
            detail="<45→12 月衰退 67%（状态概率器非定时器）。⚠ 读数为 2025-09："
                   "akshare 美源全线停更且 FRED 无 ISM，此条停留在旧观测，权重应打折（v26 审计）",
            triggered=ism[-1] < 45,
            severity="critical" if ism[-1] < 45 else "warn",
        ))

    spx_dd = v("US_SPX")
    if len(spx_dd) > 252:
        dd = spx_dd[-1] / max(spx_dd[-252:]) - 1
        rules.append(ScorecardRule(
            id="spx_drawdown", label="标普 12 个月回撤 >20%",
            current=f"{dd * 100:+.1f}%",
            detail="财富效应确认器：回撤>20%后 12 月衰退 75% vs 13%（与房价信号同族更锐）",
            triggered=dd < -0.2, severity="critical",
        ))

    # ---- v9 研究规则（检验 9.0 消费与住房资产负债表） ----
    mort_m = _month_map(cache, "MORTGAGE30")
    if len(mort_m) >= 13:
        keys = sorted(mort_m)[-13:]
        d12 = mort_m[keys[-1]] - mort_m[keys[0]]
        rules.append(ScorecardRule(
            id="mortgage_shock", label="房贷利率 12 个月上行 >1pp",
            current=f"{d12:+.2f}pp（{mort_m[keys[-1]]:.2f}%）",
            detail="最锐的单一利率传导链：冲击后 12 月衰退 51% vs 18%、开工 −4.1%；高利率不杀房价（锁定效应）",
            triggered=d12 > 1, severity="critical",
        ))

    dl_m = _month_map(cache, "CC_DELINQ")
    if len(dl_m) >= 36:
        keys = sorted(dl_m)
        rise = dl_m[keys[-1]] - min(dl_m[k] for k in keys[-36:])
        rules.append(ScorecardRule(
            id="cc_delinq_rise", label="信用卡拖欠较 3 年低点回升 >0.5pp",
            current=f"+{rise:.2f}pp（拖欠率 {dl_m[keys[-1]]:.2f}%）",
            detail="家庭资产负债表压力仪表：回升后 12 月衰退 25% vs 12%、实际零售减速一半",
            triggered=rise > 0.5, severity="warn",
        ))

    # ---- v10 研究规则（检验 10.0 劳动深层与收入端） ----
    hrs_m = _month_map(cache, "MFG_WEEKLY_HOURS")
    if hrs_m:
        cur_h = hrs_m[max(hrs_m)]
        rules.append(ScorecardRule(
            id="mfg_hours", label="制造业周工时 <40",
            current=f"{cur_h:.1f}h",
            detail="就业的一阶导：<40→12 月衰退 46% vs 23%（<39.5→47%）；雇主先砍工时再砍人（1939+ 94 年长史）",
            triggered=cur_h < 40, severity="critical" if cur_h < 39.5 else "warn",
        ))

    ahe_m, cpi_m = _month_map(cache, "AHE"), _month_map(cache, "CPIAUCSL")
    if len(ahe_m) >= 13 and len(cpi_m) >= 13:
        ak, ck = sorted(ahe_m), sorted(cpi_m)
        ahe_yoy = ahe_m[ak[-1]] / ahe_m[ak[-13]] - 1
        cpi_yoy = cpi_m[ck[-1]] / cpi_m[ck[-13]] - 1
        rw = (ahe_yoy - cpi_yoy) * 100
        rules.append(ScorecardRule(
            id="real_wage", label="实际时薪同比 <0",
            current=f"{rw:+.1f}%",
            detail="购买力侵蚀：实际时薪<0 后 12 月实际零售减半（+1.2% vs +2.4%）、衰退 33% vs 24%（1964+）",
            triggered=rw < 0, severity="warn",
        ))

    # ---- v12 研究规则（检验 12.0 上游成本与预期） ----
    mich_m = _month_map(cache, "MICH_INFL_1Y")
    if mich_m:
        cur_mich = mich_m[max(mich_m)]
        rules.append(ScorecardRule(
            id="infl_expectations", label="密歇根 1 年通胀预期 >4.5%",
            current=f"{cur_mich:.1f}%",
            detail="预期脱锚最强规则：此后 12 月 CPI 8.1% vs 2.7%、FF +0.6pp、衰退 53% vs 15%（1978+）",
            triggered=cur_mich > 4.5, severity="critical",
        ))

    # ---- v13 研究规则（检验 13.0 中国传导族） ----
    m1_m, m2_m = _month_map(cache, "CN_M1_YOY"), _month_map(cache, "CN_M2_YOY")
    if m1_m:
        cur_m1 = m1_m[max(m1_m)]
        extra = ""
        if m2_m:
            sciss = cur_m1 - m2_m[max(m2_m)]
            extra = f"（M1−M2 剪刀差 {sciss:+.1f}pp，<-5 时 PPI 必通缩）"
        rules.append(ScorecardRule(
            id="cn_m1", label="中国 M1 同比 <5%（资金活化度失速）",
            current=f"{cur_m1:.1f}%",
            detail=f"此后 6 月工业增加值 5.3% vs 9.1%（−3.8pp）{extra}",
            triggered=cur_m1 < 5, severity="warn",
        ))

    # ---- v14 研究规则（检验 14.0 全球同步） ----
    cli_m = {c: _month_map(cache, f"CLI_{c}") for c in ("US", "JP", "DE", "GB")}
    if all(len(m) >= 4 for m in cli_m.values()):
        nsync, names = 0, []
        for c, m in cli_m.items():
            keys = sorted(m)[-4:]
            if m[keys[-1]] < 100 and m[keys[-1]] < m[keys[0]]:
                nsync += 1
                names.append(c)
        rules.append(ScorecardRule(
            id="global_sync", label="全球 CLI 同步转空（≥3 国）",
            current=f"{nsync}/4 国（{'/'.join(names) if names else '无'}）",
            detail="四国 CLI<100 且 3m 下行：4 国→美国 12 月衰退 66%、3 国→43% vs 基准 21%（1961+）；价值在美国未转空时的提前量",
            triggered=nsync >= 3, severity="critical",
        ))

    # ---- v15 研究规则（检验 15.0 财富与估值的不对称定律） ----
    nw_m = _month_map(cache, "HH_NET_WORTH")
    if len(nw_m) >= 5:
        k = max(nw_m)
        k_prev = (k[0] - 1, k[1])
        if k_prev in nw_m:
            yoy_nw = (nw_m[k] / nw_m[k_prev] - 1) * 100
            rules.append(ScorecardRule(
                id="nw_shock", label="家庭净资产 4 季同比 <0（资产负债表冲击）",
                current=f"{yoy_nw:+.1f}%",
                detail="财富侧唯一有效规则：缩水→8 季衰退 53% vs 25%、实际消费 +0.4% vs +2.5%；"
                       "膨胀偏离>+10% 衰退 0%、Buffett>170% 后 SPX 反而 +16.7%（不对称定律）",
                triggered=yoy_nw < 0, severity="critical",
            ))

    # ---- v16 研究规则（检验 16.0 美元体制与商品冲击） ----
    brent_m = _month_map(cache, "BRENT")
    if len(brent_m) >= 13:
        keys = sorted(brent_m)
        b12 = (brent_m[keys[-1]] / brent_m[keys[-13]] - 1) * 100
        rules.append(ScorecardRule(
            id="oil_shock", label="Brent 12 个月 >+40%（油价冲击）",
            current=f"{b12:+.1f}%",
            detail="Hamilton 冲击 → 12 月衰退 26% vs 15%（n=96，1987+）；传导走衰退渠道不走"
                   "核心通胀（+0.14pp vs −0.08pp）；暴跌 <−40% 反而是消费红利（ISM 54.6 vs 52.0）",
            triggered=b12 > 40, severity="warn",
        ))

    # ---- v19 研究规则（检验 19.0 劳动动量与 Sahm） ----
    un_m = _month_map(cache, "UNRATE")
    if len(un_m) >= 14:
        keys = sorted(un_m)
        vals = [un_m[k] for k in keys]
        u3 = [sum(vals[i - 2:i + 1]) / 3 for i in range(2, len(vals))]
        if len(u3) >= 12:
            sahm = u3[-1] - min(u3[-12:])
            rules.append(ScorecardRule(
                id="sahm", label="Sahm 规则（失业率 3m 均值较 12m 低点 +0.5pp）",
                current=f"{sahm:+.2f}pp",
                detail="首触事件 6 月内衰退 79%（11/14，1948+）；2024-08 曾触 0.53 后自行熄灭"
                       "（77 年第 2 次假信号，疫情后供给回流噪音）",
                triggered=sahm >= 0.5, severity="critical",
            ))

    # ---- v20 研究规则（检验 20.0 曲线形态 II） ----
    s2m = _month_map(cache, "US_2Y10Y_SPREAD")
    d10m = _month_map(cache, "DGS10")
    if len(s2m) >= 4 and len(d10m) >= 4:
        k2, k10 = sorted(s2m), sorted(d10m)
        c3 = s2m[k2[-1]] - s2m[k2[-4]]
        y3 = d10m[k10[-1]] - d10m[k10[-4]]
        bull = c3 >= 0.3 and y3 < 0
        bear = c3 >= 0.3 and y3 > 0.3
        state = "牛陡（2Y 驱动）" if bull else ("熊陡（10Y 驱动）" if bear else ("走陡" if c3 >= 0.3 else "平静/走平"))
        rules.append(ScorecardRule(
            id="bull_steepener", label="曲线修复方式（牛陡=衰退路径）",
            current=f"{state}：曲线 3m {c3:+.2f}pp / 10Y 3m {y3:+.2f}pp",
            detail="修复方式决定命运：牛陡（降息投降）→ 12 月衰退 51%、SPX −14.1%；"
                   "熊陡（增长重定价）→ 19%、SPX +15.4%（1976+）",
            triggered=bull, severity="critical",
        ))

    sp3010m = _month_map(cache, "US_30Y10Y_SPREAD")
    if sp3010m:
        cur_le = sp3010m[max(sp3010m)]
        rules.append(ScorecardRule(
            id="long_end_inversion", label="长端 30Y−10Y 倒挂（危机标记）",
            current=f"{cur_le:+.2f}pp",
            detail="<0 → 12 月衰退 64% vs 14%（1977+；触发聚集于 2008-10/2020-21 购买压制期=危机确认）",
            triggered=cur_le < 0, severity="critical",
        ))

    # ---- v21 研究规则（检验 21.0 衰退深度/长度：入场时刻定性） ----
    ip_m = _month_map(cache, "INDPRO")
    fed_m = _month_map(cache, "FEDFUNDS")
    core_m = _month_map(cache, "CPILFESL")
    rec_m = _month_map(cache, "USREC")
    if len(ip_m) >= 13 and len(fed_m) >= 1 and len(core_m) >= 13 and rec_m:
        ki = sorted(ip_m)
        ip12 = (ip_m[ki[-1]] / ip_m[ki[-13]] - 1) * 100
        kf, kc = sorted(fed_m), sorted(core_m)
        cyoy = (core_m[kc[-1]] / core_m[kc[-12]] - 1) * 100
        real_in = fed_m[kf[-1]] - cyoy
        kr = sorted(rec_m)
        in_rec_now = rec_m[kr[-1]] > 0.5
        last_rec_keys = [k for k in kr if rec_m[k] > 0.5]
        age = (
            (kr[-1][0] - last_rec_keys[-1][0]) * 12 + kr[-1][1] - last_rec_keys[-1][1]
            if last_rec_keys else 999
        )
        bias = []
        if ip12 > 5:
            bias.append("动能高位 → 长衰退先验（>5% 入场 6/6 段超 10 月）")
        elif ip12 < 0:
            bias.append("动能已负 → 衰退大半已被消化")
        else:
            bias.append("动能温和 → 短衰退先验")
        if real_in > 4:
            bias.append(f"实际利率 {real_in:+.1f}pp 偏高 → 深+长（deep 均值 +4.3 vs +2.4，n=8 小样本）")
        if age > 60:
            bias.append(f"周期年龄 {age} 月偏老 → 反而偏短（ρ=−0.71, n=22）")
        rules.append(ScorecardRule(
            id="depth_context", label="衰退深度先验（若本月开启）",
            current=f"IP 12m {ip12:+.1f}% / 入场实际利率 {real_in:+.1f}pp / 周期年龄 {age} 月",
            detail="；".join(bias) + "。倒挂深度无幅度信息（曲线 min24 与深度 ρ≈0，2008 几乎未倒挂）",
            triggered=in_rec_now, severity="critical",
        ))

    # ---- v23 研究规则（检验 23.0 恐慌与利差阈值） ----
    baa_m = _month_map(cache, "BAA_SPREAD")
    if len(baa_m) >= 13:
        kb = sorted(baa_m)
        baa12 = (baa_m[kb[-1]] - baa_m[kb[-13]]) * 100  # → bp
        state = "急扩" if baa12 > 75 else ("走扩" if baa12 > 50 else ("温和" if baa12 > 25 else "收窄/平"))
        rules.append(ScorecardRule(
            id="credit_momentum", label="信用利差动量（BAA 12m 走扩）",
            current=f"12m {baa12:+.0f}bp（{state}）",
            detail="单调动量信号：>75bp → 12 月衰退 54%、50~75bp → 44%、25~50bp → 37%、收窄 → 13%"
                   "（1953+，基准 26%）；水平阈值无效（>1.8pp 反而 22% vs 其他 30%——高利差常在复苏早期，滞后不领先）；"
                   ">1.8pp 且曲线倒挂 = 晚期确认 63% vs 24%",
            triggered=baa12 > 75, severity="critical",
        ))

    vix_m = _month_map(cache, "VIX")
    if vix_m:
        cur_vix = vix_m[max(vix_m)]
        rules.append(ScorecardRule(
            id="vix_panic", label="VIX 恐慌阈值（月末口径）",
            current=f"{cur_vix:.1f}",
            detail="月末 >30 → 此后 12 月衰退 38% vs 16%（1990+，n=32）；月均 ≥40 史上仅 2 次"
                   "（2008-10/2020-03）无统计力；VIX≥30 首触后 6 月 SPX 均值 +7.6%（买恐慌成立，n=6 小样本）",
            triggered=cur_vix > 30, severity="warn",
        ))

    # ---- v25 研究规则（检验 25.0 货币量族） ----
    m2_m = _month_map(cache, "M2")
    cpi_m2 = _month_map(cache, "CPIAUCSL")
    common = sorted(set(m2_m) & set(cpi_m2))
    if len(common) >= 13:
        rm2_now = m2_m[common[-1]] / cpi_m2[common[-1]]
        rm2_12 = m2_m[common[-13]] / cpi_m2[common[-13]]
        rm2_yoy = (rm2_now / rm2_12 - 1) * 100
        rules.append(ScorecardRule(
            id="real_m2", label="实际 M2 同比（购买力余额）",
            current=f"{rm2_yoy:+.1f}%",
            detail="<0 → 12 月衰退 40% vs 24%（1959+，n=171）——名义 M2 无信号（负增长后衰退率 0%，"
                   "2022-24 唯一一段负增长无衰退）；数量论状态依赖：常规区间 ρ≈0，M2>10% 极端注入才传导通胀"
                   "（2020-26 段 ρ=+0.91）",
            triggered=rm2_yoy < 0, severity="warn",
        ))

    # ---- v28 研究规则（检验 28.0 数据修复后首验） ----
    ppi_cn = _month_map(cache, "CN_PPI_YOY")
    if len(ppi_cn) >= 4:
        keys = sorted(ppi_cn)
        ppi_chg3 = ppi_cn[keys[-1]] - ppi_cn[keys[-4]]
        rules.append(ScorecardRule(
            id="cn_ppi_momentum", label="中国 PPI 3 月上行 >1.5pp（成本冲击）",
            current=f"{ppi_chg3:+.1f}pp（{ppi_cn[keys[-1]]:+.1f}%）",
            detail="反向规则：PPI 3 月上行 >1.5pp 后上证 6 月中位 −2.9% vs 下行期 +1.7%"
                   "（2008+，n=74/79）——成本上行挤压利润并引致紧缩，非盈利复苏信号",
            triggered=ppi_chg3 > 1.5, severity="warn",
        ))

    # ---- v33 研究规则（检验 33.0 银行间流动性体制） ----
    shibor_m = _month_map(cache, "CN_SHIBOR_3M")
    if shibor_m:
        cur_shibor = shibor_m[max(shibor_m)]
        rules.append(ScorecardRule(
            id="cn_liquidity_regime", label="银行间流动性偏紧（Shibor 3M >3%）",
            current=f"{cur_shibor:.2f}%",
            detail="体制规则（水平有效、动量无效）：Shibor 3M >4.5% 后上证 12 月中位 −5.9%、"
                   "[3,4.5] −5.4%、[2,3] +4.8%、<2% +7.2%（2006+ 单调梯度，n=44/62/79/45）；"
                   "3 月动量 ρ 仅 +0.05 无信号。极松期（2009/2020/2024-25）= 政策对冲期",
            triggered=cur_shibor > 3, severity="warn",
        ))

    # ---- v34 研究规则（检验 34.0 股债性价比 ERP） ----
    pe_m = _month_map(cache, "CN_SHCOMP_PE")
    y10_m = _month_map(cache, "CN_YIELD_10Y")
    common_erp = sorted(set(pe_m) & set(y10_m))
    if len(common_erp) >= 61:
        erp_hist = [100 / pe_m[k] - y10_m[k] for k in common_erp]
        cur_erp = erp_hist[-1]
        past = erp_hist[:-1][-60:]
        erp_pct = sum(1 for x in past if x < cur_erp) / len(past)
        rules.append(ScorecardRule(
            id="cn_erp_expensive", label="股债性价比极差（ERP 滚动 60 月分位 <20%，股贵）",
            current=f"ERP {cur_erp:+.2f}pp（{erp_pct:.0%} 分位）",
            detail="格雷厄姆法则中国版：ERP=E/P−10Y 滚动 60 月分位 <20% 后上证 12 月中位 −6.6%"
                   "（n=26）vs >80% 分位 +3.8%/24 月 +17.6%（n=68，ρ=+0.28，2005+ 无前视）；"
                   "注意低利率时代 ERP 结构性抬高，绝对水平（75% 全样本分位）会高估便宜度，滚动分位才可比",
            triggered=erp_pct < 0.2, severity="warn",
        ))

    # ---- v35 研究规则（检验 35.0 已实现波动率体制） ----
    # RV20 由 CN_SHCOMP 日频库内自算（零新数据源）；1997 涨跌停后口径
    sh_got = cache.get("CN_SHCOMP")
    if sh_got and len(sh_got[1]) > 1300:
        rv_m: dict[tuple[int, int], float] = {}
        win: list[float] = []
        prev: float | None = None
        for d, v in zip(*sh_got):
            dd = _as_date(d)
            if dd.year < 1997:  # 涨跌停制度前波动无约束，剔除
                prev = v
                continue
            if prev:
                win.append(v / prev - 1)
                if len(win) > 20:
                    win.pop(0)
                if len(win) == 20:
                    mean = sum(win) / 20
                    var = sum((x - mean) ** 2 for x in win) / 19
                    rv_m[(dd.year, dd.month)] = math.sqrt(var) * math.sqrt(252) * 100
            prev = v
        rv_months = sorted(rv_m)
        if len(rv_months) >= 61:
            cur_rv = rv_m[rv_months[-1]]
            rv_ma6 = sum(rv_m[k] for k in rv_months[-6:]) / 6
            rv_past = [rv_m[k] for k in rv_months[:-1][-60:]]
            rv_pct = sum(1 for x in rv_past if x < cur_rv) / len(rv_past)
            rules.append(ScorecardRule(
                id="cn_lowvol_break", label="低波平静被打破（RV20 分位 <40% 且上穿 6 月均线）",
                current=f"RV20 {cur_rv:.1f}%（{rv_pct:.0%} 分位，{'上行' if cur_rv > rv_ma6 else '收敛'}）",
                detail="波动率体制规则（动量有效、水平无效 ρ=−0.03）：低波区（滚动 60 月分位 <40%）"
                       "RV 上穿 6 月均线 = 平静被打破，上证 12 月中位 −9.0%（n=28）vs 低波+收敛 +2.1%；"
                       "阈值 30%/50% 口径 −11.6%/−3.9% 同向稳健，2018-01 事件 −25.7%。高波极值本身"
                       "非买点（12 月 +0.6%）；但高波×ERP 便宜 +10.7% vs 高波×股贵 −8.3%——"
                       "波动率本身零方向、是估值的放大器",
                triggered=(rv_pct < 0.4 and cur_rv > rv_ma6), severity="warn",
            ))

    # ---- v42 研究规则（检验 42 量能体制：量价背离风险侧） ----
    # 天量见顶/地量见底单列分位半样本翻转（诚实否定），成立的只有条件版：
    # 价 12 月 >+10% 且量比 <0.9 = 价升量缩背离 → 上证 12 月 −4.8%（n=45，胜率 42%）
    vol_got = cache.get("CN_SHCOMP_VOLUME")
    if sh_got and vol_got and len(vol_got[1]) > 550 and len(sh_got[1]) > 550:
        vol_sum: dict[tuple[int, int], list[float]] = {}
        for d, v in zip(*vol_got):
            dd = _as_date(d)
            if v > 0:
                vol_sum.setdefault((dd.year, dd.month), [0.0, 0.0])
                vol_sum[(dd.year, dd.month)][0] += v
                vol_sum[(dd.year, dd.month)][1] += 1
        sh_last: dict[tuple[int, int], float] = {}
        for d, v in zip(*sh_got):
            dd = _as_date(d)
            sh_last[(dd.year, dd.month)] = v
        vol_months = sorted(k for k, c in vol_sum.items() if k in sh_last and c[1] >= 15)
        if len(vol_months) >= 25:
            cur_m = vol_months[-1]
            prior12 = [m for m in vol_months[:-1][-12:]]
            if len(prior12) == 12:
                base = sum(vol_sum[m][0] / vol_sum[m][1] for m in prior12) / 12
                vr = (vol_sum[cur_m][0] / vol_sum[cur_m][1]) / base if base > 0 else None
                # 价 12 月：同月上年最末可得月
                keys = sorted(sh_last)
                try:
                    idx = keys.index(cur_m)
                except ValueError:
                    idx = None
                if vr is not None and idx is not None and idx >= 12 and keys[idx - 12] == (
                    cur_m[0] - 1, cur_m[1]
                ):
                    prc12 = sh_last[cur_m] / sh_last[keys[idx - 12]] - 1
                    tag = "地量" if vr < 0.9 else ("天量" if vr > 1.1 else "量能平稳")
                    rules.append(ScorecardRule(
                        id="cn_volprice_diverge", label="量价背离（价 12 月 >+10% 且量比 <0.9）",
                        current=f"量比 {vr:.2f}（{tag}），价 12 月 {prc12:+.1%}",
                        detail="量能体制规则（检验 42）：成交量是确认器而非独立择时器——"
                               "天量/地量单列分位无前瞻力（半样本翻转，天量 >80% 分位后 12 月反而 +6.7%）。"
                               "成立的是条件版背离：价升 >10% 且量比 <0.9（价升量缩）→ 上证 12 月中位 −4.8%"
                               "（n=45，胜率 42%）vs 价升量增 +3.8%，半样本 −7.2%/−1.1% 同向；"
                               "镜像成立：价跌量缩（卖压衰竭）+3.2%（胜率 64%）= 条件地量见底",
                        triggered=(prc12 > 0.10 and vr < 0.9), severity="warn",
                    ))

    # ---- v43 研究规则（检验 43 两融杠杆：担保比例安逸区风险侧） ----
    # 融资余额动量无前瞻（ρ=+0.04，追价确认器）；有效的是维持担保比例反向——
    # 安逸区（>80% 滚动分位，安全垫厚=杠杆客满仓安逸）→ 上证 12 月 −5.6%
    mt_got = cache.get("CN_MARGIN_MAINT")
    if mt_got and len(mt_got[1]) > 1400:
        mt_m: dict[tuple[int, int], float] = {}
        for d, v in zip(*mt_got):
            dd = _as_date(d)
            if v > 0:
                mt_m[(dd.year, dd.month)] = v
        mt_months = sorted(mt_m)
        if len(mt_months) >= 61:
            cur_mt = mt_m[mt_months[-1]]
            mt_past = [mt_m[k] for k in mt_months[:-1][-60:]]
            mt_pct = sum(1 for x in mt_past if x < cur_mt) / len(mt_past)
            rules.append(ScorecardRule(
                id="cn_margin_complacency", label="两融杠杆安逸区（维持担保比例 >80% 滚动分位）",
                current=f"担保比例 {cur_mt:.0f}%（{mt_pct:.0%} 分位）",
                detail="两融杠杆规则（检验 43）：融资余额动量零前瞻（12 月变化 vs 随后 12 月 ρ=+0.04，"
                       "同期追价 ρ=+0.74——杠杆只确认不领先）。有效的是反向端：担保比例极高（>80% 滚动"
                       "60 月分位 = 杠杆客安全垫厚、安逸满仓）→ 上证 12 月中位 −5.6%（n=22，非 episode "
                       "聚集、散布 2017-2025 八年，半样本 −4.8%/−7.4% 同向，>90% 口径 −5.4%）；镜像"
                       "低分位（强平已疼过）→ +10.0%（n=16 但 4 个 episode 聚集、2018 后 16/16 期 12 月"
                       "为正，正向确认器不进记分卡）。当前 8% 分位 = 疼过区间（画像级反向支撑）",
                triggered=(mt_pct > 0.8), severity="warn",
            ))

    # ---- v44 研究规则（检验 44 中国 PMI：荣枯线反向/过热风险侧） ----
    # PMI 在 A 股是反向指标：强扩张（≥51）= 政策不会再松 + 周期末段 → 12 月 −2.5%；
    # 阈值单调 ≥51/51.5/52 → −2.5%/−6.9%/−11.2%，半样本 −2.7%/−2.3% 同向。
    # 动量零信号（ρ=−0.03，与 v28 PPI 相反）；深收缩 <49 买点前半 4万亿 +60.5% vs
    # 后半 −3.7% 翻转（episode 驱动）——画像级，不进触发。
    pm_got = cache.get("CN_PMI_MANUFACTURING")
    np_got = cache.get("CN_PMI_NON_MANUFACTURING")
    if pm_got and np_got:
        pm_cur = pm_got[1][-1]
        pm_dt = _as_date(pm_got[0][-1])
        np_vals = np_got[1]
        np_cur = np_vals[-1]
        rules.append(ScorecardRule(
            id="cn_pmi_overheat", label="PMI 荣枯线过热（制造业 ≥51 或非制造业 ≥55）",
            current=f"制造业 {pm_cur:.1f} / 非制造业 {np_cur:.1f}（{pm_dt}）"
                    f"——{'扩张' if pm_cur >= 50 else '收缩'}区",
            detail="PMI 反向规则（检验 44，2008+ 226 月）：荣枯线在 A 股是反向温度计——制造业 ≥51"
                   "（强扩张=刺激退坡+周期后段）→ 上证 12 月中位 −2.5%（n=82），阈值单调：≥51.5 → "
                   "−6.9%、≥52 → −11.2%；半样本 −2.7%/−2.3% 同向稳健。非制造业 ≥55 同构（−6.2%，"
                   "半样本 −9.1%/−5.5%）。诚实否定：PMI 动量零信号（3 月动量 ρ=−0.03，与 v28 PPI "
                   "动量相反）；深收缩 <49 → +21.8% 看似买点但半样本翻转（前半 2008-4万亿 +60.5% vs "
                   "后半 −3.7%），episode 驱动降格画像。史上 <50 占比 31%——荣枯线以下在中国是常态",
            triggered=(pm_cur >= 51 or np_cur >= 55), severity="warn",
        ))

    # ---- v45 研究规则（检验 45 能源成本冲击） ----
    # 能源 12 月变化 >80% 滚动分位 = 成本冲击区 → 上证 12 月 −8.0%（n=14，
    # 半样本 −2.3%/−7.0% 同向）；机制：能源 vs PPI 同期 ρ=+0.89（上游源头），
    # 与 v28 PPI 动量互证。镜像急跌 <20% → +13.6%（正向确认器不进记分卡）。
    en_got = cache.get("CN_ENERGY_INDEX")
    if en_got and len(en_got[1]) > 300:
        en_m: dict[tuple[int, int], float] = {}
        for d, v in zip(*en_got):
            dd = _as_date(d)
            if v > 0:
                en_m[(dd.year, dd.month)] = v
        en_months = sorted(en_m)
        if len(en_months) >= 73:
            # 量比 12 月变化 → 滚动 60 月分位（无前视：分位用当月之前的 60 个变化）
            en12_m: dict[tuple[int, int], float] = {}
            for i in range(12, len(en_months)):
                prev = en_months[i - 12]
                if en_months[i][0] - prev[0] == 1 and en_months[i][1] == prev[1] and en_m[prev] > 0:
                    en12_m[en_months[i]] = en_m[en_months[i]] / en_m[prev] - 1
            keys = sorted(en12_m)
            if len(keys) >= 61:
                cur_k = keys[-1]
                cur_chg = en12_m[cur_k]
                past = [en12_m[k] for k in keys[:-1][-60:]]
                en_pct = sum(1 for x in past if x < cur_chg) / len(past)
                rules.append(ScorecardRule(
                    id="cn_energy_shock", label="能源成本冲击（指数 12 月变化 >80% 滚动分位）",
                    current=f"能源指数 12 月 {cur_chg:+.1%}（{en_pct:.0%} 分位）",
                    detail="能源成本冲击规则（检验 45，生意社能源综合 2011-12+）：急涨 >80% 滚动"
                           "60 月分位 → 上证 12 月中位 −8.0%（n=14，半样本 −2.3%/−7.0% 同向；2021 煤荒"
                           " +105% 后 −18.4% 为极值，2022 俄乌是唯一正例外）；机制：能源 12 月变化 vs "
                           "PPI 同比同期 ρ=+0.89——煤油气是 PPI 的上游源头，与 v28 PPI 动量规则（+2.2pp "
                           "→ 6 月 −2.9%）独立互证。镜像「能源急跌」<20% 分位 → +13.6%（半样本 "
                           "+12.7%/+8.2%，正向确认器不进记分卡）",
                    triggered=(en_pct > 0.8), severity="warn",
                ))

    # ---- v47 研究规则（检验 47 股指期货基差） ----
    # IF 基差 250 日滚动分位 >80% = 升水极端 = 多头拥挤 → 沪深300 12 月
    # −5.0%（n=26，半样本 −3.7%/−8.5% 同向；2018-01 −25.1%、2021-12
    # −21.6% 为极值，2024-09 政策脉冲 +15.5% 是唯一大正例外）。镜像
    # 深贴水 <20% → +14.1%（半样本 +7.7%/+16.1%，正向确认器不进记分卡）。
    if_got = cache.get("CN_IF_CLOSE")
    cs_got = cache.get("CN_CSI300")
    if if_got and cs_got and len(if_got[1]) > 300:
        cs_map = {_as_date(d): v for d, v in zip(*cs_got) if v > 0}
        b_list: list = []
        for d, v in zip(*if_got):
            dd = _as_date(d)
            spot = cs_map.get(dd)
            if spot is not None and spot > 0 and v > 0:
                b_list.append((dd, v / spot - 1))
        b_list.sort()
        if len(b_list) >= 251:
            cur_b = b_list[-1][1]
            past = [b for _, b in b_list[-251:-1]]
            b_pct = sum(1 for x in past if x < cur_b) / len(past)
            rules.append(ScorecardRule(
                id="cn_if_premium", label="IF 升水拥挤（基差 250 日滚动分位 >80%）",
                current=f"IF 基差 {cur_b:+.2%}（{b_pct:.0%} 分位）",
                detail="股指期货基差规则（检验 47，IF 主连 vs 沪深300 2017-01+）：机构端情绪温度计——"
                       "升水/贴水收敛 >80% 滚动分位 = 多头拥挤 → 沪深300 12 月 −5.0%（n=26，半样本 "
                       "−3.7%/−8.5% 同向；2018-01 升水后 −25.1%、2021-12 −21.6%，2024-09 政策脉冲"
                       " +15.5% 唯一大正例外）；镜像深贴水 <20% 分位 = 对冲拥挤/恐慌 → +14.1%"
                       "（半样本 +7.7%/+16.1%，2025-04 谷 4% 分位后 12 月 +27.5%，正向确认器不进"
                       "记分卡）。结构性贴水（分红 5-7 月 + 套保空头）已由滚动分位消化；主连换月"
                       "跳价在日频有噪声，分位月末采样稳健",
                triggered=(b_pct > 0.8), severity="warn",
            ))

    # ---- v62 研究规则（检验 62 盈利分解） ----
    # 隐含盈利 E = 上证 ÷ PE，盈利 12 月动量 >+20% = 盈利顶 → 上证 12 月
    # −17.1%（n=37，正比例仅 19%；半样本 −17.8%/−11.6% 同向；episode 3 大段
    # 全负：2007-08→2008-07 −53.1%、2010-04→2011-07 −16.8%、2021-08→2022-02
    # −11.6%，35/37 月在负段，唯一大正例外 2008-12 危机底 +80%）。
    # 机制：市场为峰值盈利定价（P = E×PE，盈利强动量后估值往往已在高位）；
    # 与 v23/v44/v60 同族「过热即反向」。镜像双杀象限（盈↓估↓）→ +6.7%
    # 正比例 75%（正向确认器不进记分卡）。
    ep_sh = _month_map(cache, "CN_SHCOMP")
    ep_pe = _month_map(cache, "CN_SHCOMP_PE")
    ep_keys = sorted(k for k in ep_sh if k in ep_pe and ep_pe[k] > 0)
    if len(ep_keys) >= 13:
        (ly, lm), (py, pm_) = ep_keys[-1], ep_keys[-13]
        e_now = ep_sh[ep_keys[-1]] / ep_pe[ep_keys[-1]]
        e_prev = ep_sh[ep_keys[-13]] / ep_pe[ep_keys[-13]]
        e_chg = e_now / e_prev - 1
        rules.append(ScorecardRule(
            id="cn_earnings_peak", label="盈利顶（隐含盈利 12 月动量 >+20%）",
            current=f"盈利指数 12 月动量 {e_chg:+.1%}（{ly}-{lm:02d}）",
            detail="盈利顶规则（检验 62，上证÷PE 反推隐含盈利，2005-04+ 260 月）：盈利 12 月动量"
                   " >+20% = 峰值盈利已定价 → 上证 12 月 −17.1%（n=37，正比例仅 19%；半样本"
                   " −17.8%/−11.6% 同向；episode 3 大段全负——2007-08 双击顶后 −53.1%、"
                   "2010-11 盈利牛顶 −16.8%、2021-08 盈利顶 −11.6%，35/37 月在负段，唯一大正"
                   "例外 2008-12 危机底 +80%）；双击/双杀矩阵：双击 −9.1% < 盈利牛 −2.3% <"
                   " 估值牛 +3.5% < 双杀 +6.7%（正比例 75%，10/13 episode 为正，正向确认器"
                   "不进记分卡）——A 股年度尺度均值回归极强；盈利 vs PPI +0.32 / 工业增加值"
                   " +0.33 / 用电 +0.29 = 量价各半的函数",
            triggered=(e_chg > 0.2), severity="warn",
        ))

    # ---- v66 研究规则（检验 66 实体过热指数·大反向元验证） ----
    # 6 成分（PMI−50/工业/社零/用电/PPI/出口）滚动 60 月 z 合成 >0 = 实体温热
    # → 上证 12 月 −8.0%（n=56，正比例 25%；半样本 −12.7%/−5.4% 同向 n=20/36；
    # 温冷 −1~0σ 甜区 +7.4%/68% 两半样本同向）。滚动 z 消除了单指标体制下移
    # （v63/v64/v65 水平带锁定的病因），是首个跨体制稳健的实体温度计。
    # 与盈利动量 ρ=−0.03、M1 +0.07 正交 = 独立信息轨。镜像滞胀象限
    # （实体热·货币冻 → −11.2%，n=12 正比例 0%）。
    _oh_defs = (
        ("PMI", "CN_PMI_MANUFACTURING", 50.0),
        ("工业", "CN_IP_YOY", 0.0),
        ("社零", "CN_RETAIL_YOY", 0.0),
        ("用电", "CN_ELECTRICITY_YOY", 0.0),
        ("PPI", "CN_PPI_YOY", 0.0),
        ("出口", "CN_EXPORTS_YOY_USD", 0.0),
    )
    _oh_series: dict[str, dict[tuple[int, int], float]] = {}
    for _nm, _code, _off in _oh_defs:
        _m = _month_map(cache, _code)
        if len(_m) >= 36:
            _oh_series[_nm] = {k: v - _off for k, v in _m.items()}
    if len(_oh_series) >= 4:
        _oh_keys = sorted(set().union(*[set(s) for s in _oh_series.values()]))
        _heat_last: float | None = None
        _heat_key_last: tuple[int, int] | None = None
        _oh_n_last = 0
        for _k in _oh_keys:
            # 每成分取 ≤k 的最近 60 个值近似滚动窗（月度序列无缺格时等价）
            _zs: list[float] = []
            for _nm, _s in _oh_series.items():
                if _k not in _s:
                    continue
                _hist = [v for kk, v in _s.items() if kk <= _k][-60:]
                if len(_hist) >= 36:
                    _mu = sum(_hist) / len(_hist)
                    _sd = (sum((x - _mu) ** 2 for x in _hist) / len(_hist)) ** 0.5
                    if _sd > 1e-9:
                        _zs.append((_s[_k] - _mu) / _sd)
            if len(_zs) >= 4:
                _h = sum(_zs) / len(_zs)
                _heat_last, _heat_key_last = _h, _k
                _oh_n_last = len(_zs)
        if _heat_last is not None and _heat_key_last is not None:
            rules.append(ScorecardRule(
                id="cn_real_overheat", label="实体过热（6 成分温度计 z > 0）",
                current=f"过热指数 {_heat_last:+.2f}σ（{_heat_key_last[0]}-{_heat_key_last[1]:02d}，"
                        f"{_oh_n_last} 成分在册）",
                detail="实体过热规则（检验 66 大反向元验证，PMI−50/工业/社零/用电/PPI/出口 滚动"
                       " 60 月 z 合成，2008+ 197 月）：合成 >0 = 实体温热 → 上证 12 月 −8.0%"
                       "（n=56，正比例 25%；半样本 −12.7%/−5.4% 同向 n=20/36；v44 PMI/v62 盈利顶/"
                       "v64 消费/v65 GDP 四次独立发现的统一形态——实体热 = 股市前瞻冷）。滚动 z"
                       " 消除体制下移（v63/v64/v65 水平带锁定病因）= 首个跨体制稳健实体温度计；"
                       "温冷 −1~0σ 甜区 +7.4%/68% 两半样本同向（正向确认不进记分卡）；深冷 <-1σ"
                       " 半样本翻转（前 −1.6%/后 +20.5%）不立买点。滞胀象限：实体热·货币冻 →"
                       " −11.2%（n=12 正比例 0%）；与盈利动量 ρ=−0.03、M1 +0.07 正交 = 独立轨。",
                triggered=(_heat_last > 0), severity="warn",
            ))

    # ---- v73 研究规则（检验 73 进口内需·极高分位风险侧，记分卡第 40 条） ----
    # 进口同比（美元计价 1996+ 369 月）expanding 分位 >80% = 内需外购腿量价双热顶
    # → 上证 12 月 −6.1%（n=41，正比例仅 20%；半样本 −6.8%/25% 与 −7.8%/11%
    # 两半同向；4 段 episode 3 段兑现——2003 段尾后 −6.5%、2004 段 −29.9%、
    # 2021 段 −7.8%，唯 2010 复苏段 +6.2% 反例）。进口 vs PPI 领先 3 月
    # ρ=+0.69 = 量先于价；vs 能源 12 月动量 ρ=+0.72（名义值含大宗价格
    # 成分，expanding 分位口径自动扣除水平通胀）。出口动量中性（v28）、
    # 进口−出口剪刀差 era 锁定，皆不立信号。
    _imp_m = _month_map(cache, "CN_IMPORTS_YOY_USD")
    if len(_imp_m) >= 60:
        _imp_keys = sorted(_imp_m)
        _imp_pct: float | None = None
        _imp_last_k: tuple[int, int] | None = None
        _imp_last_v = 0.0
        for _i, _k in enumerate(_imp_keys):
            if _i < 59:
                continue
            _v = _imp_m[_k]
            _c = sum(1 for _j in _imp_keys[: _i + 1] if _imp_m[_j] <= _v)
            _imp_pct, _imp_last_k, _imp_last_v = _c / (_i + 1), _k, _v
        if _imp_pct is not None and _imp_last_k is not None:
            rules.append(ScorecardRule(
                id="cn_imports_extreme", label="进口过热（expanding 分位 >80%）",
                current=f"进口同比 {_imp_last_v:+.1f}%（{_imp_last_k[0]}-{_imp_last_k[1]:02d}，"
                        f"expanding {_imp_pct:.0%} 分位）",
                detail="进口过热规则（检验 73，美元计价 1996+ 369 月）：expanding 分位 >80% → 上证"
                       " 12 月 −6.1%（n=41，正比例仅 20%；半样本 −6.8%/25% 与 −7.8%/11% 两半同向；"
                       "4 段 episode 3 段兑现——2003 段尾后 −6.5%、2004 段 −29.9%、2021 段 −7.8%，唯"
                       " 2010 复苏段 +6.2% 反例）。机制：进口是内需的外购腿 + 大宗通道（vs 能源 12 月"
                       "动量 ρ=+0.72、vs PPI 领先 3 月 ρ=+0.69 = 量先于价），极高分位 = 量价双热顶。"
                       "出口动量中性（v28）、进口−出口剪刀差 era 锁定，皆不立信号。",
                triggered=(_imp_pct > 0.8), severity="warn",
            ))

    if not rules:
        return None
    red = sum(1 for r in rules if r.triggered)
    level = "高" if red >= 4 else ("中" if red >= 2 else "低")
    headline = {
        "高": "多重衰退信号共振，宏观环境明显承压，宜防御为主。",
        "中": "部分预警触发，宏观面处于再定价阶段，控制组合对单一情景的暴露。",
        "低": "经典衰退规则大多安静，宏观环境对风险资产中性。",
    }[level]
    # v24 元验证 2.0：8 条 1978+ 长史口径（剔 core_cpi——触发月衰退率 29% vs 基准 22%，
    # 滞胀期假红稀释梯度；剔除后 ≥4 → 66% vs 15%，整条梯度更陡）
    long_ids = {
        "curve_2s10s", "quality_spread", "infl_expectations",
        "mfg_hours", "real_wage", "mortgage_shock", "cc_delinq_rise", "us_ism",
    }
    long_avail = [r for r in rules if r.id in long_ids]
    if long_avail:
        long_red = sum(1 for r in long_avail if r.triggered)
        tier = "91% 共振档" if long_red >= 6 else (
            "66% 档" if long_red >= 4 else ("48% 档" if long_red >= 3 else "26% 档以下")
        )
        headline += f"（v24 元验证：长史 8 条口径 {long_red}/{len(long_avail)} 红 → 12 月衰退 {tier}；≥6 红为共振）"
    return Scorecard(red=red, total=len(rules), level=level, headline=headline, rules=rules)


# ---------------------------------------------------------------------------
# Cross-asset ratios
# ---------------------------------------------------------------------------

def _ratio_note(hi: str, lo: str, pct: float | None) -> str | None:
    if pct is None:
        return None
    if pct >= 0.8:
        return hi
    if pct <= 0.2:
        return lo
    return "处于近 5 年中位区间"


def _ratios(cache: _SeriesCache) -> list[RatioRow]:
    out: list[RatioRow] = []

    def month_ratio(a: str, b: str, rid: str, label: str, unit: str, hi: str, lo: str,
                    diff: bool = False) -> None:
        ma, mb = _month_map(cache, a), _month_map(cache, b)
        keys = sorted(set(ma) & set(mb))[-60:]  # ~5y of months
        if len(keys) < 12:
            return
        try:
            series = [(ma[k] - mb[k]) if diff else (ma[k] / mb[k]) for k in keys]
        except ZeroDivisionError:
            return
        if not series or series[-1] in (float("inf"), float("-inf")):
            return
        pct = stats.percentile_rank(series)
        out.append(RatioRow(
            id=rid, label=label, latest=round(series[-1], 4), unit=unit,
            percentile_5y=round(pct * 100, 1) if pct is not None else None,
            note=_ratio_note(hi, lo, pct),
        ))

    month_ratio(
        "IMF_COPPER", "IMF_GOLD", "copper_gold", "铜金比", "",
        "铜相对黄金走强：工业需求预期改善、风险偏好回升",
        "铜相对黄金偏弱：避险情绪或工业需求疲软主导",
    )
    month_ratio(
        "WTI", "IMF_GOLD", "oil_gold", "油金比", "",
        "能源相对黄金走强：增长与通胀预期上行",
        "能源相对黄金偏弱：需求疲软或避险主导",
    )
    month_ratio(
        "DGS10", "DE_10Y", "us_de_10y", "美德 10Y 利差", "pp",
        "利差走阔利多美元、利空欧元区风险资产",
        "利差收敛支撑欧元",
        diff=True,
    )

    # 中美 10Y 利差 uses the richer daily alignment
    dates, cols = _aligned(cache, "CN_GOV_YIELD_10Y", "DGS10")
    if len(dates) >= 120:
        series = [a - b for a, b in zip(cols["CN_GOV_YIELD_10Y"], cols["DGS10"])][-1300:]
        pct = stats.percentile_rank(series)
        out.append(RatioRow(
            id="cn_us_10y", label="中美 10Y 利差", latest=round(series[-1], 2), unit="pp",
            percentile_5y=round(pct * 100, 1) if pct is not None else None,
            note=_ratio_note(
                "利差处于高位：资本流入压力小、货币宽松空间大",
                "利差处于低位（倒挂深）：人民币承压、制约国内宽松",
                pct,
            ),
        ))
    return out


# ---------------------------------------------------------------------------
# Narrative (v2: per-domain analyst paragraphs)
# ---------------------------------------------------------------------------

def _narrative(cache: _SeriesCache, movers_up: list[Mover], movers_down: list[Mover],
               signals: list[Signal], scorecard: Scorecard | None) -> list[str]:
    """Template-based 中文简报 — per-domain analyst prose from the numbers."""

    def _moved(m: Mover) -> str:
        pct = f"{m.pct_5d:+.1f}%" if m.pct_5d is not None else (
            f"{m.chg_5d:+.2f}" if m.chg_5d is not None else "—"
        )
        return f"{m.label}（5日 {pct}）"

    def v(code: str) -> list[float]:
        return cache.values(code)

    paras: list[str] = []
    up = "、".join(_moved(m) for m in movers_up[:3])
    down = "、".join(_moved(m) for m in movers_down[:3])
    focus = []
    if up:
        focus.append(f"近一周领涨：{up}")
    if down:
        focus.append(f"领跌：{down}")
    paras.append(
        f"【市场焦点】{'；'.join(focus)}。变动幅度以标准差标准化，可跨资产比较。"
        if focus else "【市场焦点】近期各关键序列变动有限，市场处于均衡状态。"
    )

    # 【利率与曲线】
    bits: list[str] = []
    s2 = v("US_2Y10Y_SPREAD")
    if len(s2) > 60:
        inv_days = sum(1 for x in s2[-252:] if x < 0)
        tail = f"，近一年 {inv_days} 个交易日倒挂" if inv_days else ""
        bits.append(f"2Y-10Y 利差 {s2[-1]:+.2f}pp{tail}")
    dfii = v("DFII10") or v("US_10Y_REAL")
    if dfii:
        stance = "，处于限制性水平" if dfii[-1] > 2 else ("，实际融资成本为负" if dfii[-1] < 0 else "")
        bits.append(f"10Y 实际利率 {dfii[-1]:.2f}%{stance}")
    if bits:
        paras.append("【利率与曲线】" + "；".join(bits) + "。")

    # 【通胀】
    bits = []
    yoy = stats.yoy_from_index(v("CPILFESL"))
    if yoy is not None:
        bits.append(f"美国核心CPI同比 {yoy:.1f}%{'，高于目标' if yoy > 2.5 else '，向目标回落'}")
    be = v("T10YIE")
    if be:
        bits.append(f"10年盈亏平衡通胀 {be[-1]:.1f}%")
    cn_cpi, cn_ppi = v("CN_CPI_YOY"), v("CN_PPI_YOY")
    if cn_cpi:
        bits.append(f"中国CPI {cn_cpi[-1]:.1f}%")
    if cn_ppi:
        bits.append(f"PPI {cn_ppi[-1]:.1f}%")
    if bits:
        paras.append("【通胀】" + "；".join(bits) + "。")

    # 【中国】
    bits = []
    pmi = v("CN_PMI_MANUFACTURING")
    if pmi:
        drift = stats.slope(pmi, 6)
        arrow = "回升" if (drift or 0) > 0 else "回落"
        bits.append(f"制造业PMI {pmi[-1]:.1f}（{'扩张' if pmi[-1] >= 50 else '收缩'}，近月{arrow}）")
    m2 = v("CN_M2_YOY")
    if m2:
        bits.append(f"M2同比 {m2[-1]:.1f}%")
    sh = v("CN_SHIBOR_1M")
    if len(sh) > 252:
        med = stats.mean(sh[-252:])
        if med:
            bits.append(f"SHIBOR 1M {sh[-1]:.2f}%（较一年均值偏离 {(sh[-1] - med) / med * 100:+.0f}%）")
    if bits:
        paras.append("【中国】" + "；".join(bits) + "。")

    # 【风险情绪】
    bits = []
    vix = v("VIX")
    if vix:
        p = stats.percentile_rank(vix[-2600:])
        tail = f"（历史 {p * 100:.0f}% 分位）" if p is not None else ""
        bits.append(f"VIX {vix[-1]:.1f}{tail}")
    hy = v("HY_OAS")
    if hy:
        bits.append(f"高收益利差 {hy[-1]:.0f}pp")
    spx = v("US_SPX")
    gap = stats.sma_gap_pct(spx, 200) if len(spx) > 210 else None
    if gap is not None:
        bits.append(f"标普500较200日线 {gap:+.1f}%")
    if bits:
        paras.append("【风险情绪】" + "；".join(bits) + "。")

    # 【商品与汇率】
    bits = []
    wti = v("WTI") or v("BRENT")
    if wti:
        bits.append(f"WTI {wti[-1]:.0f}美元/桶")
    gold = v("IMF_GOLD")
    if gold:
        bits.append(f"黄金 {gold[-1]:.0f}美元/盎司")
    cny = v("USDCNY")
    if cny:
        bits.append(f"美元/人民币 {cny[-1]:.2f}")
    if bits:
        paras.append("【商品与汇率】" + "；".join(bits) + "。")

    # 【综合判断】
    n_critical = sum(1 for s in signals if s.severity == "critical")
    n_warn = sum(1 for s in signals if s.severity == "warn")
    if scorecard:
        paras.append(
            f"【综合判断】衰退记分卡 {scorecard.red}/{scorecard.total} 项触发"
            f"（风险等级：{scorecard.level}），另有危险级信号 {n_critical} 个、预警级 {n_warn} 个。"
            f"{scorecard.headline}"
        )
    elif n_critical or n_warn:
        paras.append(
            f"【综合判断】记分卡数据不足；当前危险级信号 {n_critical} 个、预警级 {n_warn} 个，"
            "详见信号面板。"
        )
    else:
        paras.append("【综合判断】收益率曲线、通胀动能与风险偏好未见明显失衡，宏观环境对风险资产中性偏友好。")
    return paras


def _data_notes(cache: _SeriesCache) -> list[str]:
    notes = []
    for code in ("DGS10", "US_SPX", "CN_CPI_YOY", "USDCNY"):
        d = cache.stale_days(code)
        if d is not None and d > 7:
            notes.append(f"{cache.label(code)} 已 {d} 天未更新")
    return notes


def build_insights(session: Session) -> InsightsPayload:
    cache = _SeriesCache(session)
    movers_up, movers_down = _movers(cache)
    thermo = _thermometer(cache)
    signals = _signals(cache)
    scorecard = _scorecard(cache)
    narrative = _narrative(cache, movers_up, movers_down, signals, scorecard)
    spx_full = load_spx_full(session)
    dgs10_full = load_full_series(session, ["DGS10"])
    regime = build_regime_state(
        spx=spx_full,
        vix=load_full_series(session, ["VIX", "^VIX"]),
        hy=load_full_series(session, ["HY_OAS"]),
        bei=load_full_series(session, ["T10YIE"]),
        dgs10=dgs10_full,
    )
    if regime is not None:
        line = f"【市场状态】当前宏观状态判定为「{regime.label}」"
        if regime.score is not None:
            line += f"，风险偏好指数 {regime.score:.0f}/100"
        if regime.since:
            line += f"，自 {regime.since} 起维持该状态"
        narrative.insert(0, line + f"。{regime.description}")
    ml_block = _ml_block(session, spx_full, dgs10_full, regime)
    if ml_block is not None and ml_block.hmm is not None:
        hmm = ml_block.hmm
        line = f"【统计状态】HMM 隐状态模型（{hmm.n_obs} 个交易日样本）判定当前为「{hmm.current_label}」态"
        top = max(hmm.probs) if hmm.probs else None
        if top is not None:
            line += f"（概率 {top * 100:.0f}%）"
        if hmm.rule_agreement is not None:
            line += f"，与规则模型近 24 个月月度一致率 {hmm.rule_agreement * 100:.0f}%"
        narrative.insert(1, line + "。模型为全样本估计，用于解释结构而非择时信号。")
    if ml_block is not None and ml_block.recession is not None:
        rm = ml_block.recession
        line = (
            f"【衰退概率】walk-forward 分类模型（{rm.n_obs} 个月样本，样本外 AUC "
            f"逻辑回归 {rm.auc_logit:.2f}/梯度提升 {rm.auc_gbm:.2f}）判定未来 12 个月衰退概率 "
            f"{rm.current_prob * 100:.0f}%"
        )
        if rm.sahm is not None:
            line += f"；Sahm 规则值 {rm.sahm:.2f}（触发线 0.50）"
        narrative.insert(2, line + "。样本外概率史不含前视：每次预测只用到期为止的数据。")
    return InsightsPayload(
        as_of=datetime.now(UTC),
        narrative=narrative,
        movers_up=movers_up,
        movers_down=movers_down,
        thermometer=thermo,
        signals=signals,
        charts=_charts(cache),
        correlation=_correlation(cache),
        scorecard=scorecard,
        ratios=_ratios(cache),
        regime=regime,
        ml=ml_block,
        data_notes=_data_notes(cache),
    )


def _ml_block(session: Session, spx_full, dgs10_full, regime):
    """统计学习层：HMM 状态 + PCA 吸收比 + 衰退概率分类；软依赖失败时逐项降级。"""
    import logging

    from app.schemas.insights import HMMOut, HMMStateRow, ImportanceRow, MLBlock, PCAOut, ProbPoint, RecessionOut

    from app.analysis.models import build_hmm, build_pca
    from app.analysis.recession import build_recession_model

    logger = logging.getLogger(__name__)
    try:
        hmm = build_hmm(spx_full, dgs10_full)
    except Exception as exc:  # noqa: BLE001 — ML 层故障不拖垮智库
        logger.warning("HMM build failed: %s", exc)
        hmm = None
    try:
        pca = build_pca(session, spx_full)
    except Exception as exc:  # noqa: BLE001
        logger.warning("PCA build failed: %s", exc)
        pca = None
    try:
        rec_model = build_recession_model(session)
    except Exception as exc:  # noqa: BLE001
        logger.warning("recession model build failed: %s", exc)
        rec_model = None
    if hmm is None and pca is None and rec_model is None:
        return None

    hmm_out = None
    if hmm is not None:
        # 与规则模型对照：月度"是否压力态"二分类一致率
        agreement = None
        if regime is not None and regime.history:
            rule_stress = {m.month: m.regime in (CRISIS, STAGFLATION) for m in regime.history}
            pairs = [
                (rule_stress[m], s)
                for m, s in zip(hmm.months, hmm.month_stress)
                if m in rule_stress
            ]
            if pairs:
                agreement = sum(1 for a, b in pairs if a == b) / len(pairs)
        argmax_state = max(range(len(hmm.probs)), key=lambda i: hmm.probs[i]) if hmm.probs else None
        current_label = None
        if argmax_state is not None:
            current_label = next(
                (r["label"] for r in hmm.states if r["state"] == argmax_state), None
            )
        hmm_out = HMMOut(
            n_obs=hmm.n_obs,
            sample_start=hmm.start,
            sample_end=hmm.end,
            current_label=current_label,
            probs=hmm.probs,
            states=[
                HMMStateRow(
                    state=r["state"], label=r["label"], days=r["days"], share=r["share"],
                    vol20=r["vol20"], fwd20_mean=r["fwd20_mean"], fwd20_hit=r["fwd20_hit"],
                    duration=r["duration"],
                )
                for r in hmm.states
            ],
            transition=hmm.transition,
            rule_agreement=agreement,
            note="GaussianHMM 4 状态，特征=[收益,20日已实现波动,10Y利率日变动,距一年高点回撤]，按状态波动自动赋标签。",
        )

    pca_out = None
    if pca is not None:
        pca_out = PCAOut(
            absorption=pca.absorption,
            absorption_avg=pca.absorption_avg,
            absorption_max=pca.absorption_max,
            n_assets=pca.n_assets,
            note=f"主要资产 {pca.n_assets} 项 120 日相关矩阵第一特征值占比；>0.5 表示单因子主导、分散化失效。",
        )

    rec_out = None
    if rec_model is not None:
        rec_out = RecessionOut(
            n_obs=rec_model.n_obs,
            start=rec_model.start,
            end=rec_model.end,
            n_recessions=rec_model.n_recessions,
            auc_logit=rec_model.auc_logit,
            auc_gbm=rec_model.auc_gbm,
            brier=rec_model.brier,
            current_prob=rec_model.current_prob,
            prob_history=[
                ProbPoint(month=p["month"], p=p["p"], rec=p["rec"])
                for p in rec_model.prob_history
            ],
            importances=[
                ImportanceRow(feature=r["feature"], label=r["label"], weight=r["weight"])
                for r in rec_model.importances
            ],
            sahm=rec_model.sahm,
            note=rec_model.note,
        )
    return MLBlock(hmm=hmm_out, pca=pca_out, recession=rec_out)


# ---------------------------------------------------------------------------
# Insights TTL 缓存：全量计算实测 15~30s（世纪回填后），冷启动会撞前端
# 30s axios 超时。10 分钟 TTL + stale-while-revalidate（过期先回旧值、
# 后台线程刷新）+ 启动预热，保证 API 永远秒回。
# ---------------------------------------------------------------------------
_INSIGHTS_TTL_SECONDS = 600
_insights_lock = threading.Lock()
_insights_cache: tuple[float, InsightsPayload] | None = None
_insights_refreshing = False
_insights_refresh_done = threading.Event()


def _refresh_insights_background() -> None:
    """后台重算并回填缓存（自开 session）。"""
    global _insights_cache, _insights_refreshing
    from app.db import get_session_factory

    _insights_refresh_done.clear()
    try:
        with get_session_factory()() as s:
            payload = build_insights(s)
        with _insights_lock:
            _insights_cache = (time.time() + _INSIGHTS_TTL_SECONDS, payload)
    except Exception:  # noqa: BLE001 — 刷新失败保留旧缓存，下次再试
        import logging

        logging.getLogger(__name__).warning("insights 后台刷新失败", exc_info=True)
    finally:
        _insights_refresh_done.set()
        with _insights_lock:
            _insights_refreshing = False


def get_insights_cached(session: Session) -> InsightsPayload:
    global _insights_cache, _insights_refreshing
    with _insights_lock:
        if _insights_cache is not None:
            expires, payload = _insights_cache
            if expires > time.time():
                return payload  # 新鲜
            if _insights_refreshing:
                return payload  # 旧值兜底，刷新已在路上
            _insights_refreshing = True
            threading.Thread(target=_refresh_insights_background, daemon=True).start()
            return payload  # stale-while-revalidate：先回旧值
        if _insights_refreshing:
            waiting = True  # 预热在途：锁外等它，不再并发重算
        else:
            _insights_refreshing = True
            threading.Thread(target=_refresh_insights_background, daemon=True).start()
            waiting = True
    if waiting:
        _insights_refresh_done.wait(timeout=180)
        with _insights_lock:
            if _insights_cache is not None:
                return _insights_cache[1]
    payload = build_insights(session)  # 兜底：刷新失败/超时，自己算
    with _insights_lock:
        _insights_cache = (time.time() + _INSIGHTS_TTL_SECONDS, payload)
    return payload


def warm_insights_cache() -> None:
    """进程启动预热（后台线程调用，自开 session）。"""
    from app.db import get_session_factory

    try:
        with get_session_factory()() as s:
            get_insights_cached(s)
    except Exception:  # noqa: BLE001 — 预热失败不影响启动，首个请求会再算
        import logging

        logging.getLogger(__name__).warning("insights 预热失败", exc_info=True)
