"""统计学习层：HMM 隐状态识别 + PCA 吸收比。

规则模型（regime.py）用透明阈值给人话标签；这一层让数据自己说话，作为统计对照：

1. GaussianHMM 在 [收益、20日已实现波动、10Y利率日变动(bp)、距一年高点回撤] 四个
   特征上识别 4 个隐状态。状态语义（低波/常态/高波/危机）按各状态平均波动自动
   排序，不人工指定；输出转移矩阵、期望持续期与当日状态概率。
   注意：HMM 为全样本估计，用于解释历史结构，不是无前视的交易信号。

2. PCA 吸收比：主要资产 120 日滚动相关矩阵的第一特征值占比。危机中相关性趋近
   1、第一主因子"吃掉"几乎全部方差 —— 分散化失效的量化指标。

hmmlearn/scikit-learn 为软依赖：未安装或样本不足时对应部分为 None，不影响
其余面板。
"""
from __future__ import annotations

import bisect
import math
from dataclasses import dataclass

import numpy as np
from sqlalchemy.orm import Session

from app.analysis.series import load_full_series

VOL_WINDOW = 20          # 已实现波动窗口
DD_WINDOW = 252          # 回撤参考高点窗口（约一年）
HMM_STATES = 4
HMM_RESTARTS = 3
PCA_WINDOW = 120         # 吸收比滚动窗口
PCA_LOOKBACK = 756       # 吸收比近三年背景统计
MIN_OBS = 1500           # 低于此样本量不建模（约 6 年日频）

# 按平均波动排序后的状态标签
STATE_LABELS = ["低波平静", "常态", "高波紧张", "危机"]
STRESS_LABELS = {"高波紧张", "危机"}


@dataclass(slots=True)
class HMMResult:
    n_obs: int
    start: str
    end: str
    probs: list[float]
    states: list[dict]           # 每状态: label/days/share/vol20/fwd20_mean/fwd20_hit/duration
    transition: list[list[float]]
    months: list[str]            # 近 24 个月（YYYY-MM）
    month_stress: list[bool]     # 对应月份 HMM 是否处于压力态


@dataclass(slots=True)
class PCAResult:
    absorption: float
    absorption_avg: float
    absorption_max: float
    n_assets: int


def _ts(d) -> float:
    return d.timestamp() if hasattr(d, "timestamp") else float(d)


def _near(keys: list[float], vals: list[float], key: float, tol: float = 7.0):
    """keys 升序；返回 <= key 且 |key - k| <= tol 的最后值，否则 None。"""
    i = bisect.bisect_right(keys, key)
    if i == 0 or key - keys[i - 1] > tol:
        return None
    return vals[i - 1]


def _hmm_features(spx, dgs10):
    """构建对齐的特征矩阵；返回 (days, feats, closes) 或 None。"""
    if spx is None or dgs10 is None:
        return None
    s_dates = [_ts(d) for d in spx[0]]
    y_dates = [_ts(d) for d in dgs10[0]]
    if len(spx[1]) < MIN_OBS or len(dgs10[1]) < 10:
        return None
    start_i = int(np.searchsorted(s_dates, y_dates[0]))

    days: list[str] = []
    closes: list[float] = []
    rows: list[list[float]] = []
    for i in range(max(start_i, 1), len(spx[1])):
        p0, p1 = spx[1][i - 1], spx[1][i]
        if p0 <= 0 or p1 <= 0:
            continue
        y1 = _near(y_dates, dgs10[1], s_dates[i])
        y0 = _near(y_dates, dgs10[1], s_dates[i - 1])
        if y1 is None or y0 is None:
            continue
        ret = math.log(p1 / p0)
        window = spx[1][max(0, i - VOL_WINDOW + 1):i + 1]
        rets = np.diff(np.log(window))
        vol = float(rets.std(ddof=1) * math.sqrt(252) * 100) if len(rets) > 2 else 0.0
        hi = max(spx[1][max(0, i - DD_WINDOW + 1):i + 1])
        dd = (p1 / hi - 1.0) * 100.0
        rows.append([ret, vol, (y1 - y0) * 100.0, dd])
        days.append(spx[0][i].strftime("%Y-%m-%d"))
        closes.append(p1)
    if len(rows) < MIN_OBS:
        return None
    return days, np.asarray(rows, dtype=float), np.asarray(closes, dtype=float)


