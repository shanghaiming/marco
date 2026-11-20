"""Macro regime model — classifies the daily market state and backtests it.

Model philosophy (validated on 2016-2026 daily history in dev.db, see
docs/macro-mental-model.md):

* Direction signals are weak, volatility signals are strong. Curve
  inversion / 200dma breaks / high VIX did NOT predict negative forward
  returns in sample, but reliably flagged larger forward vol & drawdowns.
  So the backtest reports forward vol and max-drawdown, not just means.
* Regime labels are analyst-readable, not black-box: a small hierarchy of
  transparent thresholds on trailing percentiles (never full-sample stats,
  so no lookahead).
* Correlation sign flips are the live regime detector: stock-bond 60d corr
  turned positive through the 2021-08→2022-08 inflation regime and negative
  again after; gold-real-rate 24m corr broke from negative to positive in
  2022-06 (central-bank gold-buying era). Both are surfaced as features.

Rules (daily, evaluated top-down):
    危机/高压   VIX or HY-OAS trailing 3y percentile > 0.85
    滞胀       盈亏平衡通胀 > 2.5% 且 标普 < 200 日均线
    增长担忧    标普 < 200 日均线（通胀不高）
    通胀过热    盈亏平衡通胀 > 2.5%（标普仍在均线上）
    金发姑娘    其余：风险偏好正常、通胀温和

A risk-appetite score (0-100) blends inverted VIX/HY percentiles with the
200dma gap. Everything degrades gracefully on missing inputs; with no equity
series there is nothing to classify → None.
"""
from __future__ import annotations

from bisect import bisect_right
from datetime import date, datetime

from app.schemas.insights import (
    RegimeFeature,
    RegimeMonth,
    RegimeState,
    RegimeStat,
)

# --- constants (thresholds cite the validation battery) ----------------------
PCT_WINDOW = 756          # ~3y trailing percentile window
PCT_MIN_OBS = 120         # need this many obs before percentile rules arm
MA_WINDOW = 200           # equity trend filter
STRESS_VIX_PCT = 0.85     # VIX 3y percentile above this → stress
STRESS_HY_PCT = 0.85      # HY OAS percentile (validated: >80% pct → higher fwd vol)
BEI_HOT = 2.5             # 10y breakeven above this = hot inflation
CORR_WINDOW = 60          # stock-bond rolling correlation window
WARMUP = 252              # skip the first trading year
MIN_SPX = 260             # below this many obs the model refuses to run

CRISIS = "危机/高压"
STAGFLATION = "滞胀"
GROWTH_SCARE = "增长担忧"
INFLATION = "通胀过热"
GOLDILOCKS = "金发姑娘"

_DESCRIPTIONS: dict[str, str] = {
    CRISIS: "恐慌指标处于历史高位：波动放大、信用定价恶化。历史上该状态下前瞻波动与回撤最大，但均值回归也最快。",
    STAGFLATION: "通胀预期偏高而股市已走弱：最不舒服的组合，股债同时承压，现金与商品相对占优。",
    GROWTH_SCARE: "股市跌破长期趋势但通胀不高：典型的增长担忧，债券对冲有效（股债相关为负）。",
    INFLATION: "通胀预期偏高、股市仍在趋势上：折现率主导，成长股/债券/黄金承压，实物资产与高息资产占优。",
    GOLDILOCKS: "风险偏好正常、通胀温和：教科书式顺境，股债经典配置有效的状态。",
}

Series = tuple[list[datetime], list[float]]


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 3:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    vx = sum((a - mx) ** 2 for a in xs)
    vy = sum((b - my) ** 2 for b in ys)
    if vx == 0 or vy == 0:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / (vx * vy) ** 0.5


def _pct_rank(vals: list[float], i: int) -> float | None:
    """Trailing percentile of vals[i] within the last PCT_WINDOW obs."""
    if i < PCT_MIN_OBS:
        return None
    ref = vals[max(0, i - PCT_WINDOW) : i + 1]
    x = vals[i]
    return sum(1 for v in ref if v <= x) / len(ref)


def _ma200(vals: list[float], i: int) -> float | None:
    if i < MA_WINDOW:
        return None
    return sum(vals[i - MA_WINDOW : i]) / MA_WINDOW


def _fwd(vals: list[float], i: int, h: int) -> float | None:
    if i + h >= len(vals):
        return None
    return vals[i + h] / vals[i] - 1 if vals[i] else None


