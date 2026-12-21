"""osb providers | urls | run | report | check | publish | history: see README.md and docs/method.md."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

from osb.check import problems
from osb.history import refresh
from osb.providers import PROVIDERS, Provider, get_provider, missing_keys, readiness
from osb.report import Call, load_calls, publish, render, seconds, summarize_run
from osb.runner import Run, build_jobs, open_run, recorded_keys
from osb.targets import Target, load_url_file
from osb.urls import build, parse_sites, render_file

logger = logging.getLogger(__name__)

DEFAULT_CONCURRENCY = 2
DEFAULT_PER_DOMAIN = 10


def today() -> str:
    return datetime.now(UTC).date().isoformat()


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="osb", description="Content-checked benchmark of web scraping APIs.")
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["INFO", "WARNING", "ERROR"],
        help="how much to log (default: %(default)s)",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("providers", help="show which providers have their keys set")

    urls = commands.add_parser("urls", help="build a URL file from a list of sites")
    urls.add_argument("sites", type=Path, help="file with one site per line, optionally with search words")
    urls.add_argument("--out", type=Path, required=True, help="URL file to write")
    urls.add_argument(
        "--per-domain", type=int, default=DEFAULT_PER_DOMAIN, help="pages per site (default: %(default)s)"
    )
    urls.add_argument("--via", help="provider that reads sites refusing a direct request (default: none)")
    urls.add_argument(
        "--search", help="provider whose web search fills in sites that give too few item pages (default: none)"
    )
    urls.add_argument("--seed", default=today(), help="which pages to pick (default: today)")

    run = commands.add_parser("run", help="run the benchmark on a URL file, or continue a stopped run")
    run.add_argument("url_file", type=Path, help="one URL per line, see docs/method.md")
    run.add_argument("--providers", help="comma-separated provider names (default: every provider with keys)")
    run.add_argument("--only", help="comma-separated sites from the file (default: all)")
    run.add_argument("--per-domain", type=int, help="pages per site, sampled from the file (default: all)")
    run.add_argument("--seed", default=today(), help="page sample seed (default: today)")
    run.add_argument(
        "--concurrency",
        type=int,
        default=DEFAULT_CONCURRENCY,
        help="calls in flight per provider (default: %(default)s)",
    )
    run.add_argument("--out", type=Path, help="run directory (default: results/<seed>)")
    run.add_argument("--dry-run", action="store_true", help="show what would be sent, send nothing")

    report = commands.add_parser("report", help="score a run again from its saved responses and rewrite report.md")
    report.add_argument("run_dir", type=Path)

    publish_cmd = commands.add_parser("publish", help="copy a run, re-scored and without bodies, to results/public")
    publish_cmd.add_argument("run_dir", type=Path)
    publish_cmd.add_argument("--out", type=Path, help="published run directory (default: results/public/<run date>)")

    check = commands.add_parser("check", help="what to look at before publishing a run; exit 1 if anything")
    check.add_argument("run_dir", type=Path)
    check.add_argument("--public", type=Path, default=Path("results") / "public", help="published runs directory")

    history = commands.add_parser("history", help="rebuild history.csv and README.md's latest run from published runs")
    history.add_argument("--public", type=Path, default=Path("results") / "public", help="published runs directory")
    return parser.parse_args(argv)


def readme_here() -> Path | None:
    """README.md in the working directory, whose latest-run block publish and history keep current."""
    readme = Path("README.md")
    return readme if readme.is_file() else None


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
    targets = load_url_file(path)
    if not only:
        return targets
    wanted = [domain.strip() for domain in only.split(",") if domain.strip()]
    known = {t.domain for t in targets}
    if unknown := [domain for domain in wanted if domain not in known]:
        raise SystemExit(f"not in {path}: {', '.join(unknown)}")
    return [t for t in targets if t.domain in wanted]


def urls_command(args: argparse.Namespace) -> int:
    via = choose_providers(args.via)[0] if args.via else None
    searcher = choose_providers(args.search)[0] if args.search else None
    if searcher is not None and searcher.search is None:
        with_search = ", ".join(p.name for p in PROVIDERS if p.search is not None) or "none"
        raise SystemExit(f"{searcher.name} has no web search; providers with one: {with_search}")
    wanted = parse_sites(args.sites.read_text(encoding="utf-8"))
    logger.info(
        "Reading %d sites%s%s",
        len(wanted),
        f", via {via.name} where refused" if via else "",
        f", searching through {searcher.name} where short" if searcher else "",
    )
    sites = asyncio.run(build(wanted, args.per_domain, args.seed, via, os.environ, searcher))
    args.out.write_text(render_file(sites, args.per_domain), encoding="utf-8")
    short = [site for site in sites if len(site.urls) < args.per_domain]
    for site in short:
        logger.warning("%s: only %d of %d pages (%s)", site.domain, len(site.urls), args.per_domain, site.source)
    if via is None and any(not site.urls for site in sites):
        logger.warning("Sites with no pages may refuse direct requests: run again with --via <provider with a key>")
    logger.info(
        "Wrote %d URLs to %s; %d sites short of %d",
        sum(len(s.urls) for s in sites),
        args.out,
        len(short),
        args.per_domain,
    )
    return 0


def run_command(args: argparse.Namespace) -> int:
    providers = choose_providers(args.providers)
    targets = choose_targets(args.url_file, args.only)
    run_dir: Path = args.out or Path("results") / args.seed
    pages = sum(len(t.pages) if args.per_domain is None else min(len(t.pages), args.per_domain) for t in targets)
    logger.info("Run %s: seed %s, %d sites, %d pages per provider", run_dir, args.seed, len(targets), pages)
    logger.info("Providers: %s", ", ".join(p.name for p in providers))
    if args.dry_run:
        return 0
    plan = open_run(run_dir, args.seed, args.per_domain, providers, targets)
    jobs = build_jobs(providers, plan, recorded_keys(run_dir / "calls.jsonl"))
    logger.info("%d calls to send", len(jobs))
    asyncio.run(Run(run_dir, os.environ, args.concurrency).execute(jobs))
    write_report(run_dir)
    return 0


def log_totals(calls: Sequence[Call]) -> None:
    for s in summarize_run(calls):
        logger.info(
            "%s: %d of %d OK (%.1f%%), median %s, p90 %s",
            s.provider,
            s.ok,
            s.calls,
            100 * s.success,
            seconds(s.median_ok_secs),
            seconds(s.p90_ok_secs),
        )


def write_report(run_dir: Path) -> None:
    """Score the run from its saved bodies into report.md and log each provider's totals."""
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    calls = load_calls(run_dir)
    report = run_dir / "report.md"
    report.write_text(render(meta, calls), encoding="utf-8")
    log_totals(calls)
    logger.info("Wrote %s", report)


