"""Location lookup through OpenStreetMap Nominatim.

Usage policy: https://operations.osmfoundation.org/policies/nominatim/
"""

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from math import ceil
from typing import Any

import httpx
from pydantic import ValidationError

from app.config import Settings
from app.providers.base import ProviderClient
from app.schemas import LocationCandidate
from app.services.cache import TTLCache

RESULT_LIMIT = 5


@dataclass(frozen=True)
class GeocodedPlace:
    candidate: LocationCandidate
    importance: float


class NominatimClient(ProviderClient):
    name = "nominatim"
    label = "location service"

    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        super().__init__(
            client,
            max_attempts=settings.provider_max_attempts,
            retry_delay_s=settings.nominatim_retry_delay_s,
        )
        self._url = f"{settings.nominatim_url.rstrip('/')}/search"
        self._timeout_s = settings.nominatim_timeout_s
        self._interval_s = settings.nominatim_min_interval_s
        self._max_queue_s = settings.nominatim_max_queue_s
        self._next_slot = 0.0
        self._cache: TTLCache[list[GeocodedPlace]] = TTLCache(settings.location_cache_ttl_s)

    async def search(self, text: str) -> list[GeocodedPlace]:
        text = " ".join(text.split())
        return await self._cache.get_or_load(text.casefold(), lambda: self._search(text))

    async def _search(self, text: str) -> list[GeocodedPlace]:
        payload = await self._request_json(
            "GET",
            self._url,
            params={
                "q": text,
                "format": "jsonv2",
                "limit": RESULT_LIMIT,
                "accept-language": "en",
            },
            timeout=self._timeout_s,
        )
        if not isinstance(payload, list):
            raise self._invalid_response()

        places: dict[str, GeocodedPlace] = {}
        for item in payload:
            place = _to_place(item)
            if place:
                # One place can be listed as both a point and a boundary.
                places.setdefault(place.candidate.display_name, place)
        if payload and not places:
            raise self._invalid_response()
        return list(places.values())

    @asynccontextmanager
    async def _slot(self) -> AsyncIterator[None]:
        """Space request starts so the whole process stays within one per second."""
        now = time.monotonic()
        slot = max(now, self._next_slot)
        wait = slot - now
        if wait > self._max_queue_s:
            raise self._rate_limited(max(1, ceil(wait - self._max_queue_s)))
        self._next_slot = slot + self._interval_s
        await asyncio.sleep(wait)
        yield


def _to_place(item: Any) -> GeocodedPlace | None:
    try:
        display_name = item["display_name"]
        return GeocodedPlace(
            candidate=LocationCandidate(
                id=f"{item['osm_type']}/{item['osm_id']}",
                name=item.get("name") or display_name.split(",")[0],
                display_name=display_name,
                type=item.get("addresstype") or item.get("type") or "place",
                latitude=item["lat"],
                longitude=item["lon"],
            ),
            importance=float(item.get("importance") or 0),
        )
    except (AttributeError, KeyError, TypeError, ValueError, ValidationError):
        return None
