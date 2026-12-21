"""Building a URL file: item pages from sitemaps first, then home pages, a web search and category pages."""

import asyncio
import random
from collections.abc import Mapping

import httpx

from osb.providers import Fetched, Provider
from osb.urls import (
    Reader,
    Site,
    SiteUrls,
    collect,
    detail_score,
    is_candidate,
    most_common_shape,
    normalize,
    parse_sites,
    render_file,
    sitemap_score,
    tidy_queries,
)

SITE = "https://shop-example.com"
ITEMS = [f"{SITE}/p/{n:06d}" for n in range(1, 31)]


def urlset(urls: list[str]) -> str:
    return "<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>"


def index(urls: list[str]) -> str:
    return "<sitemapindex>" + "".join(f"<sitemap><loc>{u}</loc></sitemap>" for u in urls) + "</sitemapindex>"


def anchors(urls: list[str]) -> str:
    return "".join(f'<a href="{u}">x</a>' for u in urls)


Routes = dict[str, tuple[int, str]]


def site(
    routes: Routes,
    via: Provider | None = None,
    count: int = 10,
    searcher: Provider | None = None,
    terms: str = "",
    start: str = "",
) -> SiteUrls:
    def handler(request: httpx.Request) -> httpx.Response:
        status, body = routes.get(str(request.url), (404, "not found"))
        return httpx.Response(status, text=body)

    async def go() -> SiteUrls:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            reader = Reader(client, via, {}, searcher)
            return await collect(reader, Site("shop-example.com", terms, start), count, random.Random("seed"))

    return asyncio.run(go())


def test_item_sitemap_is_chosen_over_category_sitemap() -> None:
    routes: Routes = {
        f"{SITE}/robots.txt": (200, f"User-agent: *\nSitemap: {SITE}/sitemap-index.xml\n"),
        f"{SITE}/sitemap-index.xml": (200, index([f"{SITE}/sitemap-categories.xml", f"{SITE}/sitemap-products.xml"])),
        f"{SITE}/sitemap-categories.xml": (200, urlset([f"{SITE}/c/toys", f"{SITE}/c/games"])),
        f"{SITE}/sitemap-products.xml": (200, urlset(ITEMS)),
    }
    result = site(routes)
    assert len(result.urls) == 10
    assert set(result.urls) <= set(ITEMS)
    assert result.source.startswith(f"sitemap {SITE}/sitemap-products.xml")


def test_home_and_category_pages_fill_in_without_a_sitemap() -> None:
    routes: Routes = {
        f"{SITE}/": (200, anchors([f"{SITE}/c/toys", f"{SITE}/login", "https://help.shop-example.com/a/123456"])),
        f"{SITE}/c/toys": (200, anchors(ITEMS[:12])),
    }
    result = site(routes)
    assert set(result.urls) <= set(ITEMS[:12])
    assert len(result.urls) == 10
    assert "category pages" in result.source


def test_provider_reads_only_what_the_site_refuses() -> None:
    asked: list[str] = []

    async def fetch(_client: httpx.AsyncClient, url: str, _env: Mapping[str, str]) -> Fetched:
        asked.append(url)
        return Fetched(200, urlset(ITEMS).encode())

    via = Provider("via", "Via", (), "fake", "https://example.com", fetch)
    routes: Routes = {
        f"{SITE}/robots.txt": (200, f"Sitemap: {SITE}/blocked.xml\n"),
        f"{SITE}/blocked.xml": (403, "<html>Access denied</html>"),
    }
    result = site(routes, via)
    assert asked == [f"{SITE}/blocked.xml"]
    assert len(result.urls) == 10


def test_a_host_that_leaves_a_request_unanswered_is_read_through_the_provider_after_that() -> None:
    direct: list[str] = []
    through: list[str] = []
    sitemaps = [f"{SITE}/sitemap-{n}.xml" for n in range(3)]

    def handler(request: httpx.Request) -> httpx.Response:
        direct.append(str(request.url))
        raise httpx.ReadTimeout("no answer", request=request)

    async def fetch(_client: httpx.AsyncClient, url: str, _env: Mapping[str, str]) -> Fetched:
        through.append(url)
        if url.endswith("/robots.txt"):
            return Fetched(200, "".join(f"Sitemap: {u}\n" for u in sitemaps).encode())
        return Fetched(200, urlset(ITEMS[:4]).encode())

    async def go() -> SiteUrls:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            reader = Reader(client, Provider("via", "Via", (), "fake", "https://example.com", fetch), {})
            return await collect(reader, Site("shop-example.com", "", ""), 10, random.Random("seed"))

    result = asyncio.run(go())
    assert direct == [f"{SITE}/robots.txt"]
    assert through[:4] == [f"{SITE}/robots.txt", *sitemaps]
    assert len(result.urls) == 4


