"""DB loaders that bypass the chart-history cap.

The think-tank chart cache caps series at `_HISTORY` (~2200 obs) to keep the
payload light. Models (regime / HMM / PCA) need the full sample instead —
these helpers load up to `limit` observations and pick, among candidate
codes, whichever series has the most data.
"""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Indicator, SeriesMetadata, TimeSeries

# 100 years of daily data ≈ 26k obs; 60k leaves headroom for future expansion.
FULL_LIMIT = 60_000


def load_full_series(
    session: Session,
    codes: list[str],
    limit: int = FULL_LIMIT,
) -> tuple[list[datetime], list[float]] | None:
    """Return (dates, values) ascending for the longest of `codes`, or None."""
    best: tuple[list[datetime], list[float]] | None = None
    for code in codes:
        row = session.execute(
            select(TimeSeries.timestamp, TimeSeries.value)
            .join(SeriesMetadata, SeriesMetadata.id == TimeSeries.series_id)
            .join(Indicator, Indicator.id == SeriesMetadata.indicator_id)
            .where(Indicator.code == code)
            .order_by(TimeSeries.timestamp.desc())
            .limit(limit)
        ).all()
        pts = [(r[0], float(r[1])) for r in reversed(row) if r[1] is not None]
        if pts and (best is None or len(pts) > len(best[1])):
            best = ([p[0] for p in pts], [p[1] for p in pts])
    return best


def load_spx_full(session: Session, limit: int = FULL_LIMIT):
    """长历史股指序列：最长候选的前段 × 最新候选的尾段，接缝按比率缩放。

    SPY（1993 起，静态回填）提供深度，US_SPX/^GSPC（定时同步）提供新鲜
    尾部；两者量纲不同（价格 vs 点位），用接缝前 10 日均价之比把早期段
    换算到尾部量纲。收益/波动/回撤对乘法缩放不变，仅接缝连续性重要。
    """
    candidates = []
    for code in ("^GSPC", "SPY", "US_SPX"):
        got = load_full_series(session, [code], limit=limit)
        if got is not None:
            candidates.append(got)
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    freshest = max(candidates, key=lambda c: c[0][-1])
    longest = max(candidates, key=lambda c: len(c[1]))
    if longest is freshest:
        return freshest
    seam = freshest[0][0]
    early = [(d, v) for d, v in zip(*longest) if d < seam]
    if not early:
        return freshest
    # 接缝比率：尾部序列前 10 日 vs 长序列同日（按最近邻）
    long_by_date = dict(zip(longest[0], longest[1]))
    ratios = [
        freshest[1][i] / long_by_date[d]
        for i, d in enumerate(freshest[0][:10])
        if d in long_by_date and long_by_date[d] > 0
    ]
    if not ratios:
        return freshest
    k = sum(ratios) / len(ratios)
    dates = [d for d, _ in early] + list(freshest[0])
    values = [v * k for _, v in early] + list(freshest[1])
    return (dates, values)
