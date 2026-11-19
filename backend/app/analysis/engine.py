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
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis import stats
from app.models import Indicator, SeriesMetadata, TimeSeries
from app.schemas.insights import InsightsPayload, Mover, Signal, ThermometerRow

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
        self._data: dict[str, tuple[list[datetime], list[float]]] = {}

    def get(self, code: str) -> tuple[list[datetime], list[float]] | None:
        if code in self._data:
            return self._data[code] or None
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
        self._data[code] = (dates, values)
        return (dates, values) if values else None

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


def _narrative(cache: _SeriesCache, movers_up: list[Mover], movers_down: list[Mover],
               signals: list[Signal]) -> list[str]:
    """Template-based 中文简报 — analyst-style prose assembled from the numbers."""
    paras: list[str] = []

    def _moved(m: Mover) -> str:
        pct = f"{m.pct_5d:+.1f}%" if m.pct_5d is not None else (
            f"{m.chg_5d:+.2f}" if m.chg_5d is not None else "—"
        )
        return f"{m.label}（5日 {pct}）"

    up = "、".join(_moved(m) for m in movers_up[:3])
    down = "、".join(_moved(m) for m in movers_down[:3])
    focus = []
    if up:
        focus.append(f"近一周领涨：{up}")
    if down:
        focus.append(f"领跌：{down}")
    paras.append(
        f"市场焦点：{'；'.join(focus)}。变动幅度均以标准差标准化，可直接跨资产比较。"
        if focus else "市场焦点：近期各关键序列变动有限，处于均衡状态。"
    )

    heads = [s.title for s in signals if s.severity in ("critical", "warn")]
    if heads:
        paras.append("需要留意的信号：" + "；".join(heads[:5]) + "。")

    n_critical = sum(1 for s in signals if s.severity == "critical")
    n_warn = sum(1 for s in signals if s.severity == "warn")
    if n_critical:
        paras.append("综合判断：出现危险级信号（见信号面板），风险资产波动可能加剧，宜控制仓位并预留对冲。")
    elif n_warn >= 3:
        paras.append("综合判断：多重预警并存，宏观面处于再定价阶段，建议降低组合对单一情景的暴露。")
    elif n_warn > 0:
        paras.append("综合判断：个别领域存在扰动，但整体宏观环境对风险资产中性。")
    else:
        paras.append("综合判断：收益率曲线、通胀动能与风险偏好未见明显失衡，宏观环境对风险资产中性偏友好。")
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
    narrative = _narrative(cache, movers_up, movers_down, signals)
    return InsightsPayload(
        as_of=datetime.now(UTC),
        narrative=narrative,
        movers_up=movers_up,
        movers_down=movers_down,
        thermometer=thermo,
        signals=signals,
        data_notes=_data_notes(cache),
    )
