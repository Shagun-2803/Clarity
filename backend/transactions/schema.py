"""Documentation-only serializers: the JSON shapes of the custom endpoints.

The analytics endpoints build plain dicts (see dashboard.py), so drf-spectacular
cannot see their shape. These classes describe it for the OpenAPI schema; they are
never used to validate or render data. tests/test_api_docs.py compares them with real
responses, so the docs fail a test instead of silently drifting.
"""
from rest_framework import serializers

from .models import Transaction

# --- POST /api/transactions/suggest-category/ ---------------------------------------


class SuggestionSerializer(serializers.Serializer):
    category = serializers.IntegerField()
    category_name = serializers.CharField()
    probability = serializers.FloatField(help_text="Posterior probability, 0-1.")


class SuggestCategoryResponseSerializer(serializers.Serializer):
    suggestions = SuggestionSerializer(many=True, help_text="Up to 3, most likely first.")
    trained_on = serializers.IntegerField(
        help_text="How many of your categorised transactions the model learned from.")


# --- GET /api/dashboard/forecast/ ---------------------------------------------------


class BacktestSerializer(serializers.Serializer):
    points = serializers.IntegerField(help_text="Months forecast only from earlier months.")
    mae_holt = serializers.FloatField(allow_null=True)
    mae_last_month = serializers.FloatField(allow_null=True,
                                            help_text='Baseline: "same as last month".')


class CategoryForecastSerializer(serializers.Serializer):
    category = serializers.IntegerField(allow_null=True, help_text="null = uncategorised.")
    category_name = serializers.CharField()
    history = serializers.ListField(child=serializers.FloatField(),
                                    help_text="Spending per month in history_months.")
    forecast = serializers.FloatField(allow_null=True)
    method = serializers.ChoiceField(choices=["holt", "last_value", "insufficient_data"])
    alpha = serializers.FloatField(allow_null=True)
    beta = serializers.FloatField(allow_null=True)
    spent_so_far = serializers.FloatField(help_text="Spent in the current month so far.")
    backtest = BacktestSerializer()


class ForecastTotalSerializer(serializers.Serializer):
    history = serializers.ListField(child=serializers.FloatField())
    forecast = serializers.FloatField(allow_null=True)
    spent_so_far = serializers.FloatField()


class ForecastResponseSerializer(serializers.Serializer):
    month = serializers.CharField(help_text="The month being forecast, YYYY-MM (the current one).")
    history_months = serializers.ListField(child=serializers.CharField(),
                                           help_text="Completed months used, YYYY-MM.")
    categories = CategoryForecastSerializer(many=True)
    total = ForecastTotalSerializer()
    backtest = BacktestSerializer()


# --- GET /api/dashboard/anomalies/ --------------------------------------------------


class AnomalySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    date = serializers.DateField()
    description = serializers.CharField(allow_blank=True)
    category = serializers.IntegerField(allow_null=True)
    category_name = serializers.CharField()
    amount = serializers.FloatField()
    median = serializers.FloatField(help_text="Typical (median) amount in this category.")
    z = serializers.FloatField(help_text="Robust z-score.")
    direction = serializers.ChoiceField(choices=["high", "low"])
    method = serializers.ChoiceField(choices=["mad", "meanad", "constant"])


class SkippedCategorySerializer(serializers.Serializer):
    category_name = serializers.CharField()
    count = serializers.IntegerField()


class AnomaliesResponseSerializer(serializers.Serializer):
    anomalies = AnomalySerializer(many=True)
    skipped = SkippedCategorySerializer(many=True,
                                        help_text="Categories with too few expenses to judge.")
    threshold = serializers.FloatField()
    min_count = serializers.IntegerField()
    log_scale = serializers.BooleanField()


# --- GET /api/transactions/recurring/ -----------------------------------------------


class RecurringPaymentSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    date = serializers.DateField()
    amount = serializers.FloatField()


class RecurringSeriesSerializer(serializers.Serializer):
    name = serializers.CharField()
    transaction_type = serializers.ChoiceField(choices=Transaction.TRANSACTION_TYPES)
    category = serializers.IntegerField(allow_null=True)
    category_name = serializers.CharField(allow_null=True)
    period = serializers.ChoiceField(choices=["weekly", "biweekly", "monthly", "yearly"])
    median_gap_days = serializers.FloatField()
    share_on_schedule = serializers.FloatField()
    occurrences = serializers.IntegerField()
    first_date = serializers.DateField()
    last_date = serializers.DateField()
    amount = serializers.FloatField(help_text="Median of the last 3 payments.")
    monthly_cost = serializers.FloatField()
    next_expected = serializers.DateField()
    status = serializers.ChoiceField(choices=["active", "overdue"])
    transactions = RecurringPaymentSerializer(many=True)


class MonthlyTotalSerializer(serializers.Serializer):
    expense = serializers.FloatField()
    income = serializers.FloatField()


class RecurringResponseSerializer(serializers.Serializer):
    series = RecurringSeriesSerializer(many=True)
    monthly_total = MonthlyTotalSerializer()
