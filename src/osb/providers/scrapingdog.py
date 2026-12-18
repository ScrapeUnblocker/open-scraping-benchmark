"""Scrapingdog Web Scraping API: returns the page HTML directly."""

from __future__ import annotations

from collections.abc import Mapping

import httpx

from osb.providers.base import Fetched, Provider

API_URL = "https://api.scrapingdog.com/scrape"


async def fetch(client: httpx.AsyncClient, url: str, env: Mapping[str, str]) -> Fetched:
    # The API takes its key only as a URL parameter; the runner hides key values in recorded errors.
    response = await client.get(
        API_URL,
        params={"api_key": env["SCRAPINGDOG_API_KEY"], "url": url, "dynamic": "true", "premium": "true"},
    )
    return Fetched(response.status_code, response.content)


PROVIDER = Provider(
    name="scrapingdog",
    label="Scrapingdog",
    env_keys=("SCRAPINGDOG_API_KEY",),
    settings="GET /scrape, dynamic=true, premium=true (residential proxies)",
    docs_url="https://www.scrapingdog.com/documentation/premium-residential-proxies/",
    fetch=fetch,
)
