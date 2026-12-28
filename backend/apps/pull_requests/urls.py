from django.urls import path
from .views import PullRequestListView

urlpatterns = [
    path("", PullRequestListView.as_view(), name="pr-list"),
]
