"""Turn dated amounts into one total per complete calendar month (pure Python)."""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Hashable, Iterable

Month = tuple[int, int]  # (year, month)


def shift_month(month: Month, delta: int) -> Month:
    index = month[0] * 12 + (month[1] - 1) + delta
    return index // 12, index % 12 + 1


def month_key(month: Month) -> str:
    return f"{month[0]:04d}-{month[1]:02d}"


def monthly_series(rows: Iterable[tuple[date, Hashable, float]], today: date) -> dict:
    """Group (date, key, amount) rows into monthly totals per key.

    Only *complete* months form the history:
      * the current month is still in progress -> returned separately as so_far;
      * the first month with data is usually partial (people start mid-month),
        so it is left out rather than read as a sudden drop in spending;
      * months without spending in a key count as 0, not as missing.
    Rows dated after the current month are ignored.
    """
    current = (today.year, today.month)
    totals: dict = defaultdict(lambda: defaultdict(float))
    so_far: dict = defaultdict(float)
    first = None
    for day, key, amount in rows:
        month = (day.year, day.month)
        if month > current:
            continue
        first = month if first is None or month < first else first
        if month == current:
            so_far[key] += float(amount)
        else:
            totals[key][month] += float(amount)
    if first is None:
        return {"months": [], "series": {}, "so_far": {}, "current": current}

    months = []
    month = shift_month(first, 1)
    while month < current:
        months.append(month)
        month = shift_month(month, 1)
    keys = set(totals) | set(so_far)
    series = {key: [round(totals[key].get(m, 0.0), 2) for m in months] for key in keys}
    return {"months": months, "series": series, "so_far": dict(so_far), "current": current}
