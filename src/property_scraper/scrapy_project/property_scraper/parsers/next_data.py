"""Extract embedded Next.js data from OnTheMarket pages."""

from __future__ import annotations

import json
import re
from typing import Any

NEXT_DATA_PATTERN = re.compile(
    r'<script[^>]+id="__NEXT_DATA__"[^>]*>(?P<payload>.*?)</script>',
    re.DOTALL | re.IGNORECASE,
)
OTM_DATA_PATTERN = re.compile(
    r"window\.__OTM_DATA__\s*=\s*(?P<payload>\{.*?\});",
    re.DOTALL,
)


def extract_embedded_json(html: str) -> dict[str, Any] | None:
    for pattern in (NEXT_DATA_PATTERN, OTM_DATA_PATTERN):
        match = pattern.search(html)
        if not match:
            continue
        try:
            return json.loads(match.group("payload"))
        except json.JSONDecodeError:
            continue
    return None


def _walk(node: Any) -> list[dict[str, Any]]:
    """Depth-first search for dicts that look like listing records."""
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        if _looks_like_listing(node):
            found.append(node)
        for value in node.values():
            found.extend(_walk(value))
    elif isinstance(node, list):
        for item in node:
            found.extend(_walk(item))
    return found


def _looks_like_listing(node: dict[str, Any]) -> bool:
    keys = set(node.keys())
    id_like = {"id", "propertyId", "listingId", "externalId"} & keys
    price_like = {"price", "priceValue", "priceText", "displayPrice"} & keys
    address_like = {"address", "displayAddress", "shortAddress"} & keys
    return bool(id_like and (price_like or address_like))


def find_listings_in_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    listings = _walk(payload)
    deduped: dict[str, dict[str, Any]] = {}
    for listing in listings:
        external_id = _extract_id(listing)
        if external_id:
            deduped[external_id] = listing
    return list(deduped.values())


def find_listing_detail(payload: dict[str, Any]) -> dict[str, Any] | None:
    listings = find_listings_in_payload(payload)
    if not listings:
        return None
    return max(listings, key=lambda item: len(item.keys()))


def _extract_id(node: dict[str, Any]) -> str | None:
    for key in ("id", "propertyId", "listingId", "externalId"):
        value = node.get(key)
        if value is not None:
            return str(value)
    url = node.get("url") or node.get("detailsUrl")
    if isinstance(url, str):
        match = re.search(r"/details/(\d+)", url)
        if match:
            return match.group(1)
    return None
