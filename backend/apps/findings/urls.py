from django.urls import path
from .views import FindingDetailView, FindingListView

urlpatterns = [
    path("", FindingListView.as_view(), name="finding-list"),
    path("<uuid:finding_id>/", FindingDetailView.as_view(), name="finding-detail"),
]
