from django.urls import path
from .views import (
    NotificationListView,
    NotificationMarkAllReadView,
    NotificationMarkReadView,
    NotificationUnreadCountView,
)

urlpatterns = [
    path("", NotificationListView.as_view(), name="org-notifications"),
    path("unread-count/", NotificationUnreadCountView.as_view(), name="org-notifications-unread-count"),
    path("read-all/", NotificationMarkAllReadView.as_view(), name="org-notifications-read-all"),
    path("<uuid:notif_id>/read/", NotificationMarkReadView.as_view(), name="org-notification-read"),
]
