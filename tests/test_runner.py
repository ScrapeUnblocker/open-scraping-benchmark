"""A whole run against fake providers: same URLs for all, resume, 429 backoff, account limits, report."""

import asyncio
import json
from collections.abc import Mapping
from pathlib import Path

import httpx

from osb.providers import Fetched, Provider
from osb.report import load_calls, percentile, render, summarize
from osb.runner import Run, build_jobs, is_account_limit, open_run, recorded_keys
from osb.targets import Page, Target
from osb.validate import MIN_BYTES, Verdict

SHOP = Target("shop.example", tuple(Page(f"https://shop.example/p/{n:06d}") for n in range(1, 21)))


def page_for(url: str) -> bytes:
    return f"<title>Item</title><body>item {url.rsplit('/', 1)[1]} {'x' * MIN_BYTES}</body>".encode()


def provider(name: str, answers: list[Fetched] | None = None) -> tuple[Provider, list[str]]:
    """A fake provider that serves the real page, or the queued answers first. Returns it and the URLs it got."""
    asked: list[str] = []

    async def fetch(_client: httpx.AsyncClient, url: str, _env: Mapping[str, str]) -> Fetched:
        asked.append(url)
        if answers:
            return answers.pop(0)
        return Fetched(200, page_for(url))

    return Provider(name, name.title(), (), "fake", "https://example.com", fetch), asked


def run(run_dir: Path, providers: list[Provider], per_target: int = 3) -> None:
    plan = open_run(run_dir, "seed", per_target, providers, [SHOP])
    jobs = build_jobs(providers, plan, recorded_keys(run_dir / "calls.jsonl"))
    asyncio.run(Run(run_dir, {}, concurrency=2, backoff_start=0).execute(jobs))


def rows(run_dir: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in (run_dir / "calls.jsonl").read_text().splitlines()]


def test_every_provider_gets_the_same_urls_and_every_call_is_saved(tmp_path: Path) -> None:
    alpha, alpha_asked = provider("alpha")
    beta, beta_asked = provider("beta")
    run(tmp_path, [alpha, beta])
    assert sorted(alpha_asked) == sorted(beta_asked)
    assert len(alpha_asked) == 3
    assert {row["verdict"] for row in rows(tmp_path)} == {"ok"}
    meta = json.loads((tmp_path / "run.json").read_text())
    assert [page["url"] for page in meta["pages"]["shop.example"]] == alpha_asked
    assert meta["providers"] == {"alpha": "fake", "beta": "fake"}


def test_rerun_continues_instead_of_repeating(tmp_path: Path) -> None:
    alpha, asked = provider("alpha")
    run(tmp_path, [alpha], per_target=2)
    run(tmp_path, [alpha], per_target=4)
    assert len(asked) == 4
    assert len(set(asked)) == 4
    assert [row["idx"] for row in rows(tmp_path)] == [0, 1, 2, 3]


def test_provider_429_is_waited_out_not_counted(tmp_path: Path) -> None:
    alpha, asked = provider("alpha", [Fetched(429, b"slow down")])
    run(tmp_path, [alpha], per_target=1)
    (row,) = rows(tmp_path)
    assert row["verdict"] == "ok"
    assert row["retries_429"] == 1
    assert len(asked) == 2


def test_account_limit_stops_the_provider_and_is_retried_later(tmp_path: Path) -> None:
    broke, _ = provider("broke", [Fetched(402, b'{"error": "insufficient balance"}')])
    run(tmp_path, [broke], per_target=3)
    first = rows(tmp_path)
    assert len(first) == 1
    assert first[0]["account_limit"] is True
    assert ("broke", "shop.example", 0) not in recorded_keys(tmp_path / "calls.jsonl")
    run(tmp_path, [broke], per_target=3)
    assert len(rows(tmp_path)) == 4


def test_account_limit_needs_account_words_or_402() -> None:
    assert is_account_limit(402, b"")
    assert is_account_limit(401, b'{"message": "Invalid API key"}')
    assert not is_account_limit(403, b"<html>Access denied</html>")
    assert not is_account_limit(500, b'{"error": "quota"}')


def test_network_error_is_a_provider_error(tmp_path: Path) -> None:
    async def fetch(_client: httpx.AsyncClient, _url: str, _env: Mapping[str, str]) -> Fetched:
        raise httpx.ReadTimeout("timed out")

    run(tmp_path, [Provider("slow", "Slow", (), "fake", "https://example.com", fetch)], per_target=1)
    (row,) = rows(tmp_path)
    assert row["status"] is None
    assert row["verdict"] == "provider_error"
    assert str(row["error"]).startswith("ReadTimeout")


def test_report_rescores_from_saved_bodies(tmp_path: Path) -> None:
    good, _ = provider("good")
    blocked, _ = provider("blocked", [Fetched(200, b"<title>Just a moment...</title>")] * 3)
    run(tmp_path, [good, blocked])
    calls = load_calls(tmp_path)
    totals = {s.provider: s for s in summarize(calls)}
    assert (totals["good"].ok, totals["good"].calls) == (3, 3)
    assert (totals["blocked"].ok, totals["blocked"].blocked) == (0, 3)
    text = render(json.loads((tmp_path / "run.json").read_text()), calls)
    assert "| shop.example | 3/3 | 0/3 |" in text
    assert {c.verdict for c in calls if c.provider == "good"} == {Verdict.OK}


def test_percentile_is_nearest_rank() -> None:
    assert percentile([5.0, 1.0, 3.0, 2.0, 4.0], 0.9) == 5.0
    assert percentile([1.0, 2.0], 0.5) == 1.0


def test_a_key_echoed_in_an_error_is_hidden(tmp_path: Path) -> None:
    key = "k3y-sent-as-a-url-parameter"
    answers = [Fetched(401, f"bad key {key}".encode())]

    async def fetch(_client: httpx.AsyncClient, _url: str, _env: Mapping[str, str]) -> Fetched:
        if not answers:
            raise httpx.ConnectError(f"failed https://api.example/scrape?api_key={key}")
        return answers.pop(0)

    leaky = Provider("leaky", "Leaky", ("LEAKY_KEY",), "fake", "https://example.com", fetch)
    plan = open_run(tmp_path, "seed", 2, [leaky], [SHOP])
    jobs = build_jobs([leaky], plan, set())
    asyncio.run(Run(tmp_path, {"LEAKY_KEY": key}, concurrency=1, backoff_start=0).execute(jobs))
    text = (tmp_path / "calls.jsonl").read_text()
    assert key not in text
    assert text.count("<hidden>") == 2
