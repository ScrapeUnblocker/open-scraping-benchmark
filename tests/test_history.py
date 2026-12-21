"""Published runs over time: history.csv, the README's latest run and the report's change since the run before."""

import json
from pathlib import Path

from osb.history import history_csv, latest_block, previous_run, refresh, update_readme
from osb.report import load_calls, publish, render

SITE = "shop.example"


def write_run(run_dir: Path, verdicts: dict[str, list[str]]) -> None:
    """A published run (no bodies): `verdicts` maps a provider to one verdict per page of SITE."""
    pages = max(len(v) for v in verdicts.values())
    urls = [f"https://{SITE}/p/{100000 + i}" for i in range(pages)]
    meta = {
        "seed": run_dir.name,
        "started": f"{run_dir.name}T06:00:00+00:00",
        "providers": dict.fromkeys(verdicts, "x"),
    }
    meta |= {"pages": {SITE: [{"url": url} for url in urls]}}
    run_dir.mkdir(parents=True)
    (run_dir / "run.json").write_text(json.dumps(meta), encoding="utf-8")
    rows = [
        {"provider": provider, "domain": SITE, "idx": i, "url": urls[i], "secs": 2.0, "status": 200}
        | {"verdict": verdict, "reason": "", "body": f"bodies/{provider}/{SITE}/{i:03}.html.gz"}
        for provider, page_verdicts in verdicts.items()
        for i, verdict in enumerate(page_verdicts)
    ]
    (run_dir / "calls.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def two_runs(public: Path) -> None:
    write_run(public / "2026-12-11", {"a": ["ok", "blocked"]})
    write_run(public / "2026-12-18", {"a": ["ok", "ok"], "b": ["ok", "blocked"]})


def test_history_has_a_row_per_provider_per_run_oldest_first(tmp_path: Path) -> None:
    two_runs(tmp_path)
    assert history_csv(tmp_path).splitlines() == [
        "run,provider,pages,ok,success_pct,median_ok_s,p90_ok_s,blocked,wrong_page,provider_error,gone_pages",
        "2026-12-11,a,2,1,50.0,2.0,2.0,1,0,0,0",
        "2026-12-18,a,2,2,100.0,2.0,2.0,0,0,0,0",
        "2026-12-18,b,2,1,50.0,2.0,2.0,1,0,0,0",
    ]


def test_the_latest_run_shows_the_change_since_the_run_before(tmp_path: Path) -> None:
    two_runs(tmp_path)
    block = latest_block(tmp_path, tmp_path)
    assert "## Latest run: 2026-12-18" in block
    assert "compared with the run of 2026-12-11" in block
    assert "| a | 100.0% | +50.0 p.p. | 2.0 s | 2.0 s |" in block
    assert "| b | 50.0% | new | 2.0 s | 2.0 s |" in block
    assert "[Full report](2026-12-18/report.md)" in block


def test_a_first_run_has_no_change_column(tmp_path: Path) -> None:
    write_run(tmp_path / "2026-12-11", {"a": ["ok", "blocked"]})
    block = latest_block(tmp_path, tmp_path)
    assert "| Provider | Success | Median | p90 |" in block
    assert "compared with" not in block


def test_the_readme_changes_only_between_its_markers(tmp_path: Path) -> None:
    readme = tmp_path / "README.md"
    readme.write_text("top\n<!-- latest-run:start -->\nold\n<!-- latest-run:end -->\nbottom\n", encoding="utf-8")
    assert update_readme(readme, "new")
    assert (
        readme.read_text(encoding="utf-8") == "top\n<!-- latest-run:start -->\nnew\n<!-- latest-run:end -->\nbottom\n"
    )
    plain = tmp_path / "PLAIN.md"
    plain.write_text("no markers\n", encoding="utf-8")
    assert not update_readme(plain, "new")
    assert plain.read_text(encoding="utf-8") == "no markers\n"


def test_refresh_writes_history_and_the_readme(tmp_path: Path) -> None:
    public = tmp_path / "results" / "public"
    two_runs(public)
    readme = tmp_path / "README.md"
    readme.write_text("<!-- latest-run:start -->\n<!-- latest-run:end -->\n", encoding="utf-8")
    refresh(public, readme)
    assert (public / "history.csv").read_text(encoding="utf-8") == history_csv(public)
    assert "[All runs](results/public/history.csv)" in readme.read_text(encoding="utf-8")


def test_the_report_shows_the_change_since_the_run_before(tmp_path: Path) -> None:
    two_runs(tmp_path)
    meta = json.loads((tmp_path / "2026-12-18" / "run.json").read_text(encoding="utf-8"))
    text = render(meta, load_calls(tmp_path / "2026-12-18"), ("2026-12-11", load_calls(tmp_path / "2026-12-11")))
    assert "| Provider | Calls | OK | Success | Change since 2026-12-11 |" in text
    assert "| a | 2 | 2 | 100.0% | +50.0 p.p. |" in text
    assert "## Sites that changed since 2026-12-11" in text
    assert "| shop.example | a | 1/2 | 2/2 |" in text


def test_publish_compares_with_the_last_published_run(tmp_path: Path) -> None:
    write_run(tmp_path / "public" / "2026-12-11", {"a": ["ok", "blocked"]})
    write_run(tmp_path / "private", {"a": ["ok", "ok"]})
    out = tmp_path / "public" / "2026-12-18"
    publish(tmp_path / "private", out)
    assert previous_run(out) == tmp_path / "public" / "2026-12-11"
    assert "| a | 2 | 2 | 100.0% | +50.0 p.p. |" in (out / "report.md").read_text(encoding="utf-8")
