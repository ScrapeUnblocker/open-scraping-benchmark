"""Report totals: gone pages are left out for everyone, other failures count; a run without bodies still scores."""

import gzip
import json
from pathlib import Path

from osb.report import Call, gone_pages, load_calls, render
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
