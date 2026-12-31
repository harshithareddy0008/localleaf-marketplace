"""Request limits, tested with simulated time and simulated providers."""

import httpx
import pytest

from app.config import Settings
from app.errors import AppError
from app.providers.overpass import OverpassClient
from app.services import limits
from app.services.limits import DAY_S, DailyBudget, VisitorLimiter, visitor_address
from tests.conftest import HTML_ERROR, element, overpass, search_body

NOON = 20_000 * DAY_S + DAY_S / 2


class Clock:
    """Wall-clock and monotonic time that advance together."""

    def __init__(self) -> None:
        self.now = NOON

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch) -> Clock:
    clock = Clock()
    # Replaces the module's reference only, so that the event loop keeps real time.
    fake = type("FakeTime", (), {"time": staticmethod(clock), "monotonic": staticmethod(clock)})
    monkeypatch.setattr(limits, "time", fake)
    return clock


def _search(client, query="pharmacies", **headers):
    names = {key.replace("_", "-"): value for key, value in headers.items()}
    return client.post("/api/search", json=search_body(query), headers=names)


def test_default_limits_match_the_agreed_plan():
    settings = Settings(_env_file=None)
    assert settings.overpass_daily_budget == 300
    assert settings.visitor_searches_per_minute == 10
    assert settings.overpass_max_per_minute == 30
    assert settings.overpass_max_concurrency == 1
    assert settings.trusted_proxy_hops == 0


def test_limits_are_configurable(monkeypatch):
    monkeypatch.setenv("LOCALLEAF_OVERPASS_DAILY_BUDGET", "50")
    monkeypatch.setenv("LOCALLEAF_VISITOR_SEARCHES_PER_MINUTE", "3")
    monkeypatch.setenv("LOCALLEAF_TRUSTED_PROXY_HOPS", "2")
    settings = Settings(_env_file=None)
    assert settings.overpass_daily_budget == 50
    assert settings.visitor_searches_per_minute == 3
    assert settings.trusted_proxy_hops == 2


def test_daily_budget_resets_at_midnight_utc(clock):
    budget = DailyBudget(300)
    for _ in range(300):
        budget.spend()
    with pytest.raises(AppError) as caught:
        budget.spend()
    assert (caught.value.status, caught.value.code) == (429, "daily_limit_reached")
    assert caught.value.retry_after == DAY_S / 2
    clock.now += DAY_S / 2 - 0.5
    with pytest.raises(AppError) as caught:
        budget.check()
    assert caught.value.retry_after == 1
    clock.now += 0.5
    budget.spend()


