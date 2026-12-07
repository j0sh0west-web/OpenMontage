"""Source adapters. Each turns raw search results into Candidate objects.

Two modes:
  * direct  - the CLI calls a public API itself (Wikimedia Commons, Pixabay/
              Pexels with a key, YouTube Data API with a key).
  * ingest  - the agent runs searches through connected tools (Composio
              YouTube, ScrapeCreators TikTok/Reddit/X/Instagram) and saves the
              raw JSON; `ingest()` normalises it. No re-querying, no extra cost.
"""
from . import manual, pixabay, scrapecreators, wikimedia, youtube

DIRECT = {"wikimedia": wikimedia.search, "pixabay": pixabay.search, "youtube": youtube.search}
INGEST = {"youtube": youtube.from_raw, "scrapecreators": scrapecreators.from_raw, "manual": manual.from_raw}
