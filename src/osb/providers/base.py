"""What a provider adapter supplies, and what it hands back for one URL."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass

import httpx


@dataclass(frozen=True, slots=True)
class Fetched:
    """One provider answer for one URL, before any judging."""

    status: int
    """HTTP status of the provider's own API response."""
    body: bytes
    """The page HTML the provider returned. For a JSON API, the HTML taken out of the envelope."""
    origin_status: int | None = None
    """The target site's HTTP status, when the provider reports it."""
    note: str | None = None
    """Why no HTML could be taken out of a successful response."""


Fetch = Callable[[httpx.AsyncClient, str, Mapping[str, str]], Awaitable[Fetched]]
"""Send one request for `url` through the provider; keys come from the mapping."""

Search = Callable[[httpx.AsyncClient, str, int, Mapping[str, str]], Awaitable[list[str]]]
"""Run one web search for a query, `pages` result pages deep; the result URLs in rank order.

Used only to build URL files (`osb urls --search`), never in a benchmark run.
"""


@dataclass(frozen=True, slots=True)
class Provider:
    name: str
    """Registry name; also the adapter's module name."""
    label: str
    """Name shown in reports."""
    env_keys: tuple[str, ...]
    """Variables the adapter reads. The provider runs only when all of them hold real values."""
    settings: str
    """The one configuration used for every target, written into each run's metadata."""
    docs_url: str
    """The provider documentation the settings follow."""
    fetch: Fetch
    search: Search | None = None
    """The provider's web search API, when it has one."""


def json_object(response: httpx.Response) -> Mapping[str, object] | None:
    """The response body as a JSON object, or None when it is not one."""
    try:
        payload = response.json()
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def field(payload: Mapping[str, object] | None, *path: str) -> object:
    """The value at `path` inside nested JSON objects, or None when any step is missing."""
    node: object = payload
    for key in path:
        if not isinstance(node, Mapping):
            return None
        node = node.get(key)
    return node


def as_status(value: object) -> int | None:
    """An HTTP status from a header or JSON value; None when absent or not a number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def html_from_json(
    response: httpx.Response, html_path: tuple[str, ...], status_path: tuple[str, ...] | None = None
) -> Fetched:
    """Unwrap a JSON API answer: the page HTML at `html_path`, the target's status at `status_path` when it has one.

    A non-2xx answer, or one without the HTML, is kept as it came so the saved body shows why.
    """
    if not response.is_success:
        return Fetched(response.status_code, response.content)
    payload = json_object(response)
    html = field(payload, *html_path)
    if not isinstance(html, str):
        return Fetched(response.status_code, response.content, note=f"no {'.'.join(html_path)} in response")
    origin_status = as_status(field(payload, *status_path)) if status_path else None
    return Fetched(response.status_code, html.encode(), origin_status=origin_status)
