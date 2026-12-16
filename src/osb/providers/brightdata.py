"""Bright Data Web Unlocker API: returns the page HTML directly with format=raw."""

from __future__ import annotations

from collections.abc import Mapping

import httpx

from osb.providers.base import Fetched, Provider

API_URL = "https://api.brightdata.com/request"


async def fetch(client: httpx.AsyncClient, url: str, env: Mapping[str, str]) -> Fetched:
    response = await client.post(
        API_URL,
        json={"zone": env["BRIGHT_DATA_ZONE"], "url": url, "format": "raw"},
        headers={"Authorization": f"Bearer {env['BRIGHT_DATA_API_KEY']}"},
    )
    return Fetched(response.status_code, response.content)


PROVIDER = Provider(
    name="brightdata",
    label="Bright Data",
    env_keys=("BRIGHT_DATA_API_KEY", "BRIGHT_DATA_ZONE"),
    settings="Web Unlocker API, POST /request, format=raw, zone from BRIGHT_DATA_ZONE",
    docs_url="https://docs.brightdata.com/scraping-automation/web-unlocker/send-your-first-request",
    fetch=fetch,
)