def build_hmm(spx, dgs10) -> HMMResult | None:
    """拟合 GaussianHMM 并产出状态统计；样本不足/依赖缺失返回 None。"""
    try:
        from hmmlearn.hmm import GaussianHMM
    except ImportError:
        return None
    prepared = _hmm_features(spx, dgs10)
    if prepared is None:
        return None
    days, feats, closes = prepared

    mu = feats.mean(axis=0)
    sd = feats.std(axis=0)
    sd[sd == 0] = 1.0
    Z = (feats - mu) / sd

    best = None
    for seed in range(HMM_RESTARTS):
        model = GaussianHMM(
            n_components=HMM_STATES,
            covariance_type="full",
            n_iter=300,
            tol=1e-3,
            random_state=7 + seed,
        )
        try:
            model.fit(Z)
            score = model.score(Z)
        except Exception:
            continue
        if best is None or score > best[0]:
            best = (score, model)
    if best is None:
        return None
    model = best[1]
    states_idx = model.predict(Z)
    probs = model.predict_proba(Z)

    # 前瞻收益仅用于状态统计，不进入特征（避免把结论偷进输入）
    fwd20 = np.full(len(closes), np.nan)
    for i in range(len(closes) - 20):
        if closes[i] > 0:
            fwd20[i] = (closes[i + 20] / closes[i] - 1.0) * 100.0

    # 按状态内平均已实现波动排序 → 语义标签
    def _vol(s: int) -> float:
        mask = states_idx == s
        return float(feats[mask, 1].mean()) if mask.any() else 0.0

    order = sorted(range(HMM_STATES), key=_vol)
    rank = {s: pos for pos, s in enumerate(order)}

    state_rows: list[dict] = []
    for s in range(HMM_STATES):
        mask = states_idx == s
        n_s = int(mask.sum())
        fwd = fwd20[mask]
        fwd = fwd[~np.isnan(fwd)]
        p_stay = float(model.transmat_[s, s])
        state_rows.append({
            "state": s,
            "label": STATE_LABELS[rank[s]],
            "days": n_s,
            "share": n_s / len(feats),
            "vol20": _vol(s),
            "fwd20_mean": float(fwd.mean()) if len(fwd) >= 30 else None,
            "fwd20_hit": float((fwd > 0).mean()) if len(fwd) >= 30 else None,
            "duration": min(1.0 / (1.0 - p_stay), 9999.0) if p_stay < 1.0 else 9999.0,
        })
    state_rows.sort(key=lambda r: r["vol20"])

    # 近 24 个月的逐月压力态标记（供与规则模型对照）
    by_month: dict[str, list[bool]] = {}
    for i, d in enumerate(days):
        by_month.setdefault(d[:7], []).append(STATE_LABELS[rank[states_idx[i]]] in STRESS_LABELS)
    months = sorted(by_month)[-24:]
    month_stress = [sum(by_month[m]) / len(by_month[m]) > 0.5 for m in months]

    return HMMResult(
        n_obs=len(feats),
        start=days[0],
        end=days[-1],
        probs=[float(x) for x in probs[-1]],
        states=state_rows,
        transition=[[float(x) for x in row] for row in model.transmat_],
        months=months,
        month_stress=month_stress,
    )


def build_pca(session: Session, spx) -> PCAResult | None:
    """主要资产 120 日相关矩阵的第一特征值占比（吸收比）及近三年背景。"""
    series: list[tuple[list[float], list[float]]] = [(_ts_lst(spx[0]), spx[1])]
    for code in ("DGS10", "WTI", "GC=F", "DX-Y.NYB"):
        got = load_full_series(session, [code])
        if got is not None and len(got[1]) >= PCA_LOOKBACK // 2:
            series.append((_ts_lst(got[0]), got[1]))
    if len(series) < 3:
        return None
    base_dates, base_vals = series[0]
    idx0 = max(1, len(base_dates) - PCA_LOOKBACK)

    rets_rows: list[list[float]] = []
    for i in range(idx0, len(base_dates)):
        row: list[float] = []
        for dates_j, vals_j in series:
            if dates_j is base_dates:
                v, p = base_vals[i], base_vals[i - 1]
            else:
                v = _near(dates_j, vals_j, base_dates[i])
                p = _near(dates_j, vals_j, base_dates[i - 1])
            if v is None or p is None or p == 0:
                row.append(float("nan"))
            elif v == p:
                row.append(0.0)  # 慢频序列两日同值 → 无信息日
            else:
                row.append(v / p - 1.0)
        rets_rows.append(row)

    R = np.asarray(rets_rows, dtype=float)
    keep = [j for j in range(R.shape[1]) if (~np.isnan(R[:, j])).mean() > 0.6]
    if len(keep) < 3:
        return None
    R = R[:, keep]

    def _absorption(mat: np.ndarray) -> float | None:
        ok = ~np.isnan(mat).any(axis=1)
        mat = mat[ok]
        if len(mat) < PCA_WINDOW or float(mat.std(axis=0).min()) == 0.0:
            return None
        corr = np.corrcoef(mat[-PCA_WINDOW:], rowvar=False)
        if np.isnan(corr).any():
            return None
        eig = np.linalg.eigvalsh(corr)
        return float(eig[-1] / eig.sum())

    cur = _absorption(R)
    if cur is None:
        return None
    vals = [cur]
    for end in range(len(R) - 1, PCA_WINDOW - 2, -21):
        v = _absorption(R[:end + 1])
        if v is None:
            break
        vals.append(v)
    return PCAResult(
        absorption=cur,
        absorption_avg=float(np.mean(vals)),
        absorption_max=float(np.max(vals)),
        n_assets=int(R.shape[1]),
    )


def _ts_lst(dates) -> list[float]:
    return [_ts(d) for d in dates]
