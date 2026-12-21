from typing import Any

from django.core.management.base import BaseCommand

from apps.agent import prompts


class Command(BaseCommand):
    help = "Rewrite PROMPTS_LOCK.json after an intentional prompt change (bump its version first)."

    def handle(self, *args: Any, **options: Any) -> None:
        prompts.write_lock()
        self.stdout.write("PROMPTS_LOCK.json updated")
