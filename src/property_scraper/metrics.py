"""Prometheus-style metrics for scraper runs."""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram, start_http_server

LISTINGS_SCRAPED = Counter(
    "property_scraper_listings_scraped_total",
    "Total listings successfully parsed",
    ["source", "mode"],
)

LISTINGS_UPSERTED = Counter(
    "property_scraper_listings_upserted_total",
    "Total listings upserted to database",
    ["source"],
)

LISTINGS_FAILED = Counter(
    "property_scraper_listings_failed_total",
    "Total listing parse or persist failures",
    ["source", "reason"],
)

PRICE_CHANGES = Counter(
    "property_scraper_price_changes_total",
    "Total price changes detected",
    ["source"],
)

SCRAPE_RUNS = Counter(
    "property_scraper_runs_total",
    "Scrape runs by terminal status",
    ["status", "mode"],
)

BLOCKED_PAGES = Counter(
    "property_scraper_blocked_pages_total",
    "Pages detected as blocked or challenged",
    ["source"],
)

REQUEST_DURATION = Histogram(
    "property_scraper_request_duration_seconds",
    "HTTP request duration during crawl",
    ["spider"],
)

ACTIVE_RUNS = Gauge(
    "property_scraper_active_runs",
    "Number of scrape runs currently in progress",
)

FIELD_MISSING = Counter(
    "property_scraper_field_missing_total",
    "Missing required field occurrences",
    ["field"],
)


def start_metrics_server(port: int) -> None:
    start_http_server(port)
