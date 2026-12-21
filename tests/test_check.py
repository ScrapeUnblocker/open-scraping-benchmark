"""A run is held back from publishing when calls are missing, a provider is broken, or a number fell without reason."""

import json
from pathlib import Path

from osb.check import problems

SITE = "shop.example"


def write_run(run_dir: Path, verdicts: dict[str, list[str]], *, limited: str | None = None) -> None:
    """A run without bodies: `verdicts` maps a provider to one verdict per page made; `limited` adds an
    account-limit row for that provider."""
    pages = max(len(v) for v in verdicts.values())
    urls = [f"https://{SITE}/p/{100000 + i}" for i in range(pages)]
    meta = {"seed": "s", "started": f"{run_dir.name[:10]}T06:00:00+00:00", "providers": dict.fromkeys(verdicts, "x")}
    meta |= {"pages": {SITE: [{"url": url} for url in urls]}}
    run_dir.mkdir(parents=True)
    (run_dir / "run.json").write_text(json.dumps(meta), encoding="utf-8")
    rows = [
        {"provider": provider, "domain": SITE, "idx": i, "url": urls[i], "secs": 2.0, "status": 200}
        | {"verdict": verdict, "reason": "", "body": f"bodies/{provider}/{i:03}.html.gz"}
        for provider, page_verdicts in verdicts.items()
        for i, verdict in enumerate(page_verdicts)
    ]
    if limited:
        rows.append({"provider": limited, "domain": SITE, "idx": pages - 1, "url": urls[-1], "account_limit": True})
    (run_dir / "calls.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def check(tmp_path: Path, verdicts: dict[str, list[str]], **kwargs: str) -> list[str]:
    write_run(tmp_path / "2026-12-28", verdicts, **kwargs)
    return problems(tmp_path / "2026-12-28", tmp_path / "public")


def test_a_complete_healthy_run_passes(tmp_path: Path) -> None:
    assert check(tmp_path, {"a": ["ok", "blocked"], "b": ["ok", "ok"]}) == []


def test_missing_calls_hold_the_run_back(tmp_path: Path) -> None:
    assert check(tmp_path, {"a": ["ok", "ok"], "b": ["ok"]}) == ["b: 1 of 2 calls made"]


def test_a_provider_stopped_by_its_account_is_named(tmp_path: Path) -> None:
    found = check(tmp_path, {"a": ["ok", "ok"], "b": ["ok"]}, limited="b")
    assert found == ["b: 1 of 2 calls made, stopped by its account (credit or plan)"]


def test_a_provider_answering_mostly_with_errors_holds_the_run_back(tmp_path: Path) -> None:
    found = check(tmp_path, {"a": ["ok", "ok"], "b": ["ok", "provider_error"]})
    assert found == ["b: 1 of 2 calls are provider errors"]


def test_a_drop_since_the_last_published_run_holds_the_run_back(tmp_path: Path) -> None:
    write_run(tmp_path / "public" / "2026-12-21", {"a": ["ok"] * 10, "b": ["ok"] * 10})
    found = check(tmp_path, {"a": ["ok"] * 9 + ["blocked"], "b": ["ok"] * 8 + ["blocked"] * 2})
    assert found == ["b: success 100.0% -> 80.0% since 2026-12-21"]


def test_a_provider_missing_since_the_last_published_run_holds_the_run_back(tmp_path: Path) -> None:
    write_run(tmp_path / "public" / "2026-12-21", {"a": ["ok"], "b": ["ok"]})
    assert check(tmp_path, {"a": ["ok"]}) == ["b: in the run of 2026-12-21, missing from this one"]


def test_a_site_no_provider_got_holds_the_run_back(tmp_path: Path) -> None:
    found = check(tmp_path, {"a": ["blocked", "blocked"], "b": ["blocked", "wrong_page"]})
    assert found == [f"{SITE}: no provider got any of its pages (4 calls)"]


def test_a_site_whose_pages_are_all_gone_is_not_a_problem(tmp_path: Path) -> None:
    assert check(tmp_path, {"a": ["moved", "moved"], "b": ["moved", "moved"]}) == []
