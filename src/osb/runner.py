"""Send every provider the same URLs at the same time and save each answer as it arrives.

A run lives in one directory:
  run.json      seed, providers with their settings, and the sampled pages per site
  calls.jsonl   one line per call, appended as it finishes
  bodies/       every response body, gzipped, for re-scoring and audit

Running the same command again continues the run: calls already recorded are skipped.
"""

from __future__ import annotations

import asyncio
import gzip
import json
import logging
import random
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

import httpx

from osb.providers import Fetched, Provider
from osb.targets import Page, Target, sample_pages
from osb.validate import judge, site_status

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 180.0
MAX_429_RETRIES = 4
"""A provider's own concurrency 429 is waited out, not counted as a failure."""
BACKOFF_START_SECONDS = 3.0
BACKOFF_MAX_SECONDS = 30.0
ERROR_BODY_CHARS = 500

ACCOUNT_LIMIT_WORDS = (
    "credit",
    "balance",
    "insufficient",
    "payment",
    "quota",
    "suspended",
    "limit reached",
    "exhausted",
    "exceeded",
    "subscription",
    "upgrade",
    "current plan",
    "trial",
    "api key",
    "unauthorized",
)
ACCOUNT_STATUSES = (401, 403, 407)
PAYMENT_REQUIRED = 402

Plan = dict[str, list[Page]]
"""Sampled pages per site, in run order."""


@dataclass(frozen=True, slots=True)
class Job:
    provider: Provider
    domain: str
    idx: int
    page: Page

    @property
    def key(self) -> tuple[str, str, int]:
        return (self.provider.name, self.domain, self.idx)


def is_account_limit(status: int | None, body: bytes) -> bool:
    """True when the provider refused for account reasons (credit, plan, key), not because of the site."""
    if status == PAYMENT_REQUIRED:
        return True
    if status not in ACCOUNT_STATUSES or not body or body.lstrip()[:1] == b"<":
        return False
    text = body[:2000].decode("utf-8", "replace").lower()
    return any(word in text for word in ACCOUNT_LIMIT_WORDS)


def pages_from_meta(meta: Mapping[str, Any]) -> Plan:
    return {domain: [Page(**page) for page in pages] for domain, pages in meta["pages"].items()}


def open_run(
    run_dir: Path, seed: str, per_domain: int | None, providers: Sequence[Provider], targets: Sequence[Target]
) -> Plan:
    """Create run.json, or check an existing one and return the pages it already fixed.

    A resumed run keeps its pages even if the URL file changed since; it only adds providers, sites or pages.
    """
    meta_path = run_dir / "run.json"
    plan = {target.domain: sample_pages(target, per_domain, seed) for target in targets}
    meta: dict[str, Any] = {
        "tool": "open-scraping-benchmark",
        "version": version("open-scraping-benchmark"),
        "seed": seed,
        "started": datetime.now(UTC).isoformat(timespec="seconds"),
        "timeout_seconds": TIMEOUT_SECONDS,
        "providers": {},
        "pages": {},
    }
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta["seed"] != seed:
            raise ValueError(f"{run_dir} was started with seed {meta['seed']!r}, not {seed!r}; use another --out")
        for domain, fixed in pages_from_meta(meta).items():
            if domain in plan:
                extra = [page for page in plan[domain] if page not in fixed]
                plan[domain] = (fixed + extra)[: max(len(plan[domain]), len(fixed))]
    for provider in providers:
        meta["providers"][provider.name] = provider.settings
    for domain, pages in plan.items():
        meta["pages"][domain] = [asdict(page) for page in pages]
    run_dir.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return plan


def recorded_keys(calls_path: Path) -> set[tuple[str, str, int]]:
    """Calls already in calls.jsonl. Account-limit rows are left out so they run again after a top-up."""
    if not calls_path.exists():
        return set()
    keys = set()
    for line in calls_path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if not row.get("account_limit"):
            keys.add((row["provider"], row["domain"], row["idx"]))
    return keys


def build_jobs(providers: Sequence[Provider], plan: Plan, done: set[tuple[str, str, int]]) -> list[Job]:
    """Page by page, every provider in turn, so all providers work through the same URLs at about the same time."""
    jobs = []
    longest = max((len(pages) for pages in plan.values()), default=0)
    for idx in range(longest):
        for domain, pages in plan.items():
            if idx >= len(pages):
                continue
            for provider in providers:
                job = Job(provider, domain, idx, pages[idx])
                if job.key not in done:
                    jobs.append(job)
    return jobs


