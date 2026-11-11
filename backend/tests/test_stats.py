"""Tests for stats helpers."""
from datetime import UTC, datetime
from decimal import Decimal

from app.core.stats import pearson, rolling_pearson, to_float


def test_to_float_handles_decimal_string_none():
    assert to_float(Decimal("1.5")) == 1.5
    assert to_float("2.5") == 2.5
    assert to_float(3) == 3.0
    assert to_float(None) is None
    assert to_float("not-a-number") is None


def test_pearson_perfect_positive():
    pairs = [(1, 2), (2, 4), (3, 6), (4, 8)]
    r = pearson(pairs)
    assert r is not None
    assert abs(r - 1.0) < 1e-9


def test_pearson_perfect_negative():
    pairs = [(1, 8), (2, 6), (3, 4), (4, 2)]
    r = pearson(pairs)
    assert r is not None
    assert abs(r - (-1.0)) < 1e-9


def test_pearson_zero_correlation():
    # x is symmetric around 0 and y is independent — no linear relationship
    pairs = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
    r = pearson(pairs)
    assert r is not None
    assert abs(r) < 1e-9


def test_pearson_too_few_pairs():
    assert pearson([]) is None
    assert pearson([(1, 2)]) is None


def test_pearson_zero_variance_returns_none():
    # If all x are equal, variance is 0 — Pearson undefined
    assert pearson([(5, 1), (5, 2), (5, 3)]) is None
    assert pearson([(1, 5), (2, 5), (3, 5)]) is None


def test_rolling_pearson_window_too_small():
    points = [
        (datetime(2024, 1, i + 1, tzinfo=UTC), float(i), float(i)) for i in range(5)
    ]
    assert rolling_pearson(points, 1) == []
    assert rolling_pearson(points, 0) == []


def test_rolling_pearson_short_input_returns_empty():
    points = [(datetime(2024, 1, 1, tzinfo=UTC), 1.0, 2.0)]
    assert rolling_pearson(points, 5) == []


def test_rolling_pearson_aligned_series():
    # x and y are identical → r = 1 at every window
    points = [
        (datetime(2024, 1, i + 1, tzinfo=UTC), float(i), float(i)) for i in range(10)
    ]
    out = rolling_pearson(points, 3)
    assert len(out) == 8  # 10 - 3 + 1
    for _, r in out:
        assert abs(r - 1.0) < 1e-9


def test_rolling_pearson_inversely_related():
    points = [
        (datetime(2024, 1, i + 1, tzinfo=UTC), float(i), float(-i)) for i in range(10)
    ]
    out = rolling_pearson(points, 4)
    assert len(out) == 7
    for _, r in out:
        assert abs(r - (-1.0)) < 1e-9
