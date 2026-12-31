"""Category catalogue: everyday words mapped to OpenStreetMap tags.

Searches are not limited to this list. Unlisted terms are matched against
business names and OpenStreetMap types instead.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass

# Tags that identify a place as a business or service.
BUSINESS_KEYS = ("shop", "amenity", "craft", "office", "healthcare", "tourism", "leisure")

# Tag filters. "a|b" accepts either value and "*" accepts any value.
Selector = Mapping[str, str]


@dataclass(frozen=True)
class CategoryDefinition:
    key: str
    label: str
    phrases: tuple[str, ...]
    selectors: tuple[Selector, ...]

    def matches(self, tags: Mapping[str, str]) -> bool:
        return any(
            all(key in tags and _accepts(values, tags[key]) for key, values in selector.items())
            for selector in self.selectors
        )


def value_pattern(values: str) -> str:
    """Pattern for one of the accepted values within a semicolon-separated tag."""
    return f"(^|;) *({values}) *(;|$)"


def _accepts(accepted: str, value: str) -> bool:
    return accepted == "*" or re.search(value_pattern(accepted), value) is not None


def _category(key: str, label: str, phrases: str, *selectors: Selector) -> CategoryDefinition:
    return CategoryDefinition(key, label, tuple(phrases.split(", ")), selectors)


# Order matters when classifying a result: specific categories come before general ones.
CATEGORIES: tuple[CategoryDefinition, ...] = (
    _category(
        "pizza",
        "Pizza",
        "pizza, pizzeria, pizza place",
        {"amenity": "restaurant|fast_food", "cuisine": "pizza"},
    ),
    _category(
        "restaurants",
        "Restaurants",
        "restaurant, places to eat, place to eat, food, dining, lunch, dinner, eatery",
        {"amenity": "restaurant|food_court"},
    ),
    _category(
        "fast_food",
        "Fast food",
        "fast food, burger, takeaway, takeout",
        {"amenity": "fast_food"},
    ),
    _category(
        "cafes",
        "Cafes",
        "cafe, coffee, coffee shop, tea shop, tea house",
        {"amenity": "cafe"},
        {"shop": "coffee|tea"},
    ),
    _category("bakeries", "Bakeries", "bakery, cake shop", {"shop": "bakery|pastry"}),
    _category("bars", "Bars and pubs", "bar, pub, nightlife", {"amenity": "bar|pub|biergarten"}),
    _category(
        "pharmacies",
        "Pharmacies",
        "pharmacy, chemist, drugstore, drug store, medical store, medical shop, medicine",
        {"amenity": "pharmacy"},
        {"healthcare": "pharmacy"},
        {"shop": "chemist"},
    ),
    _category(
        "hospitals",
        "Hospitals",
        "hospital, emergency room",
        {"amenity": "hospital"},
        {"healthcare": "hospital"},
    ),
    _category(
        "dentists",
        "Dentists",
        "dentist, dental clinic, dental",
        {"amenity": "dentist"},
        {"healthcare": "dentist"},
    ),
    _category(
        "veterinarians",
        "Veterinarians",
        "vet, veterinarian, veterinary clinic, animal hospital",
        {"amenity": "veterinary"},
    ),
    _category(
        "clinics",
        "Clinics and doctors",
        "clinic, doctor, physician, medical centre, medical center",
        {"amenity": "clinic|doctors"},
        {"healthcare": "clinic|doctor|centre"},
    ),
    _category(
        "opticians",
        "Opticians",
        "optician, eyeglasses, glasses, optical shop",
        {"shop": "optician"},
    ),
    _category(
        "groceries",
        "Groceries",
        "grocery, supermarket, convenience store, general store, kirana, kirana store",
        {"shop": "supermarket|convenience|grocery|greengrocer|general"},
    ),
    _category(
        "building_materials",
        "Building materials",
        "construction supplier, construction supply, construction material, building material, "
        "building supply, building supplier, cement, timber, lumber, tiles",
        {"shop": "trade|tiles|building_materials|wood"},
        {"trade": "*"},
    ),
    _category(
        "hardware",
        "Hardware",
        "hardware, hardware store, hardware shop, diy store, paint store, home improvement",
        {"shop": "hardware|doityourself|paint"},
    ),
    _category(
        "electricians",
        "Electricians",
        "electrician, electrical contractor, electrical repair",
        {"craft": "electrician"},
        {"shop": "electrical"},
    ),
    _category(
        "plumbers",
        "Plumbers",
        "plumber, plumbing",
        {"craft": "plumber"},
        {"shop": "plumbing"},
    ),
    _category(
        "carpenters",
        "Carpenters",
        "carpenter, cabinet maker, joiner",
        {"craft": "carpenter|cabinet_maker|joiner"},
    ),
    _category(
        "painters",
        "Painters",
        "painter, painting contractor",
        {"craft": "painter"},
    ),
    _category(
        "builders",
        "Builders",
        "builder, construction company, building contractor, contractor",
        {"craft": "builder"},
        {"office": "construction_company"},
    ),
    _category(
        "architects",
        "Architects",
        "architect, architecture firm",
        {"office": "architect"},
    ),
    _category(
        "hotels",
        "Hotels",
        "hotel, guest house, hostel, motel, lodging, accommodation, place to stay, places to stay",
        {"tourism": "hotel|guest_house|hostel|motel|apartment"},
    ),
    _category("banks", "Banks", "bank", {"amenity": "bank"}),
    _category("atms", "ATMs", "atm, cash machine", {"amenity": "atm"}, {"atm": "yes"}),
    _category(
        "fuel",
        "Fuel stations",
        "petrol, petrol pump, petrol station, gas station, fuel, fuel station",
        {"amenity": "fuel"},
    ),
    _category(
        "ev_charging",
        "EV charging",
        "ev charging, charging station, ev charger",
        {"amenity": "charging_station"},
    ),
    _category(
        "car_repair",
        "Car repair",
        "car repair, mechanic, garage, auto repair, car service, tyre shop, tire shop",
        {"shop": "car_repair|tyres"},
    ),
    _category(
        "salons",
        "Salons",
        "salon, hairdresser, barber, beauty salon, beauty parlour, beauty parlor, haircut, spa",
        {"shop": "hairdresser|beauty|massage"},
    ),
    _category(
        "laundry",
        "Laundry",
        "laundry, dry cleaner, dry cleaning, laundromat",
        {"shop": "laundry|dry_cleaning"},
    ),
    _category(
        "tailors",
        "Tailors",
        "tailor, dressmaker",
        {"craft": "tailor|dressmaker"},
        {"shop": "tailor"},
    ),
    _category(
        "locksmiths",
        "Locksmiths",
        "locksmith, key maker",
        {"craft": "locksmith|key_cutter"},
        {"shop": "locksmith"},
    ),
    _category(
        "clothing",
        "Clothing",
        "clothes, clothing, clothing store, fashion, boutique",
        {"shop": "clothes|fashion|boutique"},
    ),
    _category(
        "electronics",
        "Electronics",
        "electronics, computer shop, computer store, mobile shop, "
        "phone shop, mobile store, phone store",
        {"shop": "electronics|computer|mobile_phone"},
    ),
    _category("furniture", "Furniture", "furniture", {"shop": "furniture"}),
    _category(
        "books",
        "Books and stationery",
        "book, bookshop, bookstore, stationery",
        {"shop": "books|stationery"},
    ),
    _category(
        "shopping_malls",
        "Shopping malls",
        "mall, shopping mall, shopping centre, shopping center, department store",
        {"shop": "mall|department_store"},
    ),
    _category(
        "gyms",
        "Gyms",
        "gym, fitness, fitness centre, fitness center",
        {"leisure": "fitness_centre|sports_centre"},
    ),
    _category("schools", "Schools", "school", {"amenity": "school"}),
    _category("post_offices", "Post offices", "post office, courier", {"amenity": "post_office"}),
    _category("police", "Police", "police, police station", {"amenity": "police"}),
    _category("parks", "Parks", "park", {"leisure": "park"}),
    _category(
        "lawyers",
        "Lawyers",
        "lawyer, advocate, attorney, law firm",
        {"office": "lawyer"},
    ),
    _category(
        "estate_agents",
        "Estate agents",
        "estate agent, real estate, real estate agent, realtor",
        {"office": "estate_agent"},
        {"shop": "estate_agent"},
    ),
    _category(
        "healthcare",
        "Healthcare",
        "healthcare, health care, medical care, medical service",
        {"amenity": "hospital|clinic|doctors|dentist"},
        {"healthcare": "hospital|clinic|doctor|dentist|centre|laboratory|physiotherapist"},
    ),
    _category(
        "local_services",
        "Local services",
        "local service, home service, repair service",
        {"craft": "*"},
        {"shop": "laundry|dry_cleaning|hairdresser|repair|locksmith"},
    ),
)


# Common cuisines, dishes and shop types from OpenStreetMap that have no category of their own.
# They show that "best" in "best biryani" describes the results and is not part of a name.
# Words that are also well-known brand names, such as "western", are left out on purpose.
DESCRIPTIVE_TERMS = (
    "african, arab, asian, bangladeshi, bengali, brazilian, british, burmese, caribbean, chinese, "
    "cuban, ethiopian, filipino, french, georgian, german, greek, gujarati, hyderabadi, indian, "
    "indonesian, iranian, italian, jamaican, japanese, kerala, korean, lebanese, malaysian, "
    "mediterranean, mexican, middle eastern, moroccan, mughlai, nepali, north indian, pakistani, "
    "persian, peruvian, polish, portuguese, punjabi, russian, south indian, spanish, sri lankan, "
    "syrian, thai, tibetan, turkish, vietnamese, "
    "bagel, barbecue, bbq, biryani, breakfast, brunch, bubble tea, chaat, chicken, couscous, "
    "crepe, curry, dessert, dim sum, donut, dosa, doughnut, dumpling, falafel, fish and chips, "
    "fried chicken, frozen yogurt, gyros, haleem, halal, hot dog, hotpot, hummus, ice cream, idli, "
    "juice, kebab, kosher, momo, noodle, paneer, pancake, pasta, pho, ramen, salad, samosa, "
    "sandwich, seafood, shawarma, soup, steak, street food, sushi, sweets, taco, tandoori, tapas, "
    "tea, thali, udon, vegan, vegetarian, waffle, wings, "
    "bicycle, bike, butcher, confectionery, cosmetics, dairy, fabric, fish, flower, florist, "
    "gift, jeweller, jeweler, jewellery, jewelry, optometrist, pet, photographer, "
    "shoe, sports, tattoo, tobacco, toy, travel agent, travel agency, watch"
).split(", ")

# Broad groups used for searching. Results show the specific category instead.
_GROUPS = {"healthcare", "local_services"}


def classify(tags: Mapping[str, str]) -> tuple[str, str]:
    """Return the category key and label that best describe a place."""
    for category in CATEGORIES:
        if category.key not in _GROUPS and category.matches(tags):
            return category.key, category.label
    for key in BUSINESS_KEYS:
        value = tags.get(key, "").split(";")[0].strip()
        if value and value not in {"yes", "no"}:
            return value, value.replace("_", " ").capitalize()
    return "other", "Other"
