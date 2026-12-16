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

from osb.targets import Target
from osb.validate import Verdict, judge


@dataclass(frozen=True, slots=True)
class Call:
    provider: str
    slot: str
    secs: float
    verdict: Verdict
    reason: str


def load_calls(run_dir: Path, targets: Mapping[str, Target]) -> list[Call]:
    """Every scored call in the run. Account-limit rows are not calls; slots without a target are skipped."""
    calls = []
    for line in (run_dir / "calls.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        target = targets.get(row["slot"])
        if row.get("account_limit") or target is None:
            continue
        body = gzip.decompress((run_dir / row["body"]).read_bytes())
        verdict, reason = judge(target, row["url"], row["status"], body)
        calls.append(Call(row["provider"], row["slot"], row["secs"], verdict, reason))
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
                wrong_page=counts[Verdict.WRONG_PAGE],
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


def seconds(value: float | None) -> str:
    return "-" if value is None else f"{value:.1f} s"


def render(meta: Mapping[str, Any], calls: Sequence[Call]) -> str:
    """The run report as Markdown. Targets are named by slot and protection, not by site."""
    summaries = summarize(calls)
    providers = [s.provider for s in summaries]
    seen = {call.slot for call in calls}
    slots = [slot for slot in meta["targets"] if slot in seen] + sorted(seen - set(meta["targets"]))
    out = [
        "# Open Scraping Benchmark run",
        "",
        f"Seed `{meta['seed']}`, up to {meta['per_target']} URLs per target, started {meta['started']}.",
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
        "## By target (OK / calls)",
        "",
    ]
    rows = []
    for slot in slots:
        cells = [slot, meta["targets"].get(slot, "?")]
        for provider in providers:
            own = [c for c in calls if c.provider == provider and c.slot == slot]
            ok = sum(c.verdict is Verdict.OK for c in own)
            cells.append(f"{ok}/{len(own)}" if own else "-")
        rows.append(cells)
    out.append(table(["Target", "Protection", *providers], rows))
    out += ["", "## Settings", ""]
    out += [f"- **{name}**: {settings}" for name, settings in meta["providers"].items()]
    return "\n".join(out) + "\n"
