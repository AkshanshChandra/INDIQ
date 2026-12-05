"""Helpers for region identifiers and name normalisation."""

import re
import unicodedata

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def slugify(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    value = value.replace("&", " and ")
    return _NON_ALNUM.sub("-", value).strip("-")


def norm_name(value: str) -> str:
    """Aggressive normalisation for matching names across sources."""
    v = slugify(value)
    for a, b in (("-and-", "-"), ("-district", ""), ("-dist", "")):
        v = v.replace(a, b)
    return v.replace("-", "")


# ISO 3166-2:IN codes. Source files contain a few outdated or wrong codes, so
# state identity is resolved by name against this table.
STATE_ISO = {
    "andaman and nicobar islands": "IN-AN", "andhra pradesh": "IN-AP", "arunachal pradesh": "IN-AR", "assam": "IN-AS",
    "bihar": "IN-BR", "chandigarh": "IN-CH", "chhattisgarh": "IN-CG",
    "dadra and nagar haveli and daman and diu": "IN-DH", "delhi": "IN-DL", "goa": "IN-GA", "gujarat": "IN-GJ",
    "haryana": "IN-HR", "himachal pradesh": "IN-HP", "jammu and kashmir": "IN-JK", "jharkhand": "IN-JH",
    "karnataka": "IN-KA", "kerala": "IN-KL", "ladakh": "IN-LA", "lakshadweep": "IN-LD", "madhya pradesh": "IN-MP",
    "maharashtra": "IN-MH", "manipur": "IN-MN", "meghalaya": "IN-ML", "mizoram": "IN-MZ", "nagaland": "IN-NL",
    "odisha": "IN-OD", "puducherry": "IN-PY", "punjab": "IN-PB", "rajasthan": "IN-RJ", "sikkim": "IN-SK",
    "tamil nadu": "IN-TN", "telangana": "IN-TG", "tripura": "IN-TR", "uttar pradesh": "IN-UP",
    "uttarakhand": "IN-UK", "west bengal": "IN-WB",
}

# Alternative spellings seen in CPCB, Census 2011 and geoBoundaries.
STATE_ALIASES = {
    "andaman and nicobar": "andaman and nicobar islands", "andaman nicobar islands": "andaman and nicobar islands",
    "a and n islands": "andaman and nicobar islands", "nct of delhi": "delhi", "orissa": "odisha",
    "pondicherry": "puducherry", "uttaranchal": "uttarakhand", "jammu kashmir": "jammu and kashmir",
    "dadra and nagar haveli": "dadra and nagar haveli and daman and diu", "daman and diu": "dadra and nagar haveli and daman and diu",
    "chandigarh ut": "chandigarh",
}


def canonical_state(name: str) -> str | None:
    key = slugify(name).replace("-", " ")
    key = STATE_ALIASES.get(key, key)
    return key if key in STATE_ISO else None


def state_region_id(name: str) -> str | None:
    canon = canonical_state(name)
    return STATE_ISO[canon].lower() if canon else None
