"""The URL file a run is given, grouped by site, and the per-run sample.

File format: one URL per line; blank lines and lines starting with `#` are ignored. A URL may be followed by
whitespace and a text the real page contains; without one, the content check derives a marker from the URL.

    https://www.example.com/item/123456
    https://www.example.com/            Example Store
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

import tldextract

ID_DIGITS = 5
"""A digit run this long in the path is an item id; real pages repeat it (canonical link, data, breadcrumbs)."""
MIN_SLUG = 4
CODE_LENGTH = (6, 24)
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec")
UNITS = ("km", "mi", "kw", "hp", "ps", "cc", "kg", "mb", "gb", "tb", "mah", "mm", "cm", "ml", "hz", "mhz", "ghz", "fps")
NOT_ID_WORDS = frozenset(MONTHS + UNITS)
"""Words that make a number a date or a measure, not an item id."""
TRACKING_KEYS = ("utm_", "gclid", "fbclid", "msclkid", "click_key", "ref", "src", "campaign")
"""Query keys that say where a visitor came from, never which item they look at."""
PAGE_EXTENSIONS = (".html", ".htm", ".php", ".aspx", ".jsp")

_extract = tldextract.TLDExtract(suffix_list_urls=())  # bundled public suffix list, no network


@dataclass(frozen=True, slots=True)
class Page:
    url: str
    expect: str | None = None
    """Text the real page contains, when the file gives one."""


@dataclass(frozen=True, slots=True)
class Target:
    domain: str
    """The site: the registrable domain of its URLs (see site_of)."""
    pages: tuple[Page, ...]


def site_of(url: str) -> str:
    """The site a URL belongs to: its registrable domain, so shop. and www. pages count as one site."""
    return registrable((urlsplit(url).hostname or "").lower())


def registrable(host: str) -> str:
    """example.co.uk for shop.example.co.uk; used to tell whether a link belongs to the same site."""
    top: str = _extract(host).top_domain_under_public_suffix
    return top or host


def item_id(path: str) -> str | None:
    """An id-like token in a URL path, lower-cased: the longest digit run of ID_DIGITS or more, else a short mixed
    letter-and-digit code such as a SKU (JR8798, B0CX23V2ZK, ID6IdJFe, IDkUuIf). None when the path has neither."""
    tokens = [t for t in re.split(r"[/\-_.+,=;]", path) if t]
    digit_runs: list[str] = [run for t in tokens for run in re.findall(rf"\d{{{ID_DIGITS},}}", t)]
    if digit_runs:
        return max(digit_runs, key=len)
    codes = [
        t.lower()
        for t in tokens
        if CODE_LENGTH[0] <= len(t) <= CODE_LENGTH[1] and t.isalnum() and (is_code(t.lower()) or is_tagged_id(t))
    ]
    return codes[-1] if codes else None


def is_code(token: str) -> bool:
    """Letters and digits together, but not a number with a unit or a date (4400km, dec2026, 2026dec)."""
    digits = sum(c.isdigit() for c in token)
    if digits < 2 or not any(c.isalpha() for c in token):
        return False
    split = re.fullmatch(r"([a-z]+)(\d+)|(\d+)([a-z]+)", token)
    return not (split and (split.group(1) or split.group(4)) in NOT_ID_WORDS)


def is_tagged_id(token: str) -> bool:
    """An `ID`-prefixed code: ID6IdJFe carries a single digit, IDkUuIf none, so it is told from a word such as
    IDentity by its mixed case. Needs the token as the URL spells it."""
    if token[:2].lower() != "id":
        return False
    rest = token[2:]
    if len(rest) < 4 or not rest.isalnum() or rest.isdigit():
        return False
    mixed_case = any(c.isupper() for c in rest) and any(c.islower() for c in rest)
    return any(c.isdigit() for c in rest) or (token[:2] == "ID" and mixed_case)


def query_id(url: str) -> str | None:
    """An id-like query value, for sites that name the item in the query (details.html?id=123456)."""
    for key, value in parse_qsl(urlsplit(url).query):
        if key.lower().startswith(TRACKING_KEYS):
            continue
        found = item_id(value)
        if found:
            return found
    return None


def url_marker(url: str) -> str | None:
    """Text the real page at `url` should contain: an id-like token from the path (item_id), else the last
    path segment as a slug. None for a home page or a path too short to tell pages apart."""
    segments = [seg for seg in unquote(urlsplit(url).path).split("/") if seg and not seg.startswith("ref=")]
    if not segments:
        return None
    found = item_id("/".join(segments)) or query_id(url)
    if found:
        return found
    last = segments[-1]
    for extension in PAGE_EXTENSIONS:
        last = last.removesuffix(extension)
    return last.lower() if len(last) >= MIN_SLUG else None


def parse_url_file(text: str) -> list[Target]:
    """Targets in the order their site first appears; duplicate URLs are dropped."""
    pages: dict[str, list[Page]] = {}
    seen: set[str] = set()
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        url, *rest = line.split(None, 1)
        expect = rest[0].strip() if rest else ""
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ValueError(f"line {number}: not an http(s) URL: {url!r}")
        if url in seen:
            continue
        seen.add(url)
        pages.setdefault(site_of(url), []).append(Page(url, expect or None))
    return [Target(domain, tuple(found)) for domain, found in pages.items()]


def load_url_file(path: Path) -> list[Target]:
    targets = parse_url_file(path.read_text(encoding="utf-8"))
    if not targets:
        raise ValueError(f"{path} has no URLs")
    return targets


def sample_pages(target: Target, count: int | None, seed: str) -> list[Page]:
    """Up to `count` pages of the target (all when None), the same for every provider and every run with the seed.

    The whole list is shuffled and cut, so a larger count extends a smaller one instead of replacing it.
    """
    pages = list(target.pages)
    random.Random(f"{seed}/{target.domain}").shuffle(pages)
    return pages if count is None else pages[:count]
