from django.contrib import admin
from django.db import connection
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.integrations.views import GitHubWebhookReceiverView
from apps.organizations.views import InvitationAcceptView


class HealthCheckView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        db_status = "ok"
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception:
            db_status = "unavailable"
        return Response(
            {
                "service": "reviewx-api",
                "status": "ok" if db_status == "ok" else "degraded",
                "database": db_status,
                "version": "1.0.0",
            },
            status=200 if db_status == "ok" else 503,
        )


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health/", HealthCheckView.as_view(), name="health-check"),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/invitations/accept/", InvitationAcceptView.as_view(), name="invitation-accept"),
    path("api/v1/integrations/github/webhooks/", GitHubWebhookReceiverView.as_view(), name="github-webhook-receiver"),
    path("api/v1/orgs/", include("apps.organizations.urls")),
    path("api/v1/orgs/<slug:org_slug>/integrations/", include("apps.integrations.urls")),
    path("api/v1/orgs/<slug:org_slug>/repos/", include("apps.repositories.urls")),
    path("api/v1/orgs/<slug:org_slug>/pull-requests/", include("apps.pull_requests.urls")),
    path("api/v1/orgs/<slug:org_slug>/analysis-runs/", include("apps.analysis.urls")),
    path("api/v1/orgs/<slug:org_slug>/findings/", include("apps.findings.urls")),
    path("api/v1/orgs/<slug:org_slug>/quality/", include("apps.code_quality.urls")),
    path("api/v1/orgs/<slug:org_slug>/security/", include("apps.security.urls")),
    path("api/v1/orgs/<slug:org_slug>/analytics/", include("apps.analytics.urls")),
    path("api/v1/orgs/<slug:org_slug>/rules/", include("apps.custom_rules.urls")),
    path("api/v1/orgs/<slug:org_slug>/audit-events/", include("apps.audit.urls")),
    path("api/v1/orgs/<slug:org_slug>/notifications/", include("apps.notifications.urls")),
    # OpenAPI schema & docs
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]
