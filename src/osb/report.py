"""Score a run from its saved bodies, so a fixed content check can re-score old runs."""

from __future__ import annotations

import gzip
import json
import math
import statistics
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from osb.runner import pages_from_meta
from osb.targets import Page
from osb.validate import Verdict, judge, site_status


@dataclass(frozen=True, slots=True)
class Call:
    provider: str
    domain: str
    idx: int
    status: int | None
    secs: float
    verdict: Verdict
    reason: str

    @property
    def page(self) -> tuple[str, int]:
        return self.domain, self.idx


GONE_STATUSES = frozenset({404, 410})
MIN_GONE_REPORTS = 2


def gone_pages(calls: Sequence[Call]) -> set[tuple[str, int]]:
    """Pages the site no longer has. They are left out of every provider's totals, so a stale URL costs nobody
    anything.

    A page is gone when two or more providers were told 404 or 410 by the site, or shown another page the site
    names in its canonical link (Verdict.MOVED). One such answer is enough when no provider got the real page.
    Two are enough on their own: a gone page often still carries its own id, so a provider that hides the
    site's status can pass the content check on it.
    """
    told = Counter(call.page for call in calls if call.status in GONE_STATUSES or call.verdict is Verdict.MOVED)
    fetched = {call.page for call in calls if call.verdict is Verdict.OK}
    return {page for page, count in told.items() if count >= MIN_GONE_REPORTS or page not in fetched}


def scored_rows(run_dir: Path) -> list[dict[str, Any]]:
    """The run's calls.jsonl rows, each with the verdict and reason of the current content check. Account-limit rows
    are not calls and are left out.

    A row with its saved body is judged again from it, so a corrected content check re-scores old runs. A published
    run has no bodies; its rows keep the verdict they were published with. A run that recorded no call has no rows.
    """
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    expects = {page.url: page.expect for pages in pages_from_meta(meta).values() for page in pages}
    rows = []
    calls_file = run_dir / "calls.jsonl"
    lines = calls_file.read_text(encoding="utf-8").splitlines() if calls_file.is_file() else []
    for line in lines:
        row = json.loads(line)
        if row.get("account_limit"):
            continue
        body_path = run_dir / row["body"]
        if body_path.is_file():
            status = site_status(row["status"], row.get("origin_status"))
            verdict, reason = judge(
                Page(row["url"], expects.get(row["url"])), status, gzip.decompress(body_path.read_bytes())
            )
            row = {**row, "verdict": verdict.value, "reason": reason}
        rows.append(row)
    return rows


def load_calls(run_dir: Path) -> list[Call]:
    """Every scored call in the run (see scored_rows)."""
    return [
        Call(
            row["provider"],
            row["domain"],
            row["idx"],
            site_status(row["status"], row.get("origin_status")),
            row["secs"],
            Verdict(row["verdict"]),
            row["reason"],
        )
        for row in scored_rows(run_dir)
    ]


def publish(run_dir: Path, out: Path) -> list[Call]:
    """Write the run as published: run.json, calls.jsonl with every verdict from the current content check, and the
    report scored from that file alone, as anyone without the bodies would score it, with the change since the
    published run before it in `out`'s directory. A published run is never overwritten: a re-scored one is published
    under a new name.
    """
    if out.exists():
        raise FileExistsError(f"{out} exists; a published run is not overwritten")
    rows = scored_rows(run_dir)
    out.mkdir(parents=True)
    meta_text = (run_dir / "run.json").read_text(encoding="utf-8")
    (out / "run.json").write_text(meta_text, encoding="utf-8")
    (out / "calls.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
    )
    calls = load_calls(out)
    earlier = sorted(p for p in out.parent.iterdir() if p.name < out.name and (p / "run.json").is_file())
    previous = (earlier[-1].name, load_calls(earlier[-1])) if earlier else None
    (out / "report.md").write_text(render(json.loads(meta_text), calls, previous), encoding="utf-8")
    return calls


def percentile(values: Sequence[float], q: float) -> float:
    """Nearest-rank percentile, `q` in (0, 1]."""
    ordered = sorted(values)
    return ordered[max(math.ceil(q * len(ordered)) - 1, 0)]


@dataclass(frozen=True, slots=True)
class Summary:
    provider: str
    calls: int
    ok: int
    blocked: int
    wrong_page: int
    provider_error: int
    median_ok_secs: float | None
    p90_ok_secs: float | None

    @property
    def success(self) -> float:
        return self.ok / self.calls if self.calls else 0.0


def summarize(calls: Sequence[Call]) -> list[Summary]:
    """One summary per provider, best success rate first."""
    summaries = []
    for provider in dict.fromkeys(call.provider for call in calls):
        own = [call for call in calls if call.provider == provider]
        counts = Counter(call.verdict for call in own)
        ok_secs = [call.secs for call in own if call.verdict is Verdict.OK]
        summaries.append(
            Summary(
                provider=provider,
                calls=len(own),
                ok=counts[Verdict.OK],
                blocked=counts[Verdict.BLOCKED],
                wrong_page=counts[Verdict.WRONG_PAGE] + counts[Verdict.MOVED],
                provider_error=counts[Verdict.PROVIDER_ERROR],
                median_ok_secs=statistics.median(ok_secs) if ok_secs else None,
                p90_ok_secs=percentile(ok_secs, 0.9) if ok_secs else None,
            )
        )
    return sorted(summaries, key=lambda s: (-s.success, s.provider))


