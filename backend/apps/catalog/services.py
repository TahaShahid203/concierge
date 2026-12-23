"""Catalog operations: indexing text for search, structured listing search, soft-delete cascades."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.db.models import Min, Q, QuerySet
from django.utils import timezone
from pgvector.django import CosineDistance

from apps.catalog.domain.enums import DocumentKind, ListingStatus
from apps.catalog.embeddings import get_embedder
from apps.catalog.models import Area, Chunk, Document, Listing
from apps.core.domain.money import format_money, from_cents, to_cents
from apps.core.services import write_audit

SEARCHABLE_STATUSES = (ListingStatus.AVAILABLE, ListingStatus.UNDER_OFFER)
CHUNK_CHARS = 400
RETRIEVAL_MIN_SCORE = 0.2


def chunk_text(text: str, limit: int = CHUNK_CHARS) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    chunks: list[str] = []
    current = ""
    for sentence in filter(None, (s.strip() for s in sentences)):
        if current and len(current) + len(sentence) + 1 > limit:
            chunks.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current)
    return chunks


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@transaction.atomic
def index_listing(listing: Listing) -> int:
    embedder = get_embedder()
    Chunk.objects.filter(listing=listing).delete()
    header = f"{listing.title}. {listing.address_line}, {listing.area.name}."
    pieces = chunk_text(f"{listing.description}") or [""]
    texts = [f"{header} {p}".strip() for p in pieces]
    vectors = embedder.embed(texts)
    Chunk.objects.bulk_create(
        Chunk(listing=listing, ord=i, text=t, embedding=v, embedding_model=embedder.model_name)
        for i, (t, v) in enumerate(zip(texts, vectors, strict=True))
    )
    return len(texts)


@transaction.atomic
def index_document(document: Document) -> int:
    embedder = get_embedder()
    document.content_hash = _content_hash(document.body)
    document.save(update_fields=["content_hash", "updated_at"])
    Chunk.objects.filter(document=document).delete()
    texts = [f"{document.title}. {p}" for p in chunk_text(document.body)]
    vectors = embedder.embed(texts)
    Chunk.objects.bulk_create(
        Chunk(document=document, ord=i, text=t, embedding=v, embedding_model=embedder.model_name)
        for i, (t, v) in enumerate(zip(texts, vectors, strict=True))
    )
    return len(texts)


def embedding_status() -> dict[str, Any]:
    """Which documents/listings have chunks from the configured embedding model."""
    model = get_embedder().model_name
    docs = Document.objects.exclude(chunks__embedding_model=model).count()
    listings = Listing.objects.exclude(status=ListingStatus.SOLD).exclude(chunks__embedding_model=model).count()
    return {"model": model, "documents_missing": docs, "listings_missing": listings}


def assert_embedding_coverage() -> None:
    """Startup check: refuse to run when the configured model has no chunks for some content."""
    status = embedding_status()
    if status["documents_missing"] or status["listings_missing"]:
        raise RuntimeError(
            f"Embedding model {status['model']!r} is missing chunks for "
            f"{status['documents_missing']} documents and {status['listings_missing']} listings. "
            "Run `manage.py reindex`."
        )


@dataclass(frozen=True)
class SearchFilters:
    max_price: int | None = None  # whole currency units
    min_price: int | None = None
    bedrooms_min: int | None = None
    areas: tuple[str, ...] = ()
    property_type: str | None = None
    features: tuple[str, ...] = ()
    text_query: str | None = None

    def is_empty(self) -> bool:
        return not any(
            (
                self.max_price,
                self.min_price,
                self.bedrooms_min,
                self.areas,
                self.property_type,
                self.features,
                self.text_query,
            )
        )


def _listing_queryset(filters: SearchFilters) -> QuerySet[Listing]:
    qs = Listing.objects.filter(status__in=SEARCHABLE_STATUSES).select_related("area")
    if filters.max_price is not None:
        qs = qs.filter(price__lte=to_cents(filters.max_price))
    if filters.min_price is not None:
        qs = qs.filter(price__gte=to_cents(filters.min_price))
    if filters.bedrooms_min is not None:
        qs = qs.filter(bedrooms__gte=filters.bedrooms_min)
    if filters.areas:
        qs = qs.filter(area__slug__in=filters.areas)
    if filters.property_type:
        qs = qs.filter(property_type=filters.property_type)
    if filters.features:
        qs = qs.filter(features__contains=list(filters.features))
    return qs


def search_listings(filters: SearchFilters, limit: int = 3) -> list[Listing]:
    """SQL filters first, then (optionally) semantic ranking inside the small filtered set."""
    qs = _listing_queryset(filters)
    if not filters.text_query:
        return list(qs.order_by("price", "id")[:limit])
    embedder = get_embedder()
    qvec = embedder.embed([filters.text_query])[0]
    ranked = (
        Chunk.objects.filter(listing__in=qs, embedding_model=embedder.model_name)
        .annotate(distance=CosineDistance("embedding", qvec))
        .order_by("distance")
        .values_list("listing_id", flat=True)[:50]
    )
    order: list[int] = []
    for listing_id in ranked:
        if listing_id not in order:
            order.append(listing_id)
    by_id = {obj.id: obj for obj in qs}
    result = [by_id[i] for i in order if i in by_id]
    result += [obj for obj in qs.order_by("price", "id") if obj.id not in order]
    return result[:limit]


def search_chunks(
    query: str,
    scope: str = "ANY",
    listing: Listing | None = None,
    limit: int = 3,
    min_score: float = RETRIEVAL_MIN_SCORE,
) -> list[dict[str, Any]]:
    """Semantic search over prose. Returns [] when nothing is relevant enough: say 'I don't know'."""
    embedder = get_embedder()
    qvec = embedder.embed([query])[0]
    qs = Chunk.objects.filter(embedding_model=embedder.model_name)
    qs = qs.filter(
        Q(document__isnull=False, document__deleted_at__isnull=True)
        | Q(listing__isnull=False, listing__deleted_at__isnull=True, listing__status__in=SEARCHABLE_STATUSES)
    )
    if listing is not None:
        # That listing's own text, plus the knowledge entries (FAQ, policy, neighbourhood notes) of the requested kind.
        notes = Q(document__isnull=False)
        if scope in {k.value for k in DocumentKind}:
            notes &= Q(document__kind=scope)
        qs = qs.filter(Q(listing=listing) | notes)
    elif scope == "LISTING_DESCRIPTION":
        qs = qs.filter(listing__isnull=False)
    elif scope in {k.value for k in DocumentKind}:
        qs = qs.filter(document__kind=scope)
    rows = qs.annotate(distance=CosineDistance("embedding", qvec)).order_by("distance")[:limit]
    results = []
    for chunk in rows:
        score = 1 - float(chunk.distance)
        if score < min_score:
            continue
        results.append(
            {
                "text": chunk.text,
                "score": round(score, 3),
                "source": chunk.document.title if chunk.document else (chunk.listing.title if chunk.listing else ""),
                "listing_ref": chunk.listing.ref if chunk.listing else None,
            }
        )
    return results


