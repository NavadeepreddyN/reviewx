from django.urls import path
from .views import SecurityOverviewView

urlpatterns = [
    path("", SecurityOverviewView.as_view(), name="security-overview"),
]
