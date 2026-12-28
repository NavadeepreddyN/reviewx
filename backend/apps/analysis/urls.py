from django.urls import path
from .views import AnalysisRunCancelView, AnalysisRunDetailView, AnalysisRunListView

urlpatterns = [
    path("", AnalysisRunListView.as_view(), name="analysis-run-list"),
    path("<uuid:run_id>/", AnalysisRunDetailView.as_view(), name="analysis-run-detail"),
    path("<uuid:run_id>/cancel/", AnalysisRunCancelView.as_view(), name="analysis-run-cancel"),
]
