"""OnTheMarket spider with live and fixture modes."""

from __future__ import annotations

from pathlib import Path

import scrapy
from scrapy.http import HtmlResponse, Request

from property_scraper.logging_config import get_logger
from property_scraper.metrics import LISTINGS_FAILED, LISTINGS_SCRAPED
from property_scraper.scrapy_project.property_scraper.items import PropertyListingItem
from property_scraper.scrapy_project.property_scraper.parsers.onthemarket import (
    parse_detail_page,
    parse_search_page,
)

logger = get_logger(__name__)

DEFAULT_SEARCH_URL = "https://www.onthemarket.com/for-sale/property/london/"


class OnTheMarketSpider(scrapy.Spider):
    name = "onthemarket"
    allowed_domains = ["www.onthemarket.com", "onthemarket.com"]
    custom_settings = {}

    def __init__(
        self,
        mode: str | None = None,
        search_url: str | None = None,
        fixture_dir: str | None = None,
        max_pages: int | None = None,
        *args,
        **kwargs,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.mode = mode
        self.search_url = search_url
        self.fixture_dir = Path(fixture_dir) if fixture_dir else None
        self.max_pages = max_pages
        self.pages_crawled = 0
        self.blocked_detected = False
        self.scrape_run = None

    @classmethod
    def from_crawler(cls, crawler, *args, **kwargs):
        spider = super().from_crawler(crawler, *args, **kwargs)
        settings = crawler.settings
        spider.mode = settings.get("SCRAPER_MODE", "fixture")
        spider.search_url = settings.get("SCRAPER_SEARCH_URL")
        spider.fixture_dir = Path(settings.get("SCRAPER_FIXTURE_DIR", "tests/fixtures"))
        spider.max_pages = int(settings.get("SCRAPER_MAX_PAGES", 2))
        return spider

    async def start(self):
        async for request in self._start():
            yield request

    async def _start(self):
        search_url = self.search_url or DEFAULT_SEARCH_URL

        if self.mode == "fixture":
            search_fixture = self.fixture_dir / "search_results.html"
            if not search_fixture.exists():
                raise FileNotFoundError(f"Fixture not found: {search_fixture}")
            yield Request(
                search_url,
                callback=self.parse_search,
                dont_filter=True,
                meta={"fixture_path": str(search_fixture), "page_number": 1},
            )
            return

        if not self.search_url:
            raise ValueError("SCRAPER_SEARCH_URL must be set for live crawls")
        yield Request(
            search_url,
            callback=self.parse_search,
            errback=self.handle_error,
            meta={"page_number": 1},
        )

    def start_requests(self):
        """Backward-compatible entrypoint for Scrapy < 2.13."""
        import asyncio

        async def collect():
            items = []
            async for item in self._start():
                items.append(item)
            return items

        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        for request in loop.run_until_complete(collect()):
            yield request

    def parse_search(self, response: HtmlResponse):
        self.pages_crawled += 1
        if self.scrape_run:
            self.scrape_run.pages_crawled = self.pages_crawled

        parsed = parse_search_page(response.text, response.url)
        listings = parsed["listings"]
        logger.info("search_page_parsed", url=response.url, listings_found=len(listings))

        for summary in listings:
            detail_url = summary.get("url")
            if not detail_url:
                continue
            if self.mode == "fixture":
                external_id = summary.get("external_id")
                fixture_name = f"listing_{external_id}.html"
                fixture_path = self.fixture_dir / fixture_name
                if not fixture_path.exists():
                    logger.warning("fixture_missing", external_id=external_id, path=str(fixture_path))
                    continue
                yield Request(
                    detail_url,
                    callback=self.parse_detail,
                    dont_filter=True,
                    meta={"fixture_path": str(fixture_path), "summary": summary},
                )
            else:
                yield response.follow(
                    detail_url,
                    callback=self.parse_detail,
                    errback=self.handle_error,
                    meta={"summary": summary},
                )

        next_page = parsed.get("next_page")
        page_number = response.meta.get("page_number", 1)
        if self.mode == "live" and next_page and page_number < self.max_pages:
            yield response.follow(
                next_page,
                callback=self.parse_search,
                errback=self.handle_error,
                meta={"page_number": page_number + 1},
            )

    def parse_detail(self, response: HtmlResponse):
        summary = response.meta.get("summary") or {}
        try:
            detail = parse_detail_page(response.text, response.url)
        except Exception as exc:
            self.crawler.stats.inc_value("listing_parse_errors")
            LISTINGS_FAILED.labels(source="onthemarket", reason="parse_error").inc()
            logger.warning("listing_parse_failed", url=response.url, error=str(exc))
            return

        merged = {**summary, **{k: v for k, v in detail.items() if v not in (None, "", [])}}
        if not merged.get("external_id"):
            LISTINGS_FAILED.labels(source="onthemarket", reason="missing_external_id").inc()
            return

        if self.scrape_run:
            self.scrape_run.listings_seen += 1

        LISTINGS_SCRAPED.labels(source="onthemarket", mode=self.mode).inc()
        item = PropertyListingItem()
        for field in item.fields:
            if field in merged:
                item[field] = merged[field]
        item["scrape_run_id"] = self.scrape_run.run_id if self.scrape_run else None
        yield item

    def handle_error(self, failure):
        request = failure.request
        LISTINGS_FAILED.labels(source="onthemarket", reason="request_error").inc()
        logger.error("request_failed", url=request.url, error=repr(failure.value))
        if self.scrape_run:
            from property_scraper.db.repository import ListingRepository
            from property_scraper.db.session import session_scope

            with session_scope() as session:
                ListingRepository(session).record_event(
                    self.scrape_run.run_id,
                    event_type="request_error",
                    severity="error",
                    url=request.url,
                    message=repr(failure.value),
                )
