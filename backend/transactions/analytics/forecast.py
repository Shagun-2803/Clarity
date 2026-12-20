"""Holt's linear exponential smoothing, written by hand (no statsmodels).

Holt keeps two numbers that it updates every month:

    level_t = alpha * y_t + (1 - alpha) * (level_{t-1} + trend_{t-1})
    trend_t = beta * (level_t - level_{t-1}) + (1 - beta) * trend_{t-1}

and forecasts h months ahead as  level + h * trend.

alpha (0..1] = how quickly the level reacts to new months (1 = only the last month counts).
beta  (0..1] = how quickly the trend reacts to changes in level.

Start values: level_0 = y_0 and trend_0 = 0 ("no trend until the data shows one").
With only a few noisy months, starting from y_1 - y_0 would turn one random
jump into a trend that takes many months to wear off.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

ALPHA_GRID = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
BETA_GRID = (0.05, 0.1, 0.2, 0.3, 0.5)


@dataclass(frozen=True)
class HoltResult:
    alpha: float
    beta: float
    level: float
    trend: float
    fitted: list[float]   # the one-step-ahead forecast that was made for months 1..n-1
    sse: float            # sum of squared one-step-ahead errors (lower = better fit)

    def forecast(self, h: int = 1) -> float:
        """h months ahead. Spending cannot be negative, so clip at 0."""
        return max(0.0, self.level + h * self.trend)


def holt(series: Sequence[float], alpha: float, beta: float) -> HoltResult:
    if not series:
        raise ValueError("need at least one value")
    if not (0 < alpha <= 1 and 0 < beta <= 1):
        raise ValueError("alpha and beta must be in (0, 1]")
    level, trend = float(series[0]), 0.0
    fitted, sse = [], 0.0
    for y in series[1:]:
        prediction = level + trend                    # what we would have forecast
        fitted.append(prediction)
        sse += (y - prediction) ** 2
        previous_level = level
        level = alpha * y + (1 - alpha) * (level + trend)
        trend = beta * (level - previous_level) + (1 - beta) * trend
    return HoltResult(alpha, beta, level, trend, fitted, sse)


def fit_holt(series: Sequence[float]) -> HoltResult:
    """Grid search: the (alpha, beta) with the smallest one-step-ahead squared error.

    Ties keep the first grid entry (smallest alpha, then beta), so it is deterministic.
    """
    best = None
    for alpha in ALPHA_GRID:
        for beta in BETA_GRID:
            result = holt(series, alpha, beta)
            if best is None or result.sse < best.sse - 1e-12:
                best = result
    return best


def forecast_next(series: Sequence[float], alpha: float | None = None,
                  beta: float | None = None) -> dict:
    """Next value of a monthly series, degrading gracefully with little history.

    0 months -> no forecast; 1 month -> repeat it; 2+ months -> Holt
    (fitted by grid search unless alpha and beta are given).
    """
    if len(series) == 0:
        return {"value": None, "method": "insufficient_data", "alpha": None, "beta": None}
    if len(series) == 1:
        return {"value": float(series[0]), "method": "last_value", "alpha": None, "beta": None}
    result = holt(series, alpha, beta) if alpha and beta else fit_holt(series)
    return {"value": result.forecast(1), "method": "holt",
            "alpha": result.alpha, "beta": result.beta}


def backtest(series: Sequence[float], min_train: int = 3, alpha: float | None = None,
             beta: float | None = None) -> list[dict]:
    """Rolling-origin backtest: for each month t >= min_train, forecast it from
    months 0..t-1 only, and compare with the "same as last month" baseline."""
    points = []
    for t in range(min_train, len(series)):
        history = series[:t]
        points.append({
            "actual": series[t],
            "holt": forecast_next(history, alpha, beta)["value"],
            "last_month": history[-1],
        })
    return points


def mae(actual: Sequence[float], predicted: Sequence[float]) -> float:
    """Mean absolute error: the average size of a miss, in currency units."""
    if not actual or len(actual) != len(predicted):
        raise ValueError("need two non-empty sequences of equal length")
    return sum(abs(a - p) for a, p in zip(actual, predicted)) / len(actual)
