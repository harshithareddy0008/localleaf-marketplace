"""Safe construction of Overpass QL from interpreted searches."""

import re

from app.services.categories import BUSINESS_KEYS, Selector, value_pattern
from app.services.query_parser import ParsedQuery, singular, split_words

# Each filter names one exact tag key, which keeps queries simple for the server to run.
# Servers use the declared limits to decide whether to accept a query, so keep them modest.
_MEMORY_LIMIT_BYTES = 64 * 1024 * 1024


def _keyword_pattern(keyword: str) -> str:
    """Build a tolerant name pattern in which user text can never act as syntax."""
    words = []
    for word in split_words(keyword):
        escaped = "".join(
            "['’]?" if char in "'’" else "[.]" if char == "." else char for char in word
        )
        # "mcdonalds" should find "McDonald's".
        if len(word) > 3 and re.search(r"[^\W_]s$", word, re.IGNORECASE):
            escaped = f"{escaped[:-1]}['’]?{escaped[-1]}"
        words.append(escaped)
    return "[. _-]*".join(words)


def _patterns(keyword: str) -> dict[str, str]:
    """Return the pattern to use for each key that can hold the keyword."""
    pattern = _keyword_pattern(keyword)
    *others, last = split_words(keyword)
    # Cuisine tags are singular, so "noodles" should find cuisine=noodle.
    single = _keyword_pattern(" ".join([*others, singular(last)]))
    cuisine = pattern if single == pattern else f"{pattern}|{single}"
    return {"name": pattern, "brand": pattern, "cuisine": cuisine}


def _selector_filter(selector: Selector) -> str:
    parts = []
    for key, values in selector.items():
        if values == "*":
            parts.append(f'["{key}"]')
        elif "|" not in values and key != "cuisine":
            parts.append(f'["{key}"="{values}"]')
        else:
            parts.append(f'["{key}"~"{value_pattern(values)}"]')
    return "".join(parts)


def build_query(
    parsed: ParsedQuery,
    latitude: float,
    longitude: float,
    radius_m: int,
    *,
    timeout_s: int,
    limit: int,
) -> str:
    area = f"(around:{radius_m},{latitude:.4f},{longitude:.4f})"
    patterns = _patterns(parsed.keyword) if parsed.keyword else {}
    named = [f'["{key}"~"{pattern}",i]' for key, pattern in patterns.items()]

    if parsed.category:
        selectors = [_selector_filter(item) for item in parsed.category.selectors]
        filters = [item + match for item in selectors for match in named] if named else selectors
    else:
        # Also match OpenStreetMap types, so "bicycles" finds shop=bicycle. Names that do not
        # belong to a business, such as streets, are removed during normalisation.
        words = re.split(r"[ '’.&-]+", (parsed.keyword or "").casefold())
        types = {"_".join(words), "_".join([*words[:-1], singular(words[-1])])}
        filters = named + [
            f'["{key}"="{value}"]' for value in sorted(types) for key in BUSINESS_KEYS
        ]

    statements = "".join(f"nwr{area}{item};" for item in filters)
    return (
        f"[out:json][timeout:{timeout_s}][maxsize:{_MEMORY_LIMIT_BYTES}];"
        f"({statements});out center tags {limit};"
    )
