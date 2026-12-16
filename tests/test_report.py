"""Report totals: pages gone from their site are left out for everyone, other failures count."""

from osb.report import Call, gone_pages, render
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


def test_a_page_the_site_replaced_with_a_listing_is_gone_unless_someone_got_it() -> None:
    calls = [call("a", 0, 200, MOVED), call("a", 1, 200, MOVED), call("b", 1, 200, OK)]
    assert gone_pages(calls) == {("shop.example", 0)}
