from django.urls import path
from apps.analysis.views import TriggerPullRequestAnalysisView, TriggerRepositoryAnalysisView
from apps.pull_requests.views import (
    PullRequestCommitsView,
    PullRequestDetailView,
    PullRequestFilesView,
    PullRequestSyncView,
)
from .views import (
    RepositoryBranchesView,
    RepositoryDetailView,
    RepositoryImportView,
    RepositoryListView,
    RepositoryPermissionDetailView,
    RepositoryPermissionsView,
    RepositorySyncView,
)

urlpatterns = [
    path("", RepositoryListView.as_view(), name="repo-list"),
    path("import/", RepositoryImportView.as_view(), name="repo-import"),
    path("<uuid:repo_id>/", RepositoryDetailView.as_view(), name="repo-detail"),
    path("<uuid:repo_id>/sync/", RepositorySyncView.as_view(), name="repo-sync"),
    path("<uuid:repo_id>/analyze/", TriggerRepositoryAnalysisView.as_view(), name="repo-analyze"),
    path("<uuid:repo_id>/branches/", RepositoryBranchesView.as_view(), name="repo-branches"),
    path("<uuid:repo_id>/permissions/", RepositoryPermissionsView.as_view(), name="repo-permissions"),
    path("<uuid:repo_id>/permissions/<uuid:user_id>/", RepositoryPermissionDetailView.as_view(), name="repo-permission-detail"),
    # Nested pull request endpoints
    path("<uuid:repo_id>/pulls/<int:pr_number>/", PullRequestDetailView.as_view(), name="pr-detail"),
    path("<uuid:repo_id>/pulls/<int:pr_number>/commits/", PullRequestCommitsView.as_view(), name="pr-commits"),
    path("<uuid:repo_id>/pulls/<int:pr_number>/files/", PullRequestFilesView.as_view(), name="pr-files"),
    path("<uuid:repo_id>/pulls/<int:pr_number>/sync/", PullRequestSyncView.as_view(), name="pr-sync"),
    path("<uuid:repo_id>/pulls/<int:pr_number>/analyze/", TriggerPullRequestAnalysisView.as_view(), name="pr-analyze"),
]
