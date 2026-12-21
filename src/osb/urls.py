"""Build a fresh URL file for a list of sites: item pages from each site's sitemaps, its home page links,
a listing page named in the sites file, else a web search.

Robots.txt, sitemaps and home pages are read directly first. A site that refuses that can be read through
one of the providers (`--via`); which pages end up in the file does not depend on that provider, only on the
site's own sitemaps and links. When those give too few item pages, a provider's web search (`--search`) finds
the site's pages that a search engine has indexed.
"""

from __future__ import annotations

import asyncio
import gzip
import html
import logging
import random
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

import httpx

from osb.providers import Provider
from osb.targets import item_id, query_id, registrable, url_marker

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
)
DIRECT_TIMEOUT_SECONDS = 30.0
PROVIDER_TIMEOUT_SECONDS = 180.0
"""As long as a benchmark call may take: a provider rendering a hard page can need a minute or more."""
MAX_LIST_PAGES = 3
"""Category pages read from the home page when sitemaps and the home page give too few item pages."""
MAX_SITEMAP_READS = 10
"""Sitemaps read per site before falling back to the home page."""
SEARCH_PAGES = 3
"""Result pages read per web search."""
CANDIDATES_ENOUGH = 200
SITE_CONCURRENCY = 6
TRACKING_PARAMS = frozenset({"aid", "label", "srsltid", "gclid", "fbclid", "msclkid", "ref", "affiliate"})
DETAIL = 2
"""detail_score at or above which a URL looks like one item's page (product, listing, article)."""
ITEM_PATH_HINTS = ("/p/", "/dp/", "/ip/", "/pdp/", "/item", "/product", "/listing", "/offer", "/detail")
LIST_PATH_HINTS = ("search", "categor", "/c/", "/s/", "brand", "filter", "/tag")
SITEMAP_GOOD = ("product", "listing", "item", "offer", "detail", "advert", "vehicle", "vip", "pdp", "ads", "article")
SITEMAP_BAD = (
    "categor", "kategor", "search", "brand", "srp", "serp", "busca", "location", "static", "tag", "liste", "make",
    "image", "profile", "seller", "dealer", "b2b",
)  # fmt: skip
"""Words in a sitemap's name that say it lists searches, places or sellers. Such a sitemap is not read for pages,
even when its pages carry ids (`/livada_92783/` is a town)."""
SKIP_PATH_WORDS = (
    "login",
    "signin",
    "sign-in",
    "signup",
    "register",
    "account",
    "cart",
    "basket",
    "checkout",
    "privacy",
)
HEX_RUN = re.compile(r"[0-9a-f]{16}", re.IGNORECASE)
SESSION_QUERY = re.compile(r"(^|&)(sess|session|sid|token|jsessionid)[a-z_]*=", re.IGNORECASE)
"""Pages addressed by a session are one visitor's, not a page anyone can fetch later."""
SKIP_EXTENSIONS = (
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico", ".pdf", ".xml", ".gz", ".zip", ".css", ".js", ".json",
    ".txt", ".webmanifest",
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class Site:
    domain: str
    terms: str = ""
    """Words added to the `site:` web search, e.g. `inurl:details` to reach the site's item pages. Words with their
    own `site:` (e.g. `site:example.com/lot`) are the whole query. A site with words is searched first.
    The words also filter pages found anywhere, search or not: with `inurl:<word>` a page is kept only if its URL
    holds every such word (better fewer pages than articles in their place), and `-inurl:<word>` leaves out a page
    whose URL holds the word (a dealer's own page)."""
    start: str = ""
    """A listing page of the site to take item links from, for sites whose item pages are in no sitemap and no
    search index; given as the site's line in the sites file instead of the bare domain."""

    @property
    def query(self) -> str:
        return self.terms if "site:" in self.terms else f"site:{self.domain} {self.terms}".strip()

    @property
    def excluded(self) -> tuple[str, ...]:
        return tuple(word.strip('"').lower() for word in re.findall(r"(?:^|\s)-inurl:(\S+)", self.terms))

    @property
    def required(self) -> tuple[str, ...]:
        return tuple(word.strip('"').lower() for word in re.findall(r"(?:^|\s)inurl:(\S+)", self.terms))

    def keeps(self, url: str) -> bool:
        lowered = url.lower()
        return all(word in lowered for word in self.required) and not any(word in lowered for word in self.excluded)


@dataclass(slots=True)
class SiteUrls:
    domain: str
    urls: list[str] = field(default_factory=list)
    source: str = "nothing"


class Reader:
    """Reads a URL as text: directly, then through the `via` provider when the site refuses. Searches through
    the `searcher` provider. A host that once left a direct request unanswered is read only through the provider
    afterwards, so a site that drops our requests costs one timeout, not one per sitemap."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        via: Provider | None,
        env: Mapping[str, str],
        searcher: Provider | None = None,
    ) -> None:
        self.client = client
        self.via = via
        self.env = env
        self.searcher = searcher
        self.unanswered: set[str] = set()

    async def search(self, query: str) -> list[str]:
        """Result URLs of a web search through the `searcher` provider; none without one."""
        if self.searcher is None or self.searcher.search is None:
            return []
        try:
            return await self.searcher.search(self.client, query, SEARCH_PAGES, self.env)
        except httpx.HTTPError:
            return []

    async def read(self, url: str, *, expect: str | None = None) -> str | None:
        """The text at `url`, or None. `expect` is a substring a usable answer contains (e.g. `<loc>`), in any case:
        the sites file's `inurl:` words are lower-cased, the page may hold `Hotel_Review`."""
        text = await self.direct(url)
        if text is not None and holds(text, expect):
            return text
        return await self.through_provider(url, expect=expect)

    async def through_provider(self, url: str, *, expect: str | None = None) -> str | None:
        if self.via is None:
            return None
        try:
            fetched = await self.via.fetch(self.client, url, self.env)
        except httpx.HTTPError:
            return None
        if not fetched.status or not 200 <= fetched.status < 300:
            return None
        text = decode(fetched.body)
        return text if holds(text, expect) else None

    async def direct(self, url: str) -> str | None:
        host = httpx.URL(url).host
        if host in self.unanswered:
            return None
        try:
            response = await self.client.get(
                url, headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=DIRECT_TIMEOUT_SECONDS
            )
        except httpx.TransportError:
            self.unanswered.add(host)
            return None
        except httpx.HTTPError:
            return None
        return decode(response.content) if response.is_success else None


def holds(text: str, expect: str | None) -> bool:
    return expect is None or expect.lower() in text.lower()


def decode(body: bytes) -> str:
    if body[:2] == b"\x1f\x8b":
        try:
            body = gzip.decompress(body)
        except OSError, EOFError:
            return ""
    return body.decode("utf-8", "replace")


def sitemaps_in_robots(text: str) -> list[str]:
    return [line.split(":", 1)[1].strip() for line in text.splitlines() if line.lower().startswith("sitemap:")]


def locs(xml: str) -> list[str]:
    return [html.unescape(loc.strip()) for loc in re.findall(r"<loc>\s*(.*?)\s*</loc>", xml, re.DOTALL)]


def sitemap_score(url: str) -> int:
    """How likely a child sitemap lists item pages rather than categories or searches. Below 0 it lists no items."""
    lowered = url.lower().replace("sitemap", "")  # "sitemap" itself spells "item"
    return sum(word in lowered for word in SITEMAP_GOOD) - 2 * sum(word in lowered for word in SITEMAP_BAD)


def detail_score(url: str) -> int:
    """How much a URL looks like one item's page: an id in the path, an item-like path, no search query."""
    parts = urlsplit(url)
    path = parts.path.lower()
    if item_id(parts.path) or query_id(url):
        score = 2 - 2 * any(hint in path for hint in LIST_PATH_HINTS)
    else:
        score = -2 * bool(parts.query) - 2 * any(hint in path for hint in LIST_PATH_HINTS)
    score += any(hint in path for hint in ITEM_PATH_HINTS)
    return score


def normalize(url: str) -> str:
    """An https URL without its fragment and tracking parameters; an item URL also without the rest of its query,
    which only carries tracking once the path names the item (item_query). A partner tag (`aid`, `label`) would
    credit someone for our calls.
    """
    parts = urlsplit(url)._replace(fragment="")
    if parts.scheme == "http":
        parts = parts._replace(scheme="https")
    if item_id(parts.path):
        return parts._replace(query=item_query(parts.path, parts.query)).geturl()
    kept = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not is_tracking(k)]
    return parts._replace(query=urlencode(kept)).geturl()


