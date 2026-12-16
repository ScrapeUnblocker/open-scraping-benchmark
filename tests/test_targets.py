"""The shipped targets: every pool is usable, and the URL sample is fair and repeatable."""

from pathlib import Path
from urllib.parse import urlsplit

import pytest

from osb.targets import DEFAULT_TARGETS, Target, load_targets, sample_urls

ROOT = Path(__file__).resolve().parent.parent
MIN_POOL = 100
TARGETS = load_targets(ROOT / DEFAULT_TARGETS)


@pytest.mark.parametrize("target", TARGETS, ids=lambda t: t.slot)
def test_pool_is_large_unique_and_on_the_target_site(target: Target) -> None:
    assert len(target.urls) >= MIN_POOL
    assert len(set(target.urls)) == len(target.urls)
    assert {urlsplit(url).hostname for url in target.urls} == {target.domain}


@pytest.mark.parametrize("target", [t for t in TARGETS if t.id_pattern], ids=lambda t: t.slot)
def test_every_url_carries_the_id_the_check_looks_for(target: Target) -> None:
    assert [url for url in target.urls if target.page_id(url) is None] == []


def test_every_pool_file_belongs_to_a_target() -> None:
    files = {path.stem for path in (ROOT / "targets" / "urls").glob("*.txt")}
    assert files == {t.slot for t in TARGETS}


def test_sample_is_repeatable_per_seed_and_fresh_per_day() -> None:
    target = TARGETS[0]
    assert sample_urls(target, 10, "2026-12-16") == sample_urls(target, 10, "2026-12-16")
    assert sample_urls(target, 10, "2026-12-16") != sample_urls(target, 10, "2026-12-17")


def test_a_larger_sample_extends_a_smaller_one() -> None:
    target = TARGETS[0]
    assert sample_urls(target, 25, "s")[:10] == sample_urls(target, 10, "s")


def test_sample_larger_than_the_pool_is_refused() -> None:
    target = TARGETS[0]
    with pytest.raises(ValueError, match="pool has"):
        sample_urls(target, len(target.urls) + 1, "s")


def test_target_needs_exactly_one_marker(tmp_path: Path) -> None:
    (tmp_path / "urls").mkdir()
    (tmp_path / "urls" / "x.txt").write_text("https://example.com/1\n")
    spec = tmp_path / "targets.toml"
    spec.write_text('[[target]]\nslot = "x"\nprotection = "X"\ndomain = "example.com"\n')
    with pytest.raises(ValueError, match="exactly one"):
        load_targets(spec)
    spec.write_text(spec.read_text() + 'title_contains = "a"\ntext_contains = "b"\n')
    with pytest.raises(ValueError, match="exactly one"):
        load_targets(spec)
