"""Shared fixtures. Provider responses are simulated here and nowhere else."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

CENTRE = (17.4156, 78.4347)
HTML_ERROR = "<html><body><p>Error: runtime error: The server is too busy.</p></body></html>"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        nominatim_url="https://nominatim.test",
        overpass_url="https://overpass.test/api/interpreter",
        nominatim_retry_delay_s=0,
        overpass_retry_delay_s=0,
        cors_origins=["https://app.test"],
    )


def element(osm_id: int, name: str | None = None, *, north_m: float = 0, **extra: Any) -> dict:
    """An Overpass node placed a known distance north of the search centre."""
    tags = {"amenity": "pharmacy", **extra.pop("tags", {})}
    if name:
        tags["name"] = name
    lat = CENTRE[0] + north_m / 111_195
    return {"type": "node", "id": osm_id, "lat": lat, "lon": CENTRE[1], "tags": tags, **extra}


def overpass(*elements: dict, **extra: Any) -> httpx.Response:
    metadata = {"timestamp_osm_base": "2026-12-30T08:40:27Z"}
    return httpx.Response(200, json={"osm3s": metadata, "elements": list(elements), **extra})


def place(name: str, lat: float, lon: float, importance: float = 0.5, **extra: Any) -> dict:
    return {
        "osm_type": "node", "osm_id": abs(hash((name, lat))) % 10**9, "lat": str(lat),
        "lon": str(lon), "name": name.split(",")[0], "display_name": name,
        "addresstype": "city", "importance": importance, **extra,
    }  # fmt: skip


class Providers:
    """Routes simulated provider traffic and records it."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.nominatim: list[Any] = []
        self.overpass: list[Any] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        queue = self.nominatim if request.url.host == "nominatim.test" else self.overpass
        assert queue, f"unexpected request to {request.url.host}"
        reply = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, list):
            return httpx.Response(200, json=reply)
        return httpx.Response(reply.status_code, headers=reply.headers, content=reply.content)

    def sent_to(self, host: str) -> list[httpx.Request]:
        return [item for item in self.requests if item.url.host == f"{host}.test"]

    def last_query(self) -> str:
        body = self.sent_to("overpass")[-1].content.decode()
        return httpx.QueryParams(body)["data"]


@pytest.fixture
def providers() -> Providers:
    return Providers()


@pytest.fixture
def client_for(providers: Providers) -> Callable[[Settings], Any]:
    @contextmanager
    def build(settings: Settings) -> Iterator[TestClient]:
        with TestClient(create_app(settings, httpx.MockTransport(providers))) as client:
            yield client

    return build


@pytest.fixture
def client(client_for: Callable, settings: Settings) -> Iterator[TestClient]:
    with client_for(settings) as test_client:
        yield test_client


def search_body(query: str = "pharmacies", **overrides: Any) -> dict:
    body = {"query": query, "latitude": CENTRE[0], "longitude": CENTRE[1], "radius_m": 2000}
    return json.loads(json.dumps(body | overrides))
