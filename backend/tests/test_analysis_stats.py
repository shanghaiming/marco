"""Unit tests for the pure stats primitives in app.analysis.stats."""
import pytest

from app.analysis import stats


class TestChange:
    def test_change_basic(self):
        assert stats.change([1.0, 2.0, 5.0], 1) == 3.0
        assert stats.change([1.0, 2.0, 5.0], 2) == 4.0

    def test_change_insufficient(self):
        assert stats.change([5.0], 1) is None

    def test_pct_change(self):
        assert stats.pct_change([100.0, 110.0], 1) == pytest.approx(10.0)
        assert stats.pct_change([100.0, 100.0], 1) == 0.0

    def test_pct_change_zero_base(self):
        assert stats.pct_change([0.0, 5.0], 1) is None


class TestSigmaMove:
    def test_constant_series_returns_none(self):
        vals = [5.0] * 100
        assert stats.sigma_move(vals, n=5) is None

    def test_big_jump_is_positive_sigma(self):
        # Alternating small noise, then a large jump at the end.
        vals = [100.0 + (0.1 if i % 2 else -0.1) for i in range(60)] + [110.0]
        sig = stats.sigma_move(vals, n=1, lookback=50)
        assert sig is not None and sig > 2.0

    def test_needs_min_history(self):
        assert stats.sigma_move([1.0, 2.0, 3.0], n=1) is None


class TestPercentileRank:
    def test_at_top(self):
        vals = [float(i) for i in range(1, 101)]
        assert stats.percentile_rank(vals) == 1.0

    def test_at_bottom(self):
        vals = [float(i) for i in range(1, 101)]
        assert stats.percentile_rank(vals, value=0.5) == 0.0

    def test_median(self):
        vals = [float(i) for i in range(1, 101)]
        assert 0.49 < stats.percentile_rank(vals, value=50.5) < 0.51

    def test_ties_count_half(self):
        # 10× 1.0 then 10× 2.0; latest is 2.0: below=10, at=10 → (10+9/2)/20
        vals = [1.0] * 10 + [2.0] * 10
        got = stats.percentile_rank(vals)
        assert got is not None and 0.7 < got <= 1.0


class TestExtremes:
    def test_new_high(self):
        vals = [float(i) for i in range(100)]
        assert stats.is_new_extreme(vals, window=50, high=True)
        assert not stats.is_new_extreme(vals, window=50, high=False)

    def test_not_extreme_when_interior(self):
        vals = [float(i) for i in range(100)] + [50.0]
        assert not stats.is_new_extreme(vals, window=50, high=True)
        pos = stats.extreme_position(vals, window=100)
        assert pos is not None and abs(pos - 0.5) < 0.01


class TestIndexTransforms:
    def test_yoy_from_index(self):
        idx = [100.0] * 12 + [103.0]
        assert stats.yoy_from_index(idx) == pytest.approx(3.0)

    def test_yoy_needs_13_points(self):
        assert stats.yoy_from_index([100.0, 103.0]) is None

    def test_mom_annualized(self):
        idx = [100.0, 101.0]
        got = stats.mom_from_index(idx, annualize=True)
        assert got is not None and got > 12.0  # ~12.68%


class TestSlopeAndSma:
    def test_slope_rising(self):
        vals = [100.0 * (1.01 ** i) for i in range(30)]
        assert (stats.slope(vals, window=30) or 0) > 0

    def test_sma_gap(self):
        vals = [100.0] * 200 + [110.0]
        # SMA(200) over the last 200 points: 199×100 + 110 → 100.05
        assert stats.sma_gap_pct(vals, window=200) == pytest.approx(
            (110.0 / 100.05 - 1.0) * 100, rel=1e-9
        )

    def test_nan_and_none_filtered(self):
        vals = [1.0, None, 3.0, float("nan"), 5.0]  # type: ignore[list-item]
        assert stats.mean(vals) == 3.0
