from __future__ import annotations

from typing import Any, ClassVar, Literal

from pydantic import BaseModel, Field

from apps.agent.tools.base import Tool, ToolContext, ToolReject
from apps.catalog import services as catalog
from apps.catalog.models import Area
from apps.conversations import services as conv
from apps.core.domain.timefmt import format_range
from apps.viewings import services as viewings


class SearchListingsArgs(BaseModel):
    max_price: int | None = Field(default=None, description="Whole currency units, e.g. 400000")
    min_price: int | None = None
    bedrooms_min: int | None = None
    areas: list[str] = Field(default_factory=list, description="Area slugs")
    property_type: Literal["APARTMENT", "HOUSE", "TOWNHOUSE", "STUDIO"] | None = None
    features: list[str] = Field(default_factory=list)
    text_query: str | None = Field(default=None, description="Free text such as 'quiet street, good for kids'")
    limit: int = Field(default=3, ge=1, le=5)


class SearchListings(Tool):
    name = "search_listings"
    description = (
        "Find available listings by filters. Use it whenever the lead wants to see properties. "
        "At least one filter is required. It returns at most 3 listings; mention every one it returns in your reply."
    )
    Args = SearchListingsArgs

    def execute(self, ctx: ToolContext, args: SearchListingsArgs) -> dict[str, Any]:  # type: ignore[override]
        filters = catalog.SearchFilters(
            max_price=args.max_price,
            min_price=args.min_price,
            bedrooms_min=args.bedrooms_min,
            areas=tuple(args.areas),
            property_type=args.property_type,
            features=tuple(args.features),
            text_query=args.text_query,
        )
        if filters.is_empty():
            raise ToolReject("NO_FILTERS", "Give at least one filter (price, bedrooms, area, type, features or text).")
        if args.min_price and args.max_price and args.min_price > args.max_price:
            raise ToolReject("INVALID_FILTERS", "min_price is above max_price.")
        unknown = set(args.areas) - set(Area.objects.values_list("slug", flat=True))
        if unknown:
            raise ToolReject(
                "UNKNOWN_AREA",
                f"Unknown areas {sorted(unknown)}. Valid: {list(Area.objects.values_list('slug', flat=True))}",
            )
        found = catalog.search_listings(filters, limit=min(args.limit, 3))  # at most 3 per search keeps replies short
        results = []
        for listing in found:
            row = conv.assign_handle(ctx.conversation, listing)
            card = {"ref_handle": f"L{row.handle}", **catalog.listing_card(listing)}
            results.append(card)
            ctx.returned_listings.append({k: str(card[k]) for k in ("ref", "title", "address_line")})
        if not results:
            return {"results": [], "note": "No listing matches. Say so and offer to adjust the filters."}
        return {"results": results}


class GetListingArgs(BaseModel):
    listing: str = Field(description="Listing ref such as L1")


class GetListing(Tool):
    name = "get_listing"
    description = (
        "Get live facts for one listing in the shortlist. Always use it before stating a price, size or status."
    )
    Args = GetListingArgs

    def execute(self, ctx: ToolContext, args: GetListingArgs) -> dict[str, Any]:  # type: ignore[override]
        listing = ctx.resolve_listing(args.listing)
        card = {
            "ref_handle": args.listing.upper(),
            **catalog.listing_card(listing),
            "description": listing.description[:400],
        }
        if listing.status == "SOLD":
            card["note"] = "This listing is no longer available."
        return card


class SearchDocumentsArgs(BaseModel):
    query: str = Field(max_length=300)
    scope: Literal["ANY", "FAQ", "POLICY", "NEIGHBORHOOD", "LISTING_DESCRIPTION"] = "ANY"
    listing: str | None = None


class SearchDocuments(Tool):
    name = "search_documents"
    description = "Search FAQ, policies, neighbourhood notes and listing descriptions. Empty means we have no information: say so and hand off."
    Args = SearchDocumentsArgs

    def execute(self, ctx: ToolContext, args: SearchDocumentsArgs) -> dict[str, Any]:  # type: ignore[override]
        if not args.query.strip():
            raise ToolReject("EMPTY_QUERY", "Give a question or keywords to search for.")
        listing = ctx.resolve_listing(args.listing) if args.listing else None
        found = catalog.search_chunks(args.query, args.scope, listing)
        if not found:
            return {"results": [], "note": "Nothing relevant found. Say you don't know and offer to involve the team."}
        return {"results": found}


