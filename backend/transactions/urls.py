from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import AnomaliesView, CategoryViewSet, ForecastView, TransactionViewSet

router = DefaultRouter()
router.register(r'transactions', TransactionViewSet, basename='transaction')
router.register(r'categories', CategoryViewSet, basename='category')

urlpatterns = [
    path('dashboard/forecast/', ForecastView.as_view(), name='dashboard-forecast'),
    path('dashboard/anomalies/', AnomaliesView.as_view(), name='dashboard-anomalies'),
    path('', include(router.urls)),
]
