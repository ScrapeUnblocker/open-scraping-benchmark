"""Published runs over time: `results/public/history.csv` and the README's latest-run block.

Pages are picked fresh for every run, so runs are compared by success rate, not by page.
"""

from __future__ import annotations

import csv
import io
import logging
import os
from collections.abc import Sequence
from pathlib import Path

from osb.providers import get_provider
from osb.report import Call, Summary, change, gone_pages, load_calls, seconds, summarize, table

logger = logging.getLogger(__name__)

HISTORY_FILE = "history.csv"
HISTORY_COLUMNS = (
    "run",
    "provider",
    "pages",
    "ok",
    "success_pct",
    "median_ok_s",
    "p90_ok_s",
    "blocked",
    "wrong_page",
    "provider_error",
    "gone_pages",
)
README_START = "<!-- latest-run:start -->"
README_END = "<!-- latest-run:end -->"


def published_runs(public_dir: Path) -> list[Path]:
    """Every published run, oldest first. A run's directory name is its date, so names sort by time."""
    if not public_dir.is_dir():
        return []
    return sorted(path for path in public_dir.iterdir() if (path / "run.json").is_file())


def previous_run(run_dir: Path) -> Path | None:
    """The published run just before `run_dir`, the one a run is compared with."""
    earlier = [path for path in published_runs(run_dir.parent) if path.name < run_dir.name]
    return earlier[-1] if earlier else None


def scored(calls: Sequence[Call]) -> tuple[list[Summary], int, int]:
    """Provider totals without the pages gone from their site, the number of pages scored, and of pages gone."""
    gone = gone_pages(calls)
    kept = [call for call in calls if call.page not in gone]
    return summarize(kept), len({call.page for call in kept}), len(gone)


def label(provider: str) -> str:
    try:
        return get_provider(provider).label
    except KeyError:
        return provider


def history_csv(public_dir: Path) -> str:
    """One row per provider per published run, oldest run first."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(HISTORY_COLUMNS)
    for run_dir in published_runs(public_dir):
        summaries, _pages, gone = scored(load_calls(run_dir))
        for s in summaries:
            writer.writerow(
                [
                    run_dir.name,
                    s.provider,
                    s.calls,
                    s.ok,
                    f"{100 * s.success:.1f}",
                    "" if s.median_ok_secs is None else f"{s.median_ok_secs:.1f}",
                    "" if s.p90_ok_secs is None else f"{s.p90_ok_secs:.1f}",
                    s.blocked,
                    s.wrong_page,
                    s.provider_error,
                    gone,
                ]
            )
    return out.getvalue()


def link(target: Path, base: Path) -> str:
    return Path(os.path.relpath(target, base)).as_posix()


def latest_block(public_dir: Path, base: Path) -> str:
    """The README's latest-run section: totals of the newest published run and the change since the one before it.
    Links are relative to `base`, the README's directory.
    """
    runs = published_runs(public_dir)
    if not runs:
        return "No run is published yet."
    latest = runs[-1]
    calls = load_calls(latest)
    summaries, pages, gone = scored(calls)
    before: dict[str, float] | None = None
    if len(runs) > 1:
        before = {s.provider: s.success for s in scored(load_calls(runs[-2]))[0]}
    sites = len({call.domain for call in calls})
    compared = f", compared with the run of {runs[-2].name}" if before is not None else ""
    lines = [
        f"## Latest run: {latest.name}",
        "",
        f"{pages} item pages on {sites} sites{compared}; {gone} pages gone from their site are left out. "
        f"[Full report]({link(latest / 'report.md', base)}) · [All runs]({link(public_dir / HISTORY_FILE, base)})",
        "",
    ]
    header = ["Provider", "Success", *(["Change"] if before is not None else []), "Median", "p90"]
    rows = [
        [
            label(s.provider),
            f"{100 * s.success:.1f}%",
            *([change(s.success, before.get(s.provider))] if before is not None else []),
            seconds(s.median_ok_secs),
            seconds(s.p90_ok_secs),
        ]
        for s in summaries
    ]
    lines += [table(header, rows), ""]
    lines.append(
        "Success is the share of pages a provider returned for real. Median and p90 count successful calls only."
    )
    return "\n".join(lines)


def update_readme(readme: Path, block: str) -> bool:
    """Replace the text between the latest-run markers. False when the README has no markers."""
    text = readme.read_text(encoding="utf-8")
    start, end = text.find(README_START), text.find(README_END)
    if start < 0 or end < start:
        return False
    readme.write_text(text[: start + len(README_START)] + "\n" + block + "\n" + text[end:], encoding="utf-8")
    return True


def refresh(public_dir: Path, readme: Path | None) -> None:
    """Rebuild `history.csv` from every published run and, given a README with the markers, its latest-run block."""
    (public_dir / HISTORY_FILE).write_text(history_csv(public_dir), encoding="utf-8")
    logger.info("Wrote %s", public_dir / HISTORY_FILE)
    if readme is None:
        return
    if update_readme(readme, latest_block(public_dir, readme.parent)):
        logger.info("Updated the latest run in %s", readme)
    else:
        logger.warning("%s has no %s ... %s markers; left as it is", readme, README_START, README_END)