class GetAccessInfoArgs(BaseModel):
    listing: str


class GetAccessInfo(Tool):
    name = "get_access_info"
    description = "How a visitor gets into a property. The secret (codes) is only returned for a lead with a confirmed booking or a staff grant."
    Args = GetAccessInfoArgs

    def execute(self, ctx: ToolContext, args: GetAccessInfoArgs) -> dict[str, Any]:  # type: ignore[override]
        from apps.viewings.models import Booking

        listing = ctx.resolve_listing(args.listing)
        authorised = (
            listing.pk in ctx.secret_grants
            or Booking.objects.filter(lead=ctx.lead, status="CONFIRMED", viewing__listing=listing).exists()
        )
        out: dict[str, Any] = {
            "access_method": listing.access_method,
            "access_info": listing.access_info,
            "secret": listing.access_secret if authorised and listing.access_secret else None,
            "secret_available": authorised,
        }
        if not authorised:
            out["reason"] = "Access codes are shared once a viewing is confirmed."
        return out


class ListOpenHousesArgs(BaseModel):
    listing: str


class ListOpenHouses(Tool):
    name = "list_open_houses"
    description = "Upcoming open houses for a listing. Use it before request_viewing with viewing_type OPEN_HOUSE."
    Args = ListOpenHousesArgs

    def execute(self, ctx: ToolContext, args: ListOpenHousesArgs) -> dict[str, Any]:  # type: ignore[override]
        listing = ctx.resolve_listing(args.listing)
        found = viewings.upcoming_open_houses(listing)
        return {
            "open_houses": [
                {
                    "ref": f"O{v.pk}",
                    "time": format_range(v.starts_at, v.ends_at, ctx.timezone),
                    "spots_left": viewings.spots_left(v),
                }
                for v in found
            ],
            "note": "" if found else "No upcoming open house. A private viewing can be requested.",
        }


class GetViewingStatusArgs(BaseModel):
    request: str | None = None


class GetViewingStatus(Tool):
    name = "get_viewing_status"
    description = "Status of the lead's viewing requests and bookings, in plain terms."
    Args = GetViewingStatusArgs

    def execute(self, ctx: ToolContext, args: GetViewingStatusArgs) -> dict[str, Any]:  # type: ignore[override]
        if args.request:
            return {"requests": [viewings.describe_request(ctx.resolve_request(args.request))]}
        return {"requests": [viewings.describe_request(r) for r in viewings.lead_requests(ctx.lead)]}


class GetStaffContactArgs(BaseModel):
    pass


class GetStaffContact(Tool):
    name = "get_staff_contact"
    description = "Name (and phone/email only if the staff member allows it) of the person handling this lead."
    Args = GetStaffContactArgs

    def execute(self, ctx: ToolContext, args: GetStaffContactArgs) -> dict[str, Any]:  # type: ignore[override]
        from django.utils import timezone

        from apps.viewings.models import Booking

        booking = (
            Booking.objects.filter(lead=ctx.lead, status="CONFIRMED", viewing__starts_at__gt=timezone.now())
            .select_related("viewing__host")
            .order_by("viewing__starts_at")
            .first()
        )
        staff = (booking.viewing.host if booking else None) or ctx.conversation.assigned_to
        if staff is None:
            raise ToolReject("NO_STAFF_ASSIGNED", "No staff member is assigned yet. Say the team will share details.")
        out: dict[str, Any] = {"name": staff.display_name or staff.name}
        if staff.share_contact_with_leads:
            out |= {"phone": staff.public_phone, "email": staff.public_email}
        else:
            out["note"] = "This person has not agreed to share contact details; say the team will follow up."
        return out


READ_TOOLS: list[type[Tool]] = [
    SearchListings,
    GetListing,
    SearchDocuments,
    GetAccessInfo,
    ListOpenHouses,
    GetViewingStatus,
    GetStaffContact,
]
_ = ClassVar
