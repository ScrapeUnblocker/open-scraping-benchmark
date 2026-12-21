"""Only history.csv and a public run's run.json, calls.jsonl and report.md may be tracked under results/."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PUBLISHED = re.compile(r"results/public/(history\.csv|[^/]+/(run\.json|calls\.jsonl|report\.md))")
GIT = shutil.which("git")

pytestmark = pytest.mark.skipif(GIT is None or not (ROOT / ".git").exists(), reason="needs a git checkout")


def git(*args: str) -> subprocess.CompletedProcess[str]:
    assert GIT is not None
    return subprocess.run([GIT, *args], cwd=ROOT, capture_output=True, text=True, check=False)  # noqa: S603


def ignored(path: str) -> bool:
    return git("check-ignore", "--quiet", "--no-index", path).returncode == 0


def test_only_published_run_files_are_tracked_under_results() -> None:
    tracked = git("ls-files", "results").stdout.split()
    assert [path for path in tracked if not PUBLISHED.fullmatch(path)] == []


@pytest.mark.parametrize(
    "path",
    [
        "results/public/2026-12-17/run.json",
        "results/public/2026-12-17/calls.jsonl",
        "results/public/2026-12-17/report.md",
        "results/public/history.csv",
    ],
)
def test_published_files_are_not_ignored(path: str) -> None:
    assert not ignored(path)


@pytest.mark.parametrize(
    "path",
    [
        "results/public/2026-12-17/bodies/a/shop.example/000.html.gz",
        "results/2026-12-17/calls.jsonl",
        "results/2026-12-17/bodies/a/shop.example/000.html.gz",
    ],
)
def test_bodies_and_private_runs_are_ignored(path: str) -> None:
    assert ignored(path)