def table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def summarize_run(all_calls: Sequence[Call]) -> list[Summary]:
    """The report's totals: every provider's summary with the pages gone from their site left out."""
    gone = gone_pages(all_calls)
    return summarize([call for call in all_calls if call.page not in gone])


def seconds(value: float | None) -> str:
    return "-" if value is None else f"{value:.1f} s"


def change(now: float, before: float | None) -> str:
    """A success rate's change in percentage points, or `new` for a provider the earlier run did not have."""
    return "new" if before is None else f"{100 * (now - before):+.1f} p.p."


SITE_CHANGE = 0.3
"""A site's success rate for a provider must move by this much to be listed as a change since the previous run."""


def site_rates(calls: Sequence[Call]) -> dict[tuple[str, str], tuple[int, int]]:
    """(site, provider) -> (OK calls, calls)."""
    rates: dict[tuple[str, str], tuple[int, int]] = {}
    for call in calls:
        ok, total = rates.get((call.domain, call.provider), (0, 0))
        rates[call.domain, call.provider] = (ok + (call.verdict is Verdict.OK), total + 1)
    return rates


def site_changes(
    name: str, before: Mapping[tuple[str, str], tuple[int, int]], now: Mapping[tuple[str, str], tuple[int, int]]
) -> list[str]:
    """Sites where a provider's success rate moved by SITE_CHANGE or more since the run `name`."""
    rows = []
    for (domain, provider), (ok, total) in now.items():
        if (domain, provider) not in before:
            continue
        ok_before, total_before = before[domain, provider]
        if abs(ok / total - ok_before / total_before) >= SITE_CHANGE:
            rows.append([domain, provider, f"{ok_before}/{total_before}", f"{ok}/{total}"])
    if not rows:
        return [f"No site moved by {100 * SITE_CHANGE:.0f} p.p. or more for any provider."]
    return [table(["Site", "Provider", name, "This run"], sorted(rows))]


def render(
    meta: Mapping[str, Any], all_calls: Sequence[Call], previous: tuple[str, Sequence[Call]] | None = None
) -> str:
    """The run report as Markdown. Given the previous published run (its name and calls), totals and sites also show
    the change since it; pages differ between runs, so success rates are compared, not pages.
    """
    gone = gone_pages(all_calls)
    calls = [call for call in all_calls if call.page not in gone]
    summaries = summarize(calls)
    before_calls: list[Call] = []
    if previous is not None:
        before_gone = gone_pages(previous[1])
        before_calls = [call for call in previous[1] if call.page not in before_gone]
    before = {s.provider: s.success for s in summarize(before_calls)}
    since = [f"Change since {previous[0]}"] if previous is not None else []
    providers = [s.provider for s in summaries]
    domains = [domain for domain in meta["pages"] if any(call.domain == domain for call in calls)]
    out = [
        "# Open Scraping Benchmark run",
        "",
        f"Seed `{meta['seed']}`, {len(domains)} sites, started {meta['started']}.",
        "",
        "Pages gone from their site (two providers were told 404 or 410 or shown another of the site's pages in "
        f"their place, or one was and no provider got the real page), left out of every total: {len(gone)}.",
        "",
        "## Totals",
        "",
        table(
            [
                "Provider",
                "Calls",
                "OK",
                "Success",
                *since,
                "Median OK",
                "p90 OK",
                "Blocked",
                "Wrong page",
                "Provider error",
            ],
            [
                [
                    s.provider,
                    str(s.calls),
                    str(s.ok),
                    f"{100 * s.success:.1f}%",
                    *([change(s.success, before.get(s.provider))] if previous is not None else []),
                    seconds(s.median_ok_secs),
                    seconds(s.p90_ok_secs),
                    str(s.blocked),
                    str(s.wrong_page),
                    str(s.provider_error),
                ]
                for s in summaries
            ],
        ),
        "",
        "## By site (OK / calls)",
        "",
    ]
    rows = []
    for domain in domains:
        cells = [domain]
        for provider in providers:
            own = [c for c in calls if c.provider == provider and c.domain == domain]
            ok = sum(c.verdict is Verdict.OK for c in own)
            cells.append(f"{ok}/{len(own)}" if own else "-")
        rows.append(cells)
    out.append(table(["Site", *providers], rows))
    if previous is not None:
        out += ["", f"## Sites that changed since {previous[0]}", ""]
        out += site_changes(previous[0], site_rates(before_calls), site_rates(calls))
    out += ["", "## Settings", ""]
    out += [f"- **{name}**: {settings}" for name, settings in meta["providers"].items()]
    return "\n".join(out) + "\n"
