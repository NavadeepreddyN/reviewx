from django.urls import path
from .views import CodeQualitySummaryView

urlpatterns = [
    path("", CodeQualitySummaryView.as_view(), name="code-quality-summary"),
]
