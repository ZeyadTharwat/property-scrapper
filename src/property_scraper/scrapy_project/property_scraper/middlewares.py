"""Downloader middlewares."""

from __future__ import annotations

import time
from pathlib import Path

from scrapy import Request, Spider
from scrapy.http import HtmlResponse, Response

from property_scraper.logging_config import get_logger
from property_scraper.metrics import BLOCKED_PAGES, REQUEST_DURATION
from property_scraper.scrapy_project.property_scraper.parsers.onthemarket import is_blocked_page

logger = get_logger(__name__)


class FixtureDownloaderMiddleware:
    """Serve saved HTML for fixture-mode requests without hitting the network."""

    def process_request(self, request: Request, spider: Spider):
        if getattr(spider, "mode", None) != "fixture":
            return None
        fixture_path = request.meta.get("fixture_path")
        if not fixture_path:
            return None
        path = Path(fixture_path)
        if not path.exists():
            logger.error("fixture_not_found", path=str(path))
            return None
        body = path.read_text(encoding="utf-8")
        return HtmlResponse(url=request.url, body=body, encoding="utf-8", request=request)


class BlockedPageMiddleware:
    def process_response(self, request: Request, response: Response, spider: Spider) -> Response:
        if is_blocked_page(response.text, response.status):
            BLOCKED_PAGES.labels(source="onthemarket").inc()
            spider.crawler.stats.set_value("blocked_page_detected", 1)
            logger.error(
                "blocked_page_detected",
                url=response.url,
                status=response.status,
            )
            spider.blocked_detected = True
            if getattr(spider, "scrape_run", None):
                from property_scraper.db.repository import ListingRepository
                from property_scraper.db.session import session_scope

                with session_scope() as session:
                    ListingRepository(session).record_event(
                        spider.scrape_run.run_id,
                        event_type="blocked_page",
                        severity="error",
                        url=response.url,
                        message=(
                            "Anti-bot or CAPTCHA page detected. Crawl halted. "
                            "Manual review or an official data agreement is required."
                        ),
                        details={"status": response.status},
                    )
            raise RuntimeError(f"Blocked page detected at {response.url}")
        return response


class MetricsMiddleware:
    def process_request(self, request: Request, spider: Spider) -> None:
        request.meta["request_started_at"] = time.perf_counter()

    def process_response(self, request: Request, response: Response, spider: Spider) -> Response:
        started = request.meta.get("request_started_at")
        if started is not None:
            REQUEST_DURATION.labels(spider=spider.name).observe(time.perf_counter() - started)
        return response
