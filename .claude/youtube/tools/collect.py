#!/usr/bin/env python3
"""Collect recent uploads for channels into yt-viral's swipe.py format.

usage: collect.py competitors.txt [-n 30] > collected.json

Uses YouTube Data API v3 when YT_API_KEY is set (free quota, public data only),
otherwise falls back to `yt-dlp --flat-playlist -J` (no key). Public stats only:
views/dates. CTR and retention are private and NOT available here.
"""
import json, os, subprocess, sys, urllib.parse, urllib.request

def api(path, **q):
    q["key"] = os.environ["YT_API_KEY"]
    url = "https://www.googleapis.com/youtube/v3/" + path + "?" + urllib.parse.urlencode(q)
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)

def via_api(chan, n):
    handle = chan.rstrip("/").split("/")[-1]
    q = {"forHandle": handle} if handle.startswith("@") else {"id": handle}
    items = api("channels", part="contentDetails,snippet", **q).get("items", [])
    if not items:
        return []
    name = items[0]["snippet"]["title"]
    up = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [i["contentDetails"]["videoId"] for i in
           api("playlistItems", part="contentDetails", playlistId=up, maxResults=min(n, 50))["items"]]
    vids = api("videos", part="statistics,snippet,contentDetails", id=",".join(ids))["items"]
    return [{"channel": name, "title": v["snippet"]["title"],
             "views": int(v["statistics"].get("viewCount", 0)),
             "published": v["snippet"]["publishedAt"],
             "url": "https://youtu.be/" + v["id"],
             "iso_duration": v["contentDetails"]["duration"]} for v in vids]

def via_ytdlp(chan, n):
    url = chan.rstrip("/") + "/videos"
    if url.startswith("@"):
        url = "https://www.youtube.com/" + url
    import shutil
    if not shutil.which("yt-dlp"):
        sys.exit("yt-dlp not found: `pip install yt-dlp` (or `brew install yt-dlp`), or set YT_API_KEY")
    out = subprocess.run(["yt-dlp", "--flat-playlist", "-J", "--playlist-end", str(n), url],
                         capture_output=True, text=True, timeout=180)
    if out.returncode:
        sys.stderr.write(f"skip {chan}: {out.stderr.strip()[-200:]}\n")
        return []
    d = json.loads(out.stdout)
    name = d.get("channel") or d.get("uploader") or chan
    return [{"channel": name, "title": e.get("title"), "views": e.get("view_count") or 0,
             "url": e.get("url"), "duration": e.get("duration")}
            for e in d.get("entries", []) if e.get("view_count")]

def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__); return
    n = int(a[a.index("-n") + 1]) if "-n" in a else 30
    chans = [l.strip() for l in open(a[0]) if l.strip() and not l.startswith("#")]
    fn = via_api if os.environ.get("YT_API_KEY") else via_ytdlp
    rows = []
    for c in chans:
        rows += fn(c, n)
    json.dump(rows, sys.stdout, indent=1)

if __name__ == "__main__":
    main()
