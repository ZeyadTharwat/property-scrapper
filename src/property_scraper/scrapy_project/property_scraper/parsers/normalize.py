"""Field normalization helpers."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

PRICE_PATTERN = re.compile(
    r"£\s*([\d,]+(?:\.\d{1,2})?)",
    re.IGNORECASE,
)
BEDROOM_PATTERN = re.compile(
    r"(\d+)\s*(?:bed(?:room)?s?|br)\b",
    re.IGNORECASE,
)
STUDIO_PATTERN = re.compile(r"\bstudio\b", re.IGNORECASE)


def normalize_price(raw: str | None) -> tuple[Decimal | None, str | None]:
    """Parse UK asking prices like '£529,995' or 'POA'."""
    if not raw:
        return None, raw
    cleaned = raw.strip()
    if not cleaned or cleaned.upper() in {"POA", "PRICE ON APPLICATION", "ASK AGENT"}:
        return None, cleaned

    match = PRICE_PATTERN.search(cleaned)
    if not match:
        digits = re.sub(r"[^\d.]", "", cleaned)
        if not digits:
            return None, cleaned
        try:
            return Decimal(digits), cleaned
        except InvalidOperation:
            return None, cleaned

    numeric = match.group(1).replace(",", "")
    try:
        return Decimal(numeric), cleaned
    except InvalidOperation:
        return None, cleaned


def normalize_bedrooms(raw: str | int | None) -> tuple[int | None, str | None]:
    """Parse bedroom counts from strings like '3 bedrooms' or integers."""
    if raw is None:
        return None, None
    if isinstance(raw, int):
        return raw, str(raw)

    cleaned = str(raw).strip()
    if not cleaned:
        return None, cleaned

    if STUDIO_PATTERN.search(cleaned):
        return 0, cleaned

    match = BEDROOM_PATTERN.search(cleaned)
    if match:
        return int(match.group(1)), cleaned

    digits = re.search(r"\b(\d+)\b", cleaned)
    if digits:
        return int(digits.group(1)), cleaned

    return None, cleaned


def normalize_property_type(raw: str | None) -> tuple[str | None, str | None]:
    if not raw:
        return None, raw
    cleaned = " ".join(raw.split())
    lowered = cleaned.lower()
    mapping = {
        "terraced": "Terraced",
        "semi-detached": "Semi-detached",
        "detached": "Detached",
        "flat": "Flat",
        "apartment": "Apartment",
        "bungalow": "Bungalow",
        "studio": "Studio",
        "maisonette": "Maisonette",
        "end of terrace": "End of terrace",
    }
    for key, value in mapping.items():
        if key in lowered:
            return value, cleaned
    return cleaned.title(), cleaned


def extract_external_id_from_url(url: str) -> str | None:
    match = re.search(r"/details/(\d+)", url)
    if match:
        return match.group(1)
    return None
