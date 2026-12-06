---
name: yt-workflow
description: >-
  Run the full YouTube content loop for one brand - The Norn Irish Gamer or
  VICEWIRE - research, ideas, script, titles, thumbnail brief, SEO, video,
  publish queue (PostSyncer, approval only) and performance review. Use for
  "weekly content run", "what should TNIG/VICEWIRE make", "full pipeline",
  or any request naming one of the two brands plus YouTube planning.
---

# yt-workflow

Thin glue over the 11 yt-* skills. No new framework.

## 0. Pick the brand (mandatory, never mix)

| Brand | Folder |
|---|---|
| The Norn Irish Gamer | `.claude/youtube/brands/norn-irish-gamer/` |
| VICEWIRE | `.claude/youtube/brands/vicewire/` |

If the user did not name one, ask. Then, for every yt-* skill below, **use the brand's
`voice.md` in place of `~/.claude/youtube/voice.md`**, and also read its `strategy.md`.
Write only to that brand's `calendar.md` and `performance/`. Never read the other brand's files.

## Stages

1. **Research** - `python3 .claude/youtube/tools/collect.py <brand>/competitors.txt > /tmp/c.json`
   (public data; YT_API_KEY optional, else yt-dlp), then **yt-viral** on it: outliers vs each
   channel's own median. No competitors listed: ask for 5-10 channel URLs.
2. **Ideas / week plan** - **yt-plan** from the outlier formulas; Shorts opportunities via **yt-shorts**.
   Write the plan to `<brand>/calendar.md`.
3. **Script** - **yt-script** (hooks scored with hookscore.py; pick >= 60).
4. **Titles + thumbnail brief** - **yt-package** (title.py lint). Thumbnail = text + visual brief only.
5. **SEO** - **yt-seo**, then **yt-chapters** for long-form.
6. **Video** - existing tools only, do not rebuild:
   - VICEWIRE news Shorts: `vicewire-shorts` skill.
   - Clips from long footage: OpusClip / SupoClip MCP, ClipBot (on the Mac), **yt-edit** for EDLs.
7. **Publish queue** - PostSyncer MCP: `list-workspaces` -> `list-accounts` -> `create-post` as a
   **draft only**. Never publish, schedule or approve without the user's explicit OK for that post.
8. **Performance** - user exports Studio Advanced-mode CSV, then
   `python3 .claude/youtube/tools/perf.py export.csv --brand <brand>`; **yt-retention** on a
   retention export; PostSyncer `get-analytics-*` for cross-platform. Feed winners back into step 2.
   CTR, impressions, retention are private: only from the user's exports or authorised Analytics API.
   Never estimate them.

**yt-audit** for a periodic channel review; **yt-comment** for replies (draft only).
