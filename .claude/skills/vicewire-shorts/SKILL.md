---
name: vicewire-shorts
description: Build VICEWIRE (@VicewireUK) GTA VI vertical short-form news videos for TikTok, YouTube Shorts and Reels: facecam-free Twitch gameplay, ElevenLabs cloned-voice narration, Whisper word captions, Vice City neon graphics and REAL screenshots of the articles/notices/posts being referenced. Use whenever the user asks for a VICEWIRE video, a GTA 6 news short, a hot take video, or "the usual" vertical news format.
---

# VICEWIRE Shorts

The house format for VICEWIRE (@VicewireUK), a GTA VI news brand. This was agreed with
the user over Dec 2026. Follow it for every video unless they say otherwise for that one.

## Hard rules (the user's standing instructions)

1. **Never post, upload or schedule anything anywhere** unless the user explicitly
   approves that specific video for posting. Deliver files and stop. When they do
   approve one, post it with PostSyncer to exactly the accounts they name. Use their
   approved caption from `captions.txt`, and schedule it for the time they agree.
   - Workspaces as of Dec 2026: ViceWire `78577` has Instagram, YouTube and X (no
     TikTok). TheNIGamer `78422` has Instagram, TikTok, YouTube and X.
   - Upload files over 95 MB in 20 MB chunks to a `create-media-upload-link` URL.
     Do this once per workspace, because media is per workspace.
   - Settings: Instagram `post_type: REELS`; YouTube `video_type: short` with a title of
     100 characters or less ending "#Shorts"; TikTok `PUBLIC_TO_EVERYONE` + `DIRECT_POST`.
2. **Every video shows real source screenshots.** Whenever the script references an
   article, legal notice, report, statement or post, show a screen grab of it at the
   moment the narration mentions it. Examples: "the notice mentions a commercial
   release" gets the article quoting the notice with the phrase highlighted, and
   "Bloomberg reports" gets the Bloomberg headline.
   - Use only real pages, captured with `grab_source.py`. Never mock up, recreate or
     "illustrate" a source, tweet or headline. If a page will not load, use another
     real outlet reporting the same thing, or tell the user it's missing.
   - Record every source URL in the story JSON `sources` list and tell the user which
     outlets were used.
   - If a source's numbers differ from the script (e.g. 7,800 vs 7,900), point it out
     to the user. Don't quietly change their script.
3. **Build Video 1 (or the first of a batch) and show it before doing the rest.**
   Also show a still of each cleaned clip so the user can confirm the facecam is gone.
4. **Make it as high quality as possible.** This means near-lossless intermediates,
   Lanczos scaling, x264 `slow` at CRF 16, 256k AAC and -14 LUFS. These are already
   the builder's defaults; don't lower them to save size.
