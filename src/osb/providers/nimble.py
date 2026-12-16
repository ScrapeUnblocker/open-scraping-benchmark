"""Nimble Extract API: rendered HTML inside a JSON envelope."""

from __future__ import annotations

from collections.abc import Mapping

import httpx

from osb.providers.base import Fetched, Provider, html_from_json

API_URL = "https://api.nimbleway.com/v2/extract"


async def fetch(client: httpx.AsyncClient, url: str, env: Mapping[str, str]) -> Fetched:
    response = await client.post(
        API_URL,
        json={"url": url, "driver": "vx10-pro", "render": True, "formats": ["html"]},
        headers={"Authorization": f"Bearer {env['NIMBLE_API_KEY']}"},
    )
    return html_from_json(response, html_path=("data", "html"), status_path=("status_code",))


PROVIDER = Provider(
    name="nimble",
    label="Nimble",
    env_keys=("NIMBLE_API_KEY",),
    settings="Extract API v2, POST /v2/extract, driver=vx10-pro, render=true, formats=[html]",
    docs_url="https://docs.nimbleway.com/nimble-sdk/web-tools/extract/features/stealth-mode",
    fetch=fetch,
)
