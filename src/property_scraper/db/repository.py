"""Database repository for listings and scrape runs."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from property_scraper.db.models import (
    ExtractionQualityMetric,
    Listing,
    ListingImage,
    PriceHistory,
    ScrapeRun,
    ScraperEvent,
)
from property_scraper.logging_config import get_logger

logger = get_logger(__name__)

TRACKED_FIELDS = (
    "url",
    "address",
    "asking_price",
    "property_type",
    "bedrooms",
    "description",
    "estate_agent",
    "images",
)


@dataclass
class ListingPayload:
    source: str = "onthemarket"
    external_id: str = ""
    url: str = ""
    address: str | None = None
    address_raw: str | None = None
    asking_price: Decimal | None = None
    asking_price_raw: str | None = None
    property_type: str | None = None
    property_type_raw: str | None = None
    bedrooms: int | None = None
    bedrooms_raw: str | None = None
    description: str | None = None
    estate_agent: str | None = None
    estate_agent_raw: str | None = None
    images: list[str] = field(default_factory=list)

    def content_hash(self) -> str:
        payload = {
            "address": self.address,
            "asking_price": str(self.asking_price) if self.asking_price is not None else None,
            "property_type": self.property_type,
            "bedrooms": self.bedrooms,
            "description": self.description,
            "estate_agent": self.estate_agent,
            "images": self.images,
        }
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        return digest


@dataclass
class UpsertResult:
    listing_id: int
    created: bool
    price_changed: bool
    content_changed: bool


class ListingRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create_scrape_run(self, mode: str, search_url: str | None = None) -> ScrapeRun:
        run = ScrapeRun(
            run_id=str(uuid4()),
            source="onthemarket",
            mode=mode,
            search_url=search_url,
            status="running",
        )
        self.session.add(run)
        self.session.flush()
        return run

    def finish_scrape_run(
        self,
        run: ScrapeRun,
        *,
        status: str,
        blocked_detected: bool = False,
        error_summary: str | None = None,
    ) -> None:
        run.status = status
        run.finished_at = datetime.now(timezone.utc)
        run.blocked_detected = blocked_detected
        run.error_summary = error_summary

    def record_event(
        self,
        scrape_run_id: str | None,
        event_type: str,
        message: str,
        *,
        severity: str = "info",
        url: str | None = None,
        external_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.session.add(
            ScraperEvent(
                scrape_run_id=scrape_run_id,
                event_type=event_type,
                severity=severity,
                url=url,
                external_id=external_id,
                message=message,
                details=details,
            )
        )

    def upsert_listing(self, payload: ListingPayload, scrape_run_id: str) -> UpsertResult:
        now = datetime.now(timezone.utc)
        existing = self.session.scalar(
            select(Listing).where(
                Listing.source == payload.source,
                Listing.external_id == payload.external_id,
            )
        )

        new_hash = payload.content_hash()
        created = existing is None
        price_changed = False
        content_changed = False

        if existing is None:
            listing = Listing(
                source=payload.source,
                external_id=payload.external_id,
                url=payload.url,
                address=payload.address,
                address_raw=payload.address_raw,
                asking_price=payload.asking_price,
                asking_price_raw=payload.asking_price_raw,
                property_type=payload.property_type,
                property_type_raw=payload.property_type_raw,
                bedrooms=payload.bedrooms,
                bedrooms_raw=payload.bedrooms_raw,
                description=payload.description,
                estate_agent=payload.estate_agent,
                estate_agent_raw=payload.estate_agent_raw,
                status="active",
                first_seen_at=now,
                last_seen_at=now,
                last_scraped_at=now,
                content_hash=new_hash,
                last_scrape_run_id=scrape_run_id,
            )
            self.session.add(listing)
            self.session.flush()
            content_changed = True
        else:
            listing = existing
            content_changed = listing.content_hash != new_hash
            price_changed = self._price_changed(listing.asking_price, payload.asking_price)

            listing.url = payload.url or listing.url
            listing.address = payload.address or listing.address
            listing.address_raw = payload.address_raw or listing.address_raw
            listing.asking_price = payload.asking_price
            listing.asking_price_raw = payload.asking_price_raw
            listing.property_type = payload.property_type or listing.property_type
            listing.property_type_raw = payload.property_type_raw or listing.property_type_raw
            listing.bedrooms = payload.bedrooms if payload.bedrooms is not None else listing.bedrooms
            listing.bedrooms_raw = payload.bedrooms_raw or listing.bedrooms_raw
            listing.description = payload.description or listing.description
            listing.estate_agent = payload.estate_agent or listing.estate_agent
            listing.estate_agent_raw = payload.estate_agent_raw or listing.estate_agent_raw
            listing.status = "active"
            listing.last_seen_at = now
            listing.last_scraped_at = now
            listing.removed_at = None
            listing.content_hash = new_hash
            listing.last_scrape_run_id = scrape_run_id
            listing.updated_at = now

        if payload.asking_price is not None:
            should_record_price = created or price_changed
            if should_record_price:
                self.session.add(
                    PriceHistory(
                        listing_id=listing.id,
                        price=payload.asking_price,
                        price_raw=payload.asking_price_raw,
                        scrape_run_id=scrape_run_id,
                        change_type="initial" if created else "changed",
                    )
                )

        self._sync_images(listing, payload.images)
        return UpsertResult(
            listing_id=listing.id,
            created=created,
            price_changed=price_changed,
            content_changed=content_changed,
        )

    def mark_unseen_as_removed(self, source: str, seen_external_ids: set[str], scrape_run_id: str) -> int:
        """Mark listings not seen in the current run as removed."""
        stmt = select(Listing).where(Listing.source == source, Listing.status == "active")
        removed_count = 0
        now = datetime.now(timezone.utc)
        for listing in self.session.scalars(stmt):
            if listing.external_id not in seen_external_ids:
                listing.status = "removed"
                listing.removed_at = now
                listing.updated_at = now
                listing.last_scrape_run_id = scrape_run_id
                removed_count += 1
        return removed_count

    def record_quality_metrics(self, scrape_run_id: str, payloads: list[ListingPayload]) -> None:
        counters: dict[str, dict[str, int]] = {
            field: {"present": 0, "missing": 0, "invalid": 0} for field in TRACKED_FIELDS
        }
        for payload in payloads:
            self._tally_field(counters, "url", payload.url)
            self._tally_field(counters, "address", payload.address)
            self._tally_field(counters, "asking_price", payload.asking_price)
            self._tally_field(counters, "property_type", payload.property_type)
            self._tally_field(counters, "bedrooms", payload.bedrooms)
            self._tally_field(counters, "description", payload.description)
            self._tally_field(counters, "estate_agent", payload.estate_agent)
            self._tally_field(counters, "images", payload.images if payload.images else None)

        for field_name, counts in counters.items():
            self.session.merge(
                ExtractionQualityMetric(
                    scrape_run_id=scrape_run_id,
                    field_name=field_name,
                    present_count=counts["present"],
                    missing_count=counts["missing"],
                    invalid_count=counts["invalid"],
                )
            )

    @staticmethod
    def _price_changed(old: Decimal | None, new: Decimal | None) -> bool:
        if old is None and new is None:
            return False
        if old is None or new is None:
            return True
        return old != new

    def _sync_images(self, listing: Listing, image_urls: list[str]) -> None:
        existing = {img.image_url: img for img in listing.images}
        seen: set[str] = set()
        for position, url in enumerate(image_urls):
            if not url or url in seen:
                continue
            seen.add(url)
            if url in existing:
                existing[url].position = position
            else:
                self.session.add(
                    ListingImage(listing_id=listing.id, image_url=url, position=position)
                )

    @staticmethod
    def _tally_field(counters: dict[str, dict[str, int]], field: str, value: Any) -> None:
        if value is None or value == "" or value == []:
            counters[field]["missing"] += 1
        elif field == "asking_price" and isinstance(value, Decimal) and value <= 0:
            counters[field]["invalid"] += 1
        elif field == "bedrooms" and isinstance(value, int) and value < 0:
            counters[field]["invalid"] += 1
        else:
            counters[field]["present"] += 1
