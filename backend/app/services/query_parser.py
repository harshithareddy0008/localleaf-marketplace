"""Rule-based interpretation of keyword and plain-language searches."""

import re
import unicodedata
from dataclasses import dataclass, field

from app.services.categories import CATEGORIES, DESCRIPTIVE_TERMS, CategoryDefinition

_LEAD_IN = re.compile(
    r"^(please |can you |could you |help me )*"
    r"(find|show|search for|search|get|look for|looking for|i am looking for|i'm looking for|"
    r"i need|i want|where can i (find|get|buy|eat)|where is|where are|are there|"
    r"what is|what are|which is|which are)\b"
    r"( me\b)?( (a|an|the|some|any)\b)?",
    re.IGNORECASE,
)
_NEAR_USER = re.compile(
    r"\b(near ?(to )?me|near ?by( me)?|around (me|here)|close to me|close by|near here|"
    r"in my area|in this area|closest to me)\b",
    re.IGNORECASE,
)
_DISTANCE = re.compile(
    r"\bwithin \d+(\.\d+)? ?(kilometres|kilometers|km|metres|meters|m|miles|mi)\b", re.IGNORECASE
)
_PLACE = re.compile(
    r"^(?P<what>.*?)\s*\b(in|near|around|close to)\s+(?P<where>\S.*)$", re.IGNORECASE
)
# Requests that OpenStreetMap data cannot answer reliably.
_QUALIFIER = re.compile(
    r"\b(open now|open late|open today|open 24 hours|24 hours?|24/7|top[- ]rated|"
    r"highly rated|best|top|cheapest|cheap|affordable|good)\b",
    re.IGNORECASE,
)
# Unlike "best" or "cheap", these are not plausible parts of a business name.
_CLEAR_QUALIFIER = re.compile(
    r"\b(open now|open late|open today|open 24 hours|top[- ]rated|highly rated|cheapest)\b",
    re.IGNORECASE,
)
_NEAREST = re.compile(r"\b(nearest|closest)\b", re.IGNORECASE)
# Vowel signs and joiners are part of words in many scripts, but Python's \w leaves them out.
_MARKS = "\u200c\u200d" + "".join(
    char for char in map(chr, range(0x300, 0xFE30)) if unicodedata.category(char)[0] == "M"
)
_LETTER = rf"(?:[^\W_]|[{_MARKS}])"
_WORD = re.compile(rf"{_LETTER}+(?:['’.&-]{_LETTER}+)*")

_FILLER = {"a", "an", "and", "any", "for", "of", "or", "some", "the", "with", "to"}
_GENERIC = {"shop", "store", "service", "place", "outlet", "business", "centre", "center"}


@dataclass(frozen=True)
class ParsedQuery:
    category: CategoryDefinition | None = None
    keyword: str | None = None
    place: str | None = None
    ignored_terms: list[str] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return self.category is None and self.keyword is None


def split_words(text: str) -> list[str]:
    return _WORD.findall(text)


def singular(word: str) -> str:
    """Reduce a simple English plural so that "pharmacies" and "pharmacy" compare equal."""
    if len(word) <= 3 or word.endswith(("ss", "us", "is")):
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "xes", "sses")):
        return word[:-2]
    return word[:-1] if word.endswith("s") else word


def _normalise(words: list[str]) -> list[str]:
    return [singular(word.casefold().replace("é", "e")) for word in words]


_PHRASES = [
    (_normalise(phrase.split()), category) for category in CATEGORIES for phrase in category.phrases
]


_TERMS = sorted((" ".join(_normalise(term.split())) for term in DESCRIPTIVE_TERMS), key=len)
_ONLY_TERMS = re.compile(rf"({'|'.join(map(re.escape, reversed(_TERMS)))})( (?!$)|$)")


def _is_descriptive(words: list[str]) -> bool:
    """Whether every word belongs to a known cuisine, dish or shop type."""
    text = " ".join(_normalise(words))
    return bool(text) and not _ONLY_TERMS.sub("", text)


def _find_category(words: list[str]) -> tuple[CategoryDefinition, list[str]] | None:
    """Find the longest, then last, category phrase and return the words around it."""
    normalised = _normalise(words)
    matches = [
        (len(phrase), start, category)
        for phrase, category in _PHRASES
        for start in range(len(words) - len(phrase) + 1)
        if normalised[start : start + len(phrase)] == phrase
    ]
    if not matches:
        return None
    size, start, category = max(matches, key=lambda match: match[:2])
    return category, words[:start] + words[start + size :]


def _is_only_category(text: str) -> bool:
    found = _find_category(_WORD.findall(text))
    return found is not None and not _without(found[1], _FILLER | _GENERIC)


def _without(words: list[str], excluded: set[str]) -> list[str]:
    return [word for word in words if singular(word.casefold()) not in excluded]


def _trim(words: list[str], excluded: set[str]) -> list[str]:
    """Remove excluded words from both ends, which keeps "fish and chips" whole."""
    kept = [i for i, word in enumerate(words) if singular(word.casefold()) not in excluded]
    return words[kept[0] : kept[-1] + 1] if kept else []


def _tidy(text: str) -> str:
    return " ".join(text.split()).strip(" ,.?!;:")


def parse_query(text: str) -> ParsedQuery:
    ignored: list[str] = []
    text = _tidy(unicodedata.normalize("NFKC", text))
    text = _tidy(_LEAD_IN.sub("", text))
    text = _tidy(_NEAR_USER.sub(" ", text))

    # The radius control sets the search area, so report a typed distance instead of using it.
    if distance := _DISTANCE.search(text):
        ignored.append(distance.group())
        rest = re.sub(r"^\s*of\b", " near", text[distance.end() :], flags=re.IGNORECASE)
        text = _tidy(text[: distance.start()] + rest)

    place = None
    if match := _PLACE.match(text):
        where = re.sub(r"^the\s+", "", _tidy(match["where"]), flags=re.IGNORECASE)
        if _is_only_category(where):
            # "Cafes near a hospital" names a kind of place, not somewhere to search.
            if match["what"]:
                ignored.append(_tidy(text[match.end("what") :]))
                text = match["what"]
        elif _WORD.search(where):
            place, text = where, match["what"]

    text = _tidy(_NEAREST.sub(" ", text))

    # Only drop words such as "best" beside a known category or type; "Best Buy" is a name.
    plain = _QUALIFIER.sub(" ", text)
    found = _find_category(_WORD.findall(plain))
    if found:
        ignored.extend(match.group() for match in _QUALIFIER.finditer(text))
        category, remaining = found
        words = _without(remaining, _FILLER | _GENERIC)
        return ParsedQuery(category, " ".join(words) or None, place, ignored)

    described = _trim(_WORD.findall(plain), _FILLER | _GENERIC)
    if _QUALIFIER.search(text) and _is_descriptive(described):
        ignored.extend(match.group() for match in _QUALIFIER.finditer(text))
        return ParsedQuery(None, " ".join(described), place, ignored)

    ignored.extend(match.group() for match in _CLEAR_QUALIFIER.finditer(text))
    words = _WORD.findall(_CLEAR_QUALIFIER.sub(" ", text))
    while len(words) > 1 and singular(words[-1].casefold()) in _GENERIC:
        words.pop()
    if not _without(words, _FILLER):
        words = []
    return ParsedQuery(None, " ".join(words) or None, place, ignored)
