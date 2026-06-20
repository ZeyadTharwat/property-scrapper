"""HTML parsers for OnTheMarket search and detail pages."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urljoin

from parsel import Selector

from property_scraper.scrapy_project.property_scraper.parsers.next_data import (
    extract_embedded_json,
    find_listing_detail,
    find_listings_in_payload,
)
from property_scraper.scrapy_project.property_scraper.parsers.normalize import (
    extract_external_id_from_url,
    normalize_bedrooms,
    normalize_price,
    normalize_property_type,
)

BASE_URL = "https://www.onthemarket.com"


def is_blocked_page(html: str, status: int | None = None) -> bool:
    lowered = html.lower()
    markers = (
        "captcha",
        "cf-challenge",
        "attention required",
        "verify you are human",
        "access denied",
        "unusual traffic",
        "please enable javascript",
    )
    if status in {403, 429, 503}:
        return True
    return any(marker in lowered for marker in markers)


def parse_search_page(html: str, page_url: str = BASE_URL) -> dict[str, Any]:
    payload = extract_embedded_json(html)
    cards: list[dict[str, Any]] = []

    if payload:
        for record in find_listings_in_payload(payload):
            parsed = _map_record(record, page_url)
            if parsed.get("external_id"):
                cards.append(parsed)

    if not cards:
        cards = _parse_search_cards_fallback(html, page_url)

    next_page = _extract_next_page(html, page_url)
    return {"listings": cards, "next_page": next_page}


def parse_detail_page(html: str, page_url: str) -> dict[str, Any]:
    payload = extract_embedded_json(html)
    record: dict[str, Any] | None = None
    if payload:
        record = find_listing_detail(payload)

    if record:
        parsed = _map_record(record, page_url)
    else:
        parsed = _parse_detail_fallback(html, page_url)

    external_id = parsed.get("external_id") or extract_external_id_from_url(page_url)
    if external_id:
        parsed["external_id"] = external_id
        parsed["url"] = parsed.get("url") or f"{BASE_URL}/details/{external_id}/"
    return parsed


def _map_record(record: dict[str, Any], page_url: str) -> dict[str, Any]:
    external_id = str(
        record.get("id")
        or record.get("propertyId")
        or record.get("listingId")
        or record.get("externalId")
        or ""
    )
    url = record.get("url") or record.get("detailsUrl")
    if isinstance(url, str) and not url.startswith("http"):
        url = urljoin(BASE_URL, url)
    if not url and external_id:
        url = f"{BASE_URL}/details/{external_id}/"

    price_raw = (
        record.get("priceText")
        or record.get("displayPrice")
        or record.get("price")
        or record.get("priceShort")
    )
    if isinstance(price_raw, (int, float)):
        price_raw = f"£{price_raw:,}"

    asking_price, asking_price_raw = normalize_price(str(price_raw) if price_raw else None)
    if asking_price is None and record.get("priceValue") is not None:
        asking_price, asking_price_raw = normalize_price(str(record["priceValue"]))

    bedrooms_raw = record.get("bedrooms") or record.get("bedroomsText") or record.get("numBedrooms")
    bedrooms, bedrooms_normalized_raw = normalize_bedrooms(bedrooms_raw)

    property_type_raw = (
        record.get("propertyType")
        or record.get("propertyTypeName")
        or record.get("type")
    )
    property_type, property_type_normalized = normalize_property_type(
        str(property_type_raw) if property_type_raw else None
    )

    address_raw = record.get("address") or record.get("displayAddress") or record.get("shortAddress")
    description = record.get("description") or record.get("summary") or record.get("detailsText")
    agency = record.get("agency")
    estate_agent_raw = (
        record.get("agencyName")
        or record.get("agentName")
        or record.get("branchName")
        or (agency.get("name") if isinstance(agency, dict) else None)
    )

    images = _extract_images(record)

    return {
        "source": "onthemarket",
        "external_id": external_id or extract_external_id_from_url(str(url or "")),
        "url": url,
        "address": str(address_raw).strip() if address_raw else None,
        "address_raw": str(address_raw).strip() if address_raw else None,
        "asking_price": asking_price,
        "asking_price_raw": asking_price_raw or (str(price_raw) if price_raw else None),
        "property_type": property_type,
        "property_type_raw": property_type_normalized or (
            str(property_type_raw) if property_type_raw else None
        ),
        "bedrooms": bedrooms,
        "bedrooms_raw": bedrooms_normalized_raw or (
            str(bedrooms_raw) if bedrooms_raw is not None else None
        ),
        "description": str(description).strip() if description else None,
        "estate_agent": str(estate_agent_raw).strip() if estate_agent_raw else None,
        "estate_agent_raw": str(estate_agent_raw).strip() if estate_agent_raw else None,
        "images": images,
    }


def _extract_images(record: dict[str, Any]) -> list[str]:
    images: list[str] = []
    raw_images = record.get("images") or record.get("imageUrls") or record.get("photos")
    if isinstance(raw_images, list):
        for item in raw_images:
            if isinstance(item, str):
                images.append(item)
            elif isinstance(item, dict):
                url = item.get("url") or item.get("src") or item.get("imageUrl")
                if url:
                    images.append(str(url))
    main_image = record.get("mainImage") or record.get("imageUrl")
    if isinstance(main_image, str):
        images.insert(0, main_image)
    return list(dict.fromkeys(images))


def _parse_search_cards_fallback(html: str, page_url: str) -> list[dict[str, Any]]:
    selector = Selector(text=html)
    cards: list[dict[str, Any]] = []
    for card in selector.css('li[id^="result-"], article[data-listing-id], .otm-PropertyCard'):
        href = card.css("a::attr(href)").get()
        if not href:
            continue
        url = urljoin(page_url, href)
        external_id = extract_external_id_from_url(url)
        price_raw = (
            card.css(".text-xl::text").get()
            or card.css(".price::text").get()
            or card.css('[data-test="price"]::text').get()
        )
        asking_price, asking_price_raw = normalize_price(price_raw)
        address_raw = (
            card.css("address::text").get()
            or card.css('[data-test="address"]::text').get()
        )
        bedrooms_raw = card.css('[data-test="bedrooms"]::text').get() or card.css(".bedrooms::text").get()
        bedrooms, bedrooms_normalized_raw = normalize_bedrooms(bedrooms_raw)
        property_type_raw = card.css('[data-test="property-type"]::text').get()
        property_type, property_type_normalized = normalize_property_type(property_type_raw)
        estate_agent_raw = card.css("img::attr(alt)").get() or card.css(".agent-name::text").get()
        image = card.css("img::attr(src)").get()
        cards.append(
            {
                "source": "onthemarket",
                "external_id": external_id,
                "url": url,
                "address": address_raw.strip() if address_raw else None,
                "address_raw": address_raw,
                "asking_price": asking_price,
                "asking_price_raw": asking_price_raw,
                "property_type": property_type,
                "property_type_raw": property_type_normalized,
                "bedrooms": bedrooms,
                "bedrooms_raw": bedrooms_normalized_raw,
                "description": None,
                "estate_agent": estate_agent_raw,
                "estate_agent_raw": estate_agent_raw,
                "images": [image] if image else [],
            }
        )
    return cards


def _parse_detail_fallback(html: str, page_url: str) -> dict[str, Any]:
    selector = Selector(text=html)
    price_raw = (
        selector.css(".price::text").get()
        or selector.css(".text-denim.price::text").get()
        or selector.css('[data-test="price"]::text').get()
    )
    asking_price, asking_price_raw = normalize_price(price_raw)
    address_raw = (
        selector.css(".address::text").get()
        or selector.css("h1 + p::text").get()
        or selector.css('[data-test="address"]::text').get()
    )
    bedrooms_raw = selector.css(".bedrooms::text").get() or selector.css('[data-test="bedrooms"]::text').get()
    bedrooms, bedrooms_normalized_raw = normalize_bedrooms(bedrooms_raw)
    property_type_raw = selector.css(".type::text").get() or selector.css('[data-test="property-type"]::text').get()
    property_type, property_type_normalized = normalize_property_type(property_type_raw)
    description = " ".join(selector.css(".description ::text, [data-test='description'] ::text").getall()).strip()
    estate_agent_raw = selector.css(".agent .name::text, .otm-AgentName::text").get()
    images = selector.css(".gallery img::attr(src), .otm-MediaGallery img::attr(src)").getall()
    external_id = extract_external_id_from_url(page_url)
    return {
        "source": "onthemarket",
        "external_id": external_id,
        "url": page_url,
        "address": address_raw.strip() if address_raw else None,
        "address_raw": address_raw,
        "asking_price": asking_price,
        "asking_price_raw": asking_price_raw,
        "property_type": property_type,
        "property_type_raw": property_type_normalized,
        "bedrooms": bedrooms,
        "bedrooms_raw": bedrooms_normalized_raw,
        "description": description or None,
        "estate_agent": estate_agent_raw.strip() if estate_agent_raw else None,
        "estate_agent_raw": estate_agent_raw,
        "images": images,
    }


def _extract_next_page(html: str, page_url: str) -> str | None:
    selector = Selector(text=html)
    next_href = (
        selector.css('link[rel="next"]::attr(href)').get()
        or selector.css('a[rel="next"]::attr(href)').get()
        or selector.css('a:contains("Next")::attr(href)').get()
    )
    if next_href:
        return urljoin(page_url, next_href)

    match = re.search(r'"nextPage(?:Url)?"\s*:\s*"([^"]+)"', html)
    if match:
        return urljoin(page_url, match.group(1))
    return None
