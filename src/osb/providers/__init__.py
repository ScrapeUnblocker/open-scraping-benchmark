"""Provider registry. Adding a provider: see CONTRIBUTING.md."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from osb.providers import brightdata, contextdev, nimble, scrapeunblocker, scrapingdog, zyte
from osb.providers.base import Fetched, Provider

__all__ = ["PROVIDERS", "Fetched", "Provider", "get_provider", "is_placeholder", "missing_keys", "readiness"]

PROVIDERS: tuple[Provider, ...] = (
    brightdata.PROVIDER,
    contextdev.PROVIDER,
    nimble.PROVIDER,
    scrapeunblocker.PROVIDER,
    scrapingdog.PROVIDER,
    zyte.PROVIDER,
)
"""Every provider in the benchmark. The inclusion rule is in README.md ("Providers")."""

PLACEHOLDER_PREFIX = "your_"


def get_provider(name: str) -> Provider:
    for provider in PROVIDERS:
        if provider.name == name:
            return provider
    known = ", ".join(p.name for p in PROVIDERS)
    raise KeyError(f"unknown provider {name!r}; known: {known}")


def is_placeholder(value: str) -> bool:
    """`.env.example` values start with `your_`: a copied but unfilled line is not a key."""
    return value.strip().lower().startswith(PLACEHOLDER_PREFIX)


def missing_keys(provider: Provider, env: Mapping[str, str]) -> list[str]:
    """The provider's variables that are unset, empty or still the `.env.example` placeholder."""
    return [key for key in provider.env_keys if not env.get(key, "").strip() or is_placeholder(env[key])]


def readiness(providers: Iterable[Provider], env: Mapping[str, str]) -> str:
    """One line per provider: whether it would run, and which variables it still needs. Never holds their values."""
    providers = list(providers)
    width = max((len(p.name) for p in providers), default=0)
    lines = []
    for provider in providers:
        missing = missing_keys(provider, env)
        state = "ready" if not missing else "missing " + ", ".join(missing)
        lines.append(f"{provider.name.ljust(width)}  {state}")
    return "\n".join(lines)
