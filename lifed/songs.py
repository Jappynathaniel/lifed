"""Attach a Spotify song to a moment, without Spotify's API.

At posting time the server asks Spotify's public oEmbed endpoint (no key needed) for the
song's title and cover art and keeps a copy of the cover. Viewing a story then makes no
request to Spotify at all, unless the owner turns on "play songs inside the story",
which embeds Spotify's own player.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

TRACK_RE = re.compile(r"^/(?:intl-[a-z]{2}(?:-[a-zA-Z]{2})?/)?track/([A-Za-z0-9]{22})/?$")
OEMBED = "https://open.spotify.com/oembed?url="
COVER_HOSTS = {"i.scdn.co"}
MAX_JSON, MAX_COVER = 256 * 1024, 2 * 1024 * 1024


def track_id(url: str) -> str | None:
    """'https://open.spotify.com/track/<id>?si=...' -> '<id>'; anything else -> None."""
    try:
        u = urllib.parse.urlsplit(url.strip())
    except ValueError:
        return None
    if u.scheme != "https" or u.hostname != "open.spotify.com" or u.port or u.username:
        return None
    m = TRACK_RE.match(u.path)
    return m.group(1) if m else None


def _get(url: str, cap: int) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "private-stories/1"})
    with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310 (host checked by callers)
        if urllib.parse.urlsplit(r.geturl()).hostname != urllib.parse.urlsplit(url).hostname:
            raise ValueError("redirected to another host")
        data = r.read(cap + 1)
    if len(data) > cap:
        raise ValueError("too large")
    return data


def lookup(tid: str) -> tuple[str | None, bytes | None]:
    """(title, cover image bytes). Either can be None if Spotify doesn't answer."""
    try:
        info = json.loads(_get(OEMBED + urllib.parse.quote(f"https://open.spotify.com/track/{tid}", safe=""), MAX_JSON))
    except Exception:
        return None, None
    title = str(info.get("title") or "")[:200] or None
    cover = None
    thumb = str(info.get("thumbnail_url") or "")
    t = urllib.parse.urlsplit(thumb)
    if t.scheme == "https" and t.hostname in COVER_HOSTS and not t.port and not t.username:
        try:
            cover = _get(thumb, MAX_COVER)
        except Exception:
            cover = None
    return title, cover
