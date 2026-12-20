"""Generate realistic, reproducible demo transactions.

This module is pure Python: no database and no Django models. It returns plain
dataclasses, so it is easy to unit-test. The seed_demo management command is the
only thing that writes the result to the database.

The data is designed to exercise the features built on top of it:

* Recurring payments (rent, salary, subscriptions, a weekly class) with
  realistic monthly/weekly gaps, for subscription detection.
* Everyday spending drawn from merchant lists with noisy, bank-style
  descriptions, for the category classifier. Some merchants are deliberately
  ambiguous ("UBER TRIP" is Transport, "Uber Eats order" is Dining).
* A few known outliers (ANOMALIES), for anomaly detection.
* A seasonal utility bill, so forecasts have a trend to follow.

Everything comes from one random.Random(seed), so the same arguments always
produce exactly the same list.
"""
from __future__ import annotations

import calendar
import math
import random
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

EXPENSE, INCOME = "EXPENSE", "INCOME"

INCOME_CATEGORIES = ("Salary", "Freelance")
CATEGORIES = (
    "Groceries", "Dining", "Transport", "Shopping", "Entertainment",
    "Health & Fitness", "Utilities", "Subscriptions", "Rent",
) + INCOME_CATEGORIES


@dataclass(frozen=True, order=True)
class DemoTransaction:
    date: date
    amount: Decimal
    transaction_type: str
    category: str
    description: str


@dataclass(frozen=True)
class Monthly:
    """A bill or payment that happens once a month on (about) the same day."""
    description: str
    category: str
    day: int
    amount: float
    jitter: float = 0.0          # standard deviation of random noise on the amount
    seasonal: float = 0.0        # +/- swing over the year (peaks in January)
    weekday_only: bool = False   # move weekend dates back to Friday (payroll)


@dataclass(frozen=True)
class Everyday:
    """Irregular spending: on each day it happens with probability `daily_p`."""
    category: str
    daily_p: float
    typical: float               # typical (mean) amount
    merchants: tuple[str, ...]


@dataclass(frozen=True)
class Anomaly:
    days_before_end: int
    amount: str
    category: str
    description: str


MONTHLY = (
    Monthly("RENT - Maple Court Apartments", "Rent", day=1, amount=1850.00),
    Monthly("ACME CORP PAYROLL", "Salary", day=25, amount=4200.00, weekday_only=True),
    Monthly("PLANET FITNESS MONTHLY", "Health & Fitness", day=3, amount=24.99),
    Monthly("NETFLIX.COM", "Subscriptions", day=7, amount=15.49),
    Monthly("Spotify USA", "Subscriptions", day=12, amount=11.99),
    Monthly("Comcast Xfinity internet", "Utilities", day=15, amount=59.99),
    Monthly("T-MOBILE AUTOPAY", "Utilities", day=18, amount=65.00, jitter=2.5),
    Monthly("PG&E ELECTRIC BILL", "Utilities", day=20, amount=85.00, jitter=6.0, seasonal=35.0),
)

WEEKLY_CLASS = ("CorePower Yoga weekly class", "Health & Fitness", 22.00)

EVERYDAY = (
    Everyday("Groceries", 0.28, 55.0, ("TRADER JOE'S", "WHOLE FOODS MKT", "SAFEWAY STORE",
                                       "Costco Wholesale", "Amazon Fresh order")),
    Everyday("Dining", 0.35, 18.0, ("STARBUCKS STORE", "Chipotle Mexican Grill", "Sweetgreen",
                                    "Joe's Pizza", "DoorDash order", "Uber Eats order",
                                    "Blue Bottle Coffee")),
    Everyday("Transport", 0.25, 21.0, ("UBER TRIP", "LYFT RIDE", "Shell gas station",
                                       "Chevron fuel", "Clipper card reload",
                                       "City parking meter")),
    Everyday("Shopping", 0.08, 60.0, ("AMAZON.COM order", "Target store", "IKEA",
                                      "Best Buy", "Uniqlo")),
    Everyday("Entertainment", 0.06, 35.0, ("AMC Theatres tickets", "Steam games purchase",
                                           "Ticketmaster concert", "Lucky Strike bowling")),
    Everyday("Health & Fitness", 0.03, 30.0, ("CVS Pharmacy", "Walgreens",
                                              "Dental clinic copay")),
)

