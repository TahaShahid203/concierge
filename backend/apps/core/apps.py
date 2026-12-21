from django.apps import AppConfig
from django.conf import settings


class CoreConfig(AppConfig):
    name = "apps.core"

    def ready(self) -> None:
        if getattr(settings, "SIM_CLOCK_ENABLED", False):
            from apps.core import clock

            clock.install()
