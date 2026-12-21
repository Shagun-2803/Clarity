from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets, permissions, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from . import dashboard
from .filters import TransactionFilter
from .models import Transaction, Category
from .serializers import (CategorySerializer, SuggestCategoryInputSerializer,
                          TransactionSerializer)
from .schema import (AnomaliesResponseSerializer, ForecastResponseSerializer,
                     RecurringResponseSerializer, SuggestCategoryResponseSerializer)
from .suggestions import suggest_categories


class CategoryViewSet(viewsets.ModelViewSet):
    # Class-level queryset only tells the schema generator the model; requests always
    # go through get_queryset(), which filters by the logged-in user.
    queryset = Category.objects.none()
    serializer_class = CategorySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Category.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

class TransactionViewSet(viewsets.ModelViewSet):
    queryset = Transaction.objects.none()  # for the schema only, see CategoryViewSet
    serializer_class = TransactionSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_class = TransactionFilter
    ordering_fields = ['date', 'amount']

    def get_queryset(self):
        return Transaction.objects.filter(user=self.request.user).order_by('-date', '-created_at')

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @extend_schema(responses=RecurringResponseSerializer)
    @action(detail=False, methods=["get"], filter_backends=[], pagination_class=None)
    def recurring(self, request):
        """Recurring payments detected in the user's history, with next expected dates."""
        return Response(dashboard.recurring_for_user(request.user))

    @extend_schema(request=SuggestCategoryInputSerializer,
                   responses=SuggestCategoryResponseSerializer)
    @action(detail=False, methods=["post"], url_path="suggest-category", filter_backends=[])
    def suggest_category(self, request):
        """Top-3 categories for a description, from this user's own history."""
        data = SuggestCategoryInputSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return Response(suggest_categories(request.user, data.validated_data["description"],
                                           data.validated_data.get("transaction_type")))


class ForecastView(APIView):
    """Next-month spending forecast per category (Holt), with a backtest."""

    @extend_schema(responses=ForecastResponseSerializer)
    def get(self, request):
        return Response(dashboard.forecast_for_user(request.user))


class AnomaliesView(APIView):
    """Expenses that are unusual for their category (robust z-score)."""

    @extend_schema(responses=AnomaliesResponseSerializer)
    def get(self, request):
        return Response(dashboard.anomalies_for_user(request.user))
