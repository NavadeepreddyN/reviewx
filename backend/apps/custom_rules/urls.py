from django.urls import path
from .views import CustomRuleDetailView, CustomRuleListCreateView

urlpatterns = [
    path("", CustomRuleListCreateView.as_view(), name="custom-rule-list-create"),
    path("<uuid:rule_id>/", CustomRuleDetailView.as_view(), name="custom-rule-detail"),
]