def searching(results: list[str], asked: list[str]) -> Provider:
    async def fetch(_client: httpx.AsyncClient, _url: str, _env: Mapping[str, str]) -> Fetched:
        raise AssertionError("the searcher only searches here")

    async def search(_client: httpx.AsyncClient, query: str, _pages: int, _env: Mapping[str, str]) -> list[str]:
        asked.append(query)
        return results

    return Provider("search", "Search", (), "fake", "https://example.com", fetch, search)


def test_search_fills_in_a_site_without_item_pages_of_its_own() -> None:
    asked: list[str] = []
    found = [f"{SITE}/", f"{SITE}/c/toys", "https://other.com/p/123456", *ITEMS[:12]]
    routes: Routes = {f"{SITE}/": (200, anchors([f"{SITE}/c/toys"]))}
    result = site(routes, searcher=searching(found, asked), terms="inurl:p")
    assert asked == ["site:shop-example.com inurl:p"]
    assert len(result.urls) == 10
    assert set(result.urls) <= set(ITEMS[:12])
    assert result.source.endswith('search "site:shop-example.com inurl:p"')


def test_a_site_with_search_words_is_searched_before_its_sitemaps() -> None:
    asked: list[str] = []
    found = [f"{SITE}/lot/{n:08d}" for n in range(1, 13)]
    routes: Routes = {f"{SITE}/sitemap.xml": (200, urlset(ITEMS))}
    result = site(routes, searcher=searching(found, asked), terms="site:shop-example.com/lot")
    assert asked == ["site:shop-example.com/lot"]
    assert set(result.urls) <= set(found)


def test_no_search_when_the_site_gives_enough_item_pages() -> None:
    asked: list[str] = []
    routes: Routes = {f"{SITE}/sitemap.xml": (200, urlset(ITEMS))}
    assert len(site(routes, searcher=searching(ITEMS, asked)).urls) == 10
    assert asked == []


def test_a_site_with_only_list_pages_gives_no_pages() -> None:
    routes: Routes = {f"{SITE}/": (200, anchors([f"{SITE}/c/toys", f"{SITE}/search?q=lego", f"{SITE}/blog/winter"]))}
    assert site(routes).urls == []


def test_nothing_readable_gives_an_empty_site() -> None:
    assert site({}) == SiteUrls("shop-example.com", [], "nothing")


def test_item_urls_drop_tracking_queries_and_score_above_lists() -> None:
    assert normalize(f"{SITE}/listing/4576351772/mug?click_key=abc#reviews") == f"{SITE}/listing/4576351772/mug"
    assert normalize(f"{SITE}/details.html?id=412345678") == f"{SITE}/details.html?id=412345678"
    assert not is_candidate(f"{SITE}/offer/546319655969.html&scm=1007.45324&pvid=7ce7", "shop-example.com")
    assert detail_score(f"{SITE}/p/123456") > detail_score(f"{SITE}/search?q=toys")


def test_a_parameter_repeating_the_item_id_stays() -> None:
    item = "https://www.bestbuy.com/site/polaroid-one600-classic-instant-camera/6655014.p"
    assert normalize(f"{item}?skuId=6655014&intl=nosplash") == f"{item}?skuId=6655014"
    assert tidy_queries([f"{item}?skuId=6655014", f"{SITE}/p/123456?ref=x"], 10) == [
        f"{item}?skuId=6655014",
        f"{SITE}/p/123456",
    ]


def test_sites_file_and_rendered_url_file() -> None:
    text = "# top sites\nshop-example.com\nhttps://www.other.com/x  # note\nads.example.co.uk  inurl:details  \n"
    assert parse_sites(text + "shop-example.com inurl:p\n") == [
        Site("shop-example.com"),
        Site("www.other.com", "", "https://www.other.com/x"),
        Site("ads.example.co.uk", "inurl:details"),
    ]
    assert Site("ads.example.co.uk", "inurl:details").query == "site:ads.example.co.uk inurl:details"
    text = render_file([SiteUrls("shop-example.com", ITEMS[:2], "sitemap x")], 10)
    assert "# shop-example.com: 2 from sitemap x" in text
    assert ITEMS[0] in text.splitlines()


