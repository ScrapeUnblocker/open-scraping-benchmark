"""osb providers | run | report: see README.md "Usage"."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv

from osb.providers import PROVIDERS, Provider, get_provider, missing_keys, readiness
from osb.report import load_calls, render
from osb.runner import Run, build_jobs, open_run, recorded_keys
from osb.targets import DEFAULT_TARGETS, Target, load_targets

DEFAULT_PER_TARGET = 10
DEFAULT_CONCURRENCY = 2


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="osb", description="Content-checked benchmark of web scraping APIs.")
    parser.add_argument("--targets", type=Path, default=DEFAULT_TARGETS, help="targets file (default: %(default)s)")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("providers", help="show which providers have their keys set")

    run = commands.add_parser("run", help="run the benchmark, or continue a stopped run")
    run.add_argument("--providers", help="comma-separated provider names (default: every provider with keys)")
    run.add_argument("--only", help="comma-separated target slots (default: all)")
    run.add_argument(
        "--per-target", type=int, default=DEFAULT_PER_TARGET, help="URLs per target (default: %(default)s)"
    )
    run.add_argument("--seed", default=datetime.now(UTC).date().isoformat(), help="URL sample seed (default: today)")
    run.add_argument(
        "--concurrency",
        type=int,
        default=DEFAULT_CONCURRENCY,
        help="calls in flight per provider (default: %(default)s)",
    )
    run.add_argument("--out", type=Path, help="run directory (default: results/<seed>)")
    run.add_argument("--dry-run", action="store_true", help="show what would be sent, send nothing")

    report = commands.add_parser("report", help="score a run directory and write its report.md")
    report.add_argument("run_dir", type=Path)
    return parser.parse_args(argv)


def choose_providers(names: str | None) -> list[Provider]:
    """The named providers, or every provider with keys set. Named providers must have their keys."""
    if names:
        chosen = [get_provider(name.strip()) for name in names.split(",") if name.strip()]
        for provider in chosen:
            if missing := missing_keys(provider, os.environ):
                raise SystemExit(f"{provider.name}: set {', '.join(missing)} in .env (see .env.example)")
        return chosen
    ready = [p for p in PROVIDERS if not missing_keys(p, os.environ)]
    if not ready:
        raise SystemExit("No provider has its keys set. Copy .env.example to .env and fill in at least one.")
    return ready


def choose_targets(path: Path, only: str | None) -> list[Target]:
    targets = load_targets(path)
    if not only:
        return targets
    wanted = [slot.strip() for slot in only.split(",") if slot.strip()]
    known = {t.slot for t in targets}
    if unknown := [slot for slot in wanted if slot not in known]:
        raise SystemExit(f"unknown target slot(s) {', '.join(unknown)}; known: {', '.join(sorted(known))}")
    return [t for t in targets if t.slot in wanted]


def run_command(args: argparse.Namespace) -> int:
    providers = choose_providers(args.providers)
    targets = choose_targets(args.targets, args.only)
    run_dir: Path = args.out or Path("results") / args.seed
    calls = args.per_target * len(targets)
    print(
        f"Run {run_dir}: seed {args.seed}, {len(targets)} targets x {args.per_target} URLs = {calls} calls per provider"
    )
    print("Providers: " + ", ".join(p.name for p in providers))
    if args.dry_run:
        for target in targets:
            print(f"  {target.slot:13} {target.protection:20} pool {len(target.urls)}")
        return 0
    urls = open_run(run_dir, args.seed, args.per_target, providers, targets)
    jobs = build_jobs(providers, targets, urls, recorded_keys(run_dir / "calls.jsonl"))
    print(f"{len(jobs)} calls to send ({len(providers) * calls - len(jobs)} already recorded)")
    asyncio.run(Run(run_dir, os.environ, args.concurrency).execute(jobs))
    print(f"Done. Score it with: osb report {run_dir}")
    return 0


def report_command(args: argparse.Namespace) -> int:
    run_dir: Path = args.run_dir
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    targets = {t.slot: t for t in load_targets(args.targets)}
    text = render(meta, load_calls(run_dir, targets))
    (run_dir / "report.md").write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    load_dotenv()
    args = parse_args(argv)
    if args.command == "providers":
        print(readiness(PROVIDERS, os.environ))
        return 0
    if args.command == "run":
        return run_command(args)
    return report_command(args)


if __name__ == "__main__":
    sys.exit(main())