5. Never print or log API keys.
6. **Budget mode (the user turned it on Dec 2026, so it's the default).** Keep paid
   spend minimal. ElevenLabs (Starter plan, 30k chars/month) is the only paid service;
   everything else stays free and local. Test voice or setting changes on one short
   line (about 100 chars) before regenerating full scripts. Reuse cached `vo_N.mp3`
   unless the voice or script actually changed. Never regenerate speculatively. Check
   the remaining credits (`/v1/user/subscription`) before a batch and say what it
   will cost. Budget mode never lowers render or export quality.
7. **Low budget mode (stricter; only when the user says "low budget").**
   - Set OpenMontage cost governance to a hard cap in `config.yaml`: `budget.mode: cap`,
     `single_action_approval_usd: 0.50`, `require_approval_for_new_paid_tool: true`.
     Reject anything over the remaining budget.
   - Images: free providers only, i.e. `image_selector` with
     `allowed_providers: ["pexels", "pixabay", "local_diffusion"]`.
   - Prefer local/free tools for everything else (ffmpeg, local Remotion/HyperFrames
     renders, faster-whisper, local TTS like piper) before any paid API.
   - Announce the provider and estimated cost, and get the user's OK before the first
     paid call of each type.
   - Still never lower final render/export quality.

## Toolkit (in this skill folder)

| File | What it does |
|---|---|
| `clean_clip.py` | 16:9 stream clip → clean 1080x1920 gameplay plate (no facecam, alerts or captions; audio dropped) |
| `grab_source.py` | Playwright screenshot of a real page: `--mode headline` or `--mode quote --phrase "..."` (highlighter mark) |
| `make_video.py` | Full build from `scripts/NN.json`: TTS → Whisper → cut plan → render → loudness |
| `templates/example_story.json` | Video 1 (GTA 6 on PC) as a complete worked example |
| `assets/fonts/` | Anton (headlines), Inter (small text) |
| `assets/vicewire_logo.png` | Clean text logo (VICE white / WIRE pink / cyan underline) |

Requirements: Python 3 with `faster-whisper numpy Pillow requests playwright`, plus
ffmpeg and yt-dlp. On the user's M1 Mac, install them with
`brew install ffmpeg yt-dlp`, `pip install faster-whisper numpy pillow requests playwright`
and `playwright install chromium`. In a cloud session, use the pre-installed Chromium:
`pip install playwright==<version matching node playwright>`.

## Workflow

Project folder: `~/VICEWIRE/<slug>-<YYYY-MM-DD>/` with `raw/ clean/ scripts/ sources/NN/`.
Run every tool from the project folder; `make_video.py` reads `./scripts`, `./clean` and
`./sources`, and writes the MP4s, `captions.txt`, `build/` and `previews/` there.

1. **Footage.** Download clips: `yt-dlp -f best -o raw/A_raw.%(ext)s <twitch clip url>`.
   Extract 4 frames per clip, make a contact sheet and look at it. Find the facecam,
   the alert bar and any burned-in live captions. Then run
   `python <skill>/clean_clip.py raw/A_raw.mp4 clean/A_clean.mp4`, adjusting the
   fractions if the layout differs. The defaults match the Dec 2026 layout: alert bar
   in the top 9%, facecam bottom-right from 68.5% across and down, captions at 90–96%
   height. Scan a 16-frame sheet of the clean result for any trace of face or webcam
   border, then show the user one still per clip.
   - Layout: a 3:4 gameplay slice in the middle with a blurred gameplay fill above and
     below. The user chose this over a full-bleed crop; keep it.
   - **Variety (the user's rule, Dec 2026).** Looping the same 2–3 clips is "repetitive
     and boring". Give every video about 6 clips from the pool, a different mix and
     order per video. Always include the user's latest requested clips, plus other
     clips from their channel (`yt-dlp --flat-playlist --print "%(title)s|%(url)s"
     https://www.twitch.tv/thenornirishgamer/clips?filter=clips&range=all`).
     `make_video.py` reshuffles the clip order every round and gives each shot a
     different camera move (push in, pull out, pan, rise). Avoid near-identical clips
     side by side (e.g. two clips of the same red car).
2. **Story JSON.** Copy `templates/example_story.json` to `scripts/NN.json`. Fields:
   `slug`, `hook`, `banner` (BREAKING / VICEWIRE NEWS), `footage` (clip order),
   `cut_style` (`fast` = 2–3s cuts and reshuffled repeats; `normal` = 3–4.5s),
   `emphasis` (words that get a zoom punch), `popups`, `question` (end card),
   `narration`, `tts_text` (narration + v4 audio tags), `post_caption`, `hashtags` (5), `sources`.
3. **Sources (mandatory).** For each claim the narration attributes to someone, find
   the real coverage (web search) and grab it:
   ```
   python <skill>/grab_source.py URL sources/NN/outlet_headline.png --mode headline --width 480
   python <skill>/grab_source.py URL sources/NN/outlet_quote.png --mode quote --phrase "exact words" --width 440
   ```
   A narrow `--width` (440–520) makes the text big enough to read on a phone. Look at
   every PNG before using it. If a headline is cut off, raise `--below`, or for an
   overflowing hero headline (VGTimes) use a wider `--width` such as 1000. Crop away ads, nav clutter and hero images with
   `"crop": [x0, y0, x1, y1]` in pixels of the PNG.
   - Add `source` pop-ups anchored to the words that mention them:
     ```json
     {"kind": "source", "label": "XDA Developers", "at": "small print", "dur": 2.4, "y": 760,
      "images": ["sources/01/xda_quote.png"]}
     ```
     Several `images` fan in as a stack (stagger 0.32s). Use 1–2 headline grabs with
     the hook or first claim, then a highlighted quote grab when the script cites
     wording. Then a typographic card (e.g. `quote`) can land on the key phrase itself.
   - Cloud sessions have a network allowlist, and new outlets are usually blocked.
     Request the exact hosts (the site plus its image/CSS CDN) with the environment
     tools before grabbing. Some sites block headless browsers: TechPowerUp, TweakTown,
     TrueAchievements and Quartz (a Cloudflare check). Pick another outlet. These
     worked in Dec 2026: XDA, Notebookcheck, VICE, GamesRadar+, TheGamer,
     VGTimes, The Brief, games.gg and IBTimes AU.
   - X/Twitter posts need a logged-in browser. Use an outlet that embeds the post, or
     ask the user for a screenshot. Never fake one.
4. **Build:** `ELEVENLABS_API_KEY=... ELEVENLABS_VOICE_ID=... python <skill>/make_video.py NN --stills`
   - Voice: the user's "Irish (Northern)" clone `LJ2cpjjAPSHwuuni2oCV`. They are Northern
     Irish and want the narration full of personality, not flat. The settings below
     were agreed after A/B tests in Dec 2026; keep them.
     - Model **`eleven_v4`**, with **stability 0.5** and **similarity_boost 1.0**.
       v4 has no style, speed or speaker-boost settings.
     - **Personality comes from audio tags** in the story's `tts_text` field: the same
       narration, with tags like `[excited]`, `[sarcastic]`, `[conspiratorial]`,
       `[amused]`, `[confident]` or `[curious]` placed where the delivery should change.
       Use about one tag per sentence or beat, and stack at most 2. Exclamation marks,
       "..." and CAPS for emphasis help too.
     - Captions are built from the clean `narration` field, so tags never show on screen.
     - What failed: v2 with style 0.6 and stability 0.32 sounded American. v2 with
       stability 0.65 and style 0 was flat with no personality. v4 at stability 0.35
       was rejected in favour of 0.5.
     - If it still sounds unlike them, re-clone from 1–2+ minutes of their own
       energetic speech, since the current clone has only 2 samples.
     - In cloud sessions, the proxy injects the key, so any dummy value works for
       `ELEVENLABS_API_KEY`.
   - Whisper `small.en` gives word timings. Captions use the script's spelling,
     aligned to Whisper's timings.
   - Re-run with `--force-tts` for a new voice take. Cached files live in `build/`.
5. **Check** `previews/` stills and grab frames at each pop-up time. Look for overlaps,
   unreadable screenshots, and text outside the safe area. Fix, re-render, then send.
6. **Deliver** `VICEWIRE_NN_<slug>.mp4` + `captions.txt` (post caption + 5 hashtags per
   video) and a short summary with the folder path. Never post.

## Look (built into make_video.py)

- **Colours:** pink `#FF2E88`, purple `#8A2BE2`, cyan `#00E5FF`, near-black `#0B0614`.
  Anton for headlines, Inter for small text.
- **Safe area:** keep text out of the bottom 300px and right 150px (platform UI).
- **Every video has:**
  - a glitch-in neon hook card (0–1.9s), with a "?" burst if the hook is a question
  - a BREAKING / VICEWIRE NEWS banner sliding in top-left
  - the VICEWIRE logo bug top-right throughout
  - word-by-word captions (2–4 words, current word pink, pop-in) in the lower-middle
    third
  - 3+ animated pop-ups, real source screenshots and a "MY TAKE" stamp
  - RGB-split glitch on every cut, a slow push-in on shots and zoom punches on
    emphasis words
  - a neon progress bar along the bottom
  - an end card for the last 2s (the question plus FOLLOW @VicewireUK)
  - subtle grain and vignette, light enough to keep the gameplay clear
- **Audio:** original clip audio muted; the voiceover is the only audio.
- **Output:** H.264 High, 1080x1920, 30fps, AAC 256k, -14 LUFS. Expect about
  130 MB for 27s, which is under TikTok's 287 MB app limit.
