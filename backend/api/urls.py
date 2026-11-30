from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .ai_views import AIStatusView, JobSuggestView, ScheduleExplainView
from .notification_views import NotificationsReadView, NotificationsView
from .views import (
    ChangePasswordView,
    DashboardView,
    GeocodeLookupView,
    JobCategoriesView,
    JobViewSet,
    LoginView,
    LogoutView,
    MapJobsView,
    MeView,
    OrganizationView,
    RegisterView,
    ScheduleGenerateView,
    ScheduleMetricsView,
    ScheduleView,
    SkillViewSet,
    TechnicianArriveView,
    TechnicianCompleteView,
    TechnicianIncompleteView,
    TechnicianJobsView,
    TechnicianNotViableView,
    TechnicianViewSet,
    UserViewSet,
    get_csrf_token,
    health_check,
)

router = SimpleRouter()  # SimpleRouter: no auto-generated API root view
router.register("users", UserViewSet, basename="user")
router.register("technicians", TechnicianViewSet, basename="technician")
router.register("jobs", JobViewSet, basename="job")

urlpatterns = [
    path("health/", health_check, name="health_check"),
    path("skills/", SkillViewSet.as_view(), name="skills"),
    path("job-categories/", JobCategoriesView.as_view(), name="job-categories"),
    path("auth/csrf/", get_csrf_token, name="csrf"),
    path("auth/register/", RegisterView.as_view(), name="register"),
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
    path("auth/me/", MeView.as_view(), name="me"),
    path("auth/change-password/", ChangePasswordView.as_view(), name="change-password"),
    path("geocode/lookup/", GeocodeLookupView.as_view(), name="geocode-lookup"),
    path("map/jobs/", MapJobsView.as_view(), name="map-jobs"),
    path("organization/", OrganizationView.as_view(), name="organization"),
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("schedule/", ScheduleView.as_view(), name="schedule"),
    path("schedule/metrics/", ScheduleMetricsView.as_view(), name="schedule-metrics"),
    path(
        "schedule/generate/", ScheduleGenerateView.as_view(), name="schedule-generate"
    ),
    path("technician/me/jobs/", TechnicianJobsView.as_view(), name="technician-jobs"),
    path(
        "technician/me/jobs/<int:pk>/arrive/",
        TechnicianArriveView.as_view(),
        name="technician-job-arrive",
    ),
    path(
        "technician/me/jobs/<int:pk>/complete/",
        TechnicianCompleteView.as_view(),
        name="technician-job-complete",
    ),
    path(
        "technician/me/jobs/<int:pk>/not-viable/",
        TechnicianNotViableView.as_view(),
        name="technician-job-not-viable",
    ),
    path(
        "technician/me/jobs/<int:pk>/incomplete/",
        TechnicianIncompleteView.as_view(),
        name="technician-job-incomplete",
    ),
    path("notifications/", NotificationsView.as_view(), name="notifications"),
    path(
        "notifications/read/",
        NotificationsReadView.as_view(),
        name="notifications-read",
    ),
    path("ai/status/", AIStatusView.as_view(), name="ai-status"),
    path("jobs/suggest/", JobSuggestView.as_view(), name="job-suggest"),
    path("schedule/explain/", ScheduleExplainView.as_view(), name="schedule-explain"),
    path("", include(router.urls)),
]
