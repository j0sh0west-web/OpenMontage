# VICEWIRE Daily Discovery — Agent Runbook

Trigger: "run VICEWIRE discovery", "today's shortlist", "approve <uid>".
Module: `vicewire/discovery/` (CLI: `python -m vicewire.discovery`). Budget mode by default.

## Hard rules
- Never download, re-upload or publish footage unless `approve` passes the rights gate (classes A–D).
- E/F items: keep URL + idea only. Publicly viewable ≠ permission. Credit/crop/filters/speed/captions ≠ permission.
- Never claim a real place/vehicle is officially in GTA VI (the concepts linter enforces this; keep it on for hand-written hooks too).
- FREE ONLY (owner's standing instruction): never call ScrapeCreators or any priced Composio tool, never generate paid AI media,
  never buy anything. `allow_paid_sources: false` in queries.yaml; the CLI refuses paid ingests. TikTok/IG/X/Reddit links may
  only come in as hand-found `manual` links.
- Do not assume fair use/fair dealing (UK law has no general fair use). Flag it for the owner.
- No automatic publishing. PostSyncer gets drafts only, after the owner approves.

## Daily loop (≈30 candidates → ≤10 shortlisted → 3–5 concepts)
1. `python -m vicewire.discovery plan --n 6` → today's 6 queries.
2. Search (free first):
   - `python -m vicewire.discovery search --sources wikimedia,pixabay` (CC/stock; Pixabay needs `PIXABAY_API_KEY`).
   - Composio `YOUTUBE_SEARCH_YOU_TUBE` per query (maxResults 5–8). Then one `YOUTUBE_GET_VIDEO_DETAILS_BATCH`
     with parts `["status","contentDetails"]` for all IDs. Save as
     `{"query","category","data":{"items":[...]},"details":[...]}` in `projects/vicewire-discovery/days/<date>/raw/` and
     `ingest <file> --kind youtube`. The `status.license` field is what turns a YouTube video into class C.
   - Disabled (paid): ScrapeCreators. Social links found by hand → `ingest --kind manual`
     with `{"links":[{"url","title","creator","category"}]}`.
3. `prescore --top 12` (free keyword ranking, dedupe already applied incl. previous days).
4. Vision pass, cheap first: view the printed thumbnail for each of the top 12 (Read the image URL after saving it to the
   scratchpad). Only for items that look ≥6, look at 2–3 more frames (YouTube storyboard/`/vi/<id>/1.jpg,2.jpg,3.jpg`).
   For cleared A–D footage you may sample real frames with `tools/analysis/frame_sampler.py`.
   Write `{uid: {vehicle, environment, architecture, character, lighting, overall, notes, timestamps, comparison}}`
   and run `score <file>`. Only vision scores can shortlist (overall ≥ 7). Do not inflate scores to hit targets.
5. `shortlist` → publish `shortlist.html` to the existing Artifact URL https://claude.ai/artifact/SKdobxR455eanmWMydLZic
   (read it first, then publish with that `url`; never create a new one). Thumbnails are inlined (artifacts block remote images).
6. Rights follow-up for top items: open the source page; `verify <uid>` for CC/stock once confirmed;
   for E items with high scores, draft a permission request (do not send without owner OK);
   `grant <uid> <evidence>` when written permission arrives; `reference <uid>` for never-publish.
7. On "approve <uid>": `approve <uid>` → creates `projects/vicewire-*/` with `artifacts/vicewire_brief.json`
   and continues in the existing pipeline (documentary-montage by default; `--pipeline clip-factory` for one long source).
   Follow Rule Zero in AGENT_GUIDE.md from there; the brief's `edit_requirements` are binding.

## Scoring rubric
See `RUBRIC` in `vicewire/discovery/scoring.py` (printed by `prescore`).