def listing_card(listing: Listing) -> dict[str, Any]:
    return {
        "ref": listing.ref,
        "title": listing.title,
        "address_line": listing.address_line,
        "area": listing.area.name,
        "city": listing.city,
        "property_type": listing.property_type,
        "bedrooms": listing.bedrooms,
        "bathrooms": listing.bathrooms,
        "floor_area_sqm": listing.floor_area_sqm,
        "price": from_cents(listing.price),
        "price_display": format_money(listing.price, listing.currency),
        "status": listing.status,
        "features": listing.features,
        "available_from": listing.available_from.isoformat() if listing.available_from else None,
    }


def cheapest_available_price() -> int | None:
    price: int | None = Listing.objects.filter(status=ListingStatus.AVAILABLE).aggregate(m=Min("price"))["m"]
    return price


def soft_delete_listing(listing: Listing, staff: Any = None, *, notify: bool = True) -> dict[str, Any]:
    """Hide a listing, cancel what depends on it and tell the people affected. See `apps.core.removal`."""
    from apps.core import removal

    return removal.remove_listing(listing, staff, notify=notify)


def listing_delete_impact(listing: Listing) -> dict[str, Any]:
    from apps.core import removal

    return removal.plan_listing(listing).payload()


@transaction.atomic
def soft_delete_document(document: Document, staff: Any = None) -> None:
    Chunk.objects.filter(document=document).delete()
    document.mark_deleted()
    write_audit(staff, "DELETE", "Document", document.pk, {"title": document.title})


def upsert_area(name: str, slug: str | None = None) -> Area:
    slug = slug or re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    area: Area = Area.objects.get_or_create(slug=slug, defaults={"name": name})[0]
    return area


def next_listing_ref() -> str:
    """The next free human code, ML-0001 upward (soft-deleted listings keep their number)."""
    used = [
        int(m.group(1))
        for ref in Listing.all_objects.values_list("ref", flat=True)
        if (m := re.fullmatch(r"ML-(\d+)", ref))
    ]
    return f"ML-{max(used, default=0) + 1:04d}"


def now() -> Any:
    return timezone.now()
