# Open Scraping Benchmark

[![CI](https://github.com/ScrapeUnblocker/open-scraping-benchmark/actions/workflows/ci.yml/badge.svg)](https://github.com/ScrapeUnblocker/open-scraping-benchmark/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

How often does a web scraping API return the real page from a site behind anti-bot protection, and how fast?
This benchmark sends every provider the same fresh URLs at the same time and checks the content of every answer:
a `200` with a challenge page or the wrong page counts as a failure.

> **Status:** pre-release. The first published run is pending.

## Disclosure

This benchmark is maintained by [ScrapeUnblocker](https://www.scrapeunblocker.com), which is also one of the providers
it measures. Everything needed to check our numbers is here: the targets and URL pools, the one content check applied
to every provider, each provider's exact settings, and every raw response a run saves. Anyone can repeat a run with
their own keys, and providers are welcome to correct their own adapter by pull request.

## Providers

Included are providers that sell their scraping API self-serve and pay as you go, with no monthly plan. Each one runs
with a single configuration for every target: the one its documentation recommends for protected sites.

| Provider        | Settings                                         | Adapter                                                      | Keys                                      |
| --------------- | ------------------------------------------------ | ------------------------------------------------------------ | ----------------------------------------- |
| Bright Data     | Web Unlocker API, `format=raw`                   | [`brightdata.py`](src/osb/providers/brightdata.py)           | `BRIGHT_DATA_API_KEY`, `BRIGHT_DATA_ZONE` |
| Nimble          | Extract API v2, `driver=vx10-pro`, `render=true` | [`nimble.py`](src/osb/providers/nimble.py)                   | `NIMBLE_API_KEY`                          |
| ScrapeUnblocker | `/getPageSource`, default settings               | [`scrapeunblocker.py`](src/osb/providers/scrapeunblocker.py) | `SCRAPEUNBLOCKER_API_KEY`                 |
| Zyte API        | `/v1/extract`, `browserHtml=true`                | [`zyte.py`](src/osb/providers/zyte.py)                       | `ZYTE_API_KEY`                            |

A provider that meets the rule is missing? [Open an issue](../../issues/new?template=provider.yml).

## Method

- **Targets.** One real site per anti-bot protection (Cloudflare, Akamai, DataDome, PerimeterX, Kasada, Imperva, F5),
  defined in [`targets/targets.toml`](targets/targets.toml), each with a pool of 100+ real page URLs in
  [`targets/urls/`](targets/urls). Reports name the protection, not the site.
- **Fresh URLs, same for everyone.** Each run draws a new sample from every pool, seeded by the date by default.
  Every provider gets the same URLs in the same order, interleaved, so all of them hit a page at about the same time.
  The sample is saved in the run's `run.json`, and the same seed gives anyone the same URLs.
- **One request per attempt.** No client-side retries and no target-specific tricks. The only exception is a
  provider's own `429` (its concurrency limit), which is waited out with backoff and not counted. Timeout: 180 s.
- **Content check.** A call passes only when the provider answered `2xx` and the body is the real page: at least
  3 KB, no known challenge or block page, and the target's marker present, usually the item id taken from the URL
  itself. The rules are in [`src/osb/validate.py`](src/osb/validate.py), identical for every provider.
- **Account problems are not failures.** An answer that means "out of credit" or "plan does not allow it" stops that
  provider for the run; such rows are left out of the results and sent again when the run is continued.
- **Latency** is the median and p90 of successful calls only.

## Usage

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/ScrapeUnblocker/open-scraping-benchmark
cd open-scraping-benchmark
uv sync
cp .env.example .env          # replace the your_... values with your own keys
uv run osb providers          # which providers are ready
uv run osb run --dry-run      # what a run would send; sends nothing
uv run osb run                # writes results/<today>/
uv run osb report results/<today>
```

Run it from any branch with your own keys. `.env` stays on your machine and is ignored by git; providers you have no
key for are skipped.

`osb run` options:

| Option             | Default                  | Meaning                      |
| ------------------ | ------------------------ | ---------------------------- |
| `--providers a,b`  | every provider with keys | providers to run             |
| `--only slot,slot` | all targets              | target slots to run          |
| `--per-target N`   | 10                       | URLs per target              |
| `--seed S`         | today's date (UTC)       | URL sample seed              |
| `--concurrency N`  | 2                        | calls in flight per provider |
| `--out DIR`        | `results/<seed>`         | run directory                |
| `--dry-run`        |                          | print the plan and stop      |

A stopped run continues where it left off: run the same command again. A larger `--per-target` adds URLs to the
same run.

A run directory holds `run.json` (seed, settings, sampled URLs), `calls.jsonl` (one line per call) and `bodies/`
(every response, gzipped). `osb report` scores the run from the saved bodies, so a corrected content check re-scores
old runs, and writes `report.md`.

## Roadmap

- Published runs, with history across runs.
- More targets, and a rotation rule announced in advance: targets every provider passes give way to harder ones.
- Cost per 1,000 successful requests.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for adding a provider, proposing a target, and the development setup.
Security issues: [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