def _fwd_maxdd(vals: list[float], i: int, h: int) -> float | None:
    if i + h >= len(vals):
        return None
    peak, mdd = vals[i], 0.0
    for k in range(i, i + h + 1):
        if vals[k] > peak:
            peak = vals[k]
        dd = vals[k] / peak - 1 if peak else 0.0
        if dd < mdd:
            mdd = dd
    return mdd


def _val_map(s: Series | None) -> dict[str, float]:
    if not s:
        return {}
    return {d.date().isoformat(): v for d, v in zip(s[0], s[1])}


def _near_lookup(
    keys: list[str], vals: list[float], key: str, tol_days: int = 7
) -> tuple[int, float] | None:
    """Latest observation at or before ``key`` (within tol_days) — slow series
    like HY OAS often lag the equity calendar by a day or two."""
    i = bisect_right(keys, key) - 1
    if i < 0:
        return None
    d0 = date.fromisoformat(keys[i])
    d1 = date.fromisoformat(key)
    return (i, vals[i]) if (d1 - d0).days <= tol_days else None


def _stock_bond_corr(
    keys: list[str], spx_v: list[float], d10_m: dict[str, float], i: int
) -> float | None:
    xs, ys = [], []
    for k in range(max(1, i - CORR_WINDOW + 1), i + 1):
        y, y0 = d10_m.get(keys[k]), d10_m.get(keys[k - 1])
        if y is None or y0 is None or not spx_v[k - 1]:
            continue
        xs.append(spx_v[k] / spx_v[k - 1] - 1)
        ys.append(y - y0)
    return _pearson(xs, ys) if len(xs) >= 20 else None


