from django.urls import path
from .views import DashboardOverviewView, EngineeringAnalyticsView

urlpatterns = [
    path("", EngineeringAnalyticsView.as_view(), name="analytics-overview"),
    path("dashboard/", DashboardOverviewView.as_view(), name="analytics-dashboard"),
]
