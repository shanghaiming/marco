"""Small statistics helpers — pure Python, no numpy dependency."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal


def to_float(x: Decimal | float | int | str | None) -> float | None:
    if x is None:
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def pearson(pairs: list[tuple[float, float]]) -> float | None:
    """Pearson correlation over a list of (x, y) pairs.

    Returns None if fewer than 2 pairs or zero variance.
    """
    n = len(pairs)
    if n < 2:
        return None
    sx = sum(p[0] for p in pairs)
    sy = sum(p[1] for p in pairs)
    mx = sx / n
    my = sy / n
    num = 0.0
    vx = 0.0
    vy = 0.0
    for x, y in pairs:
        dx = x - mx
        dy = y - my
        num += dx * dy
        vx += dx * dx
        vy += dy * dy
    if vx == 0.0 or vy == 0.0:
        return None
    return num / (vx * vy) ** 0.5


def rolling_pearson(
    points: list[tuple[datetime, float, float]],
    window: int,
) -> list[tuple[datetime, float]]:
    """Sliding-window Pearson over (timestamp, x, y) points.

    Returns [(ts, r)] aligned to the right edge of each window.
    """
    if window < 2 or len(points) < window:
        return []
    out: list[tuple[datetime, float]] = []
    for i in range(window - 1, len(points)):
        slice_ = points[i - window + 1 : i + 1]
        pairs = [(x, y) for _, x, y in slice_]
        r = pearson(pairs)
        if r is not None:
            out.append((points[i][0], r))
    return out
