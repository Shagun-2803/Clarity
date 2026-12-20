"""python manage.py seed_demo  -  create (or reset) a demo user with realistic data.

Running it again wipes and rebuilds only that user's categories and transactions,
so the demo is always in a known state. Never run it against a production
database: the demo password is public.
"""
import os
from datetime import date

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from transactions.demo_data import CATEGORIES, generate
from transactions.models import Category, Transaction

DEFAULT_PASSWORD = "demo-pass-2026"


class Command(BaseCommand):
    help = "Create or reset a demo user with about 6 months of realistic transactions."

    def add_arguments(self, parser):
        parser.add_argument("--username", default="demo")
        parser.add_argument("--password", default=None,
                            help=f"Defaults to $DEMO_PASSWORD, else '{DEFAULT_PASSWORD}'.")
        parser.add_argument("--months", type=int, default=6)
        parser.add_argument("--seed", type=int, default=42,
                            help="Random seed; the same seed gives the same data.")
        parser.add_argument("--end-date", default=None,
                            help="Last day of data, YYYY-MM-DD (default: today).")

    def handle(self, *args, **opts):
        try:
            end = date.fromisoformat(opts["end_date"]) if opts["end_date"] else date.today()
        except ValueError:
            raise CommandError("--end-date must look like 2026-12-20")
        if opts["months"] < 1:
            raise CommandError("--months must be at least 1")
        password = opts["password"] or os.environ.get("DEMO_PASSWORD") or DEFAULT_PASSWORD

        rows = generate(end=end, months=opts["months"], seed=opts["seed"])

        with transaction.atomic():  # all or nothing: never leave a half-seeded user
            user, created = User.objects.get_or_create(username=opts["username"])
            if not created and (user.is_staff or user.is_superuser):
                raise CommandError(f"'{user.username}' is a staff account; refusing to wipe it.")
            user.set_password(password)
            user.save()

            # Reset only this user's data. Transactions first (they point at categories).
            Transaction.objects.filter(user=user).delete()
            Category.objects.filter(user=user).delete()

            categories = {name: Category.objects.create(user=user, name=name)
                          for name in CATEGORIES}
            Transaction.objects.bulk_create(
                Transaction(user=user, category=categories[r.category], amount=r.amount,
                            transaction_type=r.transaction_type, date=r.date,
                            description=r.description)
                for r in rows
            )

        self.stdout.write(self.style.SUCCESS(
            f"Seeded '{user.username}': {len(rows)} transactions in {len(categories)} "
            f"categories, {rows[0].date if rows else end} to {end}."))
