"""Report totals: gone pages are left out for everyone, other failures count; a run without bodies still scores,
and a published run carries the current verdicts."""

import gzip
import json
from pathlib import Path

import pytest

from osb.report import Call, gone_pages, load_calls, publish, render
from osb.validate import Verdict

OK, ERR, MOVED = Verdict.OK, Verdict.PROVIDER_ERROR, Verdict.MOVED


def call(provider: str, idx: int, status: int, verdict: Verdict) -> Call:
    return Call(provider, "shop.example", idx, status, 1.0, verdict, "")


def test_a_page_is_gone_only_when_no_provider_got_it() -> None:
    calls = [
        call("a", 0, 404, ERR),
        call("b", 0, 404, ERR),
        call("a", 1, 404, ERR),
        call("b", 1, 200, OK),
        call("a", 2, 403, ERR),
    ]
    assert gone_pages(calls) == {("shop.example", 0)}


def test_gone_pages_are_left_out_of_the_totals() -> None:
    meta = {"seed": "s", "started": "now", "providers": {"a": "fake"}, "pages": {"shop.example": []}}
    calls = [call("a", 0, 410, ERR), call("a", 1, 200, OK), call("a", 2, 403, ERR)]
    text = render(meta, calls)
    assert "left out of every total: 1." in text
    assert "| a | 2 | 1 | 50.0% |" in text


def test_two_providers_told_gone_outweigh_one_that_passed_the_gone_page() -> None:
    calls = [call("a", 0, 410, ERR), call("b", 0, 404, ERR), call("c", 0, 200, OK)]
    assert gone_pages(calls) == {("shop.example", 0)}


def test_a_page_the_site_replaced_with_a_listing_is_gone_unless_someone_got_it() -> None:
    calls = [call("a", 0, 200, MOVED), call("a", 1, 200, MOVED), call("b", 1, 200, OK)]
    assert gone_pages(calls) == {("shop.example", 0)}


def test_a_published_run_without_bodies_keeps_its_recorded_verdicts(tmp_path: Path) -> None:
    url = "https://shop.example/p/123456"
    meta = {"seed": "s", "started": "now", "providers": {"a": "fake"}, "pages": {"shop.example": [{"url": url}]}}
    (tmp_path / "run.json").write_text(json.dumps(meta), encoding="utf-8")
    row = {"provider": "a", "domain": "shop.example", "idx": 0, "url": url, "secs": 3.0, "status": 200}
    row |= {"verdict": "blocked", "reason": "block page", "body": "bodies/a/shop.example/000.html.gz"}
    (tmp_path / "calls.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    assert load_calls(tmp_path) == [Call("a", "shop.example", 0, 200, 3.0, Verdict.BLOCKED, "block page")]


def test_a_gone_page_wrapped_in_the_providers_200_is_not_a_success(tmp_path: Path) -> None:
    url = "https://shop.example/p/123456"
    meta = {"seed": "s", "started": "now", "providers": {"a": "fake"}, "pages": {"shop.example": [{"url": url}]}}
    (tmp_path / "run.json").write_text(json.dumps(meta), encoding="utf-8")
    body = f"<html><head><title>Item 123456 no longer listed</title></head><body>{url} {'x' * 4000}</body></html>"
    path = tmp_path / "bodies" / "a" / "shop.example" / "000.html.gz"
    path.parent.mkdir(parents=True)
    path.write_bytes(gzip.compress(body.encode()))
    row = {"provider": "a", "domain": "shop.example", "idx": 0, "url": url, "secs": 3.0, "status": 200}
    row |= {"origin_status": 410, "verdict": "ok", "reason": "", "body": "bodies/a/shop.example/000.html.gz"}
    (tmp_path / "calls.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    assert load_calls(tmp_path) == [Call("a", "shop.example", 0, 410, 3.0, ERR, "status 410")]


def write_run(run_dir: Path, url: str, body: str | None, recorded: str) -> None:
    meta = {"seed": "s", "started": "2026-12-18T13:35:19+00:00", "providers": {"a": "fake"}}
    meta |= {"pages": {"shop.example": [{"url": url}]}}
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "run.json").write_text(json.dumps(meta), encoding="utf-8")
    body_path = "bodies/a/shop.example/000.html.gz"
    row = {"provider": "a", "domain": "shop.example", "idx": 0, "url": url, "secs": 3.0, "status": 200}
    row |= {"verdict": recorded, "reason": "old reason", "body": body_path}
    (run_dir / "calls.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    if body is not None:
        path = run_dir / body_path
        path.parent.mkdir(parents=True)
        path.write_bytes(gzip.compress(body.encode()))


def test_a_published_run_carries_the_current_verdicts_and_no_bodies(tmp_path: Path) -> None:
    url = "https://shop.example/p/123456"
    page = f"<html><head><title>Item 123456</title></head><body>{url} {'x' * 4000}</body></html>"
    write_run(tmp_path / "run", url, page, recorded="blocked")
    out = tmp_path / "public" / "2026-12-18"
    calls = publish(tmp_path / "run", out)
    assert calls == [Call("a", "shop.example", 0, 200, 3.0, OK, "")]
    assert sorted(p.name for p in out.iterdir()) == ["calls.jsonl", "report.md", "run.json"]
    assert json.loads((out / "calls.jsonl").read_text(encoding="utf-8"))["verdict"] == "ok"
    assert "| a | 1 | 1 | 100.0% |" in (out / "report.md").read_text(encoding="utf-8")
    assert load_calls(out) == load_calls(tmp_path / "run")


def test_a_published_run_is_not_overwritten(tmp_path: Path) -> None:
    write_run(tmp_path / "run", "https://shop.example/p/123456", None, recorded="ok")
    out = tmp_path / "public" / "2026-12-18"
    out.mkdir(parents=True)
    with pytest.raises(FileExistsError):
        publish(tmp_path / "run", out)
