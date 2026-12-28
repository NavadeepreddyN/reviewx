from django.urls import path
from .views import (
    GitHubAvailableReposView,
    GitHubConnectionDeleteView,
    GitHubConnectionListCreateView,
    GitHubConnectionVerifyView,
    IntegrationsStatusView,
    WebhookEventListView,
)

urlpatterns = [
    path("status/", IntegrationsStatusView.as_view(), name="integrations-status"),
    path("github/", GitHubConnectionListCreateView.as_view(), name="github-connections"),
    path("github/<uuid:conn_id>/", GitHubConnectionDeleteView.as_view(), name="github-connection-delete"),
    path("github/<uuid:conn_id>/verify/", GitHubConnectionVerifyView.as_view(), name="github-connection-verify"),
    path("github/<uuid:conn_id>/available-repos/", GitHubAvailableReposView.as_view(), name="github-available-repos"),
    path("webhooks/", WebhookEventListView.as_view(), name="webhook-events"),
]
