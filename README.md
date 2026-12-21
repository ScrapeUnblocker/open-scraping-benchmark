# Open Scraping Benchmark

[![CI](https://github.com/ScrapeUnblocker/open-scraping-benchmark/actions/workflows/ci.yml/badge.svg)](https://github.com/ScrapeUnblocker/open-scraping-benchmark/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

How often does a web scraping API return the real page from a site behind anti-bot protection, and how fast?
This benchmark sends every provider the same fresh URLs at the same time and checks the content of every answer:
a `200` with a challenge page or the wrong page counts as a failure.

> **Status:** pre-release. First published run: [`results/public/2026-12-18`](results/public/2026-12-18/report.md).

## Disclosure

This benchmark is maintained by [ScrapeUnblocker](https://www.scrapeunblocker.com), which is also one of the providers
it measures. Everything needed to check our numbers is here: the URL files and the tool that builds them, the one content check applied
to every provider, each provider's exact settings, and every raw response a run saves. Anyone can repeat a run with
their own keys, and providers are welcome to correct their own adapter by pull request.

## Providers

Included are providers that sell their scraping API self-serve and pay as you go, with no monthly plan. Each one runs
with a single configuration for every site: the one its documentation recommends for protected sites.

| Provider        | Settings                                         | Adapter                                                      | Keys                                      |
| --------------- | ------------------------------------------------ | ------------------------------------------------------------ | ----------------------------------------- |
| Bright Data     | Web Unlocker API, `format=raw`                   | [`brightdata.py`](src/osb/providers/brightdata.py)           | `BRIGHT_DATA_API_KEY`, `BRIGHT_DATA_ZONE` |
| Context.dev     | `/v1/web/scrape`, `formats.html`, `maxAgeMs=0`   | [`contextdev.py`](src/osb/providers/contextdev.py)           | `CONTEXT_DEV_API_KEY`                     |
| Nimble          | Extract API v2, `driver=vx10-pro`, `render=true` | [`nimble.py`](src/osb/providers/nimble.py)                   | `NIMBLE_API_KEY`                          |
| ScrapeUnblocker | `/getPageSource`, default settings               | [`scrapeunblocker.py`](src/osb/providers/scrapeunblocker.py) | `SCRAPEUNBLOCKER_API_KEY`                 |
| Scrapingdog     | `/scrape`, `dynamic=true`, `premium=true`        | [`scrapingdog.py`](src/osb/providers/scrapingdog.py)         | `SCRAPINGDOG_API_KEY`                     |
| Zyte API        | `/v1/extract`, `browserHtml=true`                | [`zyte.py`](src/osb/providers/zyte.py)                       | `ZYTE_API_KEY`                            |

A provider that meets the rule is missing? [Open an issue](../../issues/new?template=provider.yml).

## Method

- **A URL file.** A run is given a plain file of page URLs, one per line, grouped into sites by domain. A URL may
  be followed by text its real page contains. [`examples/urls.txt`](examples/urls.txt) shows the format.
- **Fresh pages.** `osb urls` builds a new file for a list of sites: item pages (products, listings, articles; pages that name
  one item by an id) from each site's sitemaps, else from its home page, a web search for the site's pages, and its
  category pages. List, search, place and seller pages are never picked: sitemaps named for categories, searches,
  locations or sellers are skipped, and of the item pages found only those of the site's most common URL shape are
  kept. Sitemaps come first because they list what is on sale now; a search engine's index also holds sold and
  removed items. Rebuilding before a run keeps the pages current.
- **Same pages for everyone.** Every provider gets the same URLs in the same order, interleaved, so all of them hit
  a page at about the same time. `--per-domain` samples from the file with a seed (today's date by default); the
  pages used are saved in the run's `run.json`.
- **One request per attempt.** No client-side retries and no site-specific tricks. The only exception is a
  provider's own `429` (its concurrency limit), which is waited out with backoff and not counted. Timeout: 180 s.
- **Content check.** A call passes only when the provider answered `2xx`, the site's own status (when the provider
  reports it) is `2xx` too, and the body is the real page: at least
  3 KB, no known challenge, block or login page, and the page's marker present: the text given in the file, else
  the item id from the URL (`/p/123456`, `B0CX23V2ZK`, `?id=412345678`), else the URL's last path segment. A marker
  found only inside a URL-encoded copy of the page's own address (an ad or login link carries it on any page) does
  not count; AliExpress's internal id for an item (its public id plus 2^51) does. The rules are in
  [`src/osb/validate.py`](src/osb/validate.py), identical for every provider.
- **Pages gone from their site.** When two providers are told `404` or `410` by the site, or are shown another page
  that the site names in its own canonical link (a sold car answered with the dealer's inventory list), the page is
  left out of every provider's totals and the report says how many. One such answer is enough when no provider got
  the real page. Otherwise a page some provider did fetch counts as a failure for the others.
- **Account problems are not failures.** An answer that means "out of credit" or "plan does not allow it" stops that
  provider for the run; such rows are left out of the results and sent again when the run is continued.
- **Latency** is the median and p90 of successful calls only.

## Usage

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/ScrapeUnblocker/open-scraping-benchmark
cd open-scraping-benchmark
uv sync
cp .env.example .env                                    # replace the your_... values with your own keys
uv run osb providers                                    # which providers are ready
uv run osb urls examples/sites.txt --out urls.txt       # fresh pages for your sites (optional)
uv run osb run urls.txt --dry-run                       # what a run would send; sends nothing
uv run osb run urls.txt                                 # writes results/<today>/
uv run osb report results/<today>
uv run osb publish results/<today>                      # re-scored copy without bodies in results/public/<run date>/
```

Progress and totals are logged to stderr; `osb --log-level WARNING ...` logs only problems. Run it from any branch
with your own keys. `.env` stays on your machine and is ignored by git; providers you have no
key for are skipped.

`osb run URL_FILE` options:

| Option             | Default                  | Meaning                                 |
| ------------------ | ------------------------ | --------------------------------------- |
| `--providers a,b`  | every provider with keys | providers to run                        |
| `--only site,site` | every site in the file   | sites to run                            |
| `--per-domain N`   | all                      | pages per site, sampled from the file   |
| `--seed S`         | today's date (UTC)       | sample seed                             |
| `--concurrency N`  | 2                        | calls in flight per provider            |
| `--out DIR`        | `results/<seed>`         | run directory                           |
| `--dry-run`        |                          | log the plan and stop                   |

`osb urls SITES_FILE --out URL_FILE` takes one site per line and writes up to `--per-domain` (10) pages per site.
A site given as a URL with a path, such as `https://www.carmax.com/cars`, also takes item links from that listing
page, for sites whose item pages are in no sitemap and no search index. Tracking parameters (`utm_*`, `aid`, `label`
and the like) are dropped from every page URL, and so is the rest of a query that does not name the page: when a
site's paths tell its pages apart, the query goes but for a parameter that repeats the path's item id
(`/6655014.p?skuId=6655014`, without which a site may serve an empty page), so one hotel found from two searches is
one page; when its
pages share a path (`/viewjob?jk=...`), only the parameter whose value differs between them stays. Links are kept as https, and an
id that is a typed example (`abcdef0123456789`, which search engines index like any link) is left out.
Sites that refuse a direct request can be read through a provider with `--via <name>`; which pages are picked
depends only on the site's own sitemaps and links. With `--search <name>`, sites are also searched through that
provider's web search API: `site:<domain>` plus any words after the domain on its line, such as
`suchen.mobile.de inurl:details`, or only those words when they hold their own `site:` (`copart.com
site:copart.com/lot`). A site with search words is searched first; any other site only when its own pages give too
few item pages. `inurl:<word>` also keeps only pages whose URL holds the word, wherever they were found, so a site
gets fewer pages rather than articles or category pages in their place; `-inurl:<word>` leaves such pages out. The
query and the source of each site's pages are written into the URL file. Only providers with a search API can be
named (`scrapeunblocker` today).

A stopped run continues where it left off: run the same command again. A run directory holds `run.json` (seed,
settings, pages), `calls.jsonl` (one line per call) and `bodies/` (every response, gzipped). `osb report` scores the
run from the saved bodies, so a corrected content check re-scores old runs, and writes `report.md`.

## Published results

Published runs are measured on the sites in [`lists/public-sites.txt`](lists/public-sites.txt), chosen by the rules
at the top of that file before any provider was run on them. Their pages are fixed in
[`lists/public-urls.txt`](lists/public-urls.txt), so runs on different days measure the same pages; the file is
rebuilt only when pages are gone. Each run is kept in `results/public/<date>/` with its
`run.json`, `calls.jsonl` and `report.md`, so every number in a report can be traced to the call behind it.

Response bodies are not published: they are tens of megabytes per run and they are other sites' pages. Without them,
`osb report` scores a published run from the verdicts recorded when it ran.

```bash
uv run osb urls lists/public-sites.txt --out lists/public-urls.txt --search scrapeunblocker --via scrapeunblocker
uv run osb run lists/public-urls.txt --out results/<today>
uv run osb publish results/<today>
```

`osb publish` scores the run with the current content check, writes every call's verdict into the published
`calls.jsonl` and the report from that file alone, as anyone without the bodies would score it. A published run is
never overwritten.

Only those three files can be committed under `results/`: `.gitignore` leaves out everything else, a pre-commit hook
refuses it, and a test fails if it is tracked.

## Roadmap

- Published runs, with history across runs.
- A rotation rule announced in advance: sites every provider passes give way to harder ones.
- Cost per 1,000 successful requests.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for adding a provider, reporting a misjudged site, and the development setup.
Security issues: [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