def build_regime_state(
    spx: Series | None,
    vix: Series | None,
    hy: Series | None,
    bei: Series | None,
    dgs10: Series | None,
) -> RegimeState | None:
    """Classify the current macro regime and backtest it walk-forward.

    All inputs are ascending ``(dates, values)`` tuples (engine cache format);
    missing inputs simply disable the rules that need them. Returns None when
    the equity series is absent or too short to support a 200dma.
    """
    if not spx or len(spx[1]) < MIN_SPX:
        return None

    spx_d, spx_v = spx
    keys = [d.date().isoformat() for d in spx_d]
    d10_m = _val_map(dgs10)

    def _arrays(s: Series | None) -> tuple[list[str], list[float]]:
        if not s:
            return [], []
        return [d.date().isoformat() for d in s[0]], s[1]

    vix_k, vix_v = _arrays(vix)
    hy_k, hy_v = _arrays(hy)
    bei_k, bei_v = _arrays(bei)

    def _last(ks: list[str], vs: list[float], key: str) -> float | None:
        got = _near_lookup(ks, vs, key)
        return got[1] if got else None

    def _last_pct(ks: list[str], vs: list[float], key: str) -> float | None:
        got = _near_lookup(ks, vs, key)
        return _pct_rank(vs, got[0]) if got else None

    # Per-day classification (regime label + score), walk-forward.
    labels: list[str | None] = [None] * len(spx_v)
    scores: list[float | None] = [None] * len(spx_v)
    for i in range(WARMUP, len(spx_v)):
        k = keys[i]
        ma = _ma200(spx_v, i)
        if ma is None or not ma:
            continue
        below_ma = spx_v[i] < ma
        trend_gap = spx_v[i] / ma - 1
        bei_val = _last(bei_k, bei_v, k) if bei else None
        hot = bei_val is not None and bei_val > BEI_HOT

        vix_p = _last_pct(vix_k, vix_v, k) if vix else None
        hy_p = _last_pct(hy_k, hy_v, k) if hy else None
        stress = (vix_p is not None and vix_p > STRESS_VIX_PCT) or (
            hy_p is not None and hy_p > STRESS_HY_PCT
        )

        if stress:
            label = CRISIS
        elif hot and below_ma:
            label = STAGFLATION
        elif below_ma:
            label = GROWTH_SCARE
        elif hot:
            label = INFLATION
        else:
            label = GOLDILOCKS
        labels[i] = label

        # risk appetite 0-100: inverted VIX/HY percentiles + trend gap
        parts, w = [], 0.0
        if vix_p is not None:
            parts.append((1 - vix_p) * 0.45)
            w += 0.45
        if hy_p is not None:
            parts.append((1 - hy_p) * 0.30)
            w += 0.30
        trend_score = max(0.0, min(1.0, 0.5 + trend_gap * 2.5))
        parts.append(trend_score * 0.25)
        w += 0.25
        scores[i] = round(100 * sum(parts) / w, 1) if w else None

    done = [i for i, lab in enumerate(labels) if lab is not None]
    if not done:
        return None

    # --- backtest: forward SPX stats per regime (no lookahead by design) ---
    buckets: dict[str, dict[str, list[float]]] = {}
    for i in done:
        b = buckets.setdefault(labels[i], {"f20": [], "f60": [], "mdd": []})
        r20, r60, mdd = _fwd(spx_v, i, 20), _fwd(spx_v, i, 60), _fwd_maxdd(spx_v, i, 120)
        if r20 is not None:
            b["f20"].append(r20)
        if r60 is not None:
            b["f60"].append(r60)
        if mdd is not None:
            b["mdd"].append(mdd)

    def _mean(xs: list[float]) -> float | None:
        return round(100 * sum(xs) / len(xs), 2) if xs else None

    def _sd(xs: list[float]) -> float | None:
        if len(xs) < 2:
            return None
        m = sum(xs) / len(xs)
        return round(100 * (sum((x - m) ** 2 for x in xs) / len(xs)) ** 0.5, 2)

    backtest = [
        RegimeStat(
            regime=regime,
            days=len(b["f20"]),
            fwd20_mean_pct=_mean(b["f20"]),
            fwd20_hit=round(100 * sum(1 for x in b["f20"] if x > 0) / len(b["f20"]), 1)
            if b["f20"]
            else None,
            fwd60_mean_pct=_mean(b["f60"]),
            fwd60_vol_pct=_sd(b["f60"]),
            fwd120_maxdd_pct=_mean(b["mdd"]),
        )
        for regime, b in sorted(buckets.items(), key=lambda kv: -len(kv[1]["f20"]))
    ]

    # --- current state: streak, features, monthly history ---
    last = done[-1]
    label = labels[last]
    since_i = last
    for i in reversed(done):
        if labels[i] == label:
            since_i = i
        else:
            break

    k = keys[last]
    ma = _ma200(spx_v, last)
    feats: list[RegimeFeature] = []
    vix_last = _last(vix_k, vix_v, k) if vix else None
    if vix_last is not None:
        p = _last_pct(vix_k, vix_v, k)
        feats.append(RegimeFeature(
            id="vix", label="VIX 恐慌分位",
            value=f"{vix_last:.1f}（{p * 100:.0f}%）" if p is not None else f"{vix_last:.1f}",
            detail=f"3年分位 > {STRESS_VIX_PCT * 100:.0f}% 判定为危机/高压",
        ))
    hy_last = _last(hy_k, hy_v, k) if hy else None
    if hy_last is not None:
        p = _last_pct(hy_k, hy_v, k)
        feats.append(RegimeFeature(
            id="hy", label="高收益利差分位",
            value=f"{hy_last:.2f}pp（{p * 100:.0f}%）" if p is not None else f"{hy_last:.2f}pp",
            detail=f"3年分位 > {STRESS_HY_PCT * 100:.0f}% 判定为危机/高压",
        ))
    if ma:
        feats.append(RegimeFeature(
            id="trend", label="标普 vs 200日线",
            value=f"{(spx_v[last] / ma - 1) * 100:+.1f}%",
            detail="跌破 200 日线 → 增长担忧（滞胀需叠加通胀偏高）",
        ))
    bei_last = _last(bei_k, bei_v, k) if bei else None
    if bei_last is not None:
        feats.append(RegimeFeature(
            id="bei", label="10年盈亏平衡通胀",
            value=f"{bei_last:.2f}%",
            detail=f"> {BEI_HOT:.1f}% 视为通胀过热（油→通胀预期传导 r≈+0.5）",
        ))
    sb = _stock_bond_corr(keys, spx_v, d10_m, last)
    if sb is not None:
        feats.append(RegimeFeature(
            id="sb_corr", label="股债60日相关",
            value=f"{sb:+.2f}",
            detail="转正=通胀/抛售体制（股债对冲失效），转负=增长体制",
        ))

    by_month: dict[str, str] = {}
    for i in done:
        by_month[keys[i][:7]] = labels[i]  # last day of month wins
    history = [RegimeMonth(month=m, regime=r) for m, r in sorted(by_month.items())][-24:]

    return RegimeState(
        label=label,
        score=scores[last],
        as_of=keys[last],
        since=keys[since_i],
        description=_DESCRIPTIONS[label],
        features=feats,
        backtest=backtest,
        history=history,
        n_total=len(done),
    )
