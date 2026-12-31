import re

import pytest

from app.services.categories import CATEGORIES, classify
from app.services.overpass_query import build_query
from app.services.query_parser import parse_query


@pytest.mark.parametrize(
    ("text", "category", "keyword", "place", "ignored"),
    [
        ("Pharmacies near me", "pharmacies", None, None, []),
        ("Restaurants near me", "restaurants", None, None, []),
        ("Coffee shops", "cafes", None, None, []),
        ("Hospitals", "hospitals", None, None, []),
        ("Hardware stores", "hardware", None, None, []),
        ("Construction suppliers", "building_materials", None, None, []),
        ("Electricians", "electricians", None, None, []),
        ("Plumbers", "plumbers", None, None, []),
        ("Architects", "architects", None, None, []),
        ("Grocery stores", "groceries", None, None, []),
        ("Hotels", "hotels", None, None, []),
        ("Local services", "local_services", None, None, []),
        ("Healthcare", "healthcare", None, None, []),
        ("Restaurants near Hyderabad", "restaurants", None, "Hyderabad", []),
        ("nearest ATM", "atms", None, None, []),
        ("cafés", "cafes", None, None, []),
        ("state bank ATM", "atms", "state bank", None, []),
        ("फार्मेसी", None, "फार्मेसी", None, []),
        ("కాఫీ in Hyderabad", None, "కాఫీ", "Hyderabad", []),
        ("Apollo pharmacy", "pharmacies", "Apollo", None, []),
        ("Best Buy", None, "Best Buy", None, []),
        ("Best Western", None, "Best Western", None, []),
        ("Good Earth", None, "Good Earth", None, []),
        ("Best Indian Things", None, "Best Indian Things", None, []),
        ("Best Biryani House", None, "Best Biryani House", None, []),
        ("biryani", None, "biryani", None, []),
        ("best biryani", None, "biryani", None, ["best"]),
        ("the best sushi near me", None, "sushi", None, ["best"]),
        ("What is the best biryani in Hyderabad?", None, "biryani", "Hyderabad", ["best"]),
        ("best place for ramen", None, "ramen", None, ["best"]),
        ("good fish and chips", None, "fish and chips", None, ["good"]),
        ("best bicycle shops", None, "bicycle", None, ["best"]),
        ("cheapest dosa open now", None, "dosa", None, ["cheapest", "open now"]),
        ("top rated Paradise", None, "Paradise", None, ["top rated"]),
        ("best thai in बेंगलुरु", None, "thai", "बेंगलुरु", ["best"]),
        ("best बिरयानी", None, "best बिरयानी", None, []),
        ("bicycle shops", None, "bicycle", None, []),
        ("Where can I find a dentist in the Old Town?", "dentists", None, "Old Town", []),
        (
            "Find me the best Italian restaurants in Banjara Hills, Hyderabad",
            "restaurants", "Italian", "Banjara Hills, Hyderabad", ["best"],
        ),
        ("24 hour pharmacy open now", "pharmacies", None, None, ["24 hour", "open now"]),
        ("pharmacies within 2 km of Charminar", "pharmacies", None, "Charminar", ["within 2 km"]),
        ("cafes near a hospital", "cafes", None, None, ["near a hospital"]),
    ],
)  # fmt: skip
def test_interprets_searches(text, category, keyword, place, ignored):
    parsed = parse_query(text)
    assert (parsed.category.key if parsed.category else None) == category
    assert (parsed.keyword, parsed.place, parsed.ignored_terms) == (keyword, place, ignored)


@pytest.mark.parametrize("text", ["near me", "find", "open now", "in Paris", "!!!", "the", "«»"])
def test_recognises_searches_without_a_subject(text):
    assert parse_query(text).is_empty


def test_every_category_phrase_finds_its_own_category():
    for category in CATEGORIES:
        for phrase in category.phrases:
            assert parse_query(phrase).category is category, phrase


