"""Hand-found links (Instagram, X, news clips, anything). Always class E by default."""
from __future__ import annotations

import hashlib
from urllib.parse import urlparse

from ..models import Candidate
from ..rights import classify

HOSTS = {"instagram.com": "instagram", "x.com": "x", "twitter.com": "x", "tiktok.com": "tiktok",
         "youtube.com": "youtube", "youtu.be": "youtube", "reddit.com": "reddit", "facebook.com": "facebook"}


def from_raw(raw: dict, query: str = "", category: str = "") -> list[Candidate]:
    out = []
    for e in raw.get("links", []):
        e = {"url": e} if isinstance(e, str) else e
        host = urlparse(e["url"]).netloc.removeprefix("www.").removeprefix("m.")
        src = HOSTS.get(host, "manual")
        c = Candidate(source=src, source_id=hashlib.sha1(e["url"].encode()).hexdigest()[:12], url=e["url"],
                      title=e.get("title", e["url"]), creator=e.get("creator", ""), description=e.get("note", ""),
                      query=e.get("query", query), category=e.get("category", category))
        c.rights = classify(c)
        out.append(c)
    return out
