"""Conversion of OpenStreetMap elements into business listings."""

import re
from collections.abc import Iterable
from typing import Any
from urllib.parse import urlsplit

from app.schemas import Business, Category
from app.services.categories import BUSINESS_KEYS, classify
from app.services.geo import haversine_m

DUPLICATE_DISTANCE_M = 40
_ELEMENT_TYPES = {"node", "way", "relation"}
_STREET_FURNITURE = {
    "bench", "bicycle_parking", "drinking_water", "fountain", "grit_bin", "motorcycle_parking",
    "parking_entrance", "parking_space", "recycling", "shelter", "waste_basket", "waste_disposal",
}  # fmt: skip


def normalise(
    elements: Iterable[dict[str, Any]], latitude: float, longitude: float, radius_m: int
) -> list[Business]:
    """Return unique businesses inside the radius, nearest first."""
    businesses: dict[str, Business] = {}
    for element in elements:
        business = _to_business(element, latitude, longitude)
        if business and business.distance_m <= radius_m:
            businesses.setdefault(business.id, business)
    ordered = sorted(businesses.values(), key=lambda item: (item.distance_m, item.id))
    return _merge_duplicates(ordered)


def _to_business(element: dict[str, Any], latitude: float, longitude: float) -> Business | None:
    raw_tags = element.get("tags")
    kind, osm_id = element.get("type"), element.get("id")
    if not isinstance(raw_tags, dict) or kind not in _ELEMENT_TYPES or not isinstance(osm_id, int):
        return None
    tags = {str(key): str(value).strip() for key, value in raw_tags.items()}
    is_business = any(tags.get(key, "no") != "no" for key in (*BUSINESS_KEYS, "trade"))
    if not is_business or tags.get("amenity") in _STREET_FURNITURE:
        return None

    position = element if kind == "node" else element.get("center")
    try:
        lat, lon = float(position["lat"]), float(position["lon"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None

    key, label = classify(tags)
    route = f"{latitude:.6f}%2C{longitude:.6f}%3B{lat:.6f}%2C{lon:.6f}"
    return Business(
        id=f"{kind}/{osm_id}",
        name=_first(tags, "name", "name:en", "brand"),
        category=Category(key=key, label=label),
        latitude=lat,
        longitude=lon,
        distance_m=round(haversine_m(latitude, longitude, lat, lon)),
        address=_address(tags),
        phone=_phone(tags),
        website=_website(tags),
        opening_hours=_first(tags, "opening_hours"),
        map_url=f"https://www.openstreetmap.org/{kind}/{osm_id}",
        directions_url=f"https://www.openstreetmap.org/directions?route={route}",
    )


def _first(tags: dict[str, str], *keys: str) -> str | None:
    return next((tags[key] for key in keys if tags.get(key)), None)


def _address(tags: dict[str, str]) -> str | None:
    if full := tags.get("addr:full"):
        return full
    street = " ".join(
        filter(None, (tags.get("addr:housenumber"), _first(tags, "addr:street", "addr:place")))
    )
    parts = (street, tags.get("addr:suburb"), tags.get("addr:city"), tags.get("addr:postcode"))
    # A postcode or house number alone is not a useful address.
    if not (_first(tags, "addr:street", "addr:place", "addr:suburb", "addr:city")):
        return None
    return ", ".join(part for part in parts if part)


def _phone(tags: dict[str, str]) -> str | None:
    value = _first(tags, "phone", "contact:phone", "contact:mobile", "mobile")
    number = value.split(";")[0].strip() if value else ""
    return number if re.search(r"\d{3}", re.sub(r"\D", "", number)) else None


def _website(tags: dict[str, str]) -> str | None:
    """Return a web link only when it is safe to open."""
    value = _first(tags, "website", "contact:website", "url")
    if not value:
        return None
    url = value.split(";")[0].strip()
    if "://" not in url:
        url = f"https://{url}"
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError:
        return None
    is_safe = (
        parts.scheme in {"http", "https"}
        and "." in host
        and "@" not in parts.netloc
        and not re.search(r"[\s<>\"'\\]", url)
    )
    return url if is_safe else None


def _merge_duplicates(businesses: list[Business]) -> list[Business]:
    """Drop repeated listings of one business, such as a point inside its own building."""
    unique: list[Business] = []
    positions: dict[tuple[str, str], list[int]] = {}
    for business in businesses:
        if business.name is None:
            unique.append(business)
            continue
        same_name = positions.setdefault((business.name.casefold(), business.category.key), [])
        for index in same_name:
            kept = unique[index]
            gap = haversine_m(kept.latitude, kept.longitude, business.latitude, business.longitude)
            if gap <= DUPLICATE_DISTANCE_M:
                if _detail_count(business) > _detail_count(kept):
                    unique[index] = business
                break
        else:
            same_name.append(len(unique))
            unique.append(business)
    return sorted(unique, key=lambda item: (item.distance_m, item.id))


def _detail_count(business: Business) -> int:
    details = (business.address, business.phone, business.website, business.opening_hours)
    return sum(detail is not None for detail in details)
