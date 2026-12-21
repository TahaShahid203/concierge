from typing import Any

from django.core.management.base import BaseCommand

from apps.catalog.models import Document, Listing
from apps.catalog.services import index_document, index_listing


class Command(BaseCommand):
    help = "(Re)build searchable chunks with the configured embedding model."

    def handle(self, *args: Any, **options: Any) -> None:
        n = sum(index_listing(listing) for listing in Listing.objects.exclude(status="SOLD").select_related("area"))
        n += sum(index_document(d) for d in Document.objects.all())
        self.stdout.write(f"indexed {n} chunks")
