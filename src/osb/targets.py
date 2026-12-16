"""Benchmark targets (targets/targets.toml) and the per-run URL sample."""

from __future__ import annotations

import random
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_TARGETS = Path("targets/targets.toml")
MARKERS = ("id_pattern", "title_contains", "text_contains")


@dataclass(frozen=True, slots=True)
class Target:
    slot: str
    """Stable name used in reports, e.g. akamai-1."""
    protection: str
    """The anti-bot vendor in front of the site."""
    domain: str
    urls: tuple[str, ...]
    id_pattern: str | None = None
    title_contains: str | None = None
    text_contains: str | None = None
    reject_title_prefix: str | None = None

    def page_id(self, url: str) -> str | None:
        """The id `id_pattern` takes from `url`, or None when the target has no pattern or it does not match."""
        if self.id_pattern is None:
            return None
        match = re.search(self.id_pattern, url)
        return match.group(1) if match else None


def load_targets(path: Path = DEFAULT_TARGETS) -> list[Target]:
    """Read targets.toml and each target's urls/<slot>.txt pool, checking that every target is usable."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    targets = []
    for entry in data.get("target", []):
        slot = entry["slot"]
        markers = [key for key in MARKERS if entry.get(key)]
        if len(markers) != 1:
            raise ValueError(f"target {slot}: needs exactly one of {', '.join(MARKERS)}, has {markers or 'none'}")
        pool = path.parent / "urls" / f"{slot}.txt"
        urls = tuple(line.strip() for line in pool.read_text(encoding="utf-8").splitlines() if line.strip())
        if not urls:
            raise ValueError(f"target {slot}: {pool} has no URLs")
        targets.append(
            Target(
                slot=slot,
                protection=entry["protection"],
                domain=entry["domain"],
                urls=urls,
                id_pattern=entry.get("id_pattern"),
                title_contains=entry.get("title_contains"),
                text_contains=entry.get("text_contains"),
                reject_title_prefix=entry.get("reject_title_prefix"),
            )
        )
    slots = [t.slot for t in targets]
    if len(set(slots)) != len(slots):
        raise ValueError(f"duplicate target slots in {path}")
    return targets


def sample_urls(target: Target, count: int, seed: str) -> list[str]:
    """`count` URLs from the target's pool, the same for every provider and for anyone using the same seed.

    The whole pool is shuffled and cut, so a larger count extends a smaller one instead of replacing it.
    """
    if count > len(target.urls):
        raise ValueError(f"target {target.slot}: asked for {count} URLs, pool has {len(target.urls)}")
    pool = list(target.urls)
    random.Random(f"{seed}/{target.slot}").shuffle(pool)
    return pool[:count]
