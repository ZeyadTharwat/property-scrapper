"""Scrapy item pipelines."""

from __future__ import annotations

from decimal import Decimal

import scrapy
from itemadapter import ItemAdapter

from property_scraper.db.repository import ListingPayload, ListingRepository
from property_scraper.db.session import session_scope
from property_scraper.logging_config import get_logger
from property_scraper.metrics import LISTINGS_FAILED, LISTINGS_UPSERTED, PRICE_CHANGES
from property_scraper.scrapy_project.property_scraper.items import PropertyListingItem

logger = get_logger(__name__)


class PostgresPipeline:
    def open_spider(self, spider: scrapy.Spider) -> None:
        self.seen_external_ids: set[str] = set()
        self.upserted = 0
        self.failed = 0
        self.listings_seen = 0

    def close_spider(self, spider: scrapy.Spider) -> None:
        if not getattr(spider, "scrape_run", None):
            return
        with session_scope() as session:
            repo = ListingRepository(session)
            run = session.merge(spider.scrape_run)
            removed = repo.mark_unseen_as_removed(
                source="onthemarket",
                seen_external_ids=self.seen_external_ids,
                scrape_run_id=run.run_id,
            )
            run.listings_upserted = self.upserted
            run.listings_failed = self.failed
            run.listings_seen = self.listings_seen
            if removed:
                repo.record_event(
                    run.run_id,
                    event_type="listings_removed",
                    severity="info",
                    message=f"Marked {removed} listings as removed",
                    details={"count": removed},
                )
            status = "blocked" if getattr(spider, "blocked_detected", False) else "completed"
            if spider.crawler.stats.get_value("listing_parse_errors", 0):
                status = "completed_with_errors"
            repo.finish_scrape_run(
                run,
                status=status,
                blocked_detected=getattr(spider, "blocked_detected", False),
            )

    def process_item(self, item: PropertyListingItem, spider: scrapy.Spider):
        adapter = ItemAdapter(item)
        external_id = adapter.get("external_id")
        if not external_id:
            self.failed += 1
            LISTINGS_FAILED.labels(source="onthemarket", reason="missing_external_id").inc()
            logger.warning("listing_missing_external_id", url=adapter.get("url"))
            return item

        self.seen_external_ids.add(str(external_id))
        self.listings_seen += 1
        payload = ListingPayload(
            source=adapter.get("source", "onthemarket"),
            external_id=str(external_id),
            url=adapter.get("url", ""),
            address=adapter.get("address"),
            address_raw=adapter.get("address_raw"),
            asking_price=_to_decimal(adapter.get("asking_price")),
            asking_price_raw=adapter.get("asking_price_raw"),
            property_type=adapter.get("property_type"),
            property_type_raw=adapter.get("property_type_raw"),
            bedrooms=adapter.get("bedrooms"),
            bedrooms_raw=adapter.get("bedrooms_raw"),
            description=adapter.get("description"),
            estate_agent=adapter.get("estate_agent"),
            estate_agent_raw=adapter.get("estate_agent_raw"),
            images=list(adapter.get("images") or []),
        )

        scrape_run_id = adapter.get("scrape_run_id") or spider.scrape_run.run_id
        try:
            with session_scope() as session:
                repo = ListingRepository(session)
                result = repo.upsert_listing(payload, scrape_run_id)
                self.upserted += 1
                LISTINGS_UPSERTED.labels(source="onthemarket").inc()
                if result.price_changed:
                    PRICE_CHANGES.labels(source="onthemarket").inc()
                logger.info(
                    "listing_upserted",
                    external_id=external_id,
                    created=result.created,
                    price_changed=result.price_changed,
                )
        except Exception as exc:
            self.failed += 1
            LISTINGS_FAILED.labels(source="onthemarket", reason="db_error").inc()
            logger.exception("listing_persist_failed", external_id=external_id, error=str(exc))
            if spider.scrape_run:
                with session_scope() as session:
                    ListingRepository(session).record_event(
                        spider.scrape_run.run_id,
                        event_type="persist_error",
                        severity="error",
                        external_id=str(external_id),
                        message=str(exc),
                    )
        return item


class QualityMetricsPipeline:
    def __init__(self) -> None:
        self.items: list[ListingPayload] = []

    def process_item(self, item: PropertyListingItem, spider: scrapy.Spider):
        adapter = ItemAdapter(item)
        self.items.append(
            ListingPayload(
                source=adapter.get("source", "onthemarket"),
                external_id=str(adapter.get("external_id", "")),
                url=adapter.get("url", ""),
                address=adapter.get("address"),
                asking_price=_to_decimal(adapter.get("asking_price")),
                property_type=adapter.get("property_type"),
                bedrooms=adapter.get("bedrooms"),
                description=adapter.get("description"),
                estate_agent=adapter.get("estate_agent"),
                images=list(adapter.get("images") or []),
            )
        )
        return item

    def close_spider(self, spider: scrapy.Spider) -> None:
        if not self.items or not getattr(spider, "scrape_run", None):
            return
        with session_scope() as session:
            repo = ListingRepository(session)
            repo.record_quality_metrics(spider.scrape_run.run_id, self.items)


def _to_decimal(value) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))
