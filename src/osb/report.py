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
from osb.validate import Verdict, judge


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


def gone_pages(calls: Sequence[Call]) -> set[tuple[str, int]]:
    """Pages the site no longer has: some provider was told 404 or 410, or was shown another page the site names
    in its canonical link (Verdict.MOVED), and no provider got the real page. They are left out of every
    provider's totals, so a stale URL costs nobody anything."""
    told_gone = {call.page for call in calls if call.status in GONE_STATUSES or call.verdict is Verdict.MOVED}
    fetched = {call.page for call in calls if call.verdict is Verdict.OK}
    return told_gone - fetched


def load_calls(run_dir: Path) -> list[Call]:
    """Every scored call in the run. Account-limit rows are not calls.

    A call is judged again from its saved body, so a corrected content check re-scores old runs. A published run has
    no bodies; its calls keep the verdict recorded when it ran.
    """
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    expects = {page.url: page.expect for pages in pages_from_meta(meta).values() for page in pages}
    calls = []
    for line in (run_dir / "calls.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("account_limit"):
            continue
        body_path = run_dir / row["body"]
        if body_path.is_file():
            body = gzip.decompress(body_path.read_bytes())
            verdict, reason = judge(Page(row["url"], expects.get(row["url"])), row["status"], body)
        else:
            verdict, reason = Verdict(row["verdict"]), row["reason"]
        status = row.get("origin_status") or row["status"]
        calls.append(Call(row["provider"], row["domain"], row["idx"], status, row["secs"], verdict, reason))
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


def render(meta: Mapping[str, Any], all_calls: Sequence[Call]) -> str:
    """The run report as Markdown."""
    gone = gone_pages(all_calls)
    calls = [call for call in all_calls if call.page not in gone]
    summaries = summarize(calls)
    providers = [s.provider for s in summaries]
    domains = [domain for domain in meta["pages"] if any(call.domain == domain for call in calls)]
    out = [
        "# Open Scraping Benchmark run",
        "",
        f"Seed `{meta['seed']}`, {len(domains)} sites, started {meta['started']}.",
        "",
        "Pages gone from their site (404 or 410, or the site showed another of its pages in their place, and no "
        f"provider got the real page), left out of every total: {len(gone)}.",
        "",
        "## Totals",
        "",
        table(
            ["Provider", "Calls", "OK", "Success", "Median OK", "p90 OK", "Blocked", "Wrong page", "Provider error"],
            [
                [
                    s.provider,
                    str(s.calls),
                    str(s.ok),
                    f"{100 * s.success:.1f}%",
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
    out += ["", "## Settings", ""]
    out += [f"- **{name}**: {settings}" for name, settings in meta["providers"].items()]
    return "\n".join(out) + "\n"
