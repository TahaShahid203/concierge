"""A few realistic conversations in different states, so the inbox is not empty on first look (demo only)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.catalog.models import Listing
from apps.conversations import services as conv
from apps.conversations.domain.enums import HandoffCategory, HandoffRaisedBy
from apps.conversations.models import Conversation, Message
from apps.people.models import Lead
from apps.viewings import services as viewings

INTRO = "Hi! I'm the Maple & Co virtual assistant (a human team supports me). "
FOOTER = "\n\nReply STOP at any time to opt out."


def chat(conversation: Conversation, turns: list[tuple[str, str]], start: dt.datetime) -> None:
    for i, (who, text) in enumerate(turns):
        at = start + dt.timedelta(minutes=i * 2)
        inbound = who == "lead"
        Message.objects.create(
            conversation=conversation,
            direction="INBOUND" if inbound else "OUTBOUND",
            sender="LEAD" if inbound else "BOT",
            body=text,
            created_at=at,
            status="RECEIVED" if inbound else "READ",
            gate_outcome="HANDLED" if inbound else "",
        )
    last = start + dt.timedelta(minutes=(len(turns) - 1) * 2)
    Conversation.all_objects.filter(pk=conversation.pk).update(
        message_count=len(turns),
        last_message_at=last,
        last_inbound_at=timezone.now(),
        last_message_preview=turns[-1][1][:150],
    )


class Command(BaseCommand):
    help = "Create four demo conversations (needs times, wants a human, bot handling, booked)."

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        now = timezone.now()
        elm, oak = Listing.objects.get(ref="ML-0001"), Listing.objects.get(ref="ML-0002")

        dana = Lead.objects.create(
            phone_number="+14155550101",
            name="Dana Whitfield",
            budget_max=40_000_000,
            bedrooms_min=2,
            timeline="ONE_TO_THREE_MONTHS",
        )
        c = Conversation.objects.create(lead=dana)
        chat(
            c,
            [
                ("lead", "Hi, I'm looking for a 2 bed under 400k"),
                (
                    "bot",
                    INTRO
                    + "I found two for you:\n1) Sunny 2-bed on Elm, 12 Elm St: $385,000\n2) Quiet 2-bed on Oak, 9 Oak Ave: $392,000"
                    + FOOTER,
                ),
                ("lead", "The Elm one looks great. Can I see it on Saturday morning?"),
                (
                    "bot",
                    "I've asked our team for viewing times for Sunny 2-bed on Elm and will come back to you shortly.",
                ),
            ],
            now - dt.timedelta(minutes=40),
        )
        conv.assign_handle(c, elm)
        conv.assign_handle(c, oak)
        viewings.request_viewing(c, dana, elm, "PRIVATE", preference="Saturday morning")

        marcus = Lead.objects.create(phone_number="+14155550102", name="Marcus Bell")
        c = Conversation.objects.create(lead=marcus)
        chat(
            c,
            [
                ("lead", "Hello, is the Oak Ave flat still available?"),
                ("bot", INTRO + "Yes, Quiet 2-bed on Oak (9 Oak Ave) is available at $392,000." + FOOTER),
                ("lead", "Great. I'd rather talk to a real person about the price."),
                ("bot", "I'm passing this to a team member who'll continue with you here."),
            ],
            now - dt.timedelta(minutes=15),
        )
        conv.create_handoff(
            c,
            HandoffCategory.PRICE_NEGOTIATION,
            HandoffRaisedBy.BOT,
            lead_wants="Marcus wants to discuss the price of the Oak Ave flat with a person.",
            already_done="Confirmed it is available at $392,000 and passed him to the team.",
            human_must_do="Call or message Marcus about the price of 9 Oak Ave.",
        )

        priya = Lead.objects.create(
            phone_number="+14155550103", name="Priya Nair", budget_max=70_000_000, bedrooms_min=3
        )
        c = Conversation.objects.create(lead=priya)
        chat(
            c,
            [
                ("lead", "Hi, do you have a 3 bedroom house with a garden?"),
                (
                    "bot",
                    INTRO
                    + "Yes: Family house by the river, 44 Willow Lane, has 4 bedrooms, a garden and a garage, at $640,000."
                    + FOOTER,
                ),
                ("lead", "Lovely, thanks!"),
                ("bot", "You're welcome! Would you like to arrange a viewing?"),
            ],
            now - dt.timedelta(hours=3),
        )

        sam = Lead.objects.create(
            phone_number="+14155550104", name="Sam Okafor", budget_max=40_000_000, bedrooms_min=2, timeline="ASAP"
        )
        c = Conversation.objects.create(lead=sam)
        chat(
            c,
            [
                ("lead", "Can I view the Elm St flat?"),
                ("bot", INTRO + "I've asked our team for times." + FOOTER),
                ("lead", "The second one works"),
                (
                    "bot",
                    "Please confirm: view Sunny 2-bed on Elm (12 Elm St) on Mon 22 Dec, 14:00. Reply YES to confirm.",
                ),
                ("lead", "yes"),
                (
                    "bot",
                    "You're booked: Sunny 2-bed on Elm (12 Elm St), Mon 22 Dec, 14:00. If your plans change just tell me and I'll cancel it for you.",
                ),
            ],
            now - dt.timedelta(days=1),
        )
        self.stdout.write("4 demo conversations created")
