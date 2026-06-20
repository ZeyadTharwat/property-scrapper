"""Parser tests using saved HTML fixtures."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from property_scraper.scrapy_project.property_scraper.parsers.normalize import (
    normalize_bedrooms,
    normalize_price,
)
from property_scraper.scrapy_project.property_scraper.parsers.onthemarket import (
    is_blocked_page,
    parse_detail_page,
    parse_search_page,
)


def test_parse_search_results_page(fixtures_dir: Path):
    html = (fixtures_dir / "search_results.html").read_text(encoding="utf-8")
    parsed = parse_search_page(html)

    assert len(parsed["listings"]) == 2
    first = parsed["listings"][0]
    assert first["external_id"] == "19407938"
    assert first["asking_price"] == Decimal("785000")
    assert first["address"] == "Islington, London N1"
    assert first["bedrooms"] == 3
    assert first["property_type"] == "Terraced"
    assert parsed["next_page"].endswith("page=2")


def test_parse_listing_detail_page(fixtures_dir: Path):
    html = (fixtures_dir / "listing_19407938.html").read_text(encoding="utf-8")
    parsed = parse_detail_page(html, "https://www.onthemarket.com/details/19407938/")

    assert parsed["external_id"] == "19407938"
    assert parsed["asking_price"] == Decimal("785000")
    assert parsed["estate_agent"] == "Foxtons Islington"
    assert "Islington" in parsed["description"]
    assert len(parsed["images"]) == 2


def test_blocked_page_detection(fixtures_dir: Path):
    html = (fixtures_dir / "blocked_page.html").read_text(encoding="utf-8")
    assert is_blocked_page(html, status=403) is True


def test_normalize_price_values():
    assert normalize_price("£529,995") == (Decimal("529995"), "£529,995")
    assert normalize_price("POA") == (None, "POA")
    assert normalize_price("Guide Price £1,250,000") == (Decimal("1250000"), "Guide Price £1,250,000")


def test_normalize_bedroom_values():
    assert normalize_bedrooms("3 bedrooms") == (3, "3 bedrooms")
    assert normalize_bedrooms("Studio flat") == (0, "Studio flat")
    assert normalize_bedrooms(2) == (2, "2")
