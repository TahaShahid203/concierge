"""Wipe conversations, leads, viewings, agent runs and staff chats; keep listings, documents and staff logins."""

from typing import Any

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from apps.agent.models import AgentRun, ProposedAction, StaffChatMessage
from apps.core.models import AuditEntry
from apps.crm.models import CRMSyncLog
from apps.ingest.models import InboundEvent
from apps.people.models import Lead
from apps.viewings.models import Viewing

# TRUNCATE ... CASCADE also clears everything that points at these (conversations, messages, handoffs,
# requests, bookings, consent events...). Listings, documents, areas, settings and staff are not pointed AT, so they stay.
WIPE = [Lead, Viewing, InboundEvent, AgentRun, StaffChatMessage, ProposedAction, AuditEntry, CRMSyncLog]


class Command(BaseCommand):
    help = "Reset the demo to a clean state (keeps listings, documents and staff accounts). Needs --yes."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--yes", action="store_true")
        parser.add_argument(
            "--no-chats", action="store_true", help="Leave the inbox empty instead of reloading the demo chats"
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if not options["yes"]:
            raise CommandError("This deletes all conversations and viewings. Re-run with --yes.")
        tables = ", ".join(connection.ops.quote_name(m._meta.db_table) for m in WIPE)
        with connection.cursor() as cursor:
            cursor.execute(f"TRUNCATE {tables} RESTART IDENTITY CASCADE")
        call_command("seed_demo")
        if not options["no_chats"]:
            call_command("seed_demo_chats")
        self.stdout.write(self.style.SUCCESS("Demo reset."))