def report_command(args: argparse.Namespace) -> int:
    write_report(args.run_dir)
    return 0


def publish_command(args: argparse.Namespace) -> int:
    run_dir: Path = args.run_dir
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    out: Path = args.out or Path("results") / "public" / meta["started"][:10]
    if out.exists():
        logger.error("%s exists; a published run is not overwritten", out)
        return 1
    calls = publish(run_dir, out)
    log_totals(calls)
    logger.info("Published %s to %s", run_dir, out)
    refresh(out.parent, readme_here())
    return 0


def check_command(args: argparse.Namespace) -> int:
    found = problems(args.run_dir, args.public)
    for problem in found:
        logger.warning("Check: %s", problem)
    if found:
        logger.warning("Check failed: %d to look at before publishing %s", len(found), args.run_dir)
        return 1
    logger.info("Check passed: %s can be published", args.run_dir)
    return 0


def history_command(args: argparse.Namespace) -> int:
    public: Path = args.public
    refresh(public, readme_here())
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    load_dotenv(find_dotenv(usecwd=True))
    args = parse_args(argv)
    logging.basicConfig(level=args.log_level, format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
    # httpx logs every request URL at INFO: one more line per call, and a key sent in a query string would land in it.
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    if args.command == "providers":
        for line in readiness(PROVIDERS, os.environ).splitlines():
            logger.info("%s", line)
        return 0
    if args.command == "urls":
        return urls_command(args)
    if args.command == "run":
        return run_command(args)
    if args.command == "publish":
        return publish_command(args)
    if args.command == "history":
        return history_command(args)
    if args.command == "check":
        return check_command(args)
    return report_command(args)


if __name__ == "__main__":
    sys.exit(main())
