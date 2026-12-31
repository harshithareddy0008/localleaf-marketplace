import logging

import httpx
import pytest

from app.config import Settings
from tests.conftest import CENTRE, HTML_ERROR, element, overpass, place, search_body

SPRINGFIELDS = [
    place("Springfield, Illinois, United States", 39.799, -89.644, 0.60),
    place("Springfield, Missouri, United States", 37.208, -93.292, 0.58),
]


def test_health_does_not_contact_providers(client, providers):
    response = client.get("/api/health")
    assert response.json() == {"status": "ok", "service": "LocalLeaf API", "version": "1.0.0"}
    assert providers.requests == []


def test_locations_returns_choices(client, providers):
    providers.nominatim = [SPRINGFIELDS]
    body = client.get("/api/locations", params={"q": " Springfield "}).json()
    assert [item["display_name"] for item in body["results"]] == [
        item["display_name"] for item in SPRINGFIELDS
    ]
    assert body["results"][0]["latitude"] == 39.799
    assert body["attribution"]["text"] == "© OpenStreetMap contributors"


def test_unknown_location_is_an_empty_list(client, providers):
    providers.nominatim = [[]]
    response = client.get("/api/locations", params={"q": "zzqxnotaplace"})
    assert (response.status_code, response.json()["results"]) == (200, [])


@pytest.mark.parametrize("params", [{}, {"q": ""}, {"q": "  a "}, {"q": "x" * 201}])
def test_invalid_location_input(client, params):
    response = client.get("/api/locations", params=params)
    assert response.status_code == 422
    assert "q" in response.json()["error"]["fields"]


def test_search_near_coordinates(client, providers):
    providers.overpass = [
        overpass(
            element(1, "Second", north_m=500),
            element(2, "First", north_m=50),
            element(3, "Lab", north_m=700, tags={"amenity": "clinic"}),
        )
    ]
    body = client.post("/api/search", json=search_body("Pharmacies near me")).json()
    assert body["status"] == "ok"
    assert [item["name"] for item in body["results"]] == ["First", "Second", "Lab"]
    assert body["total_matches"] == 3
    assert body["categories"][0] == {"key": "pharmacies", "label": "Pharmacies", "count": 2}
    assert body["radius_m"] == 2000
    assert body["location"]["source"] == "request"
    assert body["completeness"]["is_complete"] is True
    assert body["data_timestamp"].startswith("2026-12-30T08:40:27")
    assert providers.sent_to("nominatim") == []


def test_no_results_is_a_successful_empty_response(client, providers):
    providers.overpass = [overpass()]
    response = client.post("/api/search", json=search_body("xylophone"))
    assert (response.status_code, response.json()["results"]) == (200, [])


def test_place_in_the_query_takes_priority(client, providers):
    providers.nominatim = [
        [place("Berlin, Germany", 52.52, 13.405, 0.85), place("Berlin, NH", 44.47, -71.18, 0.45)]
    ]
    providers.overpass = [overpass()]
    body = client.post("/api/search", json=search_body("cafes in Berlin")).json()
    assert body["location"]["name"] == "Berlin, Germany"
    assert [item["display_name"] for item in body["location_candidates"]] == ["Berlin, NH"]
    assert "52.5200,13.4050" in providers.last_query()


def test_ambiguous_place_asks_then_accepts_a_choice(client, providers):
    providers.nominatim = [SPRINGFIELDS]
    providers.overpass = [overpass()]
    body = client.post("/api/search", json=search_body("cafes in Springfield")).json()
    assert (body["status"], body["location"]) == ("location_ambiguous", None)
    assert len(body["location_candidates"]) == 2
    assert providers.sent_to("overpass") == []

    chosen = search_body(
        "cafes in Springfield", latitude=37.208, longitude=-93.292, use_query_location=False
    )
    assert client.post("/api/search", json=chosen).json()["status"] == "ok"
    assert "37.2080,-93.2920" in providers.last_query()
    assert len(providers.sent_to("nominatim")) == 1


def test_ambiguous_place_prefers_the_one_near_the_user(client, providers):
    providers.nominatim = [SPRINGFIELDS]
    providers.overpass = [overpass()]
    body = search_body("cafes in Springfield", latitude=37.2, longitude=-93.3)
    assert "Missouri" in client.post("/api/search", json=body).json()["location"]["name"]


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({"query": "pharmacies"}, 422, "location_required"),
        (search_body("near me"), 422, "query_not_understood"),
        (search_body("cafes in Nowhereville"), 404, "location_not_found"),
        (search_body("x"), 422, "invalid_request"),
        (search_body("x" * 121), 422, "invalid_request"),
        (search_body(latitude=91), 422, "invalid_request"),
        (search_body(longitude=-181), 422, "invalid_request"),
        (search_body(latitude=None), 422, "invalid_request"),
        (search_body(radius_m=499), 422, "invalid_request"),
        (search_body(radius_m=10_001), 422, "invalid_request"),
        (search_body(unexpected=True), 422, "invalid_request"),
    ],
)
def test_invalid_searches(client, providers, body, status, code):
    providers.nominatim = [[]]
    response = client.post("/api/search", json=body)
    assert (response.status_code, response.json()["error"]["code"]) == (status, code)
    assert providers.sent_to("overpass") == []


