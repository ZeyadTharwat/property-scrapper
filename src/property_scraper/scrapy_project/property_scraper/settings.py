"""Scrapy settings for property_scraper project."""

BOT_NAME = "property_scraper"

SPIDER_MODULES = ["property_scraper.scrapy_project.property_scraper.spiders"]
NEWSPIDER_MODULE = "property_scraper.scrapy_project.property_scraper.spiders"

ROBOTSTXT_OBEY = False

CONCURRENT_REQUESTS = 2
DOWNLOAD_DELAY = 2.0
RANDOMIZE_DOWNLOAD_DELAY = True
DOWNLOAD_TIMEOUT = 30
RETRY_ENABLED = True
RETRY_TIMES = 3
RETRY_HTTP_CODES = [408, 429, 500, 502, 503, 504]

AUTOTHROTTLE_ENABLED = True
AUTOTHROTTLE_START_DELAY = 2.0
AUTOTHROTTLE_MAX_DELAY = 10.0
AUTOTHROTTLE_TARGET_CONCURRENCY = 1.0

COOKIES_ENABLED = False
TELNETCONSOLE_ENABLED = False

DEFAULT_REQUEST_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9",
}

ITEM_PIPELINES = {
    "property_scraper.scrapy_project.property_scraper.pipelines.PostgresPipeline": 300,
    "property_scraper.scrapy_project.property_scraper.pipelines.QualityMetricsPipeline": 400,
}

DOWNLOADER_MIDDLEWARES = {
    "property_scraper.scrapy_project.property_scraper.middlewares.FixtureDownloaderMiddleware": 542,
    "property_scraper.scrapy_project.property_scraper.middlewares.BlockedPageMiddleware": 543,
    "property_scraper.scrapy_project.property_scraper.middlewares.MetricsMiddleware": 544,
}

EXTENSIONS = {
    "property_scraper.scrapy_project.property_scraper.extensions.ScrapeRunExtension": 500,
}

LOG_LEVEL = "INFO"

SCRAPER_MODE = "fixture"
SCRAPER_SEARCH_URL = ""
SCRAPER_MAX_PAGES = 2
SCRAPER_FIXTURE_DIR = "tests/fixtures"
DATABASE_URL = ""
