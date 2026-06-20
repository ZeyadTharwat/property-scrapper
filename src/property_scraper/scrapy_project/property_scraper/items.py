"""Scrapy item definitions."""

from __future__ import annotations

import scrapy


class PropertyListingItem(scrapy.Item):
    source = scrapy.Field()
    external_id = scrapy.Field()
    url = scrapy.Field()
    address = scrapy.Field()
    address_raw = scrapy.Field()
    asking_price = scrapy.Field()
    asking_price_raw = scrapy.Field()
    property_type = scrapy.Field()
    property_type_raw = scrapy.Field()
    bedrooms = scrapy.Field()
    bedrooms_raw = scrapy.Field()
    description = scrapy.Field()
    estate_agent = scrapy.Field()
    estate_agent_raw = scrapy.Field()
    images = scrapy.Field()
    scrape_run_id = scrapy.Field()
