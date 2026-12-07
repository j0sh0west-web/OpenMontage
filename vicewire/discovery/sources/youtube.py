"""YouTube. Licence comes from videos.list status.license:
'creativeCommon' -> CC BY 3.0 (class C after verification), else class E."""
from __future__ import annotations

import os
import re

from ..models import Candidate
from ..rights import classify
from ._http import get_json

API = "https://www.googleapis.com/youtube/v3/"


def _iso_dur(s: str):
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    if not m:
        return None
    h, mi, se = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + se


def _cand(item: dict, details: dict, query: str, category: str) -> Candidate | None:
    vid = item.get("id")
    vid = vid.get("videoId") if isinstance(vid, dict) else vid
    if not vid:
        return None
    sn = item.get("snippet", {})
    det = details.get(vid, {})
    c = Candidate(
        source="youtube", source_id=vid, url=f"https://www.youtube.com/watch?v={vid}",
        title=sn.get("title", ""), creator=sn.get("channelTitle", ""),
        creator_url=f"https://www.youtube.com/channel/{sn.get('channelId', '')}",
        description=(sn.get("description") or "")[:400], published_at=sn.get("publishedAt", ""),
        thumbnail_url=(sn.get("thumbnails", {}).get("high") or {}).get("url", f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"),
        duration_s=_iso_dur(det.get("contentDetails", {}).get("duration", "")),
        query=query, category=category,
    )
    c.rights = classify(c, det.get("status", {}).get("license", ""))
    return c


def from_raw(raw: dict | list, query: str = "", category: str = "") -> list[Candidate]:
    """Accepts a Composio YOUTUBE_SEARCH_YOU_TUBE response (optionally merged with
    {'details': [...]} from YOUTUBE_GET_VIDEO_DETAILS_BATCH) or a plain API response."""
    if isinstance(raw, dict):
        data = raw.get("data", raw)
        if isinstance(data, dict) and data.get("results"):  # full COMPOSIO_MULTI_EXECUTE_TOOL envelope
            data = data["results"][0].get("response", {}).get("data", {})
        data = data.get("response_data", data) if isinstance(data, dict) else data
        items = data.get("items", []) if isinstance(data, dict) else data
        det_items = raw.get("details", [])
        query = raw.get("query", query)
        category = raw.get("category", category)
    else:
        items, det_items = raw, []
    details = {d.get("id"): d for d in det_items if isinstance(d, dict)}
    return [c for it in items if (c := _cand(it, details, query, category))]


def search(query: str, category: str = "", limit: int = 10, creative_commons_only: bool = False) -> list[Candidate]:
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key:
        raise RuntimeError("YOUTUBE_API_KEY not set — use the Composio YouTube connection and `ingest` instead.")
    p = {"part": "snippet", "type": "video", "q": query, "maxResults": limit, "key": key}
    if creative_commons_only:
        p["videoLicense"] = "creativeCommon"
    res = get_json(API + "search", p)
    ids = [i["id"]["videoId"] for i in res.get("items", []) if i.get("id", {}).get("videoId")]
    det = get_json(API + "videos", {"part": "status,contentDetails", "id": ",".join(ids), "key": key}) if ids else {}
    return from_raw({"items": res.get("items", []), "details": det.get("items", []), "query": query, "category": category})
