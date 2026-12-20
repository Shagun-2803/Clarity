"""Unit tests for turning transactions into complete-month series."""
from datetime import date

from transactions.analytics.monthly import month_key, monthly_series, shift_month


def test_shift_month_across_years():
    assert shift_month((2026, 12), 1) == (2027, 1)
    assert shift_month((2026, 1), -1) == (2025, 12)
    assert month_key((2026, 3)) == "2026-03"


def test_excludes_partial_first_month_and_current_month_and_zero_fills():
    rows = [
        (date(2026, 6, 22), "Dining", 10.0),   # first month: partial, excluded
        (date(2026, 7, 3), "Dining", 20.0),
        (date(2026, 7, 9), "Dining", 5.0),
        (date(2026, 7, 9), "Rent", 1850.0),
        (date(2026, 9, 1), "Rent", 1850.0),    # August has no Rent -> 0.0
        (date(2026, 12, 2), "Dining", 7.0),    # current month: "spent so far"
    ]
    result = monthly_series(rows, today=date(2026, 12, 20))
    assert result["months"] == [(2026, 7), (2026, 8), (2026, 9), (2026, 10), (2026, 11)]
    assert result["current"] == (2026, 12)
    assert result["series"]["Dining"] == [25.0, 0.0, 0.0, 0.0, 0.0]
    assert result["series"]["Rent"] == [1850.0, 0.0, 1850.0, 0.0, 0.0]
    assert result["so_far"] == {"Dining": 7.0}


def test_no_rows():
    result = monthly_series([], today=date(2026, 12, 20))
    assert result["months"] == [] and result["series"] == {}


def test_data_only_in_current_month_has_no_complete_months():
    result = monthly_series([(date(2026, 12, 1), "Dining", 5.0)], today=date(2026, 12, 20))
    assert result["months"] == []
    assert result["series"] == {"Dining": []}
    assert result["so_far"] == {"Dining": 5.0}


def test_future_dated_rows_are_ignored():
    rows = [(date(2026, 7, 1), "Dining", 5.0), (date(2027, 2, 1), "Dining", 999.0)]
    result = monthly_series(rows, today=date(2026, 12, 20))
    assert sum(result["series"]["Dining"]) == 0.0  # July is the excluded first month
    assert result["so_far"] == {}
