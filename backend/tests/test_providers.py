import asyncio
import itertools
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest

from app.config import Settings
from app.errors import AppError
from app.providers import base, nominatim
from app.providers.base import parse_retry_after
from app.providers.nominatim import NominatimClient
from app.providers.overpass import OverpassClient
from app.services.cache import TTLCache
from tests.conftest import HTML_ERROR, element, overpass, place

pytestmark = pytest.mark.anyio


class FakeTime:
    """A clock that advances only when the code under test sleeps."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def fake_time(monkeypatch) -> FakeTime:
    fake = FakeTime()
    # Every module shares these two, so replacing them here also covers the request limits.
    for module in (base, nominatim):
        monkeypatch.setattr(module.time, "monotonic", fake.monotonic)
        monkeypatch.setattr(module.asyncio, "sleep", fake.sleep)
    return fake


@pytest.fixture
async def http(providers, settings):
    transport = httpx.MockTransport(providers)
    headers = {"User-Agent": settings.user_agent}
    async with httpx.AsyncClient(transport=transport, headers=headers) as client:
        yield client


async def test_nominatim_requests_follow_the_usage_policy(http, providers, settings, fake_time):
    providers.nominatim = [[place("Paris, France", 48.85, 2.35)]]
    service = NominatimClient(http, settings)
    started = []
    for index in range(4):
        await service.search(f"Town {index}")
        started.append(fake_time.now)
    assert all(later - earlier >= 1.0 for earlier, later in itertools.pairwise(started))
    request = providers.requests[0]
    assert request.headers["User-Agent"].startswith("LocalLeaf/")
    assert request.url.params["format"] == "jsonv2"


async def test_nominatim_retries_also_wait_for_a_slot(http, providers, settings, fake_time):
    providers.nominatim = [httpx.Response(503), [place("Paris, France", 48.85, 2.35)]]
    await NominatimClient(http, settings).search("Paris")
    assert len(providers.requests) == 2
    assert fake_time.now - 1000 >= 1.0


async def test_nominatim_rejects_requests_beyond_its_queue(http, providers, settings):
    providers.nominatim = [[]]
    service = NominatimClient(http, settings.model_copy(update={"nominatim_max_queue_s": 0.5}))
    results = await asyncio.gather(
        *(service.search(f"Town {index}") for index in range(3)), return_exceptions=True
    )
    assert results[0] == []
    assert [error.code for error in results[1:]] == ["rate_limited"] * 2
    assert len(providers.requests) == 1


async def test_locations_are_cached_and_deduplicated(http, providers, settings):
    providers.nominatim = [
        [place("Paris, France", 48.85, 2.35), place("Paris, France", 48.86, 2.3)]
    ]
    service = NominatimClient(http, settings)
    first, second = await asyncio.gather(service.search("Paris"), service.search("  PARIS "))
    assert first == second == await service.search("paris")
    assert len(first) == 1
    assert len(providers.requests) == 1


@pytest.mark.parametrize("payload", [{"error": "x"}, [{"lat": "x"}], ["text"], None])
async def test_unexpected_location_payloads_are_reported(http, providers, settings, payload):
    providers.nominatim = [httpx.Response(200, json=payload)]
    with pytest.raises(AppError) as caught:
        await NominatimClient(http, settings).search("Paris")
    assert caught.value.code == "provider_invalid_response"


@pytest.mark.parametrize("status", [502, 503, 504])
async def test_busy_provider_is_retried_once_then_succeeds(http, providers, settings, status):
    providers.overpass = [httpx.Response(status, text=HTML_ERROR), overpass(element(1))]
    result = await OverpassClient(http, settings).run("query")
    assert len(result.elements) == 1
    assert result.data_timestamp == datetime(2026, 12, 30, 8, 40, 27, tzinfo=UTC)
    assert len(providers.requests) == 2


async def test_busy_provider_waits_as_long_as_the_server_asks(http, providers, settings, fake_time):
    providers.overpass = [httpx.Response(504, text=HTML_ERROR)]
    settings = settings.model_copy(update={"overpass_retry_delay_s": 10})
    with pytest.raises(AppError) as caught:
        await OverpassClient(http, settings).run("query")
    assert fake_time.sleeps == [10]
    assert (caught.value.status, caught.value.retry_after) == (503, 10)


@pytest.mark.parametrize(
    ("reply", "status", "code", "attempts"),
    [
        (httpx.Response(504, text=HTML_ERROR), 503, "provider_busy", 2),
        (httpx.Response(400, text=HTML_ERROR), 502, "provider_rejected", 1),
        (httpx.Response(403, text=HTML_ERROR), 502, "provider_rejected", 1),
        (httpx.Response(200, text=HTML_ERROR), 502, "provider_invalid_response", 1),
        (httpx.Response(200, text='{"elements": ['), 502, "provider_invalid_response", 1),
        (httpx.Response(200, json=[]), 502, "provider_invalid_response", 1),
        (httpx.Response(200, json={"elements": {}}), 502, "provider_invalid_response", 1),
        (httpx.ConnectError("refused"), 502, "provider_unreachable", 2),
        (httpx.ReadTimeout("slow"), 504, "provider_timeout", 1),
        (overpass(remark="runtime error: Query timed out"), 504, "provider_timeout", 1),
        (overpass(remark="runtime error: out of memory"), 503, "provider_busy", 1),
    ],
)
async def test_failures_map_to_clear_errors(
    http, providers, settings, reply, status, code, attempts
):
    providers.overpass = [reply]
    with pytest.raises(AppError) as caught:
        await OverpassClient(http, settings).run("query")
    assert (caught.value.status, caught.value.code) == (status, code)
    assert "<" not in caught.value.message
    assert len(providers.requests) == attempts


async def test_rate_limit_pauses_further_requests(http, providers, settings, fake_time):
    providers.overpass = [httpx.Response(429, headers={"Retry-After": "20"}), overpass()]
    service = OverpassClient(http, settings)
    for expected_wait in (20, 15):
        with pytest.raises(AppError) as caught:
            await service.run("query")
        assert (caught.value.status, caught.value.retry_after) == (429, expected_wait)
        fake_time.now += 5
    assert len(providers.requests) == 1
    fake_time.now += 20
    assert (await service.run("query")).elements == []


async def test_partial_results_are_flagged_and_not_cached(http, providers, settings):
    providers.overpass = [
        overpass(element(1), remark="runtime error: Query timed out"),
        overpass(element(1), element(2)),
    ]
    service = OverpassClient(http, settings)
    assert (await service.run("query")).is_partial
    assert not (await service.run("query")).is_partial
    await service.run("query")
    assert len(providers.requests) == 2


async def test_overpass_concurrency_is_limited(settings):
    active = peak = 0

    async def handler(_: httpx.Request) -> httpx.Response:
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.01)
        active -= 1
        return overpass()

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = OverpassClient(client, settings)
        await asyncio.gather(*(service.run(f"query {index}") for index in range(6)))
    assert peak == settings.overpass_max_concurrency


async def test_overpass_allows_one_request_at_a_time_by_default():
    assert Settings(_env_file=None).overpass_max_concurrency == 1


async def test_overpass_requests_stay_within_the_minute_limit(http, providers, settings, fake_time):
    providers.overpass = [overpass()]
    limits = {"overpass_max_per_minute": 3, "overpass_max_queue_s": 15}
    service = OverpassClient(http, settings.model_copy(update=limits))
    for index in range(3):
        await service.run(f"query {index}")
    with pytest.raises(AppError) as caught:
        await service.run("query 3")
    assert (caught.value.status, caught.value.retry_after) == (429, 61)

    # A short wait is absorbed instead of being reported.
    fake_time.now += 50
    await service.run("query 4")
    assert fake_time.sleeps == [11]
    assert len(providers.requests) == 4


async def test_overpass_retries_count_towards_the_minute_limit(
    http, providers, settings, fake_time
):
    providers.overpass = [httpx.Response(504)]
    service = OverpassClient(http, settings.model_copy(update={"overpass_max_per_minute": 1}))
    with pytest.raises(AppError) as caught:
        await service.run("query")
    assert caught.value.code == "rate_limited"
    assert len(providers.requests) == 1


async def test_cache_expires_evicts_and_forgets_failures():
    now, loads = 0.0, []
    cache = TTLCache(ttl_s=10, max_entries=2, clock=lambda: now)

    async def load(key):
        async def loader():
            loads.append(key)
            if len(loads) == 1:
                raise RuntimeError
            return key

        return await cache.get_or_load(key, loader)

    with pytest.raises(RuntimeError):
        await load("a")
    await load("a")
    await load("a")
    assert loads == ["a", "a"]
    now = 11
    await load("a")
    assert len(loads) == 3
    await load("b")
    await load("c")
    await load("a")
    assert loads[3:] == ["b", "c", "a"]


async def test_cache_load_survives_a_cancelled_caller():
    release, loads = asyncio.Event(), 0
    cache = TTLCache(ttl_s=10)

    async def loader():
        nonlocal loads
        loads += 1
        await release.wait()
        return "value"

    first = asyncio.create_task(cache.get_or_load("key", loader))
    second = asyncio.create_task(cache.get_or_load("key", loader))
    await asyncio.sleep(0)
    first.cancel()
    release.set()
    assert await second == "value"
    assert loads == 1


async def test_retry_after_formats():
    assert parse_retry_after("5") == 5
    assert parse_retry_after("999999") == 3600
    assert parse_retry_after(None) is parse_retry_after("soon") is None
    soon = format_datetime(datetime.now(UTC) + timedelta(seconds=30))
    assert 25 <= parse_retry_after(soon) <= 31
