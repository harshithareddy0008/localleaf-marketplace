"""Shared request handling for external data providers."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from math import ceil
from typing import Any

import httpx

from app.errors import AppError

logger = logging.getLogger("localleaf.providers")

RETRYABLE_STATUSES = {502, 503, 504}
DEFAULT_COOLDOWN_S = 30
MAX_COOLDOWN_S = 3600


def parse_retry_after(value: str | None) -> int | None:
    """Read a Retry-After header given as seconds or as an HTTP date."""
    if not value:
        return None
    if value.strip().isdigit():
        return min(int(value), MAX_COOLDOWN_S)
    try:
        when = parsedate_to_datetime(value)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    seconds = ceil((when - datetime.now(UTC)).total_seconds())
    return min(max(seconds, 1), MAX_COOLDOWN_S)


class ProviderClient:
    """Sends requests with bounded retries and maps failures to client-safe errors."""

    name = "provider"
    label = "data service"

    def __init__(
        self, client: httpx.AsyncClient, *, max_attempts: int, retry_delay_s: float
    ) -> None:
        self._client = client
        self._max_attempts = max_attempts
        self._retry_delay_s = retry_delay_s
        self._cooldown_until = 0.0

    def _slot(self) -> AbstractAsyncContextManager[None]:
        """Permission to send one request. Providers override this with their own limits."""
        return self._unlimited()

    @asynccontextmanager
    async def _unlimited(self) -> AsyncIterator[None]:
        yield

    def _before_send(self) -> None:
        """Called once for each request that is about to be sent, including retries."""

    async def _request_json(self, method: str, url: str, **kwargs: Any) -> Any:
        for attempt in range(1, self._max_attempts + 1):
            async with self._slot():
                # Checked after waiting, because another request may have been limited meanwhile.
                self._check_cooldown()
                self._before_send()
                error = None
                started = time.monotonic()
                try:
                    response = await self._client.request(method, url, **kwargs)
                except httpx.TimeoutException as exc:
                    # Not retried: the provider may still be working on the first request.
                    self._log("timeout", attempt, started)
                    raise AppError(
                        504,
                        "provider_timeout",
                        f"The {self.label} took too long to respond. "
                        "Try again or use a smaller radius.",
                    ) from exc
                except httpx.RequestError as exc:
                    self._log(type(exc).__name__, attempt, started)
                    error = AppError(
                        502, "provider_unreachable", f"The {self.label} could not be reached."
                    )
                else:
                    self._log(response.status_code, attempt, started)
                    if response.status_code == 200:
                        return self._decode(response)
                    error = self._status_error(response)
                    if response.status_code not in RETRYABLE_STATUSES:
                        raise error

            if attempt == self._max_attempts:
                raise error
            await asyncio.sleep(self._retry_delay_s)
        raise AssertionError("unreachable")

    def _decode(self, response: httpx.Response) -> Any:
        try:
            return response.json()
        except ValueError as exc:
            raise self._invalid_response() from exc

    def _invalid_response(self) -> AppError:
        return AppError(
            502, "provider_invalid_response", f"The {self.label} returned an unreadable response."
        )

    def _busy(self, retry_after: int | None = None) -> AppError:
        return AppError(
            503,
            "provider_busy",
            f"The {self.label} is busy right now. Try again shortly.",
            retry_after or max(1, ceil(self._retry_delay_s)),
        )

    def _rate_limited(self, retry_after: int) -> AppError:
        return AppError(
            429,
            "rate_limited",
            f"The {self.label} is receiving too many requests. Try again shortly.",
            retry_after,
        )

    def _status_error(self, response: httpx.Response) -> AppError:
        retry_after = parse_retry_after(response.headers.get("Retry-After"))
        if response.status_code == 429:
            retry_after = retry_after or DEFAULT_COOLDOWN_S
            self._cooldown_until = time.monotonic() + retry_after
            return self._rate_limited(retry_after)
        if response.status_code in RETRYABLE_STATUSES:
            return self._busy(retry_after)
        return AppError(502, "provider_rejected", f"The {self.label} did not accept the request.")

    def _check_cooldown(self) -> None:
        remaining = self._cooldown_until - time.monotonic()
        if remaining > 0:
            raise self._rate_limited(ceil(remaining))

    def _log(self, outcome: int | str, attempt: int, started: float) -> None:
        level = logging.INFO if outcome == 200 else logging.WARNING
        logger.log(
            level,
            "provider request",
            extra={
                "fields": {
                    "provider": self.name,
                    "outcome": outcome,
                    "attempt": attempt,
                    "duration_ms": round((time.monotonic() - started) * 1000),
                }
            },
        )
