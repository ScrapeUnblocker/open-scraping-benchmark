"""The registry stays complete when a provider is added, and each adapter sends and reads what its docs say."""

import asyncio
import json
import re
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from osb.providers import PROVIDERS, Fetched, Provider, get_provider, missing_keys, readiness

ROOT = Path(__file__).resolve().parent.parent
ADAPTERS = ROOT / "src" / "osb" / "providers"
ENV_EXAMPLE = dict(re.findall(r"^([A-Z0-9_]+)=(.*)$", (ROOT / ".env.example").read_text(), re.MULTILINE))
KEYS = {key: f"key-{key.lower()}" for p in PROVIDERS for key in p.env_keys}


def test_names_are_unique_and_match_their_module() -> None:
    names = [p.name for p in PROVIDERS]
    assert len(set(names)) == len(names)
    for name in names:
        assert (ADAPTERS / f"{name}.py").is_file(), f"no adapter module for {name}"


def test_every_adapter_module_is_registered() -> None:
    modules = {path.stem for path in ADAPTERS.glob("*.py") if path.stem not in {"__init__", "base"}}
    assert modules == {p.name for p in PROVIDERS}, "add the adapter to PROVIDERS in providers/__init__.py"


def test_env_example_lists_exactly_the_providers_keys_as_placeholders() -> None:
    assert set(ENV_EXAMPLE) == set(KEYS), "keep .env.example in step with the providers' env_keys"
    for key, value in ENV_EXAMPLE.items():
        assert value.startswith("your_"), f"{key} in .env.example must be a your_... placeholder, not a value"


def test_readme_lists_every_provider() -> None:
    readme = (ROOT / "README.md").read_text()
    for provider in PROVIDERS:
        assert f"src/osb/providers/{provider.name}.py" in readme, f"add {provider.name} to the README table"


def test_unfilled_placeholders_count_as_missing_and_values_are_never_shown() -> None:
    provider = get_provider("brightdata")
    env = {"BRIGHT_DATA_API_KEY": "real-secret", "BRIGHT_DATA_ZONE": ENV_EXAMPLE["BRIGHT_DATA_ZONE"]}
    assert missing_keys(provider, env) == ["BRIGHT_DATA_ZONE"]
    shown = readiness(PROVIDERS, env)
    assert "real-secret" not in shown
    assert shown.splitlines()[0].split() == ["brightdata", "missing", "BRIGHT_DATA_ZONE"]
    assert readiness([get_provider("zyte")], {"ZYTE_API_KEY": "k"}) == "zyte  ready"


def test_unknown_provider_names_the_known_ones() -> None:
    with pytest.raises(KeyError, match="scrapeunblocker"):
        get_provider("nope")


Handler = Callable[[httpx.Request], httpx.Response]


def fetch_with(provider: Provider, handler: Handler, url: str = "https://example.com/p/1") -> Fetched:
    async def go() -> Fetched:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await provider.fetch(client, url, KEYS)

    return asyncio.run(go())


def test_scrapeunblocker_request_and_origin_status() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=b"<html>page</html>", headers={"x-origin-status": "404"})

    fetched = fetch_with(get_provider("scrapeunblocker"), handler)
    assert seen[0].method == "POST"
    assert seen[0].url.path == "/getPageSource"
    assert seen[0].url.params["url"] == "https://example.com/p/1"
    assert seen[0].headers["x-scrapeunblocker-key"] == KEYS["SCRAPEUNBLOCKER_API_KEY"]
    assert fetched == Fetched(200, b"<html>page</html>", origin_status=404)