def test_location_and_search_sitemaps_are_not_read_for_pages() -> None:
    towns = [f"{SITE}/livada_{n}/" for n in range(92700, 92720)]
    routes: Routes = {
        f"{SITE}/robots.txt": (200, f"Sitemap: {SITE}/sitemap.xml\n"),
        f"{SITE}/sitemap.xml": (200, index([f"{SITE}/sitemap-locations.xml", f"{SITE}/sitemap_busca_0.xml"])),
        f"{SITE}/sitemap-locations.xml": (200, urlset(towns)),
        f"{SITE}/sitemap_busca_0.xml": (200, urlset(towns)),
    }
    assert site(routes).urls == []
    assert sitemap_score(f"{SITE}/sitemap/site/business_centers_0.xml.gz") < sitemap_score(
        f"{SITE}/sitemap/site/item_akvarium_92_0.xml.gz"
    )


def test_pages_of_another_shape_such_as_a_dealer_are_left_out() -> None:
    cars = [f"{SITE}/toyota/rav4/hybrid-{n}/details.html" for n in range(44222500, 44222510)]
    dealer = f"{SITE}/aanbieder/mulders-nijmegen-13267/details.html"
    routes: Routes = {f"{SITE}/": (200, anchors([dealer, *cars]))}
    assert sorted(site(routes).urls) == sorted(cars)
    assert most_common_shape([dealer, *cars[:3]], 3) == cars[:3]
    assert most_common_shape([dealer, *cars[:3]], 4) == [dealer, *cars[:3]]


def test_a_word_excluded_from_the_search_is_left_out_everywhere() -> None:
    cars = [f"{SITE}/toyota/rav4/hybrid-{n}/details.html" for n in range(44222500, 44222503)]
    dealers = [f"{SITE}/aanbieder/dealer-{n}/details.html" for n in range(13260, 13272)]
    routes: Routes = {f"{SITE}/": (200, anchors([*dealers, *cars]))}
    assert sorted(site(routes, terms="inurl:details -inurl:aanbieder").urls) == sorted(cars)
    assert Site("a.example", "-inurl:Dealer inurl:x -inurl:seller").excluded == ("dealer", "seller")


def test_a_word_required_in_the_search_is_required_everywhere() -> None:
    cars = [f"{SITE}/vehicledetail/{n}/" for n in range(744222500, 744222504)]
    articles = [f"{SITE}/articles/best-suvs-under-{n}" for n in range(20000, 32000, 1000)]
    routes: Routes = {f"{SITE}/": (200, anchors([*articles, *cars]))}
    assert sorted(site(routes, terms="inurl:vehicledetail").urls) == sorted(cars)
    assert Site("a.example", 'inurl:"/dp/" -inurl:clp inurl:X').required == ("/dp/", "x")


def test_robots_sitemaps_are_read_best_first() -> None:
    lists = [f"{SITE}/iad/marktplatz/google/pixel-{n}" for n in range(5014400, 5014700)]
    routes: Routes = {
        f"{SITE}/robots.txt": (200, f"Sitemap: {SITE}/sitemap-marktplatz.xml\nSitemap: {SITE}/sitemap-detail.xml\n"),
        f"{SITE}/sitemap-marktplatz.xml": (200, urlset(lists)),
        f"{SITE}/sitemap-detail.xml": (200, urlset(ITEMS)),
    }
    assert set(site(routes).urls) <= set(ITEMS)


def test_a_start_page_gives_item_links_when_no_sitemap_or_search_does() -> None:
    cars = [f"{SITE}/car/{n}" for n in range(28117300, 28117312)]
    routes: Routes = {f"{SITE}/cars?zip=10001": (200, anchors([f"{SITE}/research", *cars]))}
    assert set(site(routes, terms="inurl:/car/", start=f"{SITE}/cars?zip=10001").urls) <= set(cars)
    assert len(site(routes, terms="inurl:/car/", start=f"{SITE}/cars?zip=10001").urls) == 10
    assert site(routes, terms="inurl:/car/").urls == []
    line = parse_sites("https://www.carmax.com/cars inurl:/car/\nwww.cars.com\nhttps://www.zillow.com/\n")
    assert [(s.domain, s.start) for s in line] == [
        ("www.carmax.com", "https://www.carmax.com/cars"),
        ("www.cars.com", ""),
        ("www.zillow.com", ""),
    ]


def test_tracking_parameters_are_dropped_from_page_urls() -> None:
    url = "https://www.booking.com/hotel/at/valluga.html?aid=304142&label=mkt123&lang=de&utm_source=x#map"
    assert normalize(url) == "https://www.booking.com/hotel/at/valluga.html?lang=de"


