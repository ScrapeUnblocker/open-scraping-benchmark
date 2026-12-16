"""One content check for every provider: a call passes only when the body is the real page."""

from __future__ import annotations

import re
from enum import StrEnum
from urllib.parse import quote

from osb.targets import Page, url_marker

MIN_BYTES = 3000
"""Real pages are far larger; anything smaller is an error or challenge stub."""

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
)
BLOCK_TEXTS = (
    "unable to give you access to our site",
    "access to sheetz.com denied",
    "blocked by bot protection",
    "please enable js and disable any ad blocker",
    "request unsuccessful. incapsula incident id",
    "press & hold to confirm you are",
    "your request has been blocked",
)
TEXT_SCAN_CHARS = 20_000
LOGIN_TITLES = ("log in", "login", "sign in", "sign-in")


class Verdict(StrEnum):
    OK = "ok"
    BLOCKED = "blocked"
    """A challenge, block or error page, or a body too small to be the page."""
    WRONG_PAGE = "wrong_page"
    """A page, but not the requested one: login wall, redirect, missing item."""
    PROVIDER_ERROR = "provider_error"
    """No usable answer: non-2xx from the provider, timeout, or empty body."""


def page_title(html: str) -> str:
    match = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    return re.sub(r"\s+", " ", match.group(1)).strip() if match else ""


def visible_text(html: str) -> str:
    """Lower-cased text without scripts, styles and tags."""
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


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
    if any(marker in title_lower for marker in BLOCK_TITLES) or any(marker in text for marker in BLOCK_TEXTS):
        return Verdict.BLOCKED, f"block page {title[:40]!r}"
    if len(body) < MIN_BYTES:
        return Verdict.BLOCKED, f"{len(body)} bytes {title[:30]!r}"
    if title_lower.startswith(LOGIN_TITLES):
        return Verdict.WRONG_PAGE, f"login wall {title[:40]!r}"
    marker = (page.expect or url_marker(page.url) or "").lower()
    if not marker:
        return Verdict.OK, ""
    html_lower = html.lower()
    if marker in html_lower or quote(marker).lower() in html_lower:
        return Verdict.OK, ""
    return Verdict.WRONG_PAGE, f"{marker[:30]!r} not in page, title {title[:40]!r}"