def test_scrapeunblocker_search_returns_result_urls_in_rank_order() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        organic = [{"url": "https://example.com/p/1"}, {"title": "no url"}, {"url": "https://example.com/p/2"}]
        return httpx.Response(200, json={"keyword": "x", "organic": organic})

    async def go(handler: Handler) -> list[str]:
        provider = get_provider("scrapeunblocker")
        assert provider.search is not None
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await provider.search(client, "site:example.com", 3, KEYS)

    assert asyncio.run(go(handler)) == ["https://example.com/p/1", "https://example.com/p/2"]
    assert seen[0].method == "POST"
    assert seen[0].url.path == "/serpApi"
    assert seen[0].url.params["keyword"] == "site:example.com"
    assert seen[0].url.params["pages_to_check"] == "3"
    assert asyncio.run(go(lambda _request: httpx.Response(429, json={"detail": "busy"}))) == []


def test_brightdata_request() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=b"<html>page</html>")

    fetched = fetch_with(get_provider("brightdata"), handler)
    assert seen[0].headers["authorization"] == f"Bearer {KEYS['BRIGHT_DATA_API_KEY']}"
    assert json.loads(seen[0].content) == {
        "zone": KEYS["BRIGHT_DATA_ZONE"],
        "url": "https://example.com/p/1",
        "format": "raw",
    }
    assert fetched.body == b"<html>page</html>"


def test_zyte_unwraps_browser_html() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"browserHtml": "<html>page</html>", "statusCode": 200})

    fetched = fetch_with(get_provider("zyte"), handler)
    assert seen[0].headers["authorization"].startswith("Basic ")
    assert json.loads(seen[0].content) == {"url": "https://example.com/p/1", "browserHtml": True}
    assert fetched == Fetched(200, b"<html>page</html>", origin_status=200)


def test_nimble_unwraps_data_html() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"status": "success", "status_code": 403, "data": {"html": "<html>x</html>"}})

    fetched = fetch_with(get_provider("nimble"), handler)
    assert seen[0].headers["authorization"] == f"Bearer {KEYS['NIMBLE_API_KEY']}"
    assert json.loads(seen[0].content)["driver"] == "vx10-pro"
    assert fetched == Fetched(200, b"<html>x</html>", origin_status=403)


def test_contextdev_asks_for_fresh_html_and_unwraps_it() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200, json={"url": "https://example.com/p/1", "html": {"success": True, "data": "<html>x</html>"}}
        )

    fetched = fetch_with(get_provider("contextdev"), handler)
    assert seen[0].method == "POST"
    assert seen[0].url.path == "/v1/web/scrape"
    assert seen[0].headers["authorization"] == f"Bearer {KEYS['CONTEXT_DEV_API_KEY']}"
    assert json.loads(seen[0].content) == {"url": "https://example.com/p/1", "formats": {"html": True}, "maxAgeMs": 0}
    assert fetched == Fetched(200, b"<html>x</html>")
    blocked = {"html": {"success": False, "data": None, "error_code": "WEBSITE_BLOCKED"}}
    refused = fetch_with(get_provider("contextdev"), lambda _: httpx.Response(200, json=blocked))
    assert refused.note == "no html.data in response"
    assert b"WEBSITE_BLOCKED" in refused.body


def test_scrapingdog_request() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=b"<html>page</html>")

    fetched = fetch_with(get_provider("scrapingdog"), handler)
    assert seen[0].method == "GET"
    assert seen[0].url.path == "/scrape"
    assert dict(seen[0].url.params) == {
        "api_key": KEYS["SCRAPINGDOG_API_KEY"],
        "url": "https://example.com/p/1",
        "dynamic": "true",
        "premium": "true",
    }
    assert fetched == Fetched(200, b"<html>page</html>")


def test_json_adapters_keep_errors_and_odd_answers_as_they_came() -> None:
    zyte = get_provider("zyte")
    error = fetch_with(zyte, lambda _: httpx.Response(520, json={"detail": "website ban"}))
    assert error.status == 520
    assert b"website ban" in error.body
    odd = fetch_with(zyte, lambda _: httpx.Response(200, text="not json"))
    assert odd == Fetched(200, b"not json", note="no browserHtml in response")