def test_item_links_held_only_in_embedded_json_are_found() -> None:
    paths = [f"/angebote/vw-passat-diesel-{n}" for n in range(44222500, 44222512)]
    data = ",".join(f'{{"price":1,"url":"{path}"}}' for path in paths[:6])
    data += "," + ",".join(f'{{"url":"{SITE}{path}"}}'.replace("/", "\\/") for path in paths[6:])
    page = f'<a href="/lst/vw">VW</a><script id="__NEXT_DATA__">{{"listings":[{data}]}}</script>'
    found = site({f"{SITE}/lst": (200, page)}, terms="inurl:/angebote/", start=f"{SITE}/lst").urls
    assert len(found) == 10
    assert set(found) <= {SITE + path for path in paths}


def test_a_start_page_without_item_links_is_read_through_the_provider() -> None:
    homes = [f"{SITE}/detail/koop/amsterdam/huis-{n}/" for n in range(44617100, 44617112)]
    start = f"{SITE}/zoeken/koop?area=amsterdam"
    routes: Routes = {start: (200, '<a href="/login">Log in</a> Je bent bijna op de pagina die je zoekt')}

    async def through(_client: httpx.AsyncClient, url: str, _env: Mapping[str, str]) -> Fetched:
        return Fetched(200, anchors(homes).encode()) if url == start else Fetched(404, b"not found")

    via = Provider("via", "Via", (), "fake", "https://example.com", through)
    found = site(routes, via=via, terms="inurl:/detail/", start=start).urls
    assert len(found) == 10
    assert set(found) <= set(homes)


def test_a_query_that_only_carries_search_context_is_dropped() -> None:
    hotels = [f"{SITE}/hotel/fr/{name}.html" for name in ("sully-paris", "au-fleuri", "lou-suites", "duminy")]
    found = [f"{url}?group_adults=2&srepoch={1734445812 + n}" for n, url in enumerate([*hotels, hotels[0]])]
    assert tidy_queries(found, 10) == [*hotels, hotels[0]]
    linked_thrice = [f"{url}?hpos={n}&srepoch={1734445812 + n}" for n, url in enumerate(hotels * 3)]
    assert tidy_queries(linked_thrice, 4) == hotels * 3
    routes: Routes = {f"{SITE}/": (200, anchors(found))}
    assert sorted(site(routes, count=5, terms="inurl:/hotel/").urls) == sorted(hotels)


def test_a_query_that_names_the_page_keeps_only_its_id() -> None:
    ids = [f"{n:016x}" for n in range(0x88D6993D45B2FF80, 0x88D6993D45B2FF85)]
    found = [f"{SITE}/viewjob?jk={jk}&from=vjs&lang=en" for jk in ids]
    found[0] += "&ad=-6NYlbfk&tk=1k9"
    assert tidy_queries(found, 10) == [f"{SITE}/viewjob?jk={jk}" for jk in ids]
    cars = [f"{SITE}/fahrzeuge/details.html?lang=en&id={n}&searchId=41c1cb68" for n in range(437487190, 437487193)]
    assert tidy_queries(cars, 10) == [f"{SITE}/fahrzeuge/details.html?id={n}" for n in range(437487190, 437487193)]


def test_made_up_example_ids_are_left_out() -> None:
    real = [f"{SITE}/viewjob?jk=88d6993d45b2ff{n:02x}" for n in range(12)]
    made_up = [f"{SITE}/viewjob?jk={jk}" for jk in ("abcdef0123456789", "a1b2c3d4e5f67890", "0f1e2d3c4b5a6978")]
    routes: Routes = {f"{SITE}/": (200, anchors([*made_up, *real]))}
    assert set(site(routes, terms="inurl:/viewjob").urls) <= set(real)
    assert not any(is_candidate(url, "shop-example.com") for url in made_up)


def test_an_http_link_is_kept_as_https() -> None:
    assert normalize("http://www.indeed.com/viewjob?jk=6ac9410252900edf") == (
        "https://www.indeed.com/viewjob?jk=6ac9410252900edf"
    )


def test_a_start_page_is_used_when_its_links_spell_the_inurl_word_in_another_case() -> None:
    hotels = [f"{SITE}/Hotel_Review-g60763-d{n}-Reviews-Hotel.html" for n in range(10679070, 10679082)]
    start = f"{SITE}/Hotels-g60763-New_York_City.html"
    found = site({start: (200, anchors(hotels))}, terms="inurl:Hotel_Review", start=start).urls
    assert len(found) == 10
    assert set(found) <= set(hotels)
