"""TikTok / Reddit / X / Instagram results fetched via Composio ScrapeCreators.
Discovery and reference only: these platforms grant no reuse licence, so every
result is class E until the creator gives written permission."""
from __future__ import annotations

from ..models import Candidate
from ..rights import classify


def _tiktok(it: dict) -> Candidate:
    a = it.get("author", {}) or {}
    vid = str(it.get("aweme_id") or it.get("id"))
    user = a.get("unique_id") or a.get("uniqueId") or ""
    return Candidate(source="tiktok", source_id=vid, url=it.get("url") or f"https://www.tiktok.com/@{user}/video/{vid}",
                     title=(it.get("desc") or "")[:120], creator=user, creator_url=f"https://www.tiktok.com/@{user}",
                     description=it.get("desc") or "",
                     thumbnail_url=((it.get("video") or {}).get("cover") or {}).get("url_list", [""])[0]
                     if isinstance((it.get("video") or {}).get("cover"), dict) else "")


def _reddit(it: dict) -> Candidate:
    d = it.get("data", it)
    return Candidate(source="reddit", source_id=str(d.get("id")), url="https://www.reddit.com" + d.get("permalink", ""),
                     title=d.get("title", ""), creator=d.get("author", ""),
                     creator_url=f"https://www.reddit.com/user/{d.get('author', '')}",
                     description=(d.get("selftext") or "")[:400], thumbnail_url=d.get("thumbnail", "") if str(d.get("thumbnail", "")).startswith("http") else "")


def from_raw(raw: dict, query: str = "", category: str = "") -> list[Candidate]:
    platform = raw.get("platform", "tiktok")
    query, category = raw.get("query", query), raw.get("category", category)
    data = raw.get("data", raw)
    items = []
    for k in ("search_item_list", "aweme_list", "items", "posts", "videos", "children"):
        if isinstance(data, dict) and isinstance(data.get(k), list):
            items = data[k]
            break
    fn = _reddit if platform == "reddit" else _tiktok
    out = []
    for it in items:
        it = it.get("aweme_info", it) if isinstance(it, dict) else it
        try:
            c = fn(it)
        except Exception:
            continue
        c.query, c.category = query, category
        c.rights = classify(c)
        out.append(c)
    return out
