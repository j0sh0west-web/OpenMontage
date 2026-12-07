"""Pixabay videos (free key, Pixabay Content License -> class B)."""
from __future__ import annotations

import os

from ..models import Candidate
from ..rights import classify
from ._http import get_json


def search(query: str, category: str = "", limit: int = 10, **_) -> list[Candidate]:
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        raise RuntimeError("PIXABAY_API_KEY not set (free at pixabay.com/api/docs).")
    res = get_json("https://pixabay.com/api/videos/", {"key": key, "q": query, "per_page": max(3, limit)})
    out = []
    for h in res.get("hits", []):
        v = h.get("videos", {})
        best = v.get("large") or v.get("medium") or {}
        c = Candidate(
            source="pixabay", source_id=str(h["id"]), url=h.get("pageURL", ""), title=h.get("tags", ""),
            creator=h.get("user", ""), creator_url=f"https://pixabay.com/users/{h.get('user')}-{h.get('user_id')}/",
            duration_s=h.get("duration"), thumbnail_url=best.get("thumbnail", ""), media_url=best.get("url", ""),
            query=query, category=category,
        )
        c.rights = classify(c)
        out.append(c)
    return out
