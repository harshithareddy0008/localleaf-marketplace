"""The business search workflow."""

from collections import Counter

from app.config import Settings
from app.errors import AppError
from app.providers.nominatim import GeocodedPlace, NominatimClient
from app.providers.overpass import OverpassClient
from app.schemas import (
    Business,
    Category,
    CategoryCount,
    Completeness,
    Interpretation,
    LocationCandidate,
    SearchLocation,
    SearchRequest,
    SearchResponse,
)
from app.services.geo import haversine_m
from app.services.normalizer import normalise
from app.services.overpass_query import build_query
from app.services.query_parser import ParsedQuery, parse_query

# How much more prominent a place must be to be chosen without asking the user.
CLEAR_IMPORTANCE_LEAD = 0.2
NEARBY_PLACE_M = 50_000
# Covers the shift caused by rounding coordinates before they leave the application.
ROUNDING_MARGIN_M = 20


class SearchService:
    def __init__(
        self, settings: Settings, locations: NominatimClient, businesses: OverpassClient
    ) -> None:
        self._settings = settings
        self._locations = locations
        self._businesses = businesses

    async def find_locations(self, text: str) -> list[LocationCandidate]:
        return [place.candidate for place in await self._locations.search(text)]

    async def search(self, request: SearchRequest) -> SearchResponse:
        parsed = parse_query(request.query)
        if parsed.is_empty:
            raise AppError(
                422,
                "query_not_understood",
                "Enter a type of business or a business name, such as pharmacies.",
            )

        location, candidates = await self._resolve_location(request, parsed)
        if location is None:
            return self._response(request, parsed, None, candidates)

        limit = self._settings.provider_result_limit
        found = await self._businesses.run(
            build_query(
                parsed,
                location.latitude,
                location.longitude,
                request.radius_m + ROUNDING_MARGIN_M,
                timeout_s=self._settings.overpass_timeout_s,
                limit=limit,
            )
        )
        matches = normalise(found.elements, location.latitude, location.longitude, request.radius_m)
        shown = matches[: self._settings.response_result_limit]
        completeness = _completeness(
            partial=found.is_partial,
            limited=len(found.elements) >= limit,
            shown=len(shown),
            total=len(matches),
        )
        response = self._response(request, parsed, location, candidates, shown, completeness)
        response.total_matches = len(matches)
        response.data_timestamp = found.data_timestamp
        return response

    async def _resolve_location(
        self, request: SearchRequest, parsed: ParsedQuery
    ) -> tuple[SearchLocation | None, list[LocationCandidate]]:
        """Return the location to use and any other places the user may have meant."""
        if parsed.place and request.use_query_location:
            places = await self._locations.search(parsed.place)
            if not places:
                raise AppError(
                    404,
                    "location_not_found",
                    "That location could not be found. Check the spelling or add a city.",
                )
            chosen = _choose_place(places, request)
            others = [place.candidate for place in places if place is not chosen]
            if chosen is None:
                return None, others
            return (
                SearchLocation(
                    name=chosen.candidate.display_name,
                    latitude=chosen.candidate.latitude,
                    longitude=chosen.candidate.longitude,
                    source="query",
                ),
                others,
            )

        if request.latitude is None or request.longitude is None:
            raise AppError(
                422, "location_required", "Choose a location or share yours to search nearby."
            )
        return (
            SearchLocation(
                name=None,
                latitude=request.latitude,
                longitude=request.longitude,
                source="request",
            ),
            [],
        )

    def _response(
        self,
        request: SearchRequest,
        parsed: ParsedQuery,
        location: SearchLocation | None,
        candidates: list[LocationCandidate],
        results: list[Business] | None = None,
        completeness: Completeness | None = None,
    ) -> SearchResponse:
        results = results or []
        category = parsed.category
        return SearchResponse(
            status="ok" if location else "location_ambiguous",
            interpretation=Interpretation(
                category=Category(key=category.key, label=category.label) if category else None,
                keyword=parsed.keyword,
                place=parsed.place,
                ignored_terms=parsed.ignored_terms,
            ),
            location=location,
            location_candidates=candidates,
            radius_m=request.radius_m,
            total_matches=0,
            results=results,
            categories=_count_categories(results),
            completeness=completeness or Completeness(is_complete=True),
            data_timestamp=None,
        )


def _choose_place(places: list[GeocodedPlace], request: SearchRequest) -> GeocodedPlace | None:
    ranked = sorted(places, key=lambda place: place.importance, reverse=True)
    if len(ranked) == 1 or ranked[0].importance - ranked[1].importance >= CLEAR_IMPORTANCE_LEAD:
        return ranked[0]
    if request.latitude is not None and request.longitude is not None:
        nearby = [
            place
            for place in places
            if haversine_m(
                request.latitude,
                request.longitude,
                place.candidate.latitude,
                place.candidate.longitude,
            )
            <= NEARBY_PLACE_M
        ]
        if len(nearby) == 1:
            return nearby[0]
    return None


def _count_categories(results: list[Business]) -> list[CategoryCount]:
    counts = Counter((item.category.key, item.category.label) for item in results)
    return [
        CategoryCount(key=key, label=label, count=count)
        for (key, label), count in sorted(counts.items(), key=lambda item: (-item[1], item[0][1]))
    ]


def _completeness(*, partial: bool, limited: bool, shown: int, total: int) -> Completeness:
    if partial:
        return Completeness(
            is_complete=False,
            reason="provider_partial",
            message="The data service stopped early, so some places may be missing. "
            "Try again or use a smaller radius.",
        )
    if limited:
        return Completeness(
            is_complete=False,
            reason="provider_limit",
            message="There are too many matches to retrieve, so some closer places may be "
            "missing. Use a smaller radius for complete results.",
        )
    if total > shown:
        return Completeness(
            is_complete=False,
            reason="response_limit",
            message=f"Showing the nearest {shown} of {total} matches.",
        )
    return Completeness(is_complete=True)