def item_query(path: str, query: str) -> str:
    """Only the query parameters that repeat the path's item id (`/6655014.p?skuId=6655014`): a site may serve an
    empty page without them, though the path already names the item."""
    found = item_id(path)
    return urlencode([(k, v) for k, v in parse_qsl(query, keep_blank_values=True) if found and v.lower() == found])


def tidy_queries(urls: list[str], count: int) -> list[str]:
    """The same URLs, one for one, with only the query parameters that name the page. When the paths alone name
    most of the pages, or `count` of them, the query is search context (`?hpos=3&srepoch=...`) and goes but for
    item_query, so one hotel found from two searches is one page; when pages share a path (`/viewjob?jk=...`), only
    the parameter whose value differs most between them stays (`jk`, not `from` or `lang`)."""
    parts = [urlsplit(url) for url in urls]
    paths = len({part._replace(query="") for part in parts})
    if paths * 2 > len(urls) or paths >= count:
        return [part._replace(query=item_query(part.path, part.query)).geturl() for part in parts]
    queries = [parse_qsl(part.query, keep_blank_values=True) for part in parts]
    values: dict[str, set[str]] = {}
    for query in queries:
        for key, value in query:
            values.setdefault(key, set()).add(value)
    most = max(map(len, values.values()), default=0)
    names = {key for key, seen in values.items() if len(seen) == most > 1}
    return [
        part._replace(query=urlencode([(k, v) for k, v in query if k in names])).geturl()
        for part, query in zip(parts, queries, strict=True)
    ]


