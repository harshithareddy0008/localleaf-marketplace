"""Business discovery through an Overpass API server."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from math import ceil
from typing import Any

import httpx

from app.config import Settings
from app.errors import AppError
from app.providers.base import ProviderClient
from app.services.cache import TTLCache
from app.services.limits import DailyBudget, SlidingWindow

# Slightly over a minute, so that clock differences cannot exceed the provider's limit.
RATE_WINDOW_S = 61


@dataclass(frozen=True)
class OverpassResult:
    elements: list[dict[str, Any]]
    data_timestamp: datetime | None
    is_partial: bool


class OverpassClient(ProviderClient):
    name = "overpass"
    label = "business data service"

    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        super().__init__(
            client,
            max_attempts=settings.provider_max_attempts,
            retry_delay_s=settings.overpass_retry_delay_s,
        )
        self._url = settings.overpass_url.get_secret_value()
        # Allow the server to report its own timeout before the connection is dropped.
        self._timeout = httpx.Timeout(settings.overpass_timeout_s + 5, connect=10)
        self._max_queue_s = settings.overpass_max_queue_s
        self._semaphore = asyncio.Semaphore(settings.overpass_max_concurrency)
        self._minute = SlidingWindow(settings.overpass_max_per_minute, RATE_WINDOW_S)
        self._budget = DailyBudget(settings.overpass_daily_budget)
        self._cache: TTLCache[OverpassResult] = TTLCache(
            settings.business_cache_ttl_s,
            max_entries=200,
            should_store=lambda result: not result.is_partial,
        )

    async def run(self, query: str) -> OverpassResult:
        return await self._cache.get_or_load(query, lambda: self._run(query))

    async def _run(self, query: str) -> OverpassResult:
        payload = await self._request_json(
            "POST", self._url, data={"data": query}, timeout=self._timeout
        )
        if not isinstance(payload, dict) or not isinstance(payload.get("elements"), list):
            raise self._invalid_response()

        elements = [item for item in payload["elements"] if isinstance(item, dict)]
        # Overpass reports failures during execution as a remark on a 200 response.
        remark = str(payload.get("remark") or "")
        failed = "error" in remark.lower()
        if failed and not elements:
            if "timed out" in remark.lower():
                raise AppError(
                    504,
                    "provider_timeout",
                    "This search took too long. Try a smaller radius or a more specific search.",
                )
            raise self._busy()
        return OverpassResult(elements, _timestamp(payload.get("osm3s")), is_partial=failed)

    @asynccontextmanager
    async def _slot(self) -> AsyncIterator[None]:
        try:
            await asyncio.wait_for(self._semaphore.acquire(), self._max_queue_s)
        except TimeoutError:
            raise self._busy() from None
        try:
            # Fail now instead of waiting for a request that could not be sent anyway.
            self._check_cooldown()
            self._budget.check()
            await self._wait_for_rate_limit()
            yield
        finally:
            self._semaphore.release()

    def _before_send(self) -> None:
        self._budget.spend()

    async def _wait_for_rate_limit(self) -> None:
        """Keep every request, including retries, within the per-minute limit."""
        while wait := self._minute.try_add():
            if wait > self._max_queue_s:
                raise self._rate_limited(ceil(wait))
            await asyncio.sleep(wait)


def _timestamp(metadata: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(metadata["timestamp_osm_base"])
    except (KeyError, TypeError, ValueError):
        return None
