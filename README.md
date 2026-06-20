# OnTheMarket Property Scraper

Scrapy + PostgreSQL pipeline for UK property listings. Built for the Palm take-home.

## How I approached this

I started by trying all three portals mentioned in the brief. Rightmove and OnTheMarket both looked parseable; Zoopla felt heavier on Cloudflare from the outset. I went with **OnTheMarket** because listing pages include `__NEXT_DATA__` JSON in the HTML — so I could extract structured fields without betting everything on CSS selectors.

I tried live crawling early. It worked once, then started returning challenge pages. Rather than spend the rest of the task on evasion (which felt wrong for a proptech use case anyway), I kept live mode in the codebase but built **fixture mode** so the full pipeline — parse, normalize, upsert, price history — is reviewable offline. Same code path, saved HTML.

If I had another day I'd add GitHub Actions on the fixture tests and wire the Prometheus counters to a dashboard. What I wouldn't do is bolt on Playwright for the main crawl — too slow and fragile at scale.

## Reviewer quick start (~2 min)

```bash
cp .env.example .env
docker compose up --build db migrate scraper-fixture
docker exec scrapper-db-1 psql -U scraper -d property_scraper \
  -c "SELECT external_id, address, asking_price FROM listings;"
```

You should see two listings (Islington + Bristol). Optional: `docker compose up web` → http://127.0.0.1:8000 to run another fixture crawl from the browser.

## Local setup

```bash
pip install -r requirements.txt
pip install -e .
docker compose up -d db

python -m property_scraper.cli migrate
python -m property_scraper.cli crawl --fixture
python -m property_scraper.cli listings
```

Postgres is on **port 5433** (5432 is often taken by a local install on Windows).

## Fixture vs live

| Mode | What it does |
|---|---|
| **Fixture** | Reads `tests/fixtures/*.html`. No network. Use this to review the submission. |
| **Live** | Hits onthemarket.com. Implemented with delays + retries. Often blocked — scraper logs it and stops. |

```bash
python -m property_scraper.cli crawl --fixture
python -m property_scraper.cli crawl --live --url "https://www.onthemarket.com/for-sale/property/london/"
```

## What's extracted

URL, address, asking price, property type, bedrooms, description, estate agent, image URLs.

Example output: [`data/sample_output.json`](data/sample_output.json)

## Database

Six tables — current state plus history:

- **listings** — one row per property (`source` + `external_id` unique)
- **listing_images** — image URLs in order
- **price_history** — append-only; new row only when price actually changes
- **scrape_runs** — each crawl logged (counts, status, blocked flag)
- **scraper_events** — errors, blocks
- **extraction_quality_metrics** — missing-field counts per run (for monitoring)

Migrations: `alembic/versions/001_initial_schema.py`

**pgAdmin:** `localhost:5433`, db `property_scraper`, user/pass `scraper` / `scraper`.

## Tests

```bash
pytest -v                              # parser tests, no DB needed
docker compose run --rm test           # includes repository tests
```

## Config

Copy `.env.example` → `.env`. Main knobs: `DATABASE_URL`, `SCRAPER_SEARCH_URL`, `SCRAPER_MAX_PAGES`, `SCRAPER_DOWNLOAD_DELAY`.

## Production write-up

Scaling, monitoring, and what I'd do when things break silently → [`PRODUCTION.md`](PRODUCTION.md)

## Honest limitations

- Live crawl reliability depends on the portal, not just my code.
- Fixture mode doesn't fetch the URL you pass — it replays saved HTML (URL still logged in `scrape_runs`).
- If OnTheMarket removes `__NEXT_DATA__`, the CSS fallbacks need updating.