def has_made_up_id(url: str) -> bool:
    """A 16-character hex id with every hex digit once (abcdef0123456789, a1b2c3d4e5f67890) is an example someone
    typed, which search engines index like any link; a random id comes out that way about once in a million."""
    return any(len(set(run.lower())) == 16 for run in HEX_RUN.findall(url))


def is_tracking(param: str) -> bool:
    return param.lower() in TRACKING_PARAMS or param.lower().startswith("utm_")


def same_site(url: str, domain: str) -> bool:
    """On the given host or the bare site, not on another subdomain such as help. or blog."""
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    return host in {domain.removeprefix("www."), registrable(domain)}


def is_candidate(url: str, domain: str) -> bool:
    """A page of the site that the content check can tell apart from other pages."""
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not same_site(url, domain):
        return False
    path = parts.path.lower()
    if path.endswith(SKIP_EXTENSIONS) or "sitemap" in path or "/." in path or "&" in path or "=" in path:
        return False
    if any(word in path for word in SKIP_PATH_WORDS) or SESSION_QUERY.search(parts.query) or has_made_up_id(url):
        return False
    return url_marker(url) is not None


def shape(url: str) -> tuple[int, str]:
    """Path depth and page extension. A site's item pages share them; its seller or store pages
    (`/aanbieder/<dealer>-13267/details.html` next to `/toyota/rav4/<car>-44222551/details.html`) do not."""
    segments = [segment for segment in urlsplit(url).path.split("/") if segment]
    last = segments[-1] if segments else ""
    return len(segments), last.rpartition(".")[2] if "." in last else ""


def most_common_shape(urls: list[str], count: int) -> list[str]:
    """The URLs of the most common shape when that shape alone fills `count`, else all of them, order kept."""
    shapes = Counter(map(shape, urls))
    if not shapes:
        return urls
    common, found = shapes.most_common(1)[0]
    return [url for url in urls if shape(url) == common] if found >= count else urls


def links(page: str, base: str) -> list[str]:
    """Links in href attributes, and in the page's embedded JSON: some listing pages (Next.js) hold their item
    links only there, as `"url":"/item/..."`."""
    hrefs = re.findall(r"""href\s*=\s*["']([^"'#]+)""", page, re.IGNORECASE)
    hrefs += [
        value.replace("\\/", "/")
        for value in re.findall(r'"(?:url|href|link)"\s*:\s*"((?:https?:)?(?:\\?/)[^"#\s]+)"', page, re.IGNORECASE)
    ]
    return [urljoin(base, html.unescape(href.strip())) for href in hrefs]


