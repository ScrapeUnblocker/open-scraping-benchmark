"""ScrapeUnblocker /getPageSource: returns the rendered page HTML directly. /serpApi: Google results as JSON."""

from __future__ import annotations

from collections.abc import Mapping

import httpx

from osb.providers.base import Fetched, Provider, as_status, field, json_object

API_URL = "https://api.scrapeunblocker.com/getPageSource"
SEARCH_URL = "https://api.scrapeunblocker.com/serpApi"
SEARCH_TIMEOUT_SECONDS = 180.0
"""Each result page is a separate Google page load."""


async def fetch(client: httpx.AsyncClient, url: str, env: Mapping[str, str]) -> Fetched:
    response = await client.post(
        API_URL, params={"url": url}, headers={"x-scrapeunblocker-key": env["SCRAPEUNBLOCKER_API_KEY"]}
    )
    return Fetched(
        response.status_code, response.content, origin_status=as_status(response.headers.get("x-origin-status"))
    )


async def search(client: httpx.AsyncClient, query: str, pages: int, env: Mapping[str, str]) -> list[str]:
    response = await client.post(
        SEARCH_URL,
        # full_urls: without it some results carry only the site's root instead of the page.
        params={"keyword": query, "pages_to_check": pages, "full_urls": "true"},
        headers={"x-scrapeunblocker-key": env["SCRAPEUNBLOCKER_API_KEY"]},
        timeout=SEARCH_TIMEOUT_SECONDS,
    )
    organic = field(json_object(response), "organic") if response.is_success else None
    if not isinstance(organic, list):
        return []
    found = [field(result, "url") for result in organic]
    return [url for url in found if isinstance(url, str)]


PROVIDER = Provider(
    name="scrapeunblocker",
    label="ScrapeUnblocker",
    env_keys=("SCRAPEUNBLOCKER_API_KEY",),
    settings="POST /getPageSource, default settings",
    docs_url="https://docs.scrapeunblocker.com",
    fetch=fetch,
    search=search,
)
