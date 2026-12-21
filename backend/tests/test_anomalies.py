"""Unit tests for robust (median / MAD) anomaly detection (pure Python)."""
import math

import pytest

from transactions.analytics.anomalies import find_anomalies, mad, median, robust_z_scores


def test_median_and_mad():
    assert median([3, 1, 2]) == 2
    assert median([4, 1, 3, 2]) == 2.5
    # |x - 12| = 2, 1, 0, 1, 88 -> median 1
    assert mad([10, 11, 12, 13, 100]) == 1


def test_hand_computed_robust_z():
    z, method = robust_z_scores([10, 11, 12, 13, 100])
    assert method == "mad"
    assert z[4] == pytest.approx(0.6745 * 88 / 1)   # 59.4: clearly an outlier
    assert z[0] == pytest.approx(0.6745 * -2)


def test_one_huge_value_does_not_hide_itself():
    """With mean/std the outlier inflates the std and its own z-score stays small."""
    values = [20, 21, 19, 22, 20, 18, 21, 500]
    mean = sum(values) / len(values)
    std = math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))
    assert (500 - mean) / std < 3                      # classic z-score misses it
    z, _ = robust_z_scores(values)
    assert z[-1] > 3.5                                 # robust z-score catches it


def test_mad_zero_falls_back_to_mean_absolute_deviation():
    """Most values identical (a subscription), one price rise: MAD is 0."""
    values = [15.49] * 5 + [17.99]
    z, method = robust_z_scores(values)
    assert method == "meanad"
    mean_ad = 2.5 / 6
    assert z[-1] == pytest.approx(2.5 / (1.253314 * mean_ad))  # ~4.79 -> flagged
    assert z[0] == 0


def test_all_identical_values_have_no_anomalies():
    z, method = robust_z_scores([1850.0] * 6)
    assert method == "constant"
    assert z == [0.0] * 6


def _tx(i, category, amount):
    return {"id": i, "category": category, "amount": amount}


def test_find_anomalies_flags_per_group_and_reports_direction():
    items = [_tx(i, "Dining", a) for i, a in enumerate([18, 20, 22, 19, 21, 17, 23, 20, 412])]
    items += [_tx(100 + i, "Rent", 1850) for i in range(8)]
    result = find_anomalies(items, value=lambda t: t["amount"], group=lambda t: t["category"],
                            threshold=3.5, min_count=8, log=False)
    flagged = result["anomalies"]
    assert [a["item"]["id"] for a in flagged] == [8]
    assert flagged[0]["direction"] == "high"
    assert flagged[0]["median"] == 20
    assert flagged[0]["z"] > 3.5
    assert result["skipped"] == {}


def test_groups_with_too_little_data_are_skipped_not_guessed():
    items = [_tx(i, "Travel", a) for i, a in enumerate([100, 120, 5000])]
    result = find_anomalies(items, value=lambda t: t["amount"], group=lambda t: t["category"],
                            min_count=8)
    assert result["anomalies"] == []
    assert result["skipped"] == {"Travel": 3}


def test_log_scale_judges_ratios_not_differences():
    """Spending is right-skewed: on a log scale 2x the usual counts the same
    whether the usual is $10 or $1000."""
    base = [10, 11, 9, 10, 12, 8, 10, 11]
    small = find_anomalies([_tx(i, "c", a) for i, a in enumerate(base + [40])],
                           value=lambda t: t["amount"], group=lambda t: t["category"], log=True)
    big = find_anomalies([_tx(i, "c", a * 100) for i, a in enumerate(base + [40])],
                         value=lambda t: t["amount"], group=lambda t: t["category"], log=True)
    assert small["anomalies"][0]["z"] == pytest.approx(big["anomalies"][0]["z"])


def test_low_values_are_flagged_too():
    items = [_tx(i, "Rent", a) for i, a in enumerate([1850, 1850, 1850, 1840, 1860, 1850, 1855,
                                                       1845, 50])]
    result = find_anomalies(items, value=lambda t: t["amount"], group=lambda t: t["category"],
                            log=False)
    assert result["anomalies"][0]["direction"] == "low"
