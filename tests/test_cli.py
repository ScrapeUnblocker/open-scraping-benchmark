"""The CLI reports through logging: which providers are ready, and a run's totals; a finished run writes its report."""

import gzip
import json
import logging
from pathlib import Path

import pytest

from osb.cli import main


@pytest.fixture(autouse=True)
def no_dotenv(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Run from an empty folder so a developer's own .env is never read."""
    monkeypatch.chdir(tmp_path)


def test_providers_logs_which_keys_are_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SCRAPEUNBLOCKER_API_KEY", raising=False)
    caplog.set_level(logging.INFO)
    assert main(["providers"]) == 0
    assert "scrapeunblocker  missing SCRAPEUNBLOCKER_API_KEY" in caplog.messages


def test_report_writes_the_file_and_logs_each_providers_totals(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    url = "https://shop.example/p/123456"
    meta = {"seed": "s", "started": "now", "providers": {"a": "fake"}, "pages": {"shop.example": [{"url": url}]}}
    (run_dir / "run.json").write_text(json.dumps(meta), encoding="utf-8")
    body = run_dir / "bodies" / "a" / "000.html.gz"
    body.parent.mkdir(parents=True)
    page = "<html><head><title>Mug 123456</title></head><body>" + "A blue mug. " * 400 + "</body></html>"
    body.write_bytes(gzip.compress(page.encode()))
    row = {"provider": "a", "domain": "shop.example", "idx": 0, "url": url, "secs": 2.0, "status": 200}
    row["body"] = body.relative_to(run_dir).as_posix()
    (run_dir / "calls.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    caplog.set_level(logging.INFO)

    assert main(["report", str(run_dir)]) == 0

    assert (run_dir / "report.md").read_text(encoding="utf-8").startswith("# Open Scraping Benchmark run")
    assert "a: 1 of 1 OK (100.0%), median 2.0 s, p90 2.0 s" in caplog.messages


def test_a_finished_run_writes_its_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCRAPEUNBLOCKER_API_KEY", "key")
    (tmp_path / "urls.txt").write_text("https://shop.example/p/123456\n", encoding="utf-8")

    class NoCalls:
        def __init__(self, *args: object) -> None:
            pass

        async def execute(self, jobs: object) -> None:
            pass

    monkeypatch.setattr("osb.cli.Run", NoCalls)
    assert main(["run", "urls.txt", "--providers", "scrapeunblocker", "--out", "out"]) == 0
    assert (tmp_path / "out" / "report.md").read_text(encoding="utf-8").startswith("# Open Scraping Benchmark run")
