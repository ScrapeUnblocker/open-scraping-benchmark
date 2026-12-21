"""What a run must pass before it is published: every call made, no provider broken, no unexplained drop.

A red check does not mean the numbers are wrong, only that someone should look before they go out.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from osb.history import published_runs, scored
from osb.report import gone_pages, load_calls
from osb.validate import Verdict

MAX_DROP = 0.15
"""A provider's success rate may fall by less than this since the last published run."""

MAX_ERROR_SHARE = 0.5
"""A provider whose calls are provider errors this often is out of credit or has changed its API."""


def previous_published(run_dir: Path, public_dir: Path, started: str) -> Path | None:
    """The last published run from before this one started, not counting the run itself."""
    earlier = [
        path for path in published_runs(public_dir) if path.resolve() != run_dir.resolve() and path.name <= started[:10]
    ]
    return earlier[-1] if earlier else None


def problems(run_dir: Path, public_dir: Path) -> list[str]:
    """Every reason not to publish the run as it is; empty when it can go out."""
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    planned = sum(len(pages) for pages in meta["pages"].values())
    calls = load_calls(run_dir)
    found = []

    calls_file = run_dir / "calls.jsonl"
    lines = calls_file.read_text(encoding="utf-8").splitlines() if calls_file.is_file() else []
    limited = {row["provider"] for row in map(json.loads, lines) if row.get("account_limit")}
    made = Counter(call.provider for call in calls)
    for provider in meta["providers"]:
        if made[provider] < planned:
            why = ", stopped by its account (credit or plan)" if provider in limited else ""
            found.append(f"{provider}: {made[provider]} of {planned} calls made{why}")

    summaries, _pages, _gone = scored(calls)
    found.extend(
        f"{s.provider}: {s.provider_error} of {s.calls} calls are provider errors"
        for s in summaries
        if s.calls and s.provider_error / s.calls >= MAX_ERROR_SHARE
    )

    previous = previous_published(run_dir, public_dir, meta["started"])
    if previous is not None:
        before = {s.provider: s.success for s in scored(load_calls(previous))[0]}
        now = {s.provider: s.success for s in summaries}
        for provider, rate in before.items():
            if provider not in now:
                found.append(f"{provider}: in the run of {previous.name}, missing from this one")
            elif rate - now[provider] >= MAX_DROP:
                found.append(
                    f"{provider}: success {100 * rate:.1f}% -> {100 * now[provider]:.1f}% since {previous.name}"
                )

    gone = gone_pages(calls)
    kept = [call for call in calls if call.page not in gone]
    for domain in dict.fromkeys(call.domain for call in kept):
        own = [call for call in kept if call.domain == domain]
        if not any(call.verdict is Verdict.OK for call in own):
            found.append(f"{domain}: no provider got any of its pages ({len(own)} calls)")
    return found
