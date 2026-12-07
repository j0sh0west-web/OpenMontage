"""Wikimedia Commons — free, keyless, every file carries a machine-readable licence."""
from __future__ import annotations

import html
import re

from ..models import Candidate
from ..rights import classify
from ._http import get_json

API = "https://commons.wikimedia.org/w/api.php"


def _strip(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def search(query: str, category: str = "", limit: int = 10, **_) -> list[Candidate]:
    res = get_json(API, {
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
        "gsrsearch": f"{query} filetype:video", "gsrlimit": limit, "prop": "imageinfo",
        "iiprop": "url|extmetadata|mediatype|size", "iiurlwidth": 640,
    })
    out = []
    for page in (res.get("query", {}).get("pages") or {}).values():
        ii = (page.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata", {})
        g = lambda k: _strip(md.get(k, {}).get("value", ""))
        c = Candidate(
            source="wikimedia", source_id=str(page.get("pageid")), url=ii.get("descriptionurl", ""),
            title=page.get("title", "").removeprefix("File:"), creator=g("Artist"),
            description=g("ImageDescription")[:400], published_at=g("DateTimeOriginal"),
            thumbnail_url=ii.get("thumburl", ""), media_url=ii.get("url", ""),
            duration_s=page.get("duration"), query=query, category=category,
        )
        c.rights = classify(c, g("LicenseShortName"))
        c.rights.licence_url = g("LicenseUrl")
        out.append(c)
    return out
