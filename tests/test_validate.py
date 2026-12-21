from osb.targets import Page
from osb.validate import MIN_BYTES, Verdict, judge

PAD = "<p>" + "x" * MIN_BYTES + "</p>"
LISTING = Page("https://www.etsy.com/listing/123456/mug")


def page(title: str, body: str = "") -> bytes:
    return f"<html><head><title>{title}</title></head><body>{body}{PAD}</body></html>".encode()


def test_real_page_with_the_url_id_passes() -> None:
    assert judge(LISTING, 200, page("Mug", '<link rel="canonical" href="/listing/123456/">'))[0] is Verdict.OK


def test_page_without_the_url_id_is_the_wrong_page() -> None:
    verdict, reason = judge(LISTING, 200, page("Mug", "listing 999"))
    assert verdict is Verdict.WRONG_PAGE
    assert "123456" in reason


def test_challenge_page_is_blocked_even_when_large() -> None:
    assert judge(LISTING, 200, page("Just a moment...", "123456"))[0] is Verdict.BLOCKED


def test_access_blocked_title_is_blocked() -> None:
    assert judge(LISTING, 200, page("Access blocked | Shop", "123456"))[0] is Verdict.BLOCKED


def test_an_access_blocked_heading_under_a_plain_title_is_blocked() -> None:
    body = "<h1>Access blocked</h1><p>Your access to bol has been blocked. 123456</p>"
    assert judge(LISTING, 200, page("bol", body))[0] is Verdict.BLOCKED


def test_the_ip_and_dutch_variants_of_that_block_page_are_blocked() -> None:
    ip = "<h1>IP address 192.0.2.1 is blocked</h1><p>Your access to bol has been temporarily blocked. 123456</p>"
    dutch = "<h1>Toegang geblokkeerd</h1><p>Je toegang tot bol is geblokkeerd. 123456</p>"
    assert judge(LISTING, 200, page("bol", ip))[0] is Verdict.BLOCKED
    assert judge(LISTING, 200, page("bol", dutch))[0] is Verdict.BLOCKED


def test_the_french_variant_of_that_block_page_is_blocked() -> None:
    french = "<h1>Accès bloqué</h1><p>Votre accès à bol a été bloqué. Voici quelques causes possibles. 123456</p>"
    assert judge(LISTING, 200, page("bol", french))[0] is Verdict.BLOCKED


def test_small_body_is_blocked() -> None:
    assert judge(LISTING, 200, b"<title>Mug</title>123456")[0] is Verdict.BLOCKED


def test_provider_failure_and_missing_answer() -> None:
    assert judge(LISTING, 502, page("Mug", "123456")) == (Verdict.PROVIDER_ERROR, "status 502")
    assert judge(LISTING, None, b"") == (Verdict.PROVIDER_ERROR, "no response")
    assert judge(LISTING, 200, b"") == (Verdict.PROVIDER_ERROR, "empty body")


def test_login_wall_is_the_wrong_page() -> None:
    assert judge(LISTING, 200, page("Sign in | Etsy", "123456"))[0] is Verdict.WRONG_PAGE


def test_expected_text_from_the_file_wins_over_the_url_marker() -> None:
    expected = Page("https://shop.example/", "Blue Mug")
    assert judge(expected, 200, page("Shop", "<h1>blue mug</h1>"))[0] is Verdict.OK
    assert judge(expected, 200, page("Shop", "<h1>red mug</h1>"))[0] is Verdict.WRONG_PAGE


def test_home_page_without_a_marker_needs_only_a_real_page() -> None:
    assert judge(Page("https://shop.example/"), 200, page("Shop"))[0] is Verdict.OK


def test_slug_marker_matches_percent_encoded_links() -> None:
    slug = Page("https://shop.example/a/žalias-auto")
    assert judge(slug, 200, page("Auto", '<a href="/a/%C5%BEalias-auto">'))[0] is Verdict.OK


def test_a_sold_item_shown_as_a_listing_has_moved() -> None:
    sold = Page("https://dealer.example/inventory/Used-2025-Toyota-Tacoma-3TMLB5JN3SM118073-2890")
    listing = page("Inventory", '<link href="/inventory?filters=%7B%22make%22%7D" rel="canonical">')
    verdict, reason = judge(sold, 200, listing)
    assert verdict is Verdict.MOVED
    assert "https://dealer.example/inventory?filters=" in reason


def test_missing_text_on_the_page_itself_is_still_the_wrong_page() -> None:
    wanted = Page("https://shop.example/gifts/blue-mug", "Blue Mug")
    same_place = page("Gifts", '<meta property="og:url" content="https://shop.example/gifts/blue-mug/">')
    assert judge(wanted, 200, same_place)[0] is Verdict.WRONG_PAGE
    assert judge(wanted, 200, page("Gifts"))[0] is Verdict.WRONG_PAGE


def test_a_russian_security_check_is_blocked() -> None:
    assert judge(LISTING, 200, page("Доступ ограничен: проверка безопасности", "123456"))[0] is Verdict.BLOCKED


def test_an_id_only_inside_encoded_copies_of_the_address_is_the_wrong_page() -> None:
    once = "https%3A%2F%2Fwww.etsy.com%2Flisting%2F123456%2Fmug"
    twice = once.replace("%", "%25")
    gate = (
        f'<a href="/account-verification?go={twice}">Log in</a><iframe src="https://ads.example/p?u={once}"></iframe>'
    )
    assert judge(LISTING, 200, page("Shop", gate))[0] is Verdict.WRONG_PAGE
    assert judge(LISTING, 200, page("Mug", gate + '<link rel="canonical" href="/listing/123456/">'))[0] is Verdict.OK


def test_aliexpress_internal_id_is_the_same_item() -> None:
    item = Page("https://www.aliexpress.com/item/1005001437426372.html")
    internal = '<link rel="canonical" href="https://www.aliexpress.com/item/3256801251111620.html">'
    assert judge(item, 200, page("Speaker", internal))[0] is Verdict.OK
    other = internal.replace("3256801251111620", "3256801251111621")
    assert judge(item, 200, page("Speaker", other))[0] is Verdict.MOVED


def test_mercado_libre_bot_pages_are_blocked() -> None:
    item = Page("https://articulo.mercadolibre.com.mx/MLM-3367946449-mini-altavoz-_JM")
    canonical = f'<link rel="canonical" href="{item.url}">'
    wall = "<p>¡Hola! Para continuar, ingresa a tu cuenta</p>"
    captcha = "<p>Estamos haciendo una revisión de seguridad</p><p>Solo toma unos segundos.</p>"
    landing = '<h1>Mini Altavoz</h1><script type="module">const challengeLoadTime=Date.now()</script>'
    for body in (wall, captcha, landing):
        assert judge(item, 200, page("Mercado Libre", canonical + body))[0] is Verdict.BLOCKED
    assert judge(item, 200, page("Mini Altavoz", canonical + "<h1>Mini Altavoz</h1>"))[0] is Verdict.OK
