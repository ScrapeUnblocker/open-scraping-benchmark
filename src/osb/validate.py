"""One content check for every provider: a call passes only when the body is the real page."""

from __future__ import annotations

import re
from enum import StrEnum

from osb.targets import Target

MIN_BYTES = 3000
"""Real pages of every target are far larger; anything smaller is an error or challenge stub."""

BLOCK_TITLES = (
    "just a moment",
    "attention required",
    "access denied",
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


def judge(target: Target, url: str, status: int | None, body: bytes) -> tuple[Verdict, str]:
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
    if target.reject_title_prefix and title_lower.startswith(target.reject_title_prefix):
        return Verdict.WRONG_PAGE, f"title {title[:40]!r}"
    if target.title_contains is not None:
        found = target.title_contains in title_lower
        return (Verdict.OK, "") if found else (Verdict.WRONG_PAGE, f"title {title[:40]!r}")
    if target.text_contains is not None:
        found = target.text_contains in text
        return (Verdict.OK, "") if found else (Verdict.WRONG_PAGE, f"text marker missing, title {title[:40]!r}")
    page_id = target.page_id(url)
    if page_id is None:
        return Verdict.WRONG_PAGE, "URL has no id for this target"
    if page_id in html:
        return Verdict.OK, ""
    return Verdict.WRONG_PAGE, f"id {page_id} not in page, title {title[:40]!r}"
