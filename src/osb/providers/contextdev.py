"""Context.dev Web Scrape API: rendered HTML inside a JSON envelope."""

from __future__ import annotations

from collections.abc import Mapping

import httpx

from osb.providers.base import Fetched, Provider, html_from_json

API_URL = "https://api.context.dev/v1/web/scrape"


async def fetch(client: httpx.AsyncClient, url: str, env: Mapping[str, str]) -> Fetched:
    # maxAgeMs=0: by default the API may answer from its cache; every other provider fetches live.
    response = await client.post(
        API_URL,
        json={"url": url, "formats": {"html": True}, "maxAgeMs": 0},
        headers={"Authorization": f"Bearer {env['CONTEXT_DEV_API_KEY']}"},
    )
    return html_from_json(response, html_path=("html", "data"))


PROVIDER = Provider(
    name="contextdev",
    label="Context.dev",
    env_keys=("CONTEXT_DEV_API_KEY",),
    settings="POST /v1/web/scrape, formats.html=true, maxAgeMs=0, default proxy escalation",
    docs_url="https://docs.context.dev/scrape/proxies.md",
    fetch=fetch,
)
