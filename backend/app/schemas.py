"""Public request and response models."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Latitude = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]

MIN_RADIUS_M = 500
MAX_RADIUS_M = 10_000


class Attribution(BaseModel):
    text: str = "© OpenStreetMap contributors"
    url: str = "https://www.openstreetmap.org/copyright"


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str = "LocalLeaf API"
    version: str


class LocationCandidate(BaseModel):
    id: str = Field(examples=["node/1986351715"])
    name: str
    display_name: str
    type: str = Field(description="Kind of place, for example city or suburb.")
    latitude: Latitude
    longitude: Longitude


class LocationsResponse(BaseModel):
    results: list[LocationCandidate]
    attribution: Attribution = Attribution()


class SearchRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "query": "Pharmacies near me",
                    "latitude": 17.4156,
                    "longitude": 78.4347,
                    "radius_m": 2000,
                }
            ]
        },
    )

    query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)
    ] = Field(description="Keyword, business name or plain-language request.")
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    radius_m: int = Field(default=2000, ge=MIN_RADIUS_M, le=MAX_RADIUS_M)
    use_query_location: bool = Field(
        default=True,
        description=(
            "When true, a place named in the query takes priority over the coordinates. "
            "Send false after the user has chosen a location candidate."
        ),
    )

    @model_validator(mode="after")
    def _coordinates_are_paired(self) -> "SearchRequest":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        return self


class Category(BaseModel):
    key: str
    label: str


class CategoryCount(Category):
    count: int


class Interpretation(BaseModel):
    category: Category | None
    keyword: str | None = Field(description="Text matched against business names and types.")
    place: str | None = Field(description="Place recognised in the query.")
    ignored_terms: list[str] = Field(
        description="Parts of the query that the available data cannot answer."
    )


class SearchLocation(BaseModel):
    name: str | None
    latitude: Latitude
    longitude: Longitude
    source: Literal["request", "query"]


class Business(BaseModel):
    id: str = Field(examples=["node/1883471859"])
    name: str | None = Field(description="Null when the source has no name for this place.")
    category: Category
    latitude: Latitude
    longitude: Longitude
    distance_m: int = Field(description="Straight-line distance, not travel distance.")
    address: str | None
    phone: str | None
    website: str | None
    opening_hours: str | None = Field(description="Hours in OpenStreetMap notation.")
    map_url: str
    directions_url: str


class Completeness(BaseModel):
    is_complete: bool = Field(
        description="False when matches known to the data source may be missing from the results."
    )
    reason: Literal["provider_limit", "provider_partial", "response_limit"] | None = None
    message: str | None = None


class SearchResponse(BaseModel):
    status: Literal["ok", "location_ambiguous"]
    interpretation: Interpretation
    location: SearchLocation | None
    location_candidates: list[LocationCandidate] = Field(
        description="Choices when ambiguous; otherwise alternatives to the place that was used."
    )
    radius_m: int
    total_matches: int
    results: list[Business]
    categories: list[CategoryCount]
    completeness: Completeness
    data_timestamp: datetime | None
    attribution: Attribution = Attribution()


class ErrorDetail(BaseModel):
    code: str
    message: str
    retry_after: int | None = Field(default=None, description="Seconds to wait before retrying.")
    fields: dict[str, str] | None = Field(default=None, description="Problems by input field.")


class ErrorResponse(BaseModel):
    error: ErrorDetail
