"""Minimal web UI for running crawls and viewing stored listings."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from fastapi import BackgroundTasks, FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select

from property_scraper.config import get_settings
from property_scraper.db.models import Listing, ListingImage, PriceHistory, ScrapeRun
from property_scraper.db.session import session_scope

app = FastAPI()
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
PROJECT_ROOT = Path(__file__).resolve().parents[3]


@dataclass
class Job:
    status: str = "running"
    message: str = ""


_jobs: dict[str, Job] = {}
_lock = threading.Lock()


def _validate_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("needs http or https")
    if "onthemarket.com" not in (parsed.netloc or "").lower():
        raise ValueError("onthemarket.com URLs only")
    return url.strip()


def _run_crawl(job_id: str, url: str, live: bool, max_pages: int) -> None:
    cmd = [
        sys.executable, "-m", "property_scraper.cli", "crawl",
        "--live" if live else "--fixture",
        "--url", url, "--max-pages", str(max_pages),
    ]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(PROJECT_ROOT / "src")
    env["METRICS_ENABLED"] = "false"

    try:
        proc = subprocess.run(cmd, cwd=str(PROJECT_ROOT), env=env, capture_output=True, text=True, timeout=300)
        with session_scope() as session:
            run = session.scalars(
                select(ScrapeRun).order_by(ScrapeRun.started_at.desc()).limit(1)
            ).first()
            n = run.listings_upserted if run else 0
            blocked = run.blocked_detected if run else False

        with _lock:
            job = _jobs[job_id]
            if proc.returncode != 0:
                job.status = "error"
                job.message = (proc.stderr or proc.stdout or "crawl failed")[-500:]
            elif blocked:
                job.status = "blocked"
                job.message = "site returned a block/challenge page"
            else:
                job.status = "done"
                job.message = f"{n} listings saved"
    except Exception as exc:
        with _lock:
            _jobs[job_id].status = "error"
            _jobs[job_id].message = str(exc)


def _load_page_data():
    settings = get_settings()
    with session_scope() as session:
        listings = session.scalars(select(Listing).order_by(Listing.external_id)).all()
        rows = []
        for listing in listings:
            images = session.scalars(
                select(ListingImage).where(ListingImage.listing_id == listing.id).order_by(ListingImage.position)
            ).all()
            prices = session.scalars(
                select(PriceHistory).where(PriceHistory.listing_id == listing.id).order_by(PriceHistory.recorded_at)
            ).all()
            rows.append({
                "listing": listing,
                "images": images,
                "prices": prices,
            })
        runs = session.scalars(select(ScrapeRun).order_by(ScrapeRun.started_at.desc()).limit(8)).all()
    return settings.search_url, rows, runs


@app.get("/", response_class=HTMLResponse)
async def index(request: Request, job: str | None = None, error: str | None = None):
    default_url, rows, runs = _load_page_data()
    job_status = None
    if job:
        with _lock:
            j = _jobs.get(job)
        if j:
            job_status = {"id": job, "status": j.status, "message": j.message}
    return templates.TemplateResponse(request, "index.html", {
        "default_url": default_url,
        "rows": rows,
        "runs": runs,
        "job": job_status,
        "error": error,
    })


@app.post("/run")
async def run_crawl(
    background_tasks: BackgroundTasks,
    url: str = Form(...),
    mode: str = Form("fixture"),
    max_pages: int = Form(1),
):
    try:
        url = _validate_url(url)
    except ValueError as exc:
        return RedirectResponse(f"/?error={exc}", status_code=303)

    job_id = str(uuid.uuid4())
    with _lock:
        _jobs[job_id] = Job()
    background_tasks.add_task(_run_crawl, job_id, url, mode == "live", max(1, min(max_pages, 5)))
    return RedirectResponse(f"/?job={job_id}", status_code=303)


@app.get("/status/{job_id}")
async def job_status(job_id: str):
    with _lock:
        j = _jobs.get(job_id)
    if not j:
        return {"status": "missing"}
    return {"status": j.status, "message": j.message}


def main() -> None:
    import uvicorn
    port = int(os.getenv("WEB_PORT", "8000"))
    host = os.getenv("WEB_HOST", "127.0.0.1")
    uvicorn.run("property_scraper.web.app:app", host=host, port=port)


if __name__ == "__main__":
    main()