@pytest.mark.parametrize("content", ["{", '{"query": "cafes", "latitude": NaN, "longitude": 1}'])
def test_malformed_bodies(client, content):
    response = client.post(
        "/api/search", content=content, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


@pytest.mark.parametrize(
    ("reply", "status", "retry_after"),
    [
        (httpx.Response(429, headers={"Retry-After": "7"}), 429, "7"),
        (httpx.Response(504, text=HTML_ERROR), 503, "1"),
        (httpx.Response(200, text=HTML_ERROR), 502, None),
        (httpx.ReadTimeout("slow"), 504, None),
    ],
)
def test_provider_failures_reach_the_client(client, providers, reply, status, retry_after):
    providers.overpass = [reply]
    response = client.post(
        "/api/search", json=search_body(), headers={"Origin": "https://app.test"}
    )
    assert response.status_code == status
    assert response.headers.get("Retry-After") == retry_after
    assert response.headers["Access-Control-Allow-Origin"] == "https://app.test"
    assert response.json()["error"]["message"]


@pytest.mark.parametrize(
    ("limits", "remark", "reason", "count"),
    [
        ({"provider_result_limit": 3}, None, "provider_limit", 3),
        ({"response_result_limit": 2}, None, "response_limit", 2),
        ({}, "runtime error: Query timed out", "provider_partial", 3),
    ],
)
def test_incomplete_results_are_disclosed(
    client_for, settings, providers, limits, remark, reason, count
):
    items = [element(index, f"Shop {index}", north_m=index * 100) for index in range(1, 4)]
    providers.overpass = [overpass(*items, **({"remark": remark} if remark else {}))]
    with client_for(settings.model_copy(update=limits)) as client:
        body = client.post("/api/search", json=search_body()).json()
    assert body["completeness"]["is_complete"] is False
    assert body["completeness"]["reason"] == reason
    assert body["completeness"]["message"]
    assert (len(body["results"]), body["radius_m"]) == (count, 2000)


def test_repeated_searches_use_the_cache(client, providers):
    providers.overpass = [overpass(element(1, "Care"))]
    first = client.post("/api/search", json=search_body()).json()
    assert client.post("/api/search", json=search_body()).json() == first
    assert len(providers.requests) == 1
    client.post("/api/search", json=search_body(radius_m=5000))
    assert len(providers.requests) == 2


def test_only_configured_origins_are_allowed(client):
    headers = {"Access-Control-Request-Method": "POST"}
    allowed = client.options("/api/search", headers=headers | {"Origin": "https://app.test"})
    denied = client.options("/api/search", headers=headers | {"Origin": "https://evil.test"})
    assert allowed.headers["Access-Control-Allow-Origin"] == "https://app.test"
    assert "Access-Control-Allow-Origin" not in denied.headers


def test_unexpected_errors_reveal_nothing(client, providers):
    providers.overpass = [RuntimeError("secret detail")]
    response = client.post("/api/search", json=search_body())
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret" not in response.text


def test_logs_exclude_searches_and_coordinates(client, providers, monkeypatch, caplog):
    monkeypatch.setattr(logging.getLogger("localleaf"), "propagate", True)
    providers.nominatim = [[place("Berlin, Germany", 52.52, 13.405)]]
    providers.overpass = [overpass()]
    with caplog.at_level(logging.INFO):
        client.get("/api/locations", params={"q": "Berlin"})
        client.post("/api/search", json=search_body("cafes"))
    logged = " ".join(
        str(record.__dict__) for record in caplog.records if "localleaf" in record.name
    )
    assert "/api/locations" in logged
    assert not any(text in logged for text in ("Berlin", "cafes", str(CENTRE[0])))
    assert logging.getLogger("httpx").level == logging.WARNING


def test_unknown_routes_use_the_error_format(client):
    assert client.get("/api/missing").json()["error"]["code"] == "http_error"


def test_openapi_documents_the_contract(client):
    schema = client.get("/openapi.json").json()
    assert set(schema["paths"]) == {"/api/health", "/api/locations", "/api/search"}
    responses = schema["paths"]["/api/search"]["post"]["responses"]
    assert {"200", "404", "422", "429", "502", "503", "504"} <= set(responses)
    assert "ErrorResponse" in str(responses["422"])
    assert client.get("/docs").status_code == 200


def test_settings_read_the_environment(monkeypatch):
    monkeypatch.setenv("LOCALLEAF_CORS_ORIGINS", "https://a.test/, https://b.test")
    monkeypatch.setenv("LOCALLEAF_OVERPASS_URL", "https://other.test/api")
    settings = Settings(_env_file=None)
    assert settings.cors_origins == ["https://a.test", "https://b.test"]
    assert settings.overpass_url.get_secret_value() == "https://other.test/api"


def test_nominatim_interval_cannot_be_configured_below_the_policy():
    with pytest.raises(ValueError, match="nominatim_min_interval_s"):
        Settings(_env_file=None, nominatim_min_interval_s=0.5)
