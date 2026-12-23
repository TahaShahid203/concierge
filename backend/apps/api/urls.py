from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView
from rest_framework.routers import DefaultRouter

from apps.api import views

router = DefaultRouter()
router.register("conversations", views.ConversationViewSet, basename="conversation")
router.register("viewing-requests", views.ViewingRequestViewSet, basename="viewing-request")
router.register("viewings", views.ViewingViewSet, basename="viewing")
router.register("leads", views.LeadViewSet, basename="lead")
router.register("listings", views.ListingViewSet, basename="listing")
router.register("areas", views.AreaViewSet, basename="area")
router.register("documents", views.DocumentViewSet, basename="document")
router.register("staff", views.StaffViewSet, basename="staff")
router.register("handoffs", views.HandoffViewSet, basename="handoff")
router.register("runs", views.AgentRunViewSet, basename="run")
router.register("events", views.InboundEventViewSet, basename="event")
router.register("audit", views.AuditViewSet, basename="audit")

urlpatterns = [
    path("auth/csrf/", views.csrf),
    path("auth/login/", views.login_view),
    path("auth/logout/", views.logout_view),
    path("auth/me/", views.me),
    path("settings/", views.agency_settings),
    path("assistant/messages/", views.assistant_messages),
    path("assistant/actions/<int:action_id>/<str:decision>/", views.assistant_action),
    path("geocode/", views.geocode),
    path("health/", views.health),
    path("forms/qualification/", views.forms),
    path("sim/send/", views.sim_send),
    path("sim/history/", views.sim_history),
    path("sim/receipt/", views.sim_receipt),
    path("sim/clock/", views.sim_clock),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("", include(router.urls)),
]
