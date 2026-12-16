from osb.targets import Target
from osb.validate import MIN_BYTES, Verdict, judge

PAD = "<p>" + "x" * MIN_BYTES + "</p>"
ETSY = Target("datadome", "DataDome", "www.etsy.com", ("u",), id_pattern=r"/listing/(\d+)/")
LISTING = "https://www.etsy.com/listing/123456/mug"


def page(title: str, body: str = "") -> bytes:
    return f"<html><head><title>{title}</title></head><body>{body}{PAD}</body></html>".encode()


def test_real_page_with_the_url_id_passes() -> None:
    assert judge(ETSY, LISTING, 200, page("Mug", '<a href="/listing/123456/">'))[0] is Verdict.OK


def test_page_without_the_url_id_is_the_wrong_page() -> None:
    verdict, reason = judge(ETSY, LISTING, 200, page("Mug", "listing 999"))
    assert verdict is Verdict.WRONG_PAGE
    assert "123456" in reason


def test_challenge_page_is_blocked_even_when_large() -> None:
    assert judge(ETSY, LISTING, 200, page("Just a moment...", "123456"))[0] is Verdict.BLOCKED


def test_small_body_is_blocked() -> None:
    assert judge(ETSY, LISTING, 200, b"<title>Mug</title>123456")[0] is Verdict.BLOCKED


def test_provider_failure_and_missing_answer() -> None:
    assert judge(ETSY, LISTING, 502, page("Mug", "123456")) == (Verdict.PROVIDER_ERROR, "status 502")
    assert judge(ETSY, LISTING, None, b"") == (Verdict.PROVIDER_ERROR, "no response")
    assert judge(ETSY, LISTING, 200, b"") == (Verdict.PROVIDER_ERROR, "empty body")


def test_rejected_title_prefix_is_a_login_wall() -> None:
    target = Target("cf", "Cloudflare", "example.com", ("u",), id_pattern=r"EI_IE(\d+)", reject_title_prefix="log in")
    url = "https://example.com/EI_IE42.htm"
    assert judge(target, url, 200, page("Log In | Example", "EI_IE42"))[0] is Verdict.WRONG_PAGE


def test_title_and_text_markers() -> None:
    by_title = Target("t", "X", "example.com", ("u",), title_contains="cars for sale")
    by_text = Target("t", "X", "example.com", ("u",), text_contains="find a store")
    assert judge(by_title, "u", 200, page("Used Cars For Sale"))[0] is Verdict.OK
    assert judge(by_title, "u", 200, page("Home"))[0] is Verdict.WRONG_PAGE
    assert judge(by_text, "u", 200, page("Home", "<h1>Find a Store</h1>"))[0] is Verdict.OK
    assert judge(by_text, "u", 200, page("Home", "<script>find a store</script>"))[0] is Verdict.WRONG_PAGE
