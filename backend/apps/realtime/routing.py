from django.urls import path, re_path

from apps.realtime.consumers import SimulatorConsumer, StaffConsumer

websocket_urlpatterns = [
    path("ws/staff/", StaffConsumer.as_asgi()),
    re_path(r"^ws/sim/(?P<phone>[\w+]+)/$", SimulatorConsumer.as_asgi()),
]
