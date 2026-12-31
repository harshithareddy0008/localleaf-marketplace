"""LocalLeaf API endpoints."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import StringConstraints

from app.schemas import (
    ErrorResponse,
    HealthResponse,
    LocationsResponse,
    SearchRequest,
    SearchResponse,
)
from app.services.limits import visitor_address
from app.services.search import SearchService

router = APIRouter(prefix="/api")


def _errors(**descriptions: str) -> dict[int | str, dict[str, Any]]:
    return {
        int(status[1:]): {"model": ErrorResponse, "description": description}
        for status, description in descriptions.items()
    }


PROVIDER_ERRORS = _errors(
    _422="The input is invalid.",
    _429="A visitor or provider limit was reached. See `Retry-After`.",
    _502="A provider failed or returned an invalid response.",
    _503="A provider is busy. See `Retry-After`.",
    _504="A provider took too long to respond.",
)


def get_search_service(request: Request) -> SearchService:
    return request.app.state.search_service


def limit_visitor(request: Request) -> None:
    state = request.app.state
    address = visitor_address(
        request.client.host if request.client else None,
        ",".join(request.headers.getlist("X-Forwarded-For")),
        state.trusted_proxy_hops,
    )
    state.visitor_limiter.check(address)


Service = Annotated[SearchService, Depends(get_search_service)]
LocationText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)
]


@router.get("/health", tags=["Service"], summary="Check service health")
async def health(request: Request) -> HealthResponse:
    return HealthResponse(version=request.app.version)


@router.get(
    "/locations", tags=["Discovery"], summary="Find a location by name", responses=PROVIDER_ERRORS
)
async def locations(
    service: Service,
    q: Annotated[LocationText, Query(description="City, neighbourhood, address or postcode.")],
) -> LocationsResponse:
    """Call when the user submits a location, never on each keystroke.

    An empty list means that no matching place was found.
    """
    return LocationsResponse(results=await service.find_locations(q))


@router.post(
    "/search",
    tags=["Discovery"],
    summary="Search nearby businesses",
    dependencies=[Depends(limit_visitor)],
    responses=PROVIDER_ERRORS | _errors(_404="The place named in the query was not found."),
)
async def search(service: Service, body: SearchRequest) -> SearchResponse:
    """Return real businesses from OpenStreetMap, nearest first.

    When `status` is `location_ambiguous`, ask the user to choose a candidate, then
    repeat the search with its coordinates and `use_query_location` set to false.
    """
    return await service.search(body)
