# Contributing

Thanks for helping keep this benchmark fair. Provider fixes, target proposals and bug reports are all welcome.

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

1. Uses **one configuration for every target**: the one the provider's own documentation recommends for protected
   sites. No per-target settings.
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

## Targets

Each target in `targets/targets.toml` is one real site behind one anti-bot protection, with a pool of real page
URLs in `targets/urls/<slot>.txt` and exactly one positive marker for the content check. To propose a target or
report a broken one (stale URLs, a marker that misses real pages), open an issue with example URLs.

## If you work for a provider

You are welcome to improve your own adapter. Please say so in the pull request. We confirm affiliation through
public membership of the provider's GitHub organization, or by email to support@scrapeunblocker.com from the
provider's domain.

## Pull requests

Keep them small and focused. Describe what changed and how you checked it; for an adapter change, include a short
run (`uv run osb run --providers <name> --per-target 2`) and its report.
