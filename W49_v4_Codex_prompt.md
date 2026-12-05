# VICEWIRE W49 long-form v4 — Codex prompt

Run in **Terminal** on the Mac (not the Codex chat app), so Codex can read the files:

```
cd "/Users/joshuawest/Desktop/AI Editor/tools/remotion" && codex
```

Then paste everything below the line.

---

Rebuild the VICEWIRE (GTA 6 brand) Week 49 landscape YouTube video as a NEW Remotion composition and render it locally. Work in THIS project only: /Users/joshuawest/Desktop/AI Editor/tools/remotion (source in src/, compositions registered in src/index.jsx, assets in public/). Ignore the older Remotion copy in ~/Documents/Codex/2026-12-02/new-chat-7.

Work in the checkpoints below, in order. After each one, write a line to out/w49/long_v4_progress.md saying what you finished, so a stall is visible and the work can be resumed.

## Hard rules
- Source is backed up in backups/w49-before-long-v4-*. Do NOT modify or delete: src/w49_long.jsx, src/w49_long_media.jsx, out/w49/long_v3.mp4, or anything in public/ (original recordings, ElevenLabs VO).
- Create new files only: src/w49_long_v4.jsx (plus helpers if needed) and a new composition id "W49LongV4", 1920x1080, 30fps. The only edit to an existing file is adding that composition to src/index.jsx.
- GTA VI content only, with VICEWIRE branding only (never The Norn Irish Gamer). Do not upload or publish anything.

## Checkpoint 1 — Read (no code yet)
- Brief folder: "/Users/joshuawest/Desktop/MAC WORKSPACE/02 – GTA6 CLIPS/GTA6-CLIPS/News/2026-wk49 brief/". Read wk49_status.md, LONGFORM_FIX_SPEC.md, longform_v3_shotlist.md, 09_YouTube_Longform_Compilation.md, and longform_v3_whisper_words.json (word timings of the existing takes).
- Also read ~/Documents/Codex/2026-12-02/new-chat-7/Edit Plans/longform_v3_motion_addendum.md (motion and overlay spec).
- Style reference: Short 01 Billboard Record (src/w49_v01.jsx; export "/Users/joshuawest/Desktop/MAC WORKSPACE/02 – GTA6 CLIPS/GTA6-CLIPS/Finished-Videos/W49_01_Billboard_Record_1.0x.mp4") and Short 02 Xbox Glitch (src/w49_v02.jsx; export ".../Finished-Videos/W49_02_Xbox_Patch_1.0x.mp4"), plus the shared kit src/w49kit.jsx and src/w49_caps.jsx.
- To see which media and takes exist, check the current weak cut: src/w49_long.jsx, src/w49_long_media.jsx, out/w49/long_v3.mp4.

## Checkpoint 2 — Edit plan (write it before building)
Write out/w49/long_v4_plan.md with the new chapter order, the take and word range for each line, and the graphic for each line.
- Open with the strongest GTA VI hook within the first 3 seconds and reach the payoff fast. Reorder, shorten or drop chapters freely. The runtime is whatever earns its place, probably shorter than 6:20.
- Use only clean existing presenter takes. Cut repetition and dead air. Do NOT leave long music-only "VO NEEDED" holes; tighten around them instead.
- Facts: keep only claims the brief files support. Label each one on screen as CONFIRMED / REPORTED / PREDICTION / FAN THEORY. Cut the day-one revenue figure ($3.79B) and the wrong spoken 165K number.

## Checkpoint 3 — Build
- Reuse the Shorts' components: presenter cutout treatment (webm cutouts in public/), fonts (ArchivoBlack, DMSans), neon colours, word-emphasis captions, spring easing, impact sound cues (public/*.wav). Adapt them to a proper 16:9 layout.
- Build every graphic for its own line: chart positions, source cards with real headlines from the brief, exact comparison detail.
- Hold text at least 2.5s for phone reading. Captions at least ~56px. Smooth springs, no stepping, clean settles.
- Test-render a few stills (npx remotion still) of the hook and of two graphics before the full render.

## Checkpoint 4 — Render and verify
- `npx remotion render src/index.jsx W49LongV4 out/w49/long_v4.mp4` (h264, AAC audio).
- Contact sheet: ffmpeg, 1 frame every 6s, tiled into out/w49/long_v4_contact_sheet.jpg.
- ffprobe must show 1920x1080, 30fps and an audio stream.

## Checkpoint 5 — Notes
Write out/w49/long_v4_notes.md with:
- the final chapter order with timestamps
- each surviving factual claim, with its label and source file
- a VO PICKUPS table (exact line, timestamp in v4, target duration), listing only pickups that genuinely improve the story.

Done = long_v4.mp4, the contact sheet and the notes all exist, and ffprobe passes.
