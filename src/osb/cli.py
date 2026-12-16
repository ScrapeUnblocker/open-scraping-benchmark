"""osb providers | urls | run | report: see README.md "Usage"."""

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
from osb.targets import Target, load_url_file
from osb.urls import build, parse_sites, render_file

DEFAULT_CONCURRENCY = 2
DEFAULT_PER_DOMAIN = 10


def today() -> str:
    return datetime.now(UTC).date().isoformat()


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="osb", description="Content-checked benchmark of web scraping APIs.")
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
    run.add_argument("url_file", type=Path, help="one URL per line, see README.md")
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
    print(
        f"Reading {len(wanted)} sites"
        + (f", via {via.name} where refused" if via else "")
        + (f", searching through {searcher.name} where short" if searcher else "")
    )
    sites = asyncio.run(build(wanted, args.per_domain, args.seed, via, os.environ, searcher))
    args.out.write_text(render_file(sites, args.per_domain), encoding="utf-8")
    short = [site for site in sites if len(site.urls) < args.per_domain]
    for site in short:
        print(f"  {site.domain}: {len(site.urls)} pages ({site.source})")
    print(f"Wrote {sum(len(s.urls) for s in sites)} URLs to {args.out}; {len(short)} sites short of {args.per_domain}")
    return 0


def run_command(args: argparse.Namespace) -> int:
    providers = choose_providers(args.providers)
    targets = choose_targets(args.url_file, args.only)
    run_dir: Path = args.out or Path("results") / args.seed
    pages = sum(len(t.pages) if args.per_domain is None else min(len(t.pages), args.per_domain) for t in targets)
    print(f"Run {run_dir}: seed {args.seed}, {len(targets)} sites, {pages} pages per provider")
    print("Providers: " + ", ".join(p.name for p in providers))
    if args.dry_run:
        return 0
    plan = open_run(run_dir, args.seed, args.per_domain, providers, targets)
    jobs = build_jobs(providers, plan, recorded_keys(run_dir / "calls.jsonl"))
    print(f"{len(jobs)} calls to send")
    asyncio.run(Run(run_dir, os.environ, args.concurrency).execute(jobs))
    print(f"Done. Score it with: osb report {run_dir}")
    return 0


def report_command(args: argparse.Namespace) -> int:
    run_dir: Path = args.run_dir
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    text = render(meta, load_calls(run_dir))
    (run_dir / "report.md").write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    load_dotenv()
    args = parse_args(argv)
    if args.command == "providers":
        print(readiness(PROVIDERS, os.environ))
        return 0
    if args.command == "urls":
        return urls_command(args)
    if args.command == "run":
        return run_command(args)
    return report_command(args)


if __name__ == "__main__":
    sys.exit(main())
