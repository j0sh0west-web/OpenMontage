# VICEWIRE Online Content Discovery — Integration Audit & Design

Audit date: 2026-12-07, run from the cloud session. Re-run the audit if credentials or network change.

## 1. What can actually be searched / acquired

| Source | Search | Rights metadata | Lawful acquisition | Status here |
|---|---|---|---|---|
| YouTube | ✅ Composio `YOUTUBE_SEARCH_YOU_TUBE` (connected, uses your quota) | ✅ `status.license` = `creativeCommon` / `youtube` | Only CC BY (class C, after checking the uploader owns it) or with written permission (D). Platform ToS forbids downloading otherwise. | **Working** (live test ingested 8 results) |
| Wikimedia Commons | ✅ public API, no key | ✅ licence per file | ✅ direct file URL for CC/PD | Code ready; **this cloud IP is rate-limited (429)**. Should work from a scheduled run or your own network |
| Pixabay | ✅ API (free key) | ✅ Pixabay Content License | ✅ direct file | Reachable; needs `PIXABAY_API_KEY` |
| Pexels | ✅ API (free key) | ✅ Pexels License | ✅ | **Blocked by this environment's network policy**; adapter not built yet |
| TikTok | ✅ Composio ScrapeCreators (≈$0.001/request, paid) | ❌ none (all rights reserved) | ❌ permission only (E→D) | Available, **needs your OK per run** |
| Reddit | ✅ ScrapeCreators (paid) | ❌ | ❌ permission only | Direct reddit.com blocked here |
| Instagram / X | ⚠️ profile/post lookups via ScrapeCreators; no keyword search | ❌ | ❌ permission only | Manual links → `ingest --kind manual` |
| Internet Archive | — | mixed | some PD | Blocked by network policy |
| yt-dlp | — | — | ❌ not used for third-party footage | Not installed; not needed |

Downstream (existing, unchanged): OpenMontage pipelines + FFmpeg tools, OpusClip MCP (clip-factory stage),
Canva MCP (graphics), PostSyncer MCP (drafts only), `ai-editor` / `vicewire-editor` / `Gta6clips` repos (not modified).
Picsart MCP: **not connected** in this session.

## 2. Pipeline
`plan → search/ingest → dedupe (incl. previous days) → keyword prescore (free) → vision score (Claude views frames)
→ rights classify A–F → concepts (3 hooks + formats, claims linter) → shortlist page → owner approves → gate → OpenMontage project`.

## 3. Rights classes
A owned · B licensed stock · C Creative Commons (verified, no NC/ND) · D written creator permission (evidence recorded)
· E copyrighted, needs permission · F reference only. Only A–D pass `gate()`; `handoff()` refuses everything else and
only downloads from the licensed media URL.

## 4. Monetisation safeguards
YouTube's reused-content policy (support.google.com/youtube/answer/1311392) can demonetise a channel even when the
footage is licensed, if the video lacks significant original commentary or transformation. Every brief carries binding
edit requirements: original narration, a real GTA VI comparison, original captions/graphics, a new hook, and source
footage as support rather than the whole video. Fair use/fair dealing is never assumed; uncertain cases are flagged for
the owner. Check TikTok/Instagram originality rules before cross-posting.

GTA VI trailer footage belongs to Rockstar Games. Use of it in split-screens is itself a rights question; prefer
original recreations/graphics or clearly limited commentary use, and flag it for the owner.
