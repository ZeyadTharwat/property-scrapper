FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY pyproject.toml alembic.ini scrapy.cfg ./
COPY alembic ./alembic
COPY src ./src
COPY tests ./tests
COPY data ./data

ENV PYTHONPATH=/app/src

CMD ["python", "-m", "property_scraper.cli", "migrate"]
