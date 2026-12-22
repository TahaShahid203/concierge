from __future__ import annotations

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.db import models
from pgvector.django import HnswIndex, VectorField

from apps.catalog.domain.enums import AccessMethod, DocumentKind, ListingStatus, PropertyType
from apps.core.fields import enum_check, enum_field
from apps.core.models import SoftDeleteModel, TimestampedModel


class Area(SoftDeleteModel):
    name = models.CharField(max_length=80)
    slug = models.SlugField(max_length=80)

    class Meta(SoftDeleteModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["slug"], condition=models.Q(deleted_at__isnull=True), name="area_slug_alive"
            )
        ]

    def __str__(self) -> str:
        return self.name


class Listing(SoftDeleteModel):
    ref = models.CharField(max_length=20, help_text="Human code such as ML-0012.")
    title = models.CharField(max_length=160)
    address_line = models.CharField(max_length=200)
    area = models.ForeignKey(Area, on_delete=models.PROTECT, related_name="listings")
    city = models.CharField(max_length=80)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    property_type = enum_field(PropertyType)
    bedrooms = models.PositiveSmallIntegerField()
    bathrooms = models.PositiveSmallIntegerField()
    floor_area_sqm = models.PositiveIntegerField(null=True, blank=True)
    price = models.BigIntegerField(help_text="Minor currency units (cents).")
    currency = models.CharField(max_length=3, default="USD")
    status = enum_field(ListingStatus, default=ListingStatus.AVAILABLE)
    description = models.TextField(blank=True, help_text="Prose. Feeds the searchable chunks.")
    features = ArrayField(models.CharField(max_length=40), default=list, blank=True)
    available_from = models.DateField(null=True, blank=True)
    access_method = enum_field(AccessMethod, default=AccessMethod.AGENT_MEETS)
    access_info = models.TextField(blank=True, help_text="Safe to tell any lead who asks.")
    access_secret = models.TextField(
        blank=True,
        help_text="Codes and sensitive steps. Only for a lead with a confirmed booking or a staff grant.",
    )

    class Meta(SoftDeleteModel.Meta):
        indexes = [
            GinIndex(fields=["features"], name="listing_features_gin"),
            models.Index(fields=["status", "price"], name="listing_status_price"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["ref"], condition=models.Q(deleted_at__isnull=True), name="listing_ref_alive"
            ),
            models.CheckConstraint(condition=models.Q(price__gt=0), name="listing_price_positive"),
            enum_check("listing_type_valid", "property_type", PropertyType),
            enum_check("listing_status_valid", "status", ListingStatus),
            enum_check("listing_access_valid", "access_method", AccessMethod),
        ]

    def __str__(self) -> str:
        return f"{self.ref} {self.title}"


class Document(SoftDeleteModel):
    kind = enum_field(DocumentKind)
    title = models.CharField(max_length=160)
    body = models.TextField()
    content_hash = models.CharField(max_length=64, blank=True)

    class Meta(SoftDeleteModel.Meta):
        constraints = [enum_check("document_kind_valid", "kind", DocumentKind)]

    def __str__(self) -> str:
        return self.title


class Chunk(TimestampedModel):
    """Searchable piece of a document or listing description. Derived data: rebuilt, never edited."""

    document = models.ForeignKey(Document, null=True, blank=True, on_delete=models.CASCADE, related_name="chunks")
    listing = models.ForeignKey(Listing, null=True, blank=True, on_delete=models.CASCADE, related_name="chunks")
    ord = models.PositiveSmallIntegerField(help_text="Position within its source.")
    text = models.TextField()
    embedding = VectorField(dimensions=settings.EMBEDDING_DIMENSIONS)
    embedding_model = models.CharField(max_length=120)

    class Meta:
        indexes = [
            HnswIndex(
                name="chunk_embedding_hnsw",
                fields=["embedding"],
                m=16,
                ef_construction=64,
                opclasses=["vector_cosine_ops"],
            ),
            models.Index(fields=["embedding_model"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(models.Q(document__isnull=False) & models.Q(listing__isnull=True))
                | (models.Q(document__isnull=True) & models.Q(listing__isnull=False)),
                name="chunk_exactly_one_source",
            ),
            models.UniqueConstraint(
                fields=["document", "ord", "embedding_model"],
                condition=models.Q(document__isnull=False),
                name="chunk_doc_unique",
            ),
            models.UniqueConstraint(
                fields=["listing", "ord", "embedding_model"],
                condition=models.Q(listing__isnull=False),
                name="chunk_listing_unique",
            ),
        ]
