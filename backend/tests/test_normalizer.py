import pytest

from app.services.geo import haversine_m
from app.services.normalizer import normalise
from tests.conftest import CENTRE, element


def run(*elements, radius=2000):
    return normalise(elements, *CENTRE, radius)


def test_haversine_matches_known_distances():
    assert haversine_m(*CENTRE, *CENTRE) == 0
    assert haversine_m(51.5074, -0.1278, 48.8566, 2.3522) == pytest.approx(343_556, rel=0.001)
    assert haversine_m(0, 179.9, 0, -179.9) == pytest.approx(22_239, rel=0.001)


def test_sorts_nearest_first_and_applies_the_radius():
    results = run(
        element(1, "Far", north_m=1900),
        element(2, "Near", north_m=100),
        element(3, "Outside", north_m=2100),
        element(4, "Middle", north_m=900),
    )
    assert [item.name for item in results] == ["Near", "Middle", "Far"]
    assert results[0].distance_m == pytest.approx(100, abs=1)


def test_missing_details_stay_empty():
    (item,) = run(element(1))
    assert item.name is None
    assert (item.address, item.phone, item.website, item.opening_hours) == (None,) * 4
    assert item.map_url == "https://www.openstreetmap.org/node/1"
    assert "17.415600%2C78.434700%3B" in item.directions_url


def test_reads_available_details():
    (item,) = run(
        element(
            1, "Care", tags={
                "addr:housenumber": "12", "addr:street": "Main Road", "addr:city": "Hyderabad",
                "contact:phone": "+91 40 1234 5678; +91 40 0000 0000",
                "website": "care.example.com/shop", "opening_hours": "24/7",
            },
        )
    )  # fmt: skip
    assert item.address == "12 Main Road, Hyderabad"
    assert item.phone == "+91 40 1234 5678"
    assert item.website == "https://care.example.com/shop"
    assert item.opening_hours == "24/7"


@pytest.mark.parametrize(
    "value",
    [
        "javascript:alert(1)", "javascript://x.com/%0aalert(1)", "data:text/html,x", "none",
        "https://user@evil.example.com", 'https://x.com/"onclick=', "http://[bad", "ftp://x.com",
    ],
)  # fmt: skip
def test_unsafe_websites_are_dropped(value):
    assert run(element(1, "Shop", tags={"website": value}))[0].website is None


def test_ways_use_their_centre():
    way = element(9, "Clinic")
    way |= {"type": "way", "center": {"lat": way.pop("lat"), "lon": way.pop("lon")}}
    assert run(way)[0].id == "way/9"


def test_duplicates_are_merged_and_keep_the_richer_listing():
    detailed = element(2, "care", north_m=120, tags={"phone": "040 123456"})
    results = run(
        element(1, "Care", north_m=100),
        detailed,
        detailed,
        element(3, "Care", north_m=900),
        element(4, north_m=100),
        element(5, north_m=101),
    )
    assert [item.id for item in results] == ["node/4", "node/5", "node/2", "node/3"]


@pytest.mark.parametrize(
    "broken",
    [
        {}, {"type": "node", "id": 1}, element(1, lat="x"), element(1, lat=None),
        element("1"), element(1, type="area"), element(1, lat=95),
        element(1, tags={"amenity": "bench"}), element(1, tags={"amenity": "no"}),
        {"type": "node", "id": 1, "tags": ["x"]},
    ],
)  # fmt: skip
def test_malformed_or_irrelevant_elements_are_skipped(broken):
    assert [item.name for item in run(broken, element(2, "Valid"))] == ["Valid"]
