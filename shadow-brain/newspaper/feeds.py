"""Gathering the day's candidate stories from RSS and Atom feeds.

Ported from The Daily 4B's research step. Feeds are fetched through
netguard like every other outbound request (public addresses only, size
capped), and parsed with the standard library rather than feedparser.
"""

import re
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from html import unescape

import netguard

HEADERS = {"User-Agent": "Shadow/0.1 (local newspaper)", "Accept": "application/rss+xml, application/xml, text/xml"}
MAX_FEED_BYTES = 2_000_000
TIMEOUT = 10
MAX_POOL = 80

FEEDS = {
    "world": [("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
              ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml")],
    "business": [("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
                 ("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html")],
    "tech": [("Hacker News", "https://news.ycombinator.com/rss"),
             ("The Verge", "https://www.theverge.com/rss/index.xml"),
             ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"),
             ("MIT Technology Review", "https://www.technologyreview.com/feed/")],
    "science": [("Science Daily", "https://www.sciencedaily.com/rss/all.xml"),
                ("Quanta Magazine", "https://www.quantamagazine.org/feed/")],
    "health": [("BBC Health", "https://feeds.bbci.co.uk/news/health/rss.xml")],
    "climate": [("Carbon Brief", "https://www.carbonbrief.org/feed")],
    "culture": [("BBC Entertainment & Arts", "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml")],
    "sports": [("BBC Sport", "https://feeds.bbci.co.uk/sport/rss.xml")],
}
MEDIA = "{http://search.yahoo.com/mrss/}"
ATOM = "{http://www.w3.org/2005/Atom}"
TAG = re.compile(r"<[^>]+>")


def hosts() -> list[str]:
    """Every host the paper reads from, for the privacy page."""
    names = {urllib.parse.urlparse(url).hostname for feeds in FEEDS.values() for _, url in feeds}
    return sorted(names | {"news.google.com"})


def _text(value: str | None) -> str:
    return re.sub(r"\s+", " ", unescape(TAG.sub(" ", value or ""))).strip()


def _all(item, *tags) -> str:
    """An element's whole text, markup inside it included: some feeds put raw
    HTML in a description instead of escaping it."""
    for tag in tags:
        found = item.find(tag)
        if found is not None:
            return "".join(found.itertext())
    return ""


def _image(item) -> str | None:
    for tag in (f"{MEDIA}content", f"{MEDIA}thumbnail"):
        found = item.find(tag)
        if found is not None and found.get("url"):
            return found.get("url")
    enclosure = item.find("enclosure")
    if enclosure is not None and (enclosure.get("type") or "").startswith("image/"):
        return enclosure.get("url")
    return None


def parse_feed(content: bytes, source: str, category: str, limit: int = 6) -> list[dict]:
    try:
        root = ET.fromstring(content)
    except ET.ParseError as e:
        print(f"[newspaper] {source} isn't a readable feed: {e}")
        return []
    items = root.findall("./channel/item") or root.findall(f"./{ATOM}entry")
    stories = []
    for item in items[:limit]:
        title = _text(_all(item, "title", f"{ATOM}title"))
        link = item.findtext("link") or ""
        atom_link = item.find(f"{ATOM}link")
        if not link.strip() and atom_link is not None:
            link = atom_link.get("href", "")
        publisher = _text(item.findtext("source"))
        if publisher and title.endswith(f" - {publisher}"):
            title = title[: -len(publisher) - 3]
        summary = _all(item, "description", f"{ATOM}summary", f"{ATOM}content")
        stories.append({"title": title, "link": link.strip(), "summary": _text(summary)[:400],
                        "image": _image(item), "source": publisher or source, "category": category})
    return stories


def fetch_feed(url: str, source: str, category: str, limit: int) -> list[dict]:
    try:
        response = netguard.request("GET", url, headers=HEADERS, max_bytes=MAX_FEED_BYTES, timeout=TIMEOUT)
    except Exception as e:
        print(f"[newspaper] skipped {source}: {e}")
        return []
    if response.status >= 400:
        print(f"[newspaper] skipped {source}: HTTP {response.status}")
        return []
    return parse_feed(response.body, source, category, limit)


def google_news(place: str) -> str:
    query = urllib.parse.quote(f"{place} when:1d")
    return f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"


def sources(place: str = "") -> list[tuple[str, str, str]]:
    jobs = [(url, name, section) for section, feeds in FEEDS.items() for name, url in feeds]
    if place.strip():
        jobs.append((google_news(place.strip()), f"Google News ({place.strip()})", "local"))
    return jobs


def gather(place: str = "", exclude=()) -> list[dict]:
    jobs = sources(place)
    limit = max(3, min(6, MAX_POOL // max(len(jobs), 1)))
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = pool.map(lambda job: fetch_feed(*job, limit), jobs)
    seen, stories = set(exclude), []
    for story in (s for batch in results for s in batch):
        key = story["link"] or story["title"]
        if story["title"] and key not in seen:
            seen.add(key)
            stories.append(story)
    return stories[:MAX_POOL]
