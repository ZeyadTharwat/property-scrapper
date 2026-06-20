"""Initial schema for property scraper."""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "scrape_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.String(36), nullable=False, unique=True),
        sa.Column("source", sa.String(50), nullable=False, server_default="onthemarket"),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("search_url", sa.Text(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="running"),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("listings_seen", sa.Integer(), server_default="0", nullable=False),
        sa.Column("listings_upserted", sa.Integer(), server_default="0", nullable=False),
        sa.Column("listings_failed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("pages_crawled", sa.Integer(), server_default="0", nullable=False),
        sa.Column("blocked_detected", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("metadata", postgresql.JSONB(), nullable=True),
    )
    op.create_index("ix_scrape_runs_started_at", "scrape_runs", ["started_at"])

    op.create_table(
        "listings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source", sa.String(50), nullable=False, server_default="onthemarket"),
        sa.Column("external_id", sa.String(50), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("address_raw", sa.Text(), nullable=True),
        sa.Column("asking_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("asking_price_raw", sa.String(100), nullable=True),
        sa.Column("property_type", sa.String(100), nullable=True),
        sa.Column("property_type_raw", sa.String(200), nullable=True),
        sa.Column("bedrooms", sa.Integer(), nullable=True),
        sa.Column("bedrooms_raw", sa.String(50), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("estate_agent", sa.String(255), nullable=True),
        sa.Column("estate_agent_raw", sa.String(255), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="active"),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("last_scraped_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("content_hash", sa.String(64), nullable=True),
        sa.Column("last_scrape_run_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("source", "external_id", name="uq_listings_source_external_id"),
        sa.UniqueConstraint("url", name="uq_listings_url"),
    )
    op.create_index("ix_listings_status", "listings", ["status"])
    op.create_index("ix_listings_last_seen_at", "listings", ["last_seen_at"])

    op.create_table(
        "listing_images",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("listing_id", sa.Integer(), sa.ForeignKey("listings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("image_url", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("listing_id", "image_url", name="uq_listing_images_listing_url"),
    )
    op.create_index("ix_listing_images_listing_id", "listing_images", ["listing_id"])

    op.create_table(
        "price_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("listing_id", sa.Integer(), sa.ForeignKey("listings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("price_raw", sa.String(100), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("scrape_run_id", sa.String(36), nullable=True),
        sa.Column("change_type", sa.String(20), nullable=False, server_default="observed"),
    )
    op.create_index("ix_price_history_listing_id", "price_history", ["listing_id"])
    op.create_index("ix_price_history_recorded_at", "price_history", ["recorded_at"])

    op.create_table(
        "scraper_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("scrape_run_id", sa.String(36), nullable=True),
        sa.Column("event_type", sa.String(50), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False, server_default="info"),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("external_id", sa.String(50), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("details", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_scraper_events_run_id", "scraper_events", ["scrape_run_id"])
    op.create_index("ix_scraper_events_event_type", "scraper_events", ["event_type"])

    op.create_table(
        "extraction_quality_metrics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("scrape_run_id", sa.String(36), nullable=False),
        sa.Column("field_name", sa.String(50), nullable=False),
        sa.Column("present_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("missing_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("invalid_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("scrape_run_id", "field_name", name="uq_quality_metrics_run_field"),
    )


def downgrade() -> None:
    op.drop_table("extraction_quality_metrics")
    op.drop_table("scraper_events")
    op.drop_table("price_history")
    op.drop_table("listing_images")
    op.drop_table("listings")
    op.drop_table("scrape_runs")