async def collect(reader: Reader, site: Site, count: int, rng: random.Random) -> SiteUrls:
    """Up to `count` item pages of the site, the most item-like first, picked at random among equals."""
    domain = site.domain
    home = f"https://{domain}/"
    candidates: dict[str, int] = {}
    sources: list[str] = []

    def add(urls: list[str], source: str) -> list[str]:
        """Adds the site's candidate pages; returns all same-site links for a further hop."""
        before = len(candidates)
        for url in map(normalize, urls):
            if url not in candidates and is_candidate(url, domain) and site.keeps(url):
                candidates[url] = detail_score(url)
        if len(candidates) > before:
            sources.append(source)
        return [url for url in urls if same_site(url, domain)]

    def items() -> int:
        return sum(score >= DETAIL for score in candidates.values())

    if site.terms:
        add(await reader.search(site.query), f'search "{site.query}"')
    robots = await reader.read(urljoin(home, "/robots.txt"), expect="")
    queue = sorted(sitemaps_in_robots(robots or ""), key=sitemap_score, reverse=True) or [urljoin(home, "/sitemap.xml")]
    reads = 0
    while queue and reads < MAX_SITEMAP_READS and items() < (count if site.terms else CANDIDATES_ENOUGH):
        sitemap = queue.pop(0)
        if sitemap_score(sitemap) < 0:
            continue
        reads += 1
        xml = await reader.read(sitemap, expect="<loc>")
        if xml is None:
            continue
        found = locs(xml)
        if "<sitemapindex" in xml:
            queue = sorted(found, key=sitemap_score, reverse=True) + queue
        else:
            add(found, f"sitemap {sitemap}")
    home_links: list[str] = []
    for label, page in (("home page", reader.direct), ("home page via provider", reader.through_provider)):
        if items() >= count:
            break
        html_text = await page(home)
        if html_text:
            home_links += add(links(html_text, home), label)
    if items() < count and not site.terms:
        add(await reader.search(site.query), f'search "{site.query}"')
    lists = [url for url in dict.fromkeys(home_links) if detail_score(url) < DETAIL]
    rng.shuffle(lists)
    lists.sort(key=lambda url: any(hint in url.lower() for hint in LIST_PATH_HINTS), reverse=True)
    starts = [site.start] if site.start else []
    for url in [*starts, *lists][:MAX_LIST_PAGES]:
        if items() >= count:
            break
        # A start page exists to hold item links: a direct answer without them (a bot check) goes to the provider.
        expect = site.required[0] if url == site.start and site.required else "href"
        html_text = await reader.read(url, expect=expect)
        if html_text:
            add(links(html_text, url), "start page" if url == site.start else "category pages")
    found = [url for url, score in candidates.items() if score >= DETAIL]
    scores: dict[str, int] = {}
    for url, tidy in zip(found, tidy_queries(found, count), strict=True):
        kept = is_candidate(tidy, domain) and site.keeps(tidy)
        scores.setdefault(tidy if kept else url, candidates[url])
    pool = list(scores)
    rng.shuffle(pool)
    pool.sort(key=lambda url: scores[url], reverse=True)
    best = [url for url in pool if scores[url] == scores[pool[0]]]
    if len(best) >= count:
        pool = most_common_shape(best, count)
    unique = list(dict.fromkeys(sources))
    return SiteUrls(domain, pool[:count], ", ".join(unique[:2]) + ("..." if len(unique) > 2 else "") or "nothing")


async def build(
    sites: Sequence[Site],
    count: int,
    seed: str,
    via: Provider | None,
    env: Mapping[str, str],
    searcher: Provider | None = None,
) -> list[SiteUrls]:
    limit = asyncio.Semaphore(SITE_CONCURRENCY)
    async with httpx.AsyncClient(timeout=PROVIDER_TIMEOUT_SECONDS) as client:
        reader = Reader(client, via, env, searcher)

        async def one(site: Site) -> SiteUrls:
            async with limit:
                found = await collect(reader, site, count, random.Random(f"{seed}/{site.domain}"))
            logger.info("%s: %d pages from %s", found.domain, len(found.urls), found.source)
            return found

        return list(await asyncio.gather(*(one(site) for site in sites)))


def parse_sites(text: str) -> list[Site]:
    """One site per line, as a domain or a URL, optionally followed by search words; `#` starts a comment.
    A URL with a path or query is the site's start page (Site.start)."""
    sites: dict[str, Site] = {}
    for raw in text.splitlines():
        first, _, terms = raw.split("#", 1)[0].strip().partition(" ")
        parts = urlsplit(first) if "://" in first else None
        domain = (parts.hostname or "") if parts else first.strip("/").lower()
        start = first if parts and (parts.path.strip("/") or parts.query) else ""
        if domain and domain not in sites:
            sites[domain] = Site(domain, terms.strip(), start)
    return list(sites.values())


def render_file(sites: Sequence[SiteUrls], count: int) -> str:
    built = datetime.now(UTC).date().isoformat()
    out = [
        "# Open Scraping Benchmark URL file",
        f"# Built {built} by `osb urls`: up to {count} item pages per site from its sitemaps, its home page links,",
        "# else a web search.",
        "",
    ]
    for site in sites:
        out.append(f"# {site.domain}: {len(site.urls)} from {site.source}")
        out += site.urls
        out.append("")
    return "\n".join(out)
