"""衰退概率分类模型：月频宏观面板 + expanding walk-forward 双算法。

与 HMM 的分工：HMM 用市场日频数据回答"现在是什么状态"（结构性解释）；
本模型用月频基本面回答"未来 12 个月是否衰退"（前瞻分类），并用
expanding-window walk-forward 保证零前视——每期只用截断点之前
*完整结束* 的（特征月 + 12 个月标签窗）样本训练。

特征面板（1971-01 起，全部月频化）：
  curve      收益率曲线 10Y−1Y（月频 GS 序列，1953+）
  ff_d12     联邦基金利率 12 个月变动（政策脉冲）
  indpro_yoy 工业生产同比（活动动能）
  payems_yoy 非农就业同比
  sahm       Sahm 规则值 = 失业率 3 月均值 − 12 月最低（衰退确认器）
  cfmai      芝加哥联储活动指数 3 月均值（85 指标合成）
  tcu        制造业产能利用率（78-79 荣枯线）
  baa        穆迪 BAA−10Y 利差水平；baa_d12 其 12 个月变动
  cpi_yoy    CPI 同比；m2_yoy M2 同比
  nfci       芝加哥联储金融条件指数（周频月均，105 指标合成）
  umcsent    密歇根消费者信心；psavert 个人储蓄率

VIX/股指回报不进面板：它们 1990/2004 年起才有数据，会把样本拦腰砍半；
衰退事件（8 次）太少，样本长度优先。市场维度已由 HMM 覆盖。
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.analysis.series import load_full_series

# 面板起点（NFCI 1971-01 起，其余特征均有更长历史）
PANEL_START = "1971-01"
TRAIN_MIN = 240          # 首次训练 ≥20 年（覆盖 ≥4 次衰退）
REFIT_EVERY = 12         # 每 12 个月重拟合（预测仍是逐月样本外）
HORIZON = 12             # 目标：未来 12 个月内 NBER 衰退
MIN_ROWS = 300
MIN_RECESSION_MONTHS = 24

FEATURE_LABELS: dict[str, str] = {
    "curve": "收益率曲线 10Y−1Y",
    "ff_d12": "政策利率 12 个月变动",
    "indpro_yoy": "工业生产同比",
    "payems_yoy": "非农就业同比",
    "sahm": "Sahm 规则值（失业率动量）",
    "cfmai": "芝加哥联储活动指数 3M",
    "tcu": "制造业产能利用率",
    "baa": "BAA−10Y 利差水平",
    "baa_d12": "BAA 利差 12 个月变动",
    "cpi_yoy": "CPI 同比",
    "m2_yoy": "M2 同比",
    "nfci": "金融条件指数 NFCI",
    "umcsent": "密歇根消费者信心",
    "psavert": "个人储蓄率",
    # v2 新增：实际利率/CLI/许可/粘性 CPI（均可得于面板起点之前）
    "real_rate": "实际政策利率（FF−CPI 同比）",
    "cli": "OECD 综合领先指标（美国）",
    "permits_yoy": "建筑许可同比",
    "sticky": "粘性核心 CPI 同比",
}


@dataclass
class RecessionResult:
    n_obs: int
    start: str
    end: str
    n_recessions: int
    auc_logit: float
    auc_gbm: float
    brier: float
    current_prob: float
    prob_history: list[dict] = field(default_factory=list)
    importances: list[dict] = field(default_factory=list)
    sahm: float | None = None
    note: str = ""


def _monthly(session: Session, code: str) -> pd.Series | None:
    """任一频率序列 → 月度均值（周频/日频自然聚合，月频恒等）。

    数据源偶有单月缺值（如 FRED 对 2025-10 的 UNRATE/CPI 返回 "."），
    对 *内部* 缺口做限长 2 个月的时间线性插值——只补中间，永不外推。
    """
    loaded = load_full_series(session, [code])
    if loaded is None:
        return None
    dates, values = loaded
    if len(dates) < 2:
        return None
    idx = pd.to_datetime(list(dates))
    ser = pd.Series(np.asarray(values, dtype=float), index=idx).dropna()
    if ser.empty:
        return None
    monthly = ser.groupby(ser.index.to_period("M")).mean()
    monthly.index = monthly.index.to_timestamp()
    full_idx = pd.date_range(monthly.index[0], monthly.index[-1], freq="MS")
    return monthly.reindex(full_idx).interpolate(method="time", limit=2)


def _yoy(s: pd.Series) -> pd.Series:
    return s.pct_change(12)


def build_panel(session: Session) -> pd.DataFrame | None:
    """特征 + 目标（未来 12 个月内衰退）的月频面板。"""
    m: dict[str, pd.Series] = {}
    for code in ["GS10", "GS1", "FEDFUNDS", "INDPRO", "PAYEMS", "UNRATE",
                 "CFNAI", "CAP_UTIL", "BAA_SPREAD", "CPIAUCSL", "M2",
                 "NFCI", "UMCSENT", "PSAVERT", "USREC"]:
        got = _monthly(session, code)
        if got is None:
            return None
        m[code] = got
    # v2 扩展特征 best-effort：缺失时回退 14 特征集（面板仍可用）
    for code in ["CLI_US", "PERMITS", "STICKY_CORE_CPI"]:
        got = _monthly(session, code)
        if got is not None:
            m[code] = got

    feat = pd.DataFrame(index=pd.date_range(PANEL_START, m["USREC"].index[-1], freq="MS"))

    def take(code: str) -> pd.Series:
        return m[code].reindex(feat.index)

    feat["curve"] = take("GS10") - take("GS1")
    feat["ff_d12"] = take("FEDFUNDS").diff(12)
    feat["indpro_yoy"] = _yoy(take("INDPRO"))
    feat["payems_yoy"] = _yoy(take("PAYEMS"))
    unrate = take("UNRATE")
    feat["sahm"] = unrate.rolling(3).mean() - unrate.rolling(12).min()
    feat["cfmai"] = take("CFNAI").rolling(3).mean()
    feat["tcu"] = take("CAP_UTIL")
    baa = take("BAA_SPREAD")
    feat["baa"] = baa
    feat["baa_d12"] = baa.diff(12)
    feat["cpi_yoy"] = _yoy(take("CPIAUCSL"))
    feat["m2_yoy"] = _yoy(take("M2"))
    feat["nfci"] = take("NFCI")
    feat["umcsent"] = take("UMCSENT")
    feat["psavert"] = take("PSAVERT")
    # v2 特征：实际利率（区分衰退型收紧与通胀型收紧）、CLI、许可、粘性通胀
    cpi_yoy = _yoy(take("CPIAUCSL"))
    feat["real_rate"] = take("FEDFUNDS") - cpi_yoy
    if "CLI_US" in m:
        feat["cli"] = take("CLI_US")
    if "PERMITS" in m:
        feat["permits_yoy"] = _yoy(take("PERMITS"))
    if "STICKY_CORE_CPI" in m:
        feat["sticky"] = take("STICKY_CORE_CPI")

    # rec=当月是否衰退（保留用于计数与画阴影）；target=未来 HORIZON 个月内衰退
    feat["rec"] = take("USREC").fillna(0.0)
    feat["target"] = feat["rec"].rolling(HORIZON).max().shift(-HORIZON)

    present = [c for c in FEATURE_LABELS if c in feat.columns]
    return feat.dropna(subset=present)


def _make_models():
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    logit = Pipeline([
        ("scale", StandardScaler()),
        ("lr", LogisticRegression(C=0.5, max_iter=500, class_weight="balanced")),
    ])
    gbm = HistGradientBoostingClassifier(
        max_depth=3, learning_rate=0.05, max_iter=150,
        min_samples_leaf=20, l2_regularization=1.0,
        early_stopping=True, class_weight="balanced", random_state=7,
    )
    return logit, gbm


# 进程级缓存：面板签名（月数×起止）不变则复用结果——概率按月更新，
# /api/insights 每次请求重建面板（~0.2s）但只在新月落地时重训模型。
_MODEL_CACHE: dict[str, RecessionResult] = {}


def build_recession_model(session: Session) -> RecessionResult | None:
    """walk-forward 训练 + 样本外概率史 + 最终模型解释。None=数据不足降级。"""
    try:
        feat = build_panel(session)
    except Exception:
        return None
    if feat is None or len(feat) < MIN_ROWS:
        return None
    if feat["target"].sum() < MIN_RECESSION_MONTHS:
        return None

    cache_key = f"v2:{len(feat)}:{len([c for c in FEATURE_LABELS if c in feat.columns])}:{feat.index[0].strftime('%Y-%m')}:{feat.index[-1].strftime('%Y-%m')}"
    cached = _MODEL_CACHE.get(cache_key)
    if cached is not None:
        return cached

    feature_cols = [c for c in FEATURE_LABELS if c in feat.columns]
    X_all = feat[feature_cols]
    rec_all = feat["rec"].fillna(0.0).astype(int)
    target = feat["target"]

    # 可标注样本（标签窗已完整）：用于训练、评估与解释
    labeled = target.notna()
    y_all = target[labeled].astype(int)
    X_labeled = X_all[labeled]

    # 衰退段数（连续 rec=1 的游程）
    n_recessions = int(((rec_all.diff() != 0) & (rec_all == 1)).sum() + (rec_all.iloc[0] == 1))

    oos: list[dict] = []
    n = len(feat)

    # 小数据集上 OpenMP 全核开满反而互相踩踏（640×14 拟合从 0.4s 涨到 5s）
    try:
        from threadpoolctl import threadpool_limits
        ctx = threadpool_limits(limits=2)
        ctx.__enter__()
    except ImportError:
        ctx = None

    try:
        for t_end in range(TRAIN_MIN, n, REFIT_EVERY):
            cutoff_ts = feat.index[t_end]
            # 训练集只含标签窗完整落在截断点内的样本（零前视）
            train_mask = labeled & (feat.index <= cutoff_ts - pd.DateOffset(months=HORIZON))
            train_idx = feat.index[train_mask]
            if len(train_idx) < TRAIN_MIN * 0.8 or y_all[train_mask].nunique() < 2:
                continue
            logit, gbm = _make_models()
            try:
                logit.fit(X_all.loc[train_idx], y_all[train_mask])
                gbm.fit(X_all.loc[train_idx], y_all[train_mask])
            except Exception:
                continue
            # 预测区间包含尚无标签的尾月——那正是"当前读数"
            span = feat.index[t_end:min(t_end + REFIT_EVERY, n)]
            X_span = X_all.loc[span]
            p1s = logit.predict_proba(X_span)[:, 1]
            p2s = gbm.predict_proba(X_span)[:, 1]
            for ts, p1, p2 in zip(span, p1s, p2s):
                tv = target.loc[ts]
                oos.append({
                    "month": ts.strftime("%Y-%m"),
                    "p": (p1 + p2) / 2.0,
                    "p1": float(p1),
                    "p2": float(p2),
                    "rec": int(rec_all.loc[ts]),
                    "y": None if pd.isna(tv) else int(tv),
                })
    finally:
        if ctx is not None:
            ctx.__exit__(None, None, None)

    eval_rows = [r for r in oos if r["y"] is not None]
    if len(eval_rows) < 60 or len(oos) < 60:
        return None
    oos_p = np.array([r["p"] for r in eval_rows])
    oos_p1 = np.array([r["p1"] for r in eval_rows])
    oos_p2 = np.array([r["p2"] for r in eval_rows])
    oos_y = np.array([r["y"] for r in eval_rows])
    if np.unique(oos_y).size < 2:
        return None

    from sklearn.metrics import brier_score_loss, roc_auc_score

    auc_logit = float(roc_auc_score(oos_y, oos_p1))
    auc_gbm = float(roc_auc_score(oos_y, oos_p2))
    brier = float(brier_score_loss(oos_y, oos_p))

    # 最终全样本拟合（解释用，明确标注非样本外）：标准化系数即重要性（带方向）
    logit_full, _ = _make_models()
    logit_full.fit(X_labeled, y_all)
    coefs = logit_full.named_steps["lr"].coef_[0]
    order = np.argsort(-np.abs(coefs))
    importances = [
        {"feature": feature_cols[i], "label": FEATURE_LABELS[feature_cols[i]],
         "weight": round(float(coefs[i]), 3)}
        for i in order
    ]

    sahm_now = None
    tail = feat["sahm"].dropna()
    if len(tail):
        sahm_now = round(float(tail.iloc[-1]), 3)

    note = (
        f"月频面板 {feat.index[0].strftime('%Y-%m')}–{feat.index[-1].strftime('%Y-%m')}"
        f"（{int(labeled.sum())} 个可标注月，含 {n_recessions} 段衰退），expanding walk-forward"
        f"（首训 ≥{TRAIN_MIN} 个月、每 {REFIT_EVERY} 个月重拟合、标签窗完整才入训），"
        f"样本外 AUC：逻辑回归 {auc_logit:.2f} / 梯度提升 {auc_gbm:.2f}，Brier {brier:.3f}。"
        "尾部无标签月份只预测不评估——即当前读数。特征重要性为全样本标准化逻辑回归"
        "系数（有方向，非样本外），用于解释而非择时。数据源单月缺值按时间线性插值（限 2 个月）。"
    )

    result = RecessionResult(
        n_obs=int(labeled.sum()),
        start=feat.index[0].strftime("%Y-%m"),
        end=feat.index[-1].strftime("%Y-%m"),
        n_recessions=n_recessions,
        auc_logit=auc_logit,
        auc_gbm=auc_gbm,
        brier=brier,
        current_prob=round(float(oos[-1]["p"]), 3),
        prob_history=[{"month": r["month"], "p": round(r["p"], 3), "rec": r["rec"]} for r in oos],
        importances=importances,
        sahm=sahm_now,
        note=note,
    )
    _MODEL_CACHE[cache_key] = result
    return result
