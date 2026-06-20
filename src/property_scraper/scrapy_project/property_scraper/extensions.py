"""Scrapy extensions for run lifecycle."""

from __future__ import annotations

from scrapy import signals
from scrapy.crawler import Crawler
from scrapy.exceptions import NotConfigured

from property_scraper.db.repository import ListingRepository
from property_scraper.db.session import session_scope
from property_scraper.logging_config import get_logger
from property_scraper.metrics import ACTIVE_RUNS, SCRAPE_RUNS

logger = get_logger(__name__)


class ScrapeRunExtension:
    def __init__(self, crawler: Crawler) -> None:
        self.crawler = crawler

    @classmethod
    def from_crawler(cls, crawler: Crawler) -> ScrapeRunExtension:
        if not crawler.settings.get("DATABASE_URL"):
            raise NotConfigured("DATABASE_URL is required for scrape run tracking")
        ext = cls(crawler)
        crawler.signals.connect(ext.spider_opened, signal=signals.spider_opened)
        crawler.signals.connect(ext.spider_closed, signal=signals.spider_closed)
        return ext

    def spider_opened(self, spider) -> None:
        mode = self.crawler.settings.get("SCRAPER_MODE", "fixture")
        search_url = self.crawler.settings.get("SCRAPER_SEARCH_URL")
        with session_scope() as session:
            repo = ListingRepository(session)
            scrape_run = repo.create_scrape_run(mode=mode, search_url=search_url)
            spider.scrape_run = scrape_run
            session.expunge(scrape_run)
        ACTIVE_RUNS.inc()
        logger.info("scrape_run_started", run_id=spider.scrape_run.run_id, mode=mode)

    def spider_closed(self, spider, reason: str) -> None:
        ACTIVE_RUNS.dec()
        status = "blocked" if getattr(spider, "blocked_detected", False) else reason
        SCRAPE_RUNS.labels(status=status, mode=self.crawler.settings.get("SCRAPER_MODE", "fixture")).inc()
        logger.info("scrape_run_closed", run_id=spider.scrape_run.run_id, reason=reason)
