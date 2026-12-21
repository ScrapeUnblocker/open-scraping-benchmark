# Open Scraping Benchmark

[![CI](https://github.com/ScrapeUnblocker/open-scraping-benchmark/actions/workflows/ci.yml/badge.svg)](https://github.com/ScrapeUnblocker/open-scraping-benchmark/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

How often does a web scraping API return the real page from a site behind anti-bot protection, and how fast?
Every provider gets the same pages at the same time, and every answer is checked by its content: a `200` with a
challenge page or the wrong page is a failure.

> **Status:** pre-release.

<!-- latest-run:start -->
## Latest run: 2026-12-18

480 item pages on 50 sites; 14 pages gone from their site are left out. [Full report](results/public/2026-12-18/report.md) · [All runs](results/public/history.csv)

| Provider | Success | Median | p90 |
|---|---|---|---|
| ScrapeUnblocker | 92.1% | 3.6 s | 16.1 s |
| Zyte API | 80.0% | 21.5 s | 59.7 s |
| Bright Data | 72.7% | 7.5 s | 60.5 s |
| Nimble | 71.9% | 25.2 s | 65.1 s |

Success is the share of pages a provider returned for real. Median and p90 count successful calls only.
<!-- latest-run:end -->

## Disclosure

This benchmark is maintained by [ScrapeUnblocker](https://www.scrapeunblocker.com), which is also one of the
providers it measures. So everything needed to check the numbers is here: the sites and how they were chosen, the
pages of each run, one content check for every provider, each provider's exact settings, and the result of every
call. Response bodies are not published (they are other sites' pages), but anyone can repeat a run with their own
keys, and providers are welcome to correct their own adapter by pull request.

## Providers

Included are providers that sell their scraping API self-serve and pay as you go, with no monthly plan. Each runs
with one configuration for every site: the one its documentation recommends for protected sites.

| Provider        | Settings                                         | Adapter                                                      | In runs          |
| --------------- | ------------------------------------------------ | ------------------------------------------------------------ | ---------------- |
| Bright Data     | Web Unlocker API, `format=raw`                   | [`brightdata.py`](src/osb/providers/brightdata.py)           | since 2026-12-18 |
| Context.dev     | `/v1/web/scrape`, `formats.html`, `maxAgeMs=0`   | [`contextdev.py`](src/osb/providers/contextdev.py)           | not yet          |
| Nimble          | Extract API v2, `driver=vx10-pro`, `render=true` | [`nimble.py`](src/osb/providers/nimble.py)                   | since 2026-12-18 |
| ScrapeUnblocker | `/getPageSource`, default settings               | [`scrapeunblocker.py`](src/osb/providers/scrapeunblocker.py) | since 2026-12-18 |
| Scrapingdog     | `/scrape`, `dynamic=true`, `premium=true`        | [`scrapingdog.py`](src/osb/providers/scrapingdog.py)         | not yet          |
| Zyte API        | `/v1/extract`, `browserHtml=true`                | [`zyte.py`](src/osb/providers/zyte.py)                       | since 2026-12-18 |

A provider that meets the rule is missing? [Open an issue](../../issues/new?template=provider.yml).

## How it works

- **Sites:** [`lists/public-sites.txt`](lists/public-sites.txt), 50 large sites in retail, marketplaces, cars, real
  estate, travel, jobs and reviews, chosen by the rules at the top of that file before any provider was run on them.
- **Pages:** `osb urls` picks up to 10 item pages per site (a product, a car, a home, a job) from the site's
  sitemaps, its links and a web search, into [`lists/public-urls.txt`](lists/public-urls.txt). The pages a run
  used are saved in its `run.json`.
- **Same pages, same time:** every provider gets the same URLs, interleaved, one request per page, no retries.
- **Content check:** a pass needs a `2xx` answer, a page that is no block, challenge or login page, and the page's
  own id from its URL in the content. The rules are in [`src/osb/validate.py`](src/osb/validate.py).
- **Gone pages:** a page the site no longer has is left out for every provider.

Details: [docs/method.md](docs/method.md).

## Usage

Requires [uv](https://docs.astral.sh/uv/); it installs Python 3.15 for the project if needed.

```bash
git clone https://github.com/ScrapeUnblocker/open-scraping-benchmark
cd open-scraping-benchmark
uv sync
cp .env.example .env                    # your own keys; providers without one are skipped
uv run osb providers                    # which providers are ready
uv run osb run lists/public-urls.txt --only walmart.com --per-domain 2   # a small try
uv run osb run lists/public-urls.txt    # a full run into results/<today>/; run it again to continue
uv run osb report results/<today>       # report.md from the saved responses
```

To publish a run:

```bash
uv run osb urls lists/public-sites.txt --out lists/public-urls.txt --search scrapeunblocker --via scrapeunblocker
uv run osb run lists/public-urls.txt --out results/<today>
uv run osb publish results/<today>      # results/public/<date>/: run.json, calls.jsonl, report.md
```

`osb publish` scores the run with the current content check and copies it without the response bodies; its report
shows the change since the run before. It also rebuilds [`results/public/history.csv`](results/public/history.csv)
(one row per provider per run) and the latest run at the top of this README; `osb history` does only that. A
published run is never overwritten. Nothing else under `results/` can be committed.

## Roadmap

- A run every week.
- More pay-as-you-go providers.
- A rotation rule announced in advance: sites every provider passes give way to harder ones.
- Cost per 1,000 successful pages.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for adding a provider, reporting a misjudged site, and the development setup.
Security issues: [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
