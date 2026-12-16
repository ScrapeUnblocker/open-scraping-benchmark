"""Send every provider the same URLs at the same time and save each answer as it arrives.

A run lives in one directory:
  run.json      seed, per-target count, providers with their settings, and the sampled URLs
  calls.jsonl   one line per call, appended as it finishes
  bodies/       every response body, gzipped, for re-judging and audit

Running the same command again continues the run: calls already recorded are skipped.
"""

from __future__ import annotations

import asyncio
import gzip
import json
import random
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

import httpx

from osb.providers import Fetched, Provider
from osb.targets import Target, sample_urls
from osb.validate import judge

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


@dataclass(frozen=True, slots=True)
class Job:
    provider: Provider
    target: Target
    idx: int
    url: str

    @property
    def key(self) -> tuple[str, str, int]:
        return (self.provider.name, self.target.slot, self.idx)


def is_account_limit(status: int | None, body: bytes) -> bool:
    """True when the provider refused for account reasons (credit, plan, key), not because of the target."""
    if status == PAYMENT_REQUIRED:
        return True
    if status not in ACCOUNT_STATUSES or not body or body.lstrip()[:1] == b"<":
        return False
    text = body[:2000].decode("utf-8", "replace").lower()
    return any(word in text for word in ACCOUNT_LIMIT_WORDS)


def plan_urls(targets: Sequence[Target], per_target: int, seed: str) -> dict[str, list[str]]:
    return {target.slot: sample_urls(target, per_target, seed) for target in targets}


def open_run(
    run_dir: Path, seed: str, per_target: int, providers: Sequence[Provider], targets: Sequence[Target]
) -> dict[str, list[str]]:
    """Create run.json, or check an existing one and return the URLs it already fixed.

    A resumed run keeps its URLs even if the pools changed since; it only adds providers, targets or calls.
    """
    meta_path = run_dir / "run.json"
    urls = plan_urls(targets, per_target, seed)
    meta: dict[str, Any] = {
        "tool": "open-scraping-benchmark",
        "version": version("open-scraping-benchmark"),
        "seed": seed,
        "per_target": per_target,
        "started": datetime.now(UTC).isoformat(timespec="seconds"),
        "timeout_seconds": TIMEOUT_SECONDS,
        "providers": {},
        "targets": {},
        "urls": {},
    }
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta["seed"] != seed:
            raise ValueError(f"{run_dir} was started with seed {meta['seed']!r}, not {seed!r}; use another --out")
        for slot, fixed in meta["urls"].items():
            if slot in urls:
                extra = [url for url in urls[slot] if url not in fixed]
                urls[slot] = (fixed + extra)[: max(per_target, len(fixed))]
        meta["per_target"] = max(meta["per_target"], per_target)
    for provider in providers:
        meta["providers"][provider.name] = provider.settings
    for target in targets:
        meta["targets"][target.slot] = target.protection
        meta["urls"][target.slot] = urls[target.slot]
    run_dir.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return urls


def recorded_keys(calls_path: Path) -> set[tuple[str, str, int]]:
    """Calls already in calls.jsonl. Account-limit rows are left out so they run again after a top-up."""
    if not calls_path.exists():
        return set()
    keys = set()
    for line in calls_path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if not row.get("account_limit"):
            keys.add((row["provider"], row["slot"], row["idx"]))
    return keys


def build_jobs(
    providers: Sequence[Provider],
    targets: Sequence[Target],
    urls: Mapping[str, list[str]],
    done: set[tuple[str, str, int]],
) -> list[Job]:
    """URL by URL, every provider in turn, so all providers work through the same URLs at about the same time."""
    jobs = []
    per_target = max((len(u) for u in urls.values()), default=0)
    for idx in range(per_target):
        for target in targets:
            if idx >= len(urls[target.slot]):
                continue
            for provider in providers:
                job = Job(provider, target, idx, urls[target.slot][idx])
                if job.key not in done:
                    jobs.append(job)
    return jobs


class Run:
    def __init__(
        self,
        run_dir: Path,
        env: Mapping[str, str],
        concurrency: int,
        *,
        backoff_start: float = BACKOFF_START_SECONDS,
        log: Callable[[str], None] = print,
    ) -> None:
        self.run_dir = run_dir
        self.env = env
        self.concurrency = concurrency
        self.backoff_start = backoff_start
        self.log = log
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
                fetched = await job.provider.fetch(client, job.url, self.env)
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
        body_path = self.run_dir / "bodies" / job.provider.name / f"{job.target.slot}-{job.idx:03d}.html.gz"
        body_path.parent.mkdir(parents=True, exist_ok=True)
        body_path.write_bytes(gzip.compress(body))
        verdict, reason = judge(job.target, job.url, status, body)
        row: dict[str, Any] = {
            "provider": job.provider.name,
            "slot": job.target.slot,
            "idx": job.idx,
            "url": job.url,
            "started": started,
            "secs": secs,
            "status": status,
            "origin_status": fetched.origin_status if fetched else None,
            "bytes": len(body),
            "error": error or (fetched.note if fetched else None),
            "retries_429": retries,
            "verdict": verdict.value,
            "reason": reason,
            "body": body_path.relative_to(self.run_dir).as_posix(),
        }
        if is_account_limit(status, body):
            row["account_limit"] = True
            self.stopped.add(job.provider.name)
        if status is not None and not 200 <= status < 300 and body and len(body) < 2 * ERROR_BODY_CHARS:
            row["error_body"] = body[:ERROR_BODY_CHARS].decode("utf-8", "replace")
        with (self.run_dir / "calls.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        line = f"{job.provider.name:16} {job.target.slot:13} #{job.idx:<3} {status!s:>4} {len(body):>8}B {secs:6.1f}s"
        line += f"  {verdict.value}" + (f" ({reason})" if reason else "")
        if error:
            line += f"  {error}"
        if row.get("account_limit"):
            line += f"  ACCOUNT LIMIT: {job.provider.name} stopped for this run"
        self.log(line)
