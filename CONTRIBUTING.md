# Contributing

Thanks for helping keep this benchmark fair. Provider fixes, content-check reports and bug reports are all welcome.

## Development setup

```bash
uv sync
uv run pre-commit install     # gitleaks, ruff and mypy on every commit
uv run pre-commit run --all-files
uv run pytest
```

CI runs the same checks (ruff lint and format, mypy in strict mode, pytest) plus a full-history secret scan and a
lint of the GitHub Actions workflows.

## Adapter rules

Every provider is measured the same way. An adapter:

1. Uses **one configuration for every site**: the one the provider's own documentation recommends for protected
   sites. No per-site settings.
2. Sends **one API request per attempt**. No client-side retries, no polling loops, no browser driving.
3. Returns the page HTML the provider returned, unchanged. For a JSON API, the HTML taken out of the envelope.
4. States its exact settings in `settings`; they are written into every run's `run.json`.

## Adding a provider

The provider must sell its API self-serve and pay as you go, with no monthly plan (see README "Providers").

1. Add `src/osb/providers/<name>.py` exposing `PROVIDER = Provider(...)`, following an existing adapter.
2. Register it in `PROVIDERS` in `src/osb/providers/__init__.py`.
3. Add its variables to `.env.example` as `NAME=your_...` placeholders, with a comment saying where the key comes from.
4. Add a row to the README "Providers" table linking `src/osb/providers/<name>.py`.
5. Add a test in `tests/test_providers.py` with `httpx.MockTransport`: the request it sends and the HTML it returns.

`uv run pytest` fails and names the file if any of steps 2 to 4 is missing.

A provider with a web search API may also set `search=` on its `Provider`: a function that returns the result URLs
for a query. It is used only by `osb urls --search` to find a site's pages, never in a benchmark run.

## URL files and the content check

A run takes any URL file (format: [docs/method.md](docs/method.md#the-url-file)). If the content check misjudges real pages of a site, or
`osb urls` picks pages that are not item pages, open an issue with example URLs and, if you can, the run and call.

## If you work for a provider

You are welcome to improve your own adapter. Please say so in the pull request. We confirm affiliation through
public membership of the provider's GitHub organization, or by email to support@scrapeunblocker.com from the
provider's domain.

## Pull requests

Keep them small and focused. Describe what changed and how you checked it; for an adapter change, include a short
run (`uv run osb run lists/public-urls.txt --providers <name> --per-domain 1`) and its report.
