"""Detect recurring payments (subscriptions, bills, salary) from transaction history.

Two steps, both deliberately simple so every decision can be explained:

1. Group transactions that are "the same merchant".
   A description is reduced to its words (lower-case, numbers dropped, so store
   ids like "#1234" disappear) and only the first MERCHANT_WORDS (2) are kept:
   banks put the merchant name first and append locations after it
   ("ACME CORP PAYROLL OAKLAND CA" -> "acme corp"). A key that starts with a
   shorter key ("ikea san" starts with "ikea") is then folded into it, for
   one-word merchants. Income and expenses are kept apart.

2. Check that the dates are regular.
   Take the gaps in days between consecutive (distinct) dates. The series is
   recurring when
     * the median gap falls in a known period's window (weekly 6-8 days,
       biweekly 12-16, monthly 25-35, yearly 350-380), and
     * a large share of gaps (MIN_SHARE) is on schedule. A gap of about two periods
       also counts as on schedule: one missed or skipped payment should not hide
       a subscription.
   The median makes the check robust to one odd gap; the share is the
   "low variance" test: erratic gaps around 30 days have the right median but
   fail it.
"""
from __future__ import annotations

import calendar
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Callable, Hashable, Iterable, Sequence

from transactions.ml.naive_bayes import tokenize

MIN_OCCURRENCES = 3
MERCHANT_WORDS = 2
MIN_SHARE = 0.7   # chosen on dev seeds by `manage.py evaluate_recurring`
DAYS_PER_MONTH = 365.25 / 12


@dataclass(frozen=True)
class Period:
    name: str
    days: float      # average length, used for monthly cost and lateness
    low: int         # gap window, inclusive
    high: int


PERIODS = (
    Period("weekly", 7, 6, 8),
    Period("biweekly", 14, 12, 16),
    Period("monthly", DAYS_PER_MONTH, 25, 35),
    Period("yearly", 365.25, 350, 380),
)


def merchant_key(description: str) -> tuple[str, ...]:
    return tuple(tokenize(description))


def group_key(description: str) -> tuple[str, ...]:
    return merchant_key(description)[:MERCHANT_WORDS]


def cluster_keys(keys: Iterable[tuple[str, ...]]) -> dict[tuple, tuple]:
    """Map every key to the shortest other key that is a word-prefix of it (or itself)."""
    roots: list[tuple] = []
    mapping = {}
    for key in sorted(set(keys), key=lambda k: (len(k), k)):
        root = next((r for r in roots if key[:len(r)] == r), None)
        if root is None:
            roots.append(key)
            root = key
        mapping[key] = root
    return mapping


def detect_period(gaps: Sequence[int], min_share: float = MIN_SHARE) -> dict | None:
    """Which period these gaps follow, or None if they are not regular."""
    if not gaps:
        return None
    median_gap = statistics.median(gaps)
    for period in PERIODS:
        if period.low <= median_gap <= period.high:
            on_schedule = sum(period.low <= g <= period.high
                              or 2 * period.low <= g <= 2 * period.high for g in gaps)
            share = on_schedule / len(gaps)
            if share >= min_share:
                return {"period": period.name, "period_days": period.days,
                        "median_gap": median_gap, "share": share}
            return None
    return None


def _add_months(d: date, months: int, day: int | None = None) -> date:
    index = d.year * 12 + d.month - 1 + months
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(day or d.day, calendar.monthrange(year, month)[1]))


def next_expected(last: date, period: str, day_of_month: int | None = None) -> date:
    """Next charge date. Monthly/yearly keep the calendar day (31st -> end of month)."""
    if period == "weekly":
        return last + timedelta(days=7)
    if period == "biweekly":
        return last + timedelta(days=14)
    if period == "monthly":
        return _add_months(last, 1, day_of_month)
    if period == "yearly":
        return _add_months(last, 12, day_of_month)
    raise ValueError(period)


def _display_name(descriptions: list[str]) -> str:
    counts = Counter(d.strip() for d in descriptions)
    return min(counts, key=lambda d: (-counts[d], len(d), d))


def find_recurring(items: Iterable, date: Callable, description: Callable, amount: Callable,
                   kind: Callable[[object], Hashable], today,
                   min_occurrences: int = MIN_OCCURRENCES,
                   min_share: float = MIN_SHARE, detect: Callable | None = None) -> list[dict]:
    """`detect(gaps)` can replace the gap rule (used by the evaluation to compare rules)."""
    detect = detect or (lambda gaps: detect_period(gaps, min_share))
    items = list(items)
    keys = {id(item): group_key(description(item)) for item in items}
    roots = cluster_keys(k for k in keys.values() if k)

    groups = defaultdict(list)
    for item in items:
        if keys[id(item)]:
            groups[(kind(item), roots[keys[id(item)]])].append(item)

    found = []
    for (group_kind, key), members in groups.items():
        members.sort(key=date)
        first_per_day = {}
        for m in members:
            first_per_day.setdefault(date(m), m)
        dates = sorted(first_per_day)
        if len(dates) < min_occurrences:
            continue
        gaps = [(b - a).days for a, b in zip(dates, dates[1:])]
        detected = detect(gaps)
        if detected is None:
            continue

        period = next(p for p in PERIODS if p.name == detected["period"])
        amounts = [float(amount(first_per_day[d])) for d in dates]
        typical = statistics.median(amounts[-3:])        # follows a recent price change
        day_of_month = Counter(d.day for d in dates).most_common(1)[0][0]
        upcoming = next_expected(dates[-1], period.name, day_of_month)
        grace = timedelta(days=period.high - period.days)
        found.append({
            "key": " ".join(key),
            "name": _display_name([description(m) for m in members]),
            "kind": group_kind,
            "period": period.name,
            "median_gap": detected["median_gap"],
            "share_on_schedule": round(detected["share"], 2),
            "occurrences": len(dates),
            "first_date": dates[0],
            "last_date": dates[-1],
            "amount": typical,
            "monthly_cost": typical * DAYS_PER_MONTH / period.days,
            "next_expected": upcoming,
            "status": "overdue" if today > upcoming + grace else "active",
            "items": [first_per_day[d] for d in dates],
        })
    found.sort(key=lambda s: (str(s["kind"]), -s["monthly_cost"], s["name"]))
    return found
