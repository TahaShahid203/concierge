from django.urls import path

from apps.ingest import views

urlpatterns = [
    path("whatsapp/", views.twilio_whatsapp),
    path("whatsapp/status/", views.twilio_status),
    path("simulator/", views.simulator),
    path("simulator/status/", views.simulator_status),
]
