"""Pure statistics primitives for the analysis engine.

All functions take plain float sequences (ascending by time) and return plain
Python types — no ORM, no I/O — so they are trivially testable and reusable.
Databases return Decimals; callers convert once at the boundary.
"""
from __future__ import annotations

import math


def _clean(values: list[float]) -> list[float]:
    return [float(v) for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))]


def last(values: list[float], n: int = 1) -> list[float]:
    """The final n observations."""
    v = _clean(values)
    return v[-n:]


def change(values: list[float], n: int = 1) -> float | None:
    """Change over the last n observations (latest minus n-back)."""
    v = _clean(values)
    if len(v) <= n:
        return None
    return v[-1] - v[-1 - n]


def pct_change(values: list[float], n: int = 1) -> float | None:
    """Percentage change over the last n observations, in percent."""
    v = _clean(values)
    if len(v) <= n or v[-1 - n] == 0:
        return None
    return (v[-1] / v[-1 - n] - 1.0) * 100.0


def std(values: list[float]) -> float | None:
    v = _clean(values)
    if len(v) < 2:
        return None
    mean = sum(v) / len(v)
    var = sum((x - mean) ** 2 for x in v) / (len(v) - 1)
    return math.sqrt(var)


def mean(values: list[float]) -> float | None:
    v = _clean(values)
    if not v:
        return None
    return sum(v) / len(v)


def sigma_move(values: list[float], n: int = 1, lookback: int = 252) -> float | None:
    """Latest n-period change expressed in standard deviations of the
    distribution of n-period changes over the lookback window.

    This is what makes moves comparable across assets: +2σ means the same
    thing for the S&P 500 and for SHIBOR.
    """
    v = _clean(values)
    if len(v) < n + 2:
        return None
    window = v[-(lookback + n):] if len(v) > lookback + n else v
    diffs = [window[i] - window[i - n] for i in range(n, len(window))]
    if len(diffs) < 10:  # not enough history to trust the denominator
        return None
    s = std(diffs)
    if s is None or s == 0:
        return None
    return diffs[-1] / s


def percentile_rank(values: list[float], value: float | None = None) -> float | None:
    """Where the latest (or given) value sits in the distribution, in [0, 1].

    1.0 = at/above every observation ever; 0.0 = below all of them; interior
    values use the share strictly below (ties counted half, so a rate held
    flat for a year reads as the middle of that band, not its floor).
    """
    v = _clean(values)
    if not v or len(v) < 5:
        return None
    x = v[-1] if value is None else float(value)
    if x >= max(v):
        return 1.0
    if x <= min(v):
        return 0.0
    below = sum(1 for y in v if y < x)
    at = sum(1 for y in v if y == x)
    if at > 1:  # ties (e.g. a held policy rate): count half the ties as below
        return (below + (at - 1) / 2.0) / len(v)
    return below / len(v)


def zscore(values: list[float], value: float | None = None) -> float | None:
    v = _clean(values)
    if len(v) < 10:
        return None
    m = mean(v)
    s = std(v)
    if m is None or s is None or s == 0:
        return None
    x = v[-1] if value is None else float(value)
    return (x - m) / s


def is_new_extreme(values: list[float], window: int = 252, high: bool = True) -> bool:
    """True if the latest observation is the extreme of the trailing window."""
    v = _clean(values)
    if len(v) < 2:
        return False
    w = v[-window:]
    return w[-1] == (max(w) if high else min(w))


def extreme_position(values: list[float], window: int = 252) -> float | None:
    """Where the latest value sits in the trailing window range, in [0, 1]."""
    v = _clean(values)
    if len(v) < 2:
        return None
    w = v[-window:]
    lo, hi = min(w), max(w)
    if hi == lo:
        return 0.5
    return (w[-1] - lo) / (hi - lo)


def yoy_from_index(values: list[float]) -> float | None:
    """Year-over-year percent from a level index (needs 13 points for monthly,
    or works with any spacing — it simply compares 12 observations back)."""
    v = _clean(values)
    if len(v) < 13 or v[-13] == 0:
        return None
    return (v[-1] / v[-13] - 1.0) * 100.0


def mom_from_index(values: list[float], annualize: bool = False) -> float | None:
    """Month-over-month percent from a level index; optionally annualized."""
    v = _clean(values)
    if len(v) < 2 or v[-2] == 0:
        return None
    r = (v[-1] / v[-2] - 1.0) * 100.0
    return ((1 + r / 100.0) ** 12 - 1.0) * 100.0 if annualize else r


def slope(values: list[float], window: int = 60) -> float | None:
    """OLS slope of the trailing window, normalized by the window's mean level
    so slopes of series in different units are comparable."""
    v = _clean(values)
    if len(v) < max(3, window // 2):
        return None
    w = v[-window:]
    n = len(w)
    xs = list(range(n))
    mx, my = sum(xs) / n, sum(w) / n
    denom = sum((x - mx) ** 2 for x in xs)
    if denom == 0:
        return None
    b = sum((x - mx) * (y - my) for x, y in zip(xs, w)) / denom
    if my == 0:
        return None
    return b / abs(my)  # per-period relative drift


def sma_gap_pct(values: list[float], window: int = 200) -> float | None:
    """Percent distance of the latest value above (+) / below (-) its SMA."""
    v = _clean(values)
    if len(v) < window:
        w = v
        if len(w) < 5:
            return None
    else:
        w = v[-window:]
    m = mean(w)
    if not m or m == 0:
        return None
    return (v[-1] / m - 1.0) * 100.0
