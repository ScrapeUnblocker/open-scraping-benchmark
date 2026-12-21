# Method in detail

The short version is in the [README](../README.md#how-it-works). This page is for anyone who wants to check a
number or repeat a run.

## Picking pages: `osb urls`

`osb urls SITES_FILE --out URL_FILE` takes one site per line and writes up to `--per-domain` (10) item pages per
site: pages that name one item by an id, such as a product, a car, a home, a job or a hotel.

- **Where pages come from.** The site's sitemaps first, because they list what is on sale now; a search engine's
  index also holds sold and removed items. Then the home page's links, a web search for the site's pages, and its
  category pages. A site given as a URL with a path, such as `https://www.carmax.com/cars`, also takes item links
  from that listing page.
- **Only item pages.** List, search, place and seller pages are never picked: sitemaps named for categories,
  searches, locations or sellers are skipped, and of the item pages found only those of the site's most common URL
  shape are kept.
- **Clean URLs.** Tracking parameters (`utm_*`, `aid`, `label` and the like) are dropped. When a site's paths tell
  its pages apart, the query goes, but for a parameter that repeats the path's item id
  (`/6655014.p?skuId=6655014`, without which a site may serve an empty page). When its pages share a path
  (`/viewjob?jk=...`), only the parameter whose value differs between them stays. Links are kept as https, and an
  id that is a typed example (`abcdef0123456789`) is left out.
- **`--via <name>`** reads sites that refuse a direct request through a provider; which pages are picked depends
  only on the site's own sitemaps and links.
- **`--search <name>`** also searches through that provider's web search API: `site:<domain>` plus any words after
  the domain on its line (`suchen.mobile.de inurl:details`), or only those words when they hold their own `site:`.
  A site with search words is searched first, any other site only when its own pages give too few. `inurl:<word>`
  keeps only pages whose URL holds the word; `-inurl:<word>` leaves them out. Only providers with a search API can
  be named (`scrapeunblocker` today).

The query and the source of each site's pages are written into the URL file.

## The URL file

One URL per line, grouped into sites by domain; `#` lines are comments. A URL may be followed by text its real page
contains, which then replaces the id as the page's marker.

## Running: `osb run`

| Option             | Default                  | Meaning                               |
| ------------------ | ------------------------ | ------------------------------------- |
| `--providers a,b`  | every provider with keys | providers to run                      |
| `--only site,site` | every site in the file   | sites to run, as named in the report  |
| `--per-domain N`   | all                      | pages per site, sampled from the file |
| `--seed S`         | today's date (UTC)       | sample seed                           |
| `--concurrency N`  | 2                        | calls in flight per provider          |
| `--out DIR`        | `results/<seed>`         | run directory                         |
| `--dry-run`        |                          | log the plan and stop                 |

- Every provider gets the same URLs in the same order, interleaved, so all of them hit a page at about the same
  time. The pages used are saved in the run's `run.json`.
- One request per page. No client-side retries and no site-specific settings. The only exception is a provider's
  own `429` (its concurrency limit), which is waited out with backoff and not counted. Timeout: 180 s.
- An answer that means "out of credit" or "plan does not allow it" stops that provider for the run; such rows are
  left out of the results and sent again when the run is continued.
- A stopped run continues where it left off: run the same command again.

A run directory holds `run.json` (seed, settings, pages), `calls.jsonl` (one line per call) and `bodies/` (every
response, gzipped). `osb report` scores the run from the saved bodies, so a corrected content check re-scores old
runs.

## The content check

A call passes only when:

- the provider answered `2xx`, and the site's own status is `2xx` too when the provider reports it;
- the body is at least 3 KB and is no known challenge, block or login page;
- the page's marker is in it: the text given in the URL file, else the item id from the URL (`/p/123456`,
  `B0CX23V2ZK`, `?id=412345678`), else the URL's last path segment. A marker found only inside a URL-encoded copy of
  the page's own address (an ad or login link carries it on any page) does not count; AliExpress's internal id for an
  item (its public id plus 2^51) does.

The rules are in [`src/osb/validate.py`](../src/osb/validate.py), the same for every provider.

## Pages gone from their site

When two providers are told `404` or `410` by the site, or are shown another page that the site names in its own
canonical link (a sold car answered with the dealer's inventory list), the page is left out of every provider's
totals and the report says how many. One such answer is enough when no provider got the real page. Otherwise a page
some provider did fetch counts as a failure for the others.

## Latency

The median and p90 of successful calls only.

## Publishing a run

Published runs use the public site list, with pages picked fresh before each run:

```bash
uv run osb urls lists/public-sites.txt --out lists/public-urls.txt --search scrapeunblocker --via scrapeunblocker
uv run osb run lists/public-urls.txt --out results/<today>
uv run osb check results/<today>        # exit 1 and the reasons if the run should be looked at first
uv run osb publish results/<today>
```

`osb check` holds a run back when a provider did not make every call (for example it ran out of credit), when
half or more of a provider's calls are its own errors, when a provider's success rate fell by 15 p.p. or more since
the last published run or the provider is missing from it, or when no provider got any page of a site.

`osb publish` scores the run with the current content check and copies it to `results/public/<date>/` without the
response bodies (they are other sites' pages): `run.json`, `calls.jsonl` with every call's verdict, and `report.md`
with the change since the run before. It also rebuilds `results/public/history.csv` (one row per provider per run)
and the latest run at the top of the README; `osb history` does only that. A published run is never overwritten,
and nothing else under `results/` can be committed.
