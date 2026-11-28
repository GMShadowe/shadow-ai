"""A photo for stories whose feed had none: the article page's og:image.
Ported from The Daily 4B; fetched through netguard. The browser never loads
these directly - the reader shows them through /preview/image."""

import re
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from urllib.parse import urljoin, urlparse

import netguard

META = re.compile(r"<meta\b[^>]*>", re.I)
ATTR = re.compile(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
KEYS = ("og:image", "og:image:url", "og:image:secure_url", "twitter:image", "twitter:image:src")
SKIP_HOSTS = ("news.google.com",)
MAX_BYTES = 400_000


def find_image(html: str, base_url: str) -> str | None:
    head = re.split(r"</head>", html, maxsplit=1, flags=re.I)[0]
    found = {}
    for tag in META.findall(head):
        attrs = {name.lower(): unescape(dq or sq) for name, dq, sq in ATTR.findall(tag)}
        key = (attrs.get("property") or attrs.get("name") or "").lower()
        if key in KEYS and attrs.get("content", "").strip():
            found.setdefault(key, attrs["content"].strip())
    for key in KEYS:
        if key in found:
            image = urljoin(base_url, found[key])
            return image if image.startswith(("http://", "https://")) else None
    return None


def fetch_image(url: str) -> str | None:
    parsed = urlparse(url or "")
    if parsed.scheme not in ("http", "https") or parsed.hostname in SKIP_HOSTS:
        return None
    try:
        response = netguard.request("GET", url, headers={"User-Agent": "Shadow/0.1"}, max_bytes=MAX_BYTES,
                                    timeout=8, stop_at=b"</head>")
    except Exception as e:
        print(f"[newspaper] no photo from {parsed.hostname}: {e}")
        return None
    if response.status >= 400:
        return None
    return find_image(response.text(), url)


def enrich(articles: list[dict]) -> int:
    missing = [a for a in articles if not a.get("image")]
    with ThreadPoolExecutor(max_workers=6) as pool:
        for article, image in zip(missing, pool.map(lambda a: fetch_image(a["link"]), missing)):
            article["image"] = image
    return sum(1 for a in missing if a["image"])
