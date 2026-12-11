"""Bring activity in from apps that publish an open RSS feed (Letterboxd, Goodreads).

Only allow-listed hosts are fetched, over HTTPS, so a pasted URL can't make the
server call anything else. Imported items arrive as "just me" moments: nothing
is shared until the owner chooses to.
"""
from __future__ import annotations

import html
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

SOURCES = {  # host -> label shown on the story
    "letterboxd.com": "Letterboxd",
    "www.goodreads.com": "Goodreads",
}
MAX_BYTES = 2 * 1024 * 1024
MAX_ITEMS = 20


def source_for(url: str) -> str | None:
    u = urlparse(url.strip())
    if u.scheme != "https" or u.username or u.password or u.port not in (None, 443):
        return None
    return SOURCES.get((u.hostname or "").lower())


def fetch(url: str) -> bytes:
    if not source_for(url):
        raise ValueError("not an allowed feed")
    req = urllib.request.Request(url, headers={"User-Agent": "private-stories/0.1 (feed import)"})
    with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310 - host allow-listed above
        if not source_for(r.geturl()):  # a redirect to another host is refused
            raise ValueError("feed redirected to a host that isn't allowed")
        return r.read(MAX_BYTES + 1)[:MAX_BYTES]


def _text(el, tag):
    found = el.find(tag)
    return (found.text or "").strip() if found is not None and found.text else ""


def parse(xml_bytes: bytes) -> list[dict]:
    """RSS 2.0 items -> [{guid, title, link, when, note}] newest first, capped."""
    root = ET.fromstring(xml_bytes)
    items = []
    for it in root.iter("item"):
        title = _text(it, "title")
        link = _text(it, "link")
        guid = _text(it, "guid") or link or title
        when = None
        if _text(it, "pubDate"):
            try:
                when = parsedate_to_datetime(_text(it, "pubDate")).astimezone(timezone.utc).replace(tzinfo=None)
            except (TypeError, ValueError):
                when = None
        desc = re.sub(r"<[^>]+>", " ", html.unescape(_text(it, "description")))
        desc = re.sub(r"\s+", " ", desc).strip()
        if title and guid:
            items.append({"guid": guid[:500], "title": title[:300],
                          "link": link if link.startswith("https://") else None,
                          "when": when, "note": desc[:500]})
        if len(items) >= MAX_ITEMS:
            break
    return items
