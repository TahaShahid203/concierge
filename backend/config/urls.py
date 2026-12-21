from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path


def healthz(_request: object) -> HttpResponse:
    return HttpResponse("ok")


urlpatterns = [
    path("healthz", healthz),
    path("admin/", admin.site.urls),
    path("webhooks/", include("apps.ingest.urls")),
    path("api/", include("apps.api.urls")),
]
