# Open Scraping Benchmark

[![CI](https://github.com/ScrapeUnblocker/open-scraping-benchmark/actions/workflows/ci.yml/badge.svg)](https://github.com/ScrapeUnblocker/open-scraping-benchmark/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Which web scraping API gets the real page from sites behind anti-bot protection, and how fast? This benchmark sends
every provider the same pages at the same time and checks what comes back: a `200` with a challenge page or the
wrong page counts as a failure.

> **Status:** pre-release.

## What you can do with it

- **Compare providers:** the latest results are below, every published run is in
  [`results/public`](results/public).
- **Test them on your own sites** before you pay for one: bring your sites and your own keys, get the same report
  for your pages. See [Try it on your sites](#try-it-on-your-sites).
- **Check our numbers:** every call of a published run is in its `calls.jsonl`, and the same run can be repeated
  with your keys.
- **Fix or add a provider:** see [CONTRIBUTING.md](CONTRIBUTING.md).

<!-- latest-run:start -->
## Latest run: 2026-12-28

483 item pages on 50 sites, compared with the run of 2026-12-18; 7 pages gone from their site are left out. [Full report](results/public/2026-12-28/report.md) · [All runs](results/public/history.csv)

| Provider | Success | Change | Median | p90 |
|---|---|---|---|---|
| ScrapeUnblocker | 96.3% | +4.2 p.p. | 2.6 s | 16.9 s |
| Bright Data | 79.9% | +7.2 p.p. | 5.2 s | 41.2 s |
| Zyte API | 78.7% | -1.3 p.p. | 19.3 s | 42.8 s |
| Nimble | 74.3% | +2.5 p.p. | 10.4 s | 36.9 s |

Success is the share of pages a provider returned for real. Median and p90 count successful calls only.
<!-- latest-run:end -->

## Try it on your sites

You need [uv](https://docs.astral.sh/uv/) (it installs the right Python) and an API key for each provider you want
to test.

```bash
git clone https://github.com/ScrapeUnblocker/open-scraping-benchmark
cd open-scraping-benchmark
uv sync
cp .env.example .env        # put in your keys; providers without one are skipped
uv run osb providers        # shows which providers are ready
```

1. **List your sites**, one per line, in a file such as `my-sites.txt`:

   ```text
   www.example-shop.com
   www.example-cars.de
   ```

2. **Find pages to test.** This takes up to 10 item pages per site (products, listings) from the site's sitemaps and
   links. Add `--via zyte` (or another provider you have a key for) if a site refuses direct requests. If you already
   have your URLs, skip this and put them in `my-urls.txt`, one per line.

   ```bash
   uv run osb urls my-sites.txt --out my-urls.txt
   ```

3. **Run it.** Every provider with a key gets the same pages, one request per page, so 2 sites with 10 pages each cost
   20 requests per provider. A stopped run continues when you run the same command again.

   ```bash
   uv run osb run my-urls.txt
   ```

4. **Read `results/<today>/report.md`:** success rate, speed, and the result per site for each provider. Every
   response is saved under `results/<today>/bodies/`, so you can open any page a provider returned.

To repeat the published benchmark instead, use [`lists/public-urls.txt`](lists/public-urls.txt) as the URL file.
How runs are published: [docs/method.md](docs/method.md#publishing-a-run).

## Providers

Included are providers that sell their scraping API self-serve and pay as you go, with no monthly plan. Each runs
with one configuration for every site: the one its documentation recommends for protected sites.

| Provider        | Settings                                         | Adapter                                                      |
| --------------- | ------------------------------------------------ | ------------------------------------------------------------ |
| Bright Data     | Web Unlocker API, `format=raw`                   | [`brightdata.py`](src/osb/providers/brightdata.py)           |
| Nimble          | Extract API v2, `driver=vx10-pro`, `render=true` | [`nimble.py`](src/osb/providers/nimble.py)                   |
| ScrapeUnblocker | `/getPageSource`, default settings               | [`scrapeunblocker.py`](src/osb/providers/scrapeunblocker.py) |
| Zyte API        | `/v1/extract`, `browserHtml=true`                | [`zyte.py`](src/osb/providers/zyte.py)                       |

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

## Disclosure

This benchmark is maintained by [ScrapeUnblocker](https://www.scrapeunblocker.com), which is also one of the
providers it measures. So everything needed to check the numbers is here: the sites and how they were chosen, the
pages of each run, one content check for every provider, each provider's exact settings, and the result of every
call. Response bodies are not published (they are other sites' pages), but anyone can repeat a run with their own
keys, and providers are welcome to correct their own adapter by pull request.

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
