"""Unit tests for Holt's linear exponential smoothing (pure Python)."""
import pytest

from transactions.analytics.forecast import (
    backtest, fit_holt, forecast_next, holt, mae,
)


# --- Holt recursion -------------------------------------------------------------

def test_hand_computed_example():
    """y = 10, 12, 14 with alpha = beta = 0.5, starting level 10 and trend 0.

    t=1: forecast 10 ; level = .5*12 + .5*(10+0) = 11 ; trend = .5*(11-10) + .5*0 = 0.5
    t=2: forecast 11.5 ; level = .5*14 + .5*11.5 = 12.75 ; trend = .5*1.75 + .5*0.5 = 1.125
    next month: 12.75 + 1.125 = 13.875
    """
    result = holt([10, 12, 14], alpha=0.5, beta=0.5)
    assert result.level == pytest.approx(12.75)
    assert result.trend == pytest.approx(1.125)
    assert result.fitted == pytest.approx([10, 11.5])        # one-step-ahead forecasts
    assert result.sse == pytest.approx(2 ** 2 + 2.5 ** 2)
    assert result.forecast(1) == pytest.approx(13.875)
    assert result.forecast(2) == pytest.approx(15.0)


def test_follows_a_perfect_trend_when_fully_reactive():
    assert holt([1, 2, 3, 4], alpha=1, beta=1).forecast(1) == pytest.approx(5)


def test_constant_series_forecasts_the_constant():
    for alpha in (0.1, 0.5, 0.9):
        for beta in (0.1, 0.5):
            assert holt([40, 40, 40, 40], alpha, beta).forecast(1) == pytest.approx(40)


def test_spending_forecast_never_goes_negative():
    assert holt([30, 20, 10], alpha=1, beta=1).forecast(1) == 0.0


@pytest.mark.parametrize("alpha,beta", [(0, 0.5), (1.1, 0.5), (0.5, -0.1), (0.5, 1.5)])
def test_parameters_must_be_in_range(alpha, beta):
    with pytest.raises(ValueError):
        holt([1, 2], alpha, beta)


def test_needs_at_least_one_value():
    with pytest.raises(ValueError):
        holt([], 0.5, 0.5)


# --- fitting and choosing a method ------------------------------------------------

def test_fit_picks_parameters_with_lowest_one_step_error():
    series = [100, 120, 140, 160, 180, 200]
    fitted = fit_holt(series)
    for alpha, beta in [(0.1, 0.1), (0.5, 0.05), (0.3, 0.3)]:
        assert fitted.sse <= holt(series, alpha, beta).sse
    assert fitted.forecast(1) == pytest.approx(220, rel=0.05)


def test_forecast_next_methods_by_history_length():
    assert forecast_next([]) == {"value": None, "method": "insufficient_data",
                                 "alpha": None, "beta": None}
    assert forecast_next([55.0])["method"] == "last_value"
    assert forecast_next([55.0])["value"] == 55.0
    result = forecast_next([10, 12, 14, 16])
    assert result["method"] == "holt"
    assert 0 < result["alpha"] <= 1 and 0 < result["beta"] <= 1
    assert result["value"] > 16


# --- backtest -----------------------------------------------------------------------

def test_backtest_uses_only_the_past():
    series = [10, 20, 30, 40, 50]
    points = backtest(series, min_train=3)
    assert [p["actual"] for p in points] == [40, 50]
    assert [p["last_month"] for p in points] == [30, 40]
    # Holt forecasts for month 4 must not change if months 5+ change.
    other = backtest([10, 20, 30, 40, 999], min_train=3)
    assert other[0]["holt"] == pytest.approx(points[0]["holt"])


def test_backtest_too_short_is_empty():
    assert backtest([10, 20, 30], min_train=3) == []


def test_mae():
    assert mae([1, 2, 3], [2, 2, 5]) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        mae([], [])
