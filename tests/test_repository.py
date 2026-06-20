"""Repository and price-history behaviour tests."""

from __future__ import annotations

from decimal import Decimal

from property_scraper.db.repository import ListingPayload, ListingRepository


def _payload(price: str, external_id: str = "19407938") -> ListingPayload:
    value = Decimal(price)
    return ListingPayload(
        external_id=external_id,
        url=f"https://www.onthemarket.com/details/{external_id}/",
        address="Islington, London N1",
        asking_price=value,
        asking_price_raw=f"£{value:,}",
        property_type="Terraced",
        bedrooms=3,
        description="Test listing",
        estate_agent="Foxtons Islington",
        images=["https://media.onthemarket.com/properties/19407938/image-0-480x320.jpg"],
    )


def test_upsert_creates_listing_and_initial_price_history(db_session):
    repo = ListingRepository(db_session)
    run = repo.create_scrape_run(mode="fixture")
    db_session.flush()

    result = repo.upsert_listing(_payload("785000"), run.run_id)
    db_session.flush()

    assert result.created is True
    assert result.price_changed is False

    from property_scraper.db.models import Listing, PriceHistory
    from sqlalchemy import select

    stored = db_session.scalar(select(Listing).where(Listing.external_id == "19407938"))
    assert stored is not None
    assert stored.asking_price == Decimal("785000")

    history = db_session.scalars(select(PriceHistory).where(PriceHistory.listing_id == stored.id)).all()
    assert len(history) == 1
    assert history[0].change_type == "initial"


def test_upsert_records_price_change(db_session):
    repo = ListingRepository(db_session)
    run = repo.create_scrape_run(mode="fixture")
    db_session.flush()

    repo.upsert_listing(_payload("785000"), run.run_id)
    result = repo.upsert_listing(_payload("775000"), run.run_id)
    db_session.flush()

    assert result.created is False
    assert result.price_changed is True

    from property_scraper.db.models import Listing, PriceHistory
    from sqlalchemy import select

    stored = db_session.scalar(select(Listing).where(Listing.external_id == "19407938"))
    history = db_session.scalars(
        select(PriceHistory).where(PriceHistory.listing_id == stored.id).order_by(PriceHistory.id)
    ).all()
    assert len(history) == 2
    assert history[-1].price == Decimal("775000")
    assert history[-1].change_type == "changed"


def test_mark_unseen_as_removed(db_session):
    repo = ListingRepository(db_session)
    run = repo.create_scrape_run(mode="fixture")
    db_session.flush()

    repo.upsert_listing(_payload("785000", external_id="111"), run.run_id)
    repo.upsert_listing(_payload("500000", external_id="222"), run.run_id)
    removed = repo.mark_unseen_as_removed("onthemarket", {"111"}, run.run_id)
    db_session.flush()

    assert removed == 1

    from property_scraper.db.models import Listing
    from sqlalchemy import select

    active = db_session.scalars(select(Listing).where(Listing.status == "active")).all()
    removed_listing = db_session.scalar(select(Listing).where(Listing.external_id == "222"))
    assert len(active) == 1
    assert removed_listing.status == "removed"
    assert removed_listing.removed_at is not None