def hide_keys(text: str, provider: Provider, env: Mapping[str, str]) -> str:
    """`text` with the provider's key values replaced: a key sent as a URL parameter can come back in an error."""
    for name in provider.env_keys:
        value = env.get(name, "").strip()
        if value:
            text = text.replace(value, "<hidden>")
    return text


class Run:
    def __init__(
        self,
        run_dir: Path,
        env: Mapping[str, str],
        concurrency: int,
        *,
        backoff_start: float = BACKOFF_START_SECONDS,
    ) -> None:
        self.run_dir = run_dir
        self.env = env
        self.concurrency = concurrency
        self.backoff_start = backoff_start
        self.stopped: set[str] = set()
        self.limits: dict[str, asyncio.Semaphore] = {}

    async def execute(self, jobs: Sequence[Job], client: httpx.AsyncClient | None = None) -> None:
        for job in jobs:
            self.limits.setdefault(job.provider.name, asyncio.Semaphore(self.concurrency))
        own_client = client is None
        if client is None:
            client = httpx.AsyncClient(timeout=TIMEOUT_SECONDS, limits=httpx.Limits(max_connections=None))
        try:
            async with asyncio.TaskGroup() as group:
                for job in jobs:
                    group.create_task(self.call(client, job))
        finally:
            if own_client:
                await client.aclose()

    async def call(self, client: httpx.AsyncClient, job: Job) -> None:
        name = job.provider.name
        if name in self.stopped:
            return
        async with self.limits[name]:
            if name in self.stopped:
                return
            started, secs, fetched, error, retries = await self.send(client, job)
        self.record(job, started, secs, fetched, error, retries)

    async def send(self, client: httpx.AsyncClient, job: Job) -> tuple[str, float, Fetched | None, str | None, int]:
        retries = 0
        delay = self.backoff_start
        while True:
            started = datetime.now(UTC).isoformat(timespec="seconds")
            clock = time.monotonic()
            fetched: Fetched | None = None
            error: str | None = None
            try:
                fetched = await job.provider.fetch(client, job.page.url, self.env)
            except httpx.HTTPError as exc:  # timeout, connection reset, DNS
                error = f"{type(exc).__name__}: {exc}"[:200]
            secs = round(time.monotonic() - clock, 2)
            if fetched is not None and fetched.status == httpx.codes.TOO_MANY_REQUESTS and retries < MAX_429_RETRIES:
                retries += 1
                await asyncio.sleep(delay + random.uniform(0, 1))
                delay = min(delay * 2, BACKOFF_MAX_SECONDS)
                continue
            return started, secs, fetched, error, retries

    def record(
        self, job: Job, started: str, secs: float, fetched: Fetched | None, error: str | None, retries: int
    ) -> None:
        status = fetched.status if fetched else None
        body = fetched.body if fetched else b""
        body_path = self.run_dir / "bodies" / job.provider.name / job.domain / f"{job.idx:03d}.html.gz"
        body_path.parent.mkdir(parents=True, exist_ok=True)
        body_path.write_bytes(gzip.compress(body))
        verdict, reason = judge(job.page, site_status(status, fetched.origin_status if fetched else None), body)
        problem = error or (fetched.note if fetched else None)
        if problem:
            problem = hide_keys(problem, job.provider, self.env)
        row: dict[str, Any] = {
            "provider": job.provider.name,
            "domain": job.domain,
            "idx": job.idx,
            "url": job.page.url,
            "started": started,
            "secs": secs,
            "status": status,
            "origin_status": fetched.origin_status if fetched else None,
            "bytes": len(body),
            "error": problem,
            "retries_429": retries,
            "verdict": verdict.value,
            "reason": reason,
            "body": body_path.relative_to(self.run_dir).as_posix(),
        }
        if is_account_limit(status, body):
            row["account_limit"] = True
            self.stopped.add(job.provider.name)
        if status is not None and not 200 <= status < 300 and body and len(body) < 2 * ERROR_BODY_CHARS:
            row["error_body"] = hide_keys(body[:ERROR_BODY_CHARS].decode("utf-8", "replace"), job.provider, self.env)
        with (self.run_dir / "calls.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        logger.info(
            "%-16s %-28s #%-3d %4s %8dB %6.1fs  %s%s%s",
            job.provider.name,
            job.domain[:28],
            job.idx,
            status,
            len(body),
            secs,
            verdict.value,
            f" ({reason})" if reason else "",
            f"  {problem}" if error and problem else "",
        )
        if row.get("account_limit"):
            logger.warning("%s hit its account limit and is stopped for this run", job.provider.name)
