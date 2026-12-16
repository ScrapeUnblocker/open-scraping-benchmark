"""The URL file: parsing, grouping by site, URL markers, and a fair, repeatable sample."""

import pytest

from osb.targets import Page, Target, item_id, parse_url_file, sample_pages, site_of, url_marker

FILE = """
# comment
https://www.shop-example.com/p/123456
https://shop-example.com/p/234567    Blue Mug
https://m.shop-example.com/p/345678
https://other.example.co.uk/item/ABC123

https://www.shop-example.com/p/123456
"""


def test_file_groups_by_site_keeps_order_and_expected_text() -> None:
    targets = parse_url_file(FILE)
    assert [t.domain for t in targets] == ["shop-example.com", "example.co.uk"]
    assert targets[0].pages == (
        Page("https://www.shop-example.com/p/123456"),
        Page("https://shop-example.com/p/234567", "Blue Mug"),
        Page("https://m.shop-example.com/p/345678"),
    )


def test_a_line_that_is_not_a_url_is_refused() -> None:
    with pytest.raises(ValueError, match="line 1"):
        parse_url_file("shop.example/p/1\n")


@pytest.mark.parametrize(
    ("url", "marker"),
    [
        ("https://www.etsy.com/listing/4576351772/wall-calendar", "4576351772"),
        ("https://www.adidas.com/us/country-ii-shoes/JR8798.html", "jr8798"),
        ("https://www.amazon.com/Echo-Dot/dp/B0CX23V2ZK/ref=sr_1_1", "b0cx23v2zk"),
        ("https://suchen.mobile.de/fahrzeuge/details.html?id=412345678", "412345678"),
        ("https://www.otomoto.pl/oferta/honda-hornet-sp-4400km-raty-ID6IdJFe.html", "id6idjfe"),
        ("https://www.olx.ro/d/oferta/apartament-2-camere-IDkUuIf.html", "idkuuif"),
        ("https://www.shop.example/sell/?utm_campaign=carousel-2026-sep-ab12cd", "sell"),
        ("https://distiller.com/spirits/new-riff-bourbon", "new-riff-bourbon"),
        ("https://www.shop.example/", None),
        ("https://www.shop.example/de", None),
    ],
)
def test_url_marker(url: str, marker: str | None) -> None:
    assert url_marker(url) == marker


def test_item_id_ignores_years_and_short_codes() -> None:
    assert item_id("/news/2026/12/fire") is None
    assert item_id("/s40-pro") is None


@pytest.mark.parametrize("token", ["4400km", "dec2026", "2026dec", "150hp", "256gb"])
def test_dates_and_measures_are_not_ids(token: str) -> None:
    assert item_id(f"/offer/honda-hornet-{token}-raty") is None


def test_a_listing_with_mileage_in_its_slug_is_known_by_its_code() -> None:
    url = "https://www.otomoto.pl/motocykle/oferta/honda-hornet-4400km-raty-ID6HGx3d.html"
    assert url_marker(url) == "id6hgx3d"


def test_site_of_uses_the_registrable_domain() -> None:
    assert site_of("https://jp.shop.example.co.uk/x") == "example.co.uk"
    assert site_of("https://www.etsy.com/x") == "etsy.com"


def test_sample_is_repeatable_fresh_per_seed_and_extends() -> None:
    target = Target("shop.example", tuple(Page(f"https://shop.example/p/{n:06d}") for n in range(50)))
    assert sample_pages(target, 10, "2026-12-16") == sample_pages(target, 10, "2026-12-16")
    assert sample_pages(target, 10, "2026-12-16") != sample_pages(target, 10, "2026-12-17")
    assert sample_pages(target, 25, "s")[:10] == sample_pages(target, 10, "s")
    assert len(sample_pages(target, None, "s")) == 50


def test_an_id_prefixed_word_is_not_a_code() -> None:
    assert item_id("/guides/IDentity-check") is None
    assert item_id("/guides/IDLEWILD-park") is None
