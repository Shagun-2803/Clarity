"""Robust anomaly detection with the modified z-score (median and MAD).

The classic z-score (x - mean) / std breaks on exactly the data we care about:
one huge purchase drags the mean up and inflates the std, which shrinks its
own z-score. (With n values the classic z can never exceed (n-1)/sqrt(n): 2.47
for n = 8, so a threshold of 3 can never fire on a small category.)

Median and MAD (median absolute deviation) ignore a few extreme values:

    MAD = median(|x_i - median(x)|)
    z_i = 0.6745 * (x_i - median) / MAD          (Iglewicz & Hoaglin, 1993)

0.6745 is the 75th percentile of the standard normal, so MAD / 0.6745 estimates
the standard deviation for normal data and z is on the familiar scale.
|z| > 3.5 is their recommended cut-off.

Edge cases:
  * MAD = 0 (more than half the values identical, e.g. a fixed subscription):
    fall back to the mean absolute deviation around the median,
    z = (x - median) / (1.253314 * MeanAD)   [1.253314 = sqrt(pi/2) for normal data].
    A price rise on a fixed subscription is then flagged.
  * All values identical: nothing is unusual, every z = 0.
  * Fewer than min_count values in a group: skipped and reported, not guessed.
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Callable, Hashable, Iterable, Sequence

MAD_TO_Z = 0.6745
MEANAD_TO_Z = 1.253314
THRESHOLD = 3.5
MIN_COUNT = 8


def median(values: Sequence[float]) -> float:
    ordered = sorted(values)
    n = len(ordered)
    if n == 0:
        raise ValueError("median of no values")
    mid = n // 2
    return ordered[mid] if n % 2 else (ordered[mid - 1] + ordered[mid]) / 2


def mad(values: Sequence[float]) -> float:
    m = median(values)
    return median([abs(v - m) for v in values])


def robust_z_scores(values: Sequence[float]) -> tuple[list[float], str]:
    """Modified z-score for every value, and which scale estimate was used."""
    m = median(values)
    spread = mad(values)
    if spread > 0:
        return [MAD_TO_Z * (v - m) / spread for v in values], "mad"
    mean_ad = sum(abs(v - m) for v in values) / len(values)
    if mean_ad > 0:
        return [(v - m) / (MEANAD_TO_Z * mean_ad) for v in values], "meanad"
    return [0.0] * len(values), "constant"


def find_anomalies(items: Iterable, value: Callable[[object], float],
                   group: Callable[[object], Hashable], threshold: float = THRESHOLD,
                   min_count: int = MIN_COUNT, log: bool = True) -> dict:
    """Flag items whose value is unusual *for their own group* (e.g. category).

    log=True scores log(amount) instead of amount, so "4x the usual" counts the
    same for coffee and for rent; spending is right-skewed, which a log makes
    roughly symmetric. Amounts must then be > 0.
    """
    groups = defaultdict(list)
    for item in items:
        groups[group(item)].append(item)

    anomalies, skipped = [], {}
    for key, members in groups.items():
        if len(members) < min_count:
            skipped[key] = len(members)
            continue
        raw = [float(value(m)) for m in members]
        scored = [math.log(v) for v in raw] if log else raw
        z_scores, method = robust_z_scores(scored)
        typical = median(raw)
        for member, z in zip(members, z_scores):
            if abs(z) > threshold:
                anomalies.append({"item": member, "z": z, "method": method, "median": typical,
                                  "direction": "high" if z > 0 else "low"})
    return {"anomalies": anomalies, "skipped": skipped}
