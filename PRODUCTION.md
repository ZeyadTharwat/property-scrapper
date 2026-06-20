# Production notes

How I'd run this scraper if it had to feed a real product — not everything below is built in the repo, but the schema and run tracking are designed with this in mind.

---

## Scaling to hundreds of thousands of listings

One Scrapy process crawling for hours isn't how I'd do it in production. I'd split search and detail into separate job types on a queue:

```text
Airflow/Prefect  →  Redis (search URLs / detail URLs)  →  worker pool  →  Postgres
                                                              ↘ S3 raw HTML (when debugging)
```

Search workers enqueue detail URLs and dedupe on `external_id` in Redis so spotlight listings don't get fetched five times. Detail workers call the same repository upsert logic that's in this repo.

I'd cap requests to onthemarket.com globally — maybe 1–2/sec per IP — regardless of how many workers are running. More machines shouldn't mean hammering the portal harder.

On Postgres: partition `price_history` once it's big, archive old `removed` listings, read analytics from a replica.

---

## Price changes

This is partly why I didn't just dump JSON into a single table. `listings.asking_price` is current state; `price_history` is append-only and only gets a new row when the numeric price changes. Each row links to `scrape_run_id` so you can trace when you saw the drop.

In production I'd add a nightly check for big week-on-week reductions. If a parser bug writes nonsense prices, quarantine that run's rows and replay from stored HTML.

---

## The failure I'd actually worry about

Not a red error in Sentry — those get fixed. I'd worry about the job **succeeding** but returning rubbish: zero listings, empty prices, stale data for three days while dashboards still look fine.

That's what `scrape_runs`, `extraction_quality_metrics`, and `scraper_events` are for in this schema.

**How I'd catch it:**

- After every run: `listings_upserted == 0` → page someone.
- Canary listings fetched hourly outside the main crawl; compare parsed output to last week's baseline.
- Track missing-field rate from `extraction_quality_metrics` — if `asking_price` starts showing up null on 10% of rows, something changed on the site.
- Simple heartbeat: no successful run in 24h → alert.

**When it fires:** check if fixture tests still pass (parser regression vs site block), pull one live page manually, diff against fixtures, fix parser or pause and pursue a data feed.

---

## Monitoring (what I'd wire up next)

The repo exposes Prometheus counters and structlog events. In production they'd go to Grafana and Loki/Sentry with tags like `scrape_run_id` and `external_id`.

Alert routing I'd use:

- **P1** — scheduler missed, blocked pages across the board, DB down
- **P2** — zero upserts, parse failure spike
- **P3** — quality drift, latency creeping up

Failed URLs after retries → dead-letter queue. Replay after fix. Don't auto-retry CAPTCHA responses.

---

## Rate limits, CAPTCHAs, JS, anti-bot

Briefly, because the brief asked:

- **Rate limits** — AutoThrottle, low concurrency, off-peak backfills. Commercial use → talk to the portal.
- **CAPTCHAs** — detect, log, stop. Already in the middleware. No solving services.
- **JS** — today the data is in server-side `__NEXT_DATA__`. If that goes away, network tab first; Playwright only for canaries, not bulk.
- **Anti-bot** — I hit this on live runs during development. Correct response is pause + alert + licensed feed, not better evasion.
- **Official feeds** — for a real proptech product at national scale, I'd run scraper-as-validation alongside a proper data agreement.

---

## Architecture sketch

```text
Airflow ──▶ Redis queues ──▶ Scrapy workers (K8s/ECS)
                                  │
                                  ▼
                             PostgreSQL
                                  │
                    Prometheus / Grafana / Sentry / Slack
```

Post-run: mark unseen listings removed, emit quality report, fail the DAG if completeness drops below threshold.

---

## Runbooks (short)

**Blocked page** — `scraper_events` → pause → fixture tests pass? → site issue, not code → escalate feed/licensing.

**Zero upserts** — last `scrape_runs` row → parse vs request errors → single canary URL → update fixtures.

**Bad prices** — isolate `scrape_run_id` → replay HTML → fix rows in a transaction → add regression fixture.
