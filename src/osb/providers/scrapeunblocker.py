"""ScrapeUnblocker /getPageSource: returns the rendered page HTML directly."""

from __future__ import annotations

from collections.abc import Mapping

import httpx

from osb.providers.base import Fetched, Provider, as_status

API_URL = "https://api.scrapeunblocker.com/getPageSource"


async def fetch(client: httpx.AsyncClient, url: str, env: Mapping[str, str]) -> Fetched:
    response = await client.post(
        API_URL, params={"url": url}, headers={"x-scrapeunblocker-key": env["SCRAPEUNBLOCKER_API_KEY"]}
    )
    return Fetched(
        response.status_code, response.content, origin_status=as_status(response.headers.get("x-origin-status"))
    )


PROVIDER = Provider(
    name="scrapeunblocker",
    label="ScrapeUnblocker",
    env_keys=("SCRAPEUNBLOCKER_API_KEY",),
    settings="POST /getPageSource, default settings",
    docs_url="https://docs.scrapeunblocker.com",
    fetch=fetch,
)
