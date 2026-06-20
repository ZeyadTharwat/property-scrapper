"""CLI entrypoint for migrations and crawls."""

from __future__ import annotations

import argparse
import json
import threading
from decimal import Decimal
from pathlib import Path

from alembic import command
from alembic.config import Config
from scrapy.crawler import CrawlerProcess
from scrapy.utils.project import get_project_settings
from sqlalchemy import select

from property_scraper.config import get_settings
from property_scraper.db.models import Listing, ListingImage, PriceHistory
from property_scraper.db.session import session_scope
from property_scraper.logging_config import configure_logging, get_logger
from property_scraper.metrics import start_metrics_server

logger = get_logger(__name__)


def migrate() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    alembic_cfg = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    command.upgrade(alembic_cfg, "head")
    logger.info("migrations_applied")


def crawl(
    *,
    live: bool,
    fixture: bool,
    search_url: str | None = None,
    max_pages: int | None = None,
) -> None:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)

    if settings.metrics_enabled and not fixture:
        thread = threading.Thread(
            target=start_metrics_server,
            args=(settings.metrics_port,),
            daemon=True,
        )
        thread.start()
        logger.info("metrics_server_started", port=settings.metrics_port)

    scrapy_settings = get_project_settings()
    scrapy_settings.set("USER_AGENT", settings.user_agent)
    scrapy_settings.set("CONCURRENT_REQUESTS", settings.concurrent_requests)
    scrapy_settings.set("DOWNLOAD_DELAY", settings.download_delay)
    scrapy_settings.set("DOWNLOAD_TIMEOUT", settings.download_timeout)
    scrapy_settings.set("RETRY_TIMES", settings.retry_times)
    scrapy_settings.set("DATABASE_URL", settings.database_url)
    scrapy_settings.set("SCRAPER_SEARCH_URL", search_url or settings.search_url)
    scrapy_settings.set("SCRAPER_MAX_PAGES", max_pages if max_pages is not None else settings.max_pages)
    scrapy_settings.set("SCRAPER_FIXTURE_DIR", str(settings.fixture_dir))

    mode = "live" if live else "fixture"
    scrapy_settings.set("SCRAPER_MODE", mode)
    if live:
        scrapy_settings.set("ROBOTSTXT_OBEY", True)

    process = CrawlerProcess(scrapy_settings)
    process.crawl("onthemarket")
    process.start()


def show_listings() -> None:
    configure_logging()
    with session_scope() as session:
        listings = session.scalars(select(Listing).order_by(Listing.external_id)).all()
        output = []
        for listing in listings:
            images = session.scalars(
                select(ListingImage)
                .where(ListingImage.listing_id == listing.id)
                .order_by(ListingImage.position)
            ).all()
            prices = session.scalars(
                select(PriceHistory)
                .where(PriceHistory.listing_id == listing.id)
                .order_by(PriceHistory.recorded_at)
            ).all()
            output.append(
                {
                    "external_id": listing.external_id,
                    "url": listing.url,
                    "address": listing.address,
                    "asking_price": float(listing.asking_price) if listing.asking_price else None,
                    "property_type": listing.property_type,
                    "bedrooms": listing.bedrooms,
                    "estate_agent": listing.estate_agent,
                    "description": listing.description,
                    "images": [img.image_url for img in images],
                    "price_history": [
                        {"price": float(p.price), "change_type": p.change_type} for p in prices
                    ],
                }
            )
    print(json.dumps(output, indent=2, default=lambda o: float(o) if isinstance(o, Decimal) else o))


def main() -> None:
    parser = argparse.ArgumentParser(description="OnTheMarket property scraper")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("migrate", help="Apply database migrations")
    sub.add_parser("listings", help="Print stored listings as JSON")

    crawl_parser = sub.add_parser("crawl", help="Run the scraper")
    crawl_group = crawl_parser.add_mutually_exclusive_group(required=True)
    crawl_group.add_argument("--live", action="store_true", help="Crawl the live website")
    crawl_group.add_argument("--fixture", action="store_true", help="Crawl saved HTML fixtures")
    crawl_parser.add_argument("--url", help="OnTheMarket search URL to scrape")
    crawl_parser.add_argument("--max-pages", type=int, help="Maximum search result pages")

    args = parser.parse_args()
    if args.command == "migrate":
        migrate()
    elif args.command == "listings":
        show_listings()
    elif args.command == "crawl":
        crawl(
            live=args.live,
            fixture=args.fixture,
            search_url=args.url,
            max_pages=args.max_pages,
        )


if __name__ == "__main__":
    main()
