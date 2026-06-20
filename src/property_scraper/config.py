"""Application configuration from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DEFAULT_SEARCH_URL = (
    "https://www.onthemarket.com/for-sale/property/london/?max-price=500000"
)
DEFAULT_USER_AGENT = "PropertyScraper/0.1 (+https://github.com; data-engineering trial)"


@dataclass(frozen=True)
class Settings:
    database_url: str
    user_agent: str
    search_url: str
    live_scrape: bool
    fixture_dir: Path
    max_pages: int
    concurrent_requests: int
    download_delay: float
    download_timeout: int
    retry_times: int
    metrics_enabled: bool
    metrics_port: int
    log_level: str
    log_json: bool

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            database_url=os.getenv(
                "DATABASE_URL",
                "postgresql+psycopg://scraper:scraper@localhost:5433/property_scraper",
            ),
            user_agent=os.getenv("SCRAPER_USER_AGENT", DEFAULT_USER_AGENT),
            search_url=os.getenv("SCRAPER_SEARCH_URL", DEFAULT_SEARCH_URL),
            live_scrape=os.getenv("SCRAPER_LIVE", "false").lower() in {"1", "true", "yes"},
            fixture_dir=Path(os.getenv("SCRAPER_FIXTURE_DIR", "tests/fixtures")),
            max_pages=int(os.getenv("SCRAPER_MAX_PAGES", "2")),
            concurrent_requests=int(os.getenv("SCRAPER_CONCURRENT_REQUESTS", "2")),
            download_delay=float(os.getenv("SCRAPER_DOWNLOAD_DELAY", "2.0")),
            download_timeout=int(os.getenv("SCRAPER_DOWNLOAD_TIMEOUT", "30")),
            retry_times=int(os.getenv("SCRAPER_RETRY_TIMES", "3")),
            metrics_enabled=os.getenv("METRICS_ENABLED", "true").lower() in {"1", "true", "yes"},
            metrics_port=int(os.getenv("METRICS_PORT", "9090")),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            log_json=os.getenv("LOG_JSON", "false").lower() in {"1", "true", "yes"},
        )


def get_settings() -> Settings:
    return Settings.from_env()
