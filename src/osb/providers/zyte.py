"""Zyte API: browser-rendered HTML inside a JSON envelope."""

from __future__ import annotations

from collections.abc import Mapping

import httpx

from osb.providers.base import Fetched, Provider, html_from_json

API_URL = "https://api.zyte.com/v1/extract"


async def fetch(client: httpx.AsyncClient, url: str, env: Mapping[str, str]) -> Fetched:
    response = await client.post(API_URL, json={"url": url, "browserHtml": True}, auth=(env["ZYTE_API_KEY"], ""))
    return html_from_json(response, html_path=("browserHtml",), status_path=("statusCode",))


PROVIDER = Provider(
    name="zyte",
    label="Zyte API",
    env_keys=("ZYTE_API_KEY",),
    settings="POST /v1/extract, browserHtml=true",
    docs_url="https://docs.zyte.com/zyte-api/usage/browser.html",
    fetch=fetch,
)