def test_classifies_known_and_unknown_types():
    assert classify({"amenity": "pharmacy"}) == ("pharmacies", "Pharmacies")
    assert classify({"amenity": "restaurant", "cuisine": "indian;pizza"})[0] == "pizza"
    assert classify({"shop": "musical_instrument"}) == ("musical_instrument", "Musical instrument")
    # Broad search groups never replace a specific category.
    assert classify({"amenity": "hospital"})[0] == "hospitals"
    assert classify({"amenity": "dentist"})[0] == "dentists"
    assert classify({"craft": "tailor"})[0] == "tailors"
    assert classify({"shop": "yes"}) == ("other", "Other")


def _query(text: str) -> str:
    return build_query(parse_query(text), 17.41561234, 78.43471234, 2000, timeout_s=20, limit=50)


def test_builds_bounded_queries_with_rounded_coordinates():
    query = _query("pharmacies")
    assert query.startswith("[out:json][timeout:20][maxsize:")
    assert "(around:2000,17.4156,78.4347)" in query
    assert query.endswith("out center tags 50;")


@pytest.mark.parametrize(
    "text",
    [
        '"];node(1);out;["x"="',
        'pharmacy"];(node;);out meta;//',
        "cafe .*|.+ (a+)+$",
        'shop\\"][~"."~"."]',
        "food {{bbox}} [date:x]; >;",
    ],
)
def test_user_text_cannot_change_query_structure(text):
    parsed = parse_query(text)
    hostile, plain = _query(text), _query("pharmacies" if parsed.category else "zebra")
    assert hostile.count(";out ") == 1
    assert hostile.count('"') % 2 == 0
    assert "\\" not in hostile
    # Outside quoted strings, only the application's own syntax may appear.
    skeleton = re.sub(r'"[^"]*"', "S", hostile)
    allowed = r"[\[\]():;,.~=\-\w ]+"
    assert re.fullmatch(allowed, skeleton)
    assert "node" not in skeleton and "meta" not in skeleton
    assert plain.split("(", 1)[0] == hostile.split("(", 1)[0]


@pytest.mark.parametrize(
    ("typed", "name"),
    [
        ("mcdonalds", "McDonald's"),
        ("McDonald's", "McDonald’s"),
        ("McDonald's", "McDonalds"),
        ("med plus", "MedPlus"),
        ("dr. smith", "Dr. Smith"),
        ("मेडिकल स्टोर", "श्री मेडिकल स्टोर"),
        ("h&m", "H&M"),
    ],
)
def test_name_matching_tolerates_common_spellings(typed, name):
    pattern = re.search(r'\["name"~"([^"]+)",i\]', _query(typed)).group(1)
    assert re.search(pattern, name, re.IGNORECASE)


def test_filters_always_name_their_tag_key():
    """Queries use exact keys instead of patterns that scan every tag."""
    for text in ("bicycles", "mcdonalds", "italian restaurants", "local services"):
        assert "[~" not in _query(text)
    assert '["shop"="bicycle"]' in _query("bicycles")
    assert '["cuisine"~"italian",i]' in _query("italian restaurants")
    assert '["cuisine"~"biryani",i]' in _query("biryani")


@pytest.mark.parametrize(
    ("typed", "tag"),
    [
        ("best noodles", "noodle"),
        ("north indian", "north_indian"),
        ("best ice cream", "ice_cream"),
        ("fish and chips", "fish_and_chips"),
        ("tapas", "tapas"),
    ],
)
def test_cuisine_words_match_openstreetmap_values(typed, tag):
    pattern = re.search(r'\["cuisine"~"([^"]+)",i\]', _query(typed)).group(1)
    assert re.search(pattern, tag, re.IGNORECASE)


def test_removing_best_never_hides_a_business_with_that_name():
    pattern = re.search(r'\["name"~"([^"]+)",i\]', _query("Best Thai")).group(1)
    assert re.search(pattern, "Best Thai", re.IGNORECASE)