# Deliberate outliers: far above what is normal for their category.
ANOMALIES = (
    Anomaly(18, "412.00", "Dining", "Anniversary dinner - Le Bernardin"),
    Anomaly(74, "2199.00", "Shopping", "Apple Store MacBook Pro"),
    Anomaly(131, "285.00", "Transport", "AAA tow truck service"),
)

LOCATIONS = ("SAN FRANCISCO CA", "OAKLAND CA", "BERKELEY CA", "DALY CITY CA")


def add_months(d: date, months: int) -> date:
    """Move a date by whole months, clamping the day (Mar 31 - 1 month = Feb 28)."""
    index = d.year * 12 + (d.month - 1) + months
    year, month = divmod(index, 12)
    month += 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def to_cents(value: float) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def lognormal_amount(rng: random.Random, typical: float, sigma: float = 0.45) -> Decimal:
    """Right-skewed positive amounts, like real spending (many small, a few large).

    If X ~ Normal(mu, sigma) then exp(X) has mean exp(mu + sigma^2 / 2), so
    choosing mu = ln(typical) - sigma^2 / 2 makes the mean equal `typical`.
    """
    mu = math.log(typical) - sigma ** 2 / 2
    return max(to_cents(rng.lognormvariate(mu, sigma)), Decimal("1.00"))


def bank_style(rng: random.Random, merchant: str) -> str:
    """Add the kind of noise real statements have: a store number and/or a city."""
    text = merchant
    if rng.random() < 0.4:
        text += f" #{rng.randint(100, 9999)}"
    if rng.random() < 0.3:
        text += f" {rng.choice(LOCATIONS)}"
    return text


def _type_for(category: str) -> str:
    return INCOME if category in INCOME_CATEGORIES else EXPENSE


def _month_starts(start: date, end: date):
    current = date(start.year, start.month, 1)
    while current <= end:
        yield current
        current = add_months(current, 1)


def generate(end: date, months: int = 6, seed: int = 42) -> list[DemoTransaction]:
    """Return demo transactions for the `months` months ending on `end` (inclusive)."""
    rng = random.Random(seed)
    start = add_months(end, -months)          # exclusive lower bound
    in_range = lambda d: start < d <= end     # noqa: E731
    out: list[DemoTransaction] = []

    # 1. Monthly bills and salary.
    for month_start in _month_starts(start, end):
        for bill in MONTHLY:
            last_day = calendar.monthrange(month_start.year, month_start.month)[1]
            day = month_start.replace(day=min(bill.day, last_day))
            if bill.weekday_only and day.weekday() >= 5:      # Sat/Sun -> Friday
                day -= timedelta(days=day.weekday() - 4)
            amount = bill.amount
            amount += bill.seasonal * math.cos(2 * math.pi * (day.month - 1) / 12)
            amount += rng.gauss(0, bill.jitter) if bill.jitter else 0.0
            if in_range(day):
                out.append(DemoTransaction(day, to_cents(amount), _type_for(bill.category),
                                           bill.category, bill.description))

    # 2. A weekly class on the same weekday.
    description, category, price = WEEKLY_CLASS
    day = start + timedelta(days=1 + (1 - (start.weekday() + 1)) % 7)  # first Tuesday after start
    while day <= end:
        out.append(DemoTransaction(day, to_cents(price), EXPENSE, category, description))
        day += timedelta(days=7)

    # 3. Everyday spending, one pass per day in a fixed category order.
    day = start + timedelta(days=1)
    while day <= end:
        for spec in EVERYDAY:
            if rng.random() < spec.daily_p:
                merchant = rng.choice(spec.merchants)
                out.append(DemoTransaction(day, lognormal_amount(rng, spec.typical), EXPENSE,
                                           spec.category, bank_style(rng, merchant)))
        day += timedelta(days=1)

    # 4. Occasional freelance income at irregular intervals.
    day = start + timedelta(days=rng.randint(10, 30))
    while day <= end:
        amount = to_cents(rng.uniform(300, 900))
        out.append(DemoTransaction(day, amount, INCOME, "Freelance", "Upwork freelance payout"))
        day += timedelta(days=rng.randint(35, 70))

    # 5. Known anomalies.
    for anomaly in ANOMALIES:
        day = end - timedelta(days=anomaly.days_before_end)
        if in_range(day):
            out.append(DemoTransaction(day, Decimal(anomaly.amount), EXPENSE,
                                       anomaly.category, anomaly.description))

    out.sort()
    return out