def test_cached_searches_do_not_use_the_budget(client_for, settings, providers, clock):
    providers.overpass = [overpass(element(1, "Care"))]
    with client_for(settings.model_copy(update={"overpass_daily_budget": 1})) as client:
        assert [_search(client).status_code for _ in range(3)] == [200] * 3
        refused = _search(client, "cafes")
        assert refused.status_code == 429
        assert refused.json()["error"]["code"] == "daily_limit_reached"
        assert refused.json()["error"]["retry_after"] == DAY_S // 2
        assert refused.headers["Retry-After"] == str(DAY_S // 2)
        # Results that are already cached stay available.
        assert _search(client).status_code == 200
    assert len(providers.requests) == 1


@pytest.mark.anyio
async def test_retries_and_failures_use_the_budget(settings, providers, clock):
    providers.overpass = [httpx.Response(504, text=HTML_ERROR), overpass(), overpass()]
    settings = settings.model_copy(update={"overpass_daily_budget": 2})
    async with httpx.AsyncClient(transport=httpx.MockTransport(providers)) as http:
        service = OverpassClient(http, settings)
        await service.run("first")
        with pytest.raises(AppError) as caught:
            await service.run("second")
    assert caught.value.code == "daily_limit_reached"
    assert len(providers.requests) == 2


@pytest.mark.anyio
async def test_requests_blocked_by_a_cooldown_do_not_use_the_budget(settings, providers, clock):
    providers.overpass = [httpx.Response(429, headers={"Retry-After": "20"})]
    settings = settings.model_copy(update={"overpass_daily_budget": 2})
    async with httpx.AsyncClient(transport=httpx.MockTransport(providers)) as http:
        service = OverpassClient(http, settings)
        for _ in range(4):
            with pytest.raises(AppError) as caught:
                await service.run("query")
            assert caught.value.code == "rate_limited"
    assert len(providers.requests) == 1


def test_visitor_limit_is_separate_from_provider_limits(client, providers, clock):
    providers.overpass = [overpass()]
    for _ in range(10):
        assert _search(client).status_code == 200
        clock.now += 1
    refused = _search(client)
    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "visitor_rate_limited"
    assert refused.json()["error"]["retry_after"] == 50
    assert refused.headers["Retry-After"] == "50"
    assert len(providers.requests) == 1
    assert client.get("/api/health").status_code == 200

    # Refused attempts do not extend the wait.
    clock.now += 49
    assert _search(client).status_code == 429
    clock.now += 1
    assert _search(client).status_code == 200


def test_changing_the_forwarded_header_does_not_evade_the_limit(
    client_for, settings, providers, clock
):
    providers.overpass = [overpass()]
    with client_for(settings.model_copy(update={"visitor_searches_per_minute": 2})) as client:
        statuses = [
            _search(client, X_Forwarded_For=f"198.51.100.{index}").status_code for index in range(3)
        ]
    assert statuses == [200, 200, 429]


def test_trusted_proxies_separate_visitors_but_not_spoofed_entries(
    client_for, settings, providers, clock
):
    providers.overpass = [overpass()]
    limits = {"visitor_searches_per_minute": 1, "trusted_proxy_hops": 1}
    with client_for(settings.model_copy(update=limits)) as client:
        assert _search(client, X_Forwarded_For="203.0.113.1").status_code == 200
        assert _search(client, X_Forwarded_For="203.0.113.2").status_code == 200
        assert _search(client, X_Forwarded_For="10.9.9.9, 203.0.113.1").status_code == 429


@pytest.mark.parametrize(
    ("peer", "header", "hops", "expected"),
    [
        ("192.0.2.1", "203.0.113.5", 0, "192.0.2.1"),
        ("192.0.2.1", "1.1.1.1, 203.0.113.5", 1, "203.0.113.5"),
        ("192.0.2.1", "1.1.1.1, 203.0.113.5, 198.51.100.7", 2, "203.0.113.5"),
        ("192.0.2.1", "203.0.113.5", 2, "192.0.2.1"),
        ("192.0.2.1", "", 1, "192.0.2.1"),
        ("192.0.2.1", "not-an-address", 1, "192.0.2.1"),
        ("::ffff:192.0.2.1", "", 0, "192.0.2.1"),
        (None, "", 0, "unknown"),
    ],
)
def test_visitor_address_uses_only_trusted_entries(peer, header, hops, expected):
    assert visitor_address(peer, header, hops) == expected


def test_ipv6_visitors_are_grouped_by_network():
    first, second, other = (
        visitor_address(address, "", 0)
        for address in ("2001:db8:1:1::5", "2001:db8:1:1:ffff::9", "2001:db8:1:2::5")
    )
    assert first == second != other


def test_visitor_records_are_bounded_anonymous_and_short_lived(clock):
    limiter = VisitorLimiter(limit=2, max_visitors=3)
    for index in range(5):
        limiter.check(f"192.0.2.{index}")
    assert len(limiter._visitors) == 3
    assert "192.0.2" not in repr(limiter.__dict__)
    clock.now += 61
    limiter.check("192.0.2.9")
    assert len(limiter._visitors) == 1


@pytest.mark.parametrize(
    "url",
    [
        "http://overpass.test/v1/private-key-value/interpreter",
        "ftp://overpass.test/private-key-value",
        "//overpass.test/private-key-value",
        "https://[private-key-value",
        "private-key-value",
        "",
    ],
)
@pytest.mark.parametrize("name", ["overpass_url", "nominatim_url"])
def test_unsafe_provider_addresses_stop_startup_without_being_shown(name, url):
    with pytest.raises(ValueError, match="must be a complete https:// address") as caught:
        Settings(_env_file=None, **{name: url})
    assert "private-key-value" not in str(caught.value)


def test_local_provider_addresses_may_use_http():
    assert Settings(_env_file=None, nominatim_url="http://localhost:8080").nominatim_url
