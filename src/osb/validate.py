"""One content check for every provider: a call passes only when the body is the real page."""

from __future__ import annotations

import re
from enum import StrEnum
from html import unescape
from urllib.parse import quote, urljoin, urlsplit

from osb.targets import Page, url_marker

MIN_BYTES = 3000
"""Real pages are far larger; anything smaller is an error or challenge stub."""
ALIEXPRESS_ID_OFFSET = 2**51

BLOCK_TITLES = (
    "just a moment",
    "attention required",
    "access denied",
    "access blocked",
    "are you a human",
    "verify you are human",
    "pardon our interruption",
    "security check",
    "captcha",
    "please wait",
    "human verification",
    "checking your browser",
    "one moment, please",
    "403 forbidden",
    "502 bad gateway",
    "504 gateway",
    "доступ ограничен",
)
BLOCK_TEXTS = (
    "unable to give you access to our site",
    "access to sheetz.com denied",
    "blocked by bot protection",
    "please enable js and disable any ad blocker",
    "request unsuccessful. incapsula incident id",
    "press & hold to confirm you are",
    "your request has been blocked",
    "access blocked your access to",
    "is blocked your access to",
    "toegang geblokkeerd je toegang tot",
    "accès bloqué votre accès à",
    "para continuar, ingresa a tu cuenta",
    "estamos haciendo una revisión de seguridad",
)
BLOCK_HTML = ("const challengeloadtime=",)
"""Challenge pages that copy the item's own title and canonical link (Mercado Libre's micro-landing), told apart
only by their script."""
TEXT_SCAN_CHARS = 20_000
LOGIN_TITLES = ("log in", "login", "sign in", "sign-in")


class Verdict(StrEnum):
    OK = "ok"
    BLOCKED = "blocked"
    """A challenge, block or error page, or a body too small to be the page."""
    WRONG_PAGE = "wrong_page"
    """A page, but not the requested one: login wall, redirect, missing item."""
    MOVED = "moved"
    """The site answered with another of its pages and names it in its canonical link: the item was sold or
    taken down, and the site now shows a listing in its place. A fact about the site, not the provider."""
    PROVIDER_ERROR = "provider_error"
    """No usable answer: non-2xx from the provider, timeout, or empty body."""


def page_title(html: str) -> str:
    match = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    return re.sub(r"\s+", " ", match.group(1)).strip() if match else ""


def canonical_url(html: str, base: str) -> str | None:
    """The address the page gives itself: its <link rel="canonical">, else its og:url."""
    for tag in re.findall(r"<link\b[^>]*>", html, re.IGNORECASE):
        if re.search(r"""\brel\s*=\s*["']?canonical\b""", tag, re.IGNORECASE):
            href = re.search(r"""\bhref\s*=\s*["']([^"']+)""", tag, re.IGNORECASE)
            if href:
                return urljoin(base, unescape(href.group(1).strip()))
    for tag in re.findall(r"<meta\b[^>]*>", html, re.IGNORECASE):
        if re.search(r"""\bproperty\s*=\s*["']og:url["']""", tag, re.IGNORECASE):
            content = re.search(r"""\bcontent\s*=\s*["']([^"']+)""", tag, re.IGNORECASE)
            if content:
                return urljoin(base, unescape(content.group(1).strip()))
    return None


def moved_to(url: str, html: str, marker: str) -> str | None:
    """The other page the site says it is showing instead of `url`, or None. Only for a page without the marker."""
    canonical = canonical_url(html, url)
    if not canonical or marker in canonical.lower():
        return None
    requested, given = urlsplit(url), urlsplit(canonical)
    if (given.path.rstrip("/").lower(), given.query) == (requested.path.rstrip("/").lower(), requested.query):
        return None
    return canonical


def visible_text(html: str) -> str:
    """Lower-cased text without scripts, styles and tags."""
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def without_address_echoes(html_lower: str, url: str) -> str:
    """The page without URL-encoded copies of its own address: ad and tracking links carry the requested address
    whatever the page holds, so an id found only inside them does not make it the real page."""
    parts = urlsplit(url)
    for address in (f"{parts.path}?{parts.query}" if parts.query else "", parts.path):
        once = quote(address, safe="") if address else ""
        for echo in (quote(once, safe=""), once):
            if echo:
                html_lower = html_lower.replace(echo.lower(), " ")
    return html_lower


def marker_forms(url: str, marker: str) -> list[str]:
    """The marker and any other form the site gives the same id. AliExpress shows some items under an internal id,
    the public one plus 2**51 (1005001437426372 as 3256801251111620)."""
    host = (urlsplit(url).hostname or "").lower()
    if marker.isdigit() and (host == "aliexpress.com" or host.endswith(".aliexpress.com")):
        return [marker, str(int(marker) + ALIEXPRESS_ID_OFFSET)]
    return [marker]


def site_status(status: int | None, origin_status: int | None) -> int | None:
    """The status to judge: the site's own answer when the provider reports it, else the provider's.

    Some APIs wrap a 404 or 410 from the site in their own 200; such a page is not a success.
    """
    if status is None or not 200 <= status < 300:
        return status
    return origin_status or status


def judge(page: Page, status: int | None, body: bytes) -> tuple[Verdict, str]:
    """The verdict for one saved answer, and a short reason when it is not OK."""
    if status is None or not 200 <= status < 300:
        return Verdict.PROVIDER_ERROR, "no response" if status is None else f"status {status}"
    if not body:
        return Verdict.PROVIDER_ERROR, "empty body"
    html = body.decode("utf-8", "replace")
    title = page_title(html)
    title_lower = title.lower()
    text = visible_text(html)[:TEXT_SCAN_CHARS]
    if (
        any(marker in title_lower for marker in BLOCK_TITLES)
        or any(marker in text for marker in BLOCK_TEXTS)
        or any(marker in html.lower() for marker in BLOCK_HTML)
    ):
        return Verdict.BLOCKED, f"block page {title[:40]!r}"
    if len(body) < MIN_BYTES:
        return Verdict.BLOCKED, f"{len(body)} bytes {title[:30]!r}"
    if title_lower.startswith(LOGIN_TITLES):
        return Verdict.WRONG_PAGE, f"login wall {title[:40]!r}"
    marker = (page.expect or url_marker(page.url) or "").lower()
    if not marker:
        return Verdict.OK, ""
    html_lower = without_address_echoes(html.lower(), page.url)
    if any(form in html_lower or quote(form).lower() in html_lower for form in marker_forms(page.url, marker)):
        return Verdict.OK, ""
    moved = moved_to(page.url, html, marker)
    if moved:
        return Verdict.MOVED, f"{marker[:30]!r} not in page, the site shows {moved[:80]!r}"
    return Verdict.WRONG_PAGE, f"{marker[:30]!r} not in page, title {title[:40]!r}"
