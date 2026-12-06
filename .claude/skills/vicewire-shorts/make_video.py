#!/usr/bin/env python3
"""
VICEWIRE short-form news builder (1080x1920, 30fps, H.264/AAC, ~-14 LUFS).

Usage:
    python make_video.py 1                 # build video 1 from scripts/01.json
    python make_video.py 1 --force-tts     # regenerate the ElevenLabs voiceover
    python make_video.py 1 --force-whisper # re-run Whisper word timings
    python make_video.py 1 --stills        # also dump a few preview stills
    python make_video.py --captions        # only (re)write captions.txt

Pop-up kinds in scripts/NN.json: stat, quote, badge, arrow, source (real screenshots
from grab_source.py, every story MUST have them), plus an automatic "MY TAKE" stamp.

Run from the project folder (or pass --project DIR). Inputs, relative to it:
    clean/A_clean.mp4, B_clean.mp4, C_clean.mp4   facecam-free 1080x1920 gameplay
    scripts/NN.json                                script, graphics and footage plan
    assets/fonts/                                  Anton + Inter
Env:
    ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID        (the key is never printed)

For a new story: copy a scripts/NN.json, edit it, run `python make_video.py NN`.
"""
import argparse
import difflib
import json
import math
import os
import random
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SKILL_DIR = Path(__file__).resolve().parent
ROOT = Path.cwd()          # project folder; override with --project
W, H, FPS = 1080, 1920, 30

PINK = (255, 46, 136)
PURPLE = (138, 43, 226)
CYAN = (0, 229, 255)
INK = (11, 6, 20)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
COLORS = {"pink": PINK, "cyan": CYAN, "purple": PURPLE}

# 9:16 safe area: avoid bottom 300px and right 150px (platform UI)
SAFE_L, SAFE_R, SAFE_T, SAFE_B = 60, W - 150, 150, H - 300
SAFE_CX = (SAFE_L + SAFE_R) // 2

FONTS = next((d for d in (SKILL_DIR / "assets" / "fonts", Path.cwd() / "assets" / "fonts")
              if (d / "Anton-Regular.ttf").exists()), SKILL_DIR / "assets" / "fonts")
F_HEAD = str(FONTS / "Anton-Regular.ttf")
F_BOLD = str(FONTS / "Inter-ExtraBold.otf")
F_BLACK = str(FONTS / "Inter-Black.otf")
F_SEMI = str(FONTS / "Inter-SemiBold.otf")

END_CARD = 2.0      # seconds
TAIL = 0.8          # silence after the voiceover so the end card can breathe
HOOK_DUR = 1.9
GLITCH_FRAMES = 3   # frames either side of a cut


# ----------------------------------------------------------------------------- utils
def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def ffprobe_duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out_cubic(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_in_cubic(x):
    x = clamp(x)
    return x ** 3


def ease_out_back(x, s=1.9):
    x = clamp(x)
    return 1 + (s + 1) * (x - 1) ** 3 + s * (x - 1) ** 2


def norm_tok(w):
    return re.sub(r"[^a-z0-9]", "", w.lower())


# ----------------------------------------------------------------------------- voiceover
def tts(text, out_path):
    import requests
    key = os.environ.get("ELEVENLABS_API_KEY")
    voice = os.environ.get("ELEVENLABS_VOICE_ID")
    if not key or not voice:
        sys.exit("Set ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID first.")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_44100_128"
    # Eleven v4 (most emotive; faithful to cloned timbre/cadence). Personality comes from
    # [audio tags] in tts_text. v4 only takes stability + similarity (no style/speed).
    # Stability 0.5 = "balanced", picked by the user over 0.35 and v3. Higher stability
    # (0.65+) made the clone monotone; style 0.6 on v2 made it sound American.
    payload = {
        "text": text,
        "model_id": "eleven_v4",
        "voice_settings": {"stability": 0.5, "similarity_boost": 1.0},
    }
    r = requests.post(url, json=payload, timeout=180,
                      headers={"xi-api-key": key, "accept": "audio/mpeg"})
    if r.status_code != 200:
        sys.exit(f"ElevenLabs error {r.status_code}: {r.text[:300]}")
    out_path.write_bytes(r.content)
    print(f"  voiceover -> {out_path.name}")


def whisper_words(mp3, cache):
    from faster_whisper import WhisperModel
    model = WhisperModel("small.en", device="cpu", compute_type="int8")
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp3), "-ac", "1", "-ar", "16000",
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    audio = np.frombuffer(pcm, np.float32)
    segs, _ = model.transcribe(audio, word_timestamps=True, beam_size=5, vad_filter=False,
                               language="en")
    words = [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3)}
             for s in segs for w in s.words]
    cache.write_text(json.dumps(words, indent=1))
    print(f"  whisper -> {cache.name} ({len(words)} words)")
    return words


def align(script_text, wwords):
    """Map every script token onto Whisper timings (script spelling wins for captions)."""
    toks = script_text.split()
    a = [norm_tok(t) for t in toks]
    b = [norm_tok(w["w"]) for w in wwords]
    times = [None] * len(toks)
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            ww = wwords[blk.b + k]
            times[blk.a + k] = (ww["s"], ww["e"])
    # fill gaps by spreading unmatched tokens across the gap
    i = 0
    n = len(toks)
    while i < n:
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < n and times[j] is None:
            j += 1
        t0 = times[i - 1][1] if i > 0 else (wwords[0]["s"] if wwords else 0.0)
        t1 = times[j][0] if j < n else (wwords[-1]["e"] if wwords else t0 + 0.4 * (j - i))
        if t1 <= t0:
            t1 = t0 + 0.3 * (j - i)
        step = (t1 - t0) / (j - i)
        for k in range(i, j):
            times[k] = (t0 + step * (k - i), t0 + step * (k - i + 1))
        i = j
    out = []
    for t, (s, e) in zip(toks, times):
        disp = t.strip('.,"“”:;!').upper()
        if disp.endswith("?"):
            disp = disp  # keep question marks
        out.append({"w": disp, "n": norm_tok(t), "s": s, "e": max(e, s + 0.06), "raw": t})
    return out


def loudnorm(src, dst):
    """Two-pass EBU R128 normalisation to -14 LUFS."""
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-af",
                        "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = json.loads(p.stderr[p.stderr.rfind("{"):p.stderr.rfind("}") + 1])
    af = ("loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={input_i}:measured_TP={input_tp}:"
          "measured_LRA={input_lra}:measured_thresh={input_thresh}:offset={target_offset}:"
          "linear=true").format(**m)
    run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", af, "-ar", "48000", "-ac", "2",
         str(dst)])


# ----------------------------------------------------------------------------- footage plan
def luma_profile(clip, cache):
    if cache.exists():
        return json.loads(cache.read_text())
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-vf",
                        "fps=2,scale=36:64,format=gray", "-f", "rawvideo", "-"],
                       capture_output=True, check=True)
    arr = np.frombuffer(p.stdout, np.uint8).reshape(-1, 64 * 36)
    prof = [float(x) for x in arr.mean(axis=1)]
    cache.write_text(json.dumps(prof))
    return prof


def plan_segments(cfg, total, words, clip_lens, lumas, rng):
    order = cfg["footage"]
    fast = cfg.get("cut_style") == "fast"
    lo, hi = (2.0, 3.0) if fast else (3.0, 4.5)

    # clip sequence
    def seq_gen():
        # first pass in the story's order, then a fresh shuffle every round so the
        # clip order never repeats in a pattern (and never the same clip twice in a row)
        prev = list(order)
        yield from prev
        while True:
            for _ in range(50):
                nxt = list(order)
                rng.shuffle(nxt)
                if len(nxt) < 2 or (nxt != prev and nxt[0] != prev[-1]):
                    break
            prev = nxt
            yield from prev

    # boundaries snapped to word starts for punchier cuts
    starts = [w["s"] for w in words]
    bounds = [0.0]
    t = 0.0
    while True:
        d = rng.uniform(lo, hi)
        nt = t + d
        if total - nt < lo * 0.8:
            break
        near = [s for s in starts if abs(s - nt) < 0.35 and s - t > lo * 0.75]
        if near:
            nt = min(near, key=lambda s: abs(s - nt))
        bounds.append(nt)
        t = nt
    bounds.append(total)

    cursors = {c: rng.uniform(0.0, clip_lens[c] * 0.45) for c in set(order)}
    segs = []
    gen = seq_gen()
    for i in range(len(bounds) - 1):
        c = next(gen)
        dur = bounds[i + 1] - bounds[i]
        L = clip_lens[c]
        prof = lumas[c]
        start = None
        cur = cursors[c]
        for attempt in range(int(L * 2) + 2):
            s = cur + attempt * 0.5
            if s + dur > L - 0.15:
                s = (s + dur) % (L - dur - 0.15) if L - dur - 0.15 > 0 else 0.0
            a, b = int(s * 2), int((s + dur) * 2) + 1
            if prof[a:b] and min(prof[a:b]) > 22:
                start = s
                break
        if start is None:
            start = 0.0
        cursors[c] = start + dur + 0.5
        if cursors[c] + 1.5 > L:
            cursors[c] = rng.uniform(0, 3)
        moves = ["in", "out", "pan_l", "pan_r", "rise", "in"]
        prev_mv = segs[-1]["move"] if segs else None
        mv = rng.choice([m for m in moves if m != prev_mv])
        segs.append({"clip": c, "t0": bounds[i], "t1": bounds[i + 1], "src": round(start, 3),
                     "move": mv})
    return segs


# ----------------------------------------------------------------------------- drawing kit
_fc = {}


def font(path, size):
    k = (path, int(size))
    if k not in _fc:
        _fc[k] = ImageFont.truetype(path, int(size))
    return _fc[k]


def colorize(mask, color, mul=1.0):
    layer = Image.new("RGBA", mask.size, color + (0,))
    layer.putalpha(mask if mul == 1.0 else mask.point(lambda v: int(min(255, v * mul))))
    return layer


def text_sprite(text, path, size, fill=WHITE, stroke=0, stroke_fill=BLACK, glow=None,
                glow_r=16, glow_mul=1.6, shadow=0):
    f = font(path, size)
    l, t, r, b = f.getbbox(text, stroke_width=stroke)
    pad = (glow_r * 2 if glow else 6) + shadow + 4
    w, h = r - l + 2 * pad, b - t + 2 * pad
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    org = (pad - l, pad - t)
    if glow:
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).text(org, text, font=f, fill=255, stroke_width=max(stroke, 2))
        img.alpha_composite(colorize(m.filter(ImageFilter.GaussianBlur(glow_r)), glow, glow_mul))
        img.alpha_composite(colorize(m.filter(ImageFilter.GaussianBlur(glow_r / 3)), glow, 0.9))
    if shadow:
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).text((org[0] + shadow, org[1] + shadow), text, font=f, fill=200,
                               stroke_width=stroke)
        img.alpha_composite(colorize(m.filter(ImageFilter.GaussianBlur(4)), BLACK))
    ImageDraw.Draw(img).text(org, text, font=f, fill=fill + (255,), stroke_width=stroke,
                             stroke_fill=stroke_fill + (255,))
    img.info["pad"] = pad
    return img


def neon_panel(w, h, border=PINK, fill=INK + (228,), bw=5, radius=24, glow_r=18, pad=34):
    img = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    m = Image.new("L", img.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((pad, pad, pad + w, pad + h), radius, outline=255,
                                        width=bw + 6)
    img.alpha_composite(colorize(m.filter(ImageFilter.GaussianBlur(glow_r)), border, 1.8))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((pad, pad, pad + w, pad + h), radius, fill=fill, outline=border + (255,),
                        width=bw)
    return img, pad


def icon(kind, size=110, bg=PURPLE, fg=WHITE):
    S = size * 4
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((0, 0, S - 1, S - 1), fill=bg + (255,))
    d.ellipse((10, 10, S - 11, S - 11), outline=WHITE + (90,), width=10)
    c = S / 2
    lw = int(S * 0.075)
    f = fg + (255,)
    if kind == "x":
        o = S * 0.23
        d.line((c - o, c - o, c + o, c + o), fill=f, width=lw)
        d.line((c - o, c + o, c + o, c - o), fill=f, width=lw)
    elif kind == "calendar":
        x0, y0, x1, y1 = c - S * .24, c - S * .18, c + S * .24, c + S * .24
        d.rounded_rectangle((x0, y0, x1, y1), 18, outline=f, width=lw // 2 + 4)
        d.rectangle((x0, y0, x1, y0 + S * .1), fill=f)
        for xx in (x0 + S * .12, x1 - S * .12):
            d.line((xx, y0 - S * .07, xx, y0 + S * .04), fill=f, width=lw // 2 + 4)
        d.text((c, c + S * .07), "?", font=font(F_BLACK, int(S * .26)), fill=f, anchor="mm")
    elif kind == "clock":
        r = S * .26
        d.ellipse((c - r, c - r, c + r, c + r), outline=f, width=lw // 2 + 6)
        d.line((c, c, c, c - r * .7), fill=f, width=lw // 2 + 6)
        d.line((c, c, c + r * .5, c + r * .2), fill=f, width=lw // 2 + 6)
    elif kind == "trophy":
        d.pieslice((c - S * .2, c - S * .32, c + S * .2, c + S * .12), 0, 180, fill=f)
        d.rectangle((c - S * .2, c - S * .26, c + S * .2, c - S * .1), fill=f)
        d.arc((c - S * .3, c - S * .24, c - S * .1, c - S * .02), 90, 270, fill=f, width=lw // 2)
        d.arc((c + S * .1, c - S * .24, c + S * .3, c - S * .02), 270, 90, fill=f, width=lw // 2)
        d.rectangle((c - S * .04, c + S * .1, c + S * .04, c + S * .2), fill=f)
        d.rectangle((c - S * .14, c + S * .2, c + S * .14, c + S * .27), fill=f)
    elif kind == "music":
        d.ellipse((c - S * .24, c + S * .06, c - S * .06, c + S * .22), fill=f)
        d.ellipse((c + S * .04, c + S * .0, c + S * .22, c + S * .16), fill=f)
        d.line((c - S * .07, c + S * .14, c - S * .07, c - S * .22), fill=f, width=lw // 2 + 4)
        d.line((c + S * .21, c + S * .08, c + S * .21, c - S * .28), fill=f, width=lw // 2 + 4)
        d.polygon([(c - S * .07, c - S * .22), (c + S * .21, c - S * .28),
                   (c + S * .21, c - S * .18), (c - S * .07, c - S * .12)], fill=f)
    elif kind in ("down", "up"):
        sgn = 1 if kind == "down" else -1
        pts = [(c - S * .26, c - sgn * S * .18), (c - S * .06, c + sgn * S * .0),
               (c + S * .06, c - sgn * S * .08), (c + S * .22, c + sgn * S * .14)]
        d.line(pts, fill=f, width=lw // 2 + 6, joint="curve")
        tip = pts[-1]
        d.polygon([tip, (tip[0] - S * .14, tip[1] + sgn * S * .0),
                   (tip[0] + S * .0, tip[1] - sgn * S * .14)], fill=f)
    elif kind == "dollar":
        d.text((c, c), "$", font=font(F_BLACK, int(S * .55)), fill=f, anchor="mm")
    elif kind == "gamepad":
        d.rounded_rectangle((c - S * .3, c - S * .14, c + S * .3, c + S * .16), 60, fill=f)
        bgc = bg + (255,)
        d.rectangle((c - S * .2, c - S * .025, c - S * .08, c + S * .035), fill=bgc)
        d.rectangle((c - S * .17, c - S * .06, c - S * .11, c + S * .07), fill=bgc)
        for dx, dy in ((.13, -.03), (.2, .04)):
            d.ellipse((c + S * dx - 18, c + S * dy - 18, c + S * dx + 18, c + S * dy + 18),
                      fill=bgc)
    elif kind == "news":
        d.rounded_rectangle((c - S * .25, c - S * .2, c + S * .25, c + S * .22), 16, outline=f,
                            width=lw // 2 + 4)
        for k, yy in enumerate((-.1, 0.0, .1)):
            d.line((c - S * .17, c + S * yy, c + S * (.17 if k else .02), c + S * yy), fill=f,
                   width=lw // 2)
    else:  # question
        d.text((c, c), "?", font=font(F_BLACK, int(S * .6)), fill=f, anchor="mm")
    return img.resize((size, size), Image.LANCZOS)


def place(base, spr, cx, cy, scale=1.0, alpha=1.0, angle=0.0):
    if spr is None or scale <= 0.02 or alpha <= 0.01:
        return
    s = spr
    if angle:
        s = s.rotate(angle, resample=Image.BICUBIC, expand=True)
    if abs(scale - 1) > 0.004:
        s = s.resize((max(1, int(s.width * scale)), max(1, int(s.height * scale))),
                     Image.BICUBIC)
    if alpha < 0.995:
        s = s.copy()
        s.putalpha(s.getchannel("A").point(lambda v, a=alpha: int(v * a)))
    base.paste(s, (int(cx - s.width / 2), int(cy - s.height / 2)), s)


def stack(sprites, gap=0, align="center"):
    w = max(s.width for s in sprites)
    h = sum(s.height for s in sprites) + gap * (len(sprites) - 1)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    y = 0
    for s in sprites:
        x = (w - s.width) // 2 if align == "center" else 0
        img.alpha_composite(s, (x, y))
        y += s.height + gap
    return img


def wrap_words(text, path, size, maxw):
    f = font(path, size)
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if f.getlength(t) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


# ----------------------------------------------------------------------------- graphics
class Graphics:
    def __init__(self, cfg, words, total):
        self.cfg, self.words, self.T = cfg, words, total
        self.end0 = total - END_CARD
        self.rng = random.Random(7)
        self._build_static()
        self._build_captions()
        self._build_popups()

    # -- static sprites
    def _build_static(self):
        # logo bug
        vice = text_sprite("VICE", F_HEAD, 58, WHITE, stroke=2, stroke_fill=INK, glow=PURPLE,
                           glow_r=10, glow_mul=0.9)
        wire = text_sprite("WIRE", F_HEAD, 58, PINK, stroke=2, stroke_fill=INK, glow=PURPLE,
                           glow_r=10, glow_mul=0.9)
        pv = vice.info["pad"]
        logo = Image.new("RGBA", (vice.width + wire.width - 2 * pv + 4, vice.height + 14),
                         (0, 0, 0, 0))
        logo.alpha_composite(vice, (0, 0))
        logo.alpha_composite(wire, (vice.width - 2 * pv + 4, 0))
        d = ImageDraw.Draw(logo)
        y = vice.height - pv + 2
        d.rectangle((pv, y, logo.width - pv, y + 5), fill=CYAN + (255,))
        self.logo = logo
        (ROOT / "assets").mkdir(exist_ok=True)
        self.logo.save(ROOT / "assets" / "vicewire_logo.png")

        # banner
        label = self.cfg.get("banner", "BREAKING").upper()
        t1 = text_sprite(label, F_HEAD, 50, WHITE)
        t2 = text_sprite("VICEWIRE NEWS" if label != "VICEWIRE NEWS" else "GTA VI DESK",
                         F_BOLD, 26, WHITE)
        p1, p2 = t1.info["pad"], t2.info["pad"]
        w1 = t1.width - 2 * p1 + 70
        w2 = t2.width - 2 * p2 + 40
        hgt = 78
        ban = Image.new("RGBA", (w1 + w2 + 40, hgt + 40), (0, 0, 0, 0))
        m = Image.new("L", ban.size, 0)
        ImageDraw.Draw(m).polygon([(20, 20), (20 + w1 + w2, 20), (20 + w1 + w2 - 18, 20 + hgt),
                                   (20, 20 + hgt)], fill=255)
        ban.alpha_composite(colorize(m.filter(ImageFilter.GaussianBlur(12)), PINK, 1.3))
        d = ImageDraw.Draw(ban)
        d.polygon([(20 + w1 - 14, 20), (20 + w1 + w2, 20), (20 + w1 + w2 - 18, 20 + hgt),
                   (20 + w1 - 32, 20 + hgt)], fill=INK + (240,))
        d.polygon([(20, 20), (20 + w1, 20), (20 + w1 - 18, 20 + hgt), (20, 20 + hgt)],
                  fill=PINK + (255,))
        ban.alpha_composite(t1, (20 + 46 - p1, 20 + (hgt - t1.height) // 2))
        ban.alpha_composite(t2, (20 + w1 + 6 - p2, 20 + (hgt - t2.height) // 2))
        self.banner = ban
        self.banner_dot = (20 + 24, 20 + hgt // 2)

        # hook
        hook = self.cfg["hook"].upper()
        lines = wrap_words(hook, F_HEAD, 150, 820)
        size = 150 if len(lines) <= 2 else 124
        lines = wrap_words(hook, F_HEAD, size, 820)
        sprs = []
        for i, ln in enumerate(lines):
            sprs.append(text_sprite(ln, F_HEAD, size, WHITE if i % 2 == 0 else CYAN, glow=PINK,
                                    glow_r=22, glow_mul=1.7, stroke=2, stroke_fill=INK))
        txt = stack(sprs, gap=-int(sprs[0].info["pad"] * 1.6))
        tag = text_sprite("VICEWIRE HOT TAKE", F_BLACK, 30, PINK)
        panel, pp = neon_panel(min(900, txt.width - 20), txt.height - 40 + tag.height,
                               border=PURPLE, fill=INK + (205,), radius=28)
        hookimg = Image.new("RGBA", panel.size, (0, 0, 0, 0))
        hookimg.alpha_composite(panel)
        hookimg.alpha_composite(tag, ((panel.width - tag.width) // 2, pp + 4))
        hookimg.alpha_composite(txt, ((panel.width - txt.width) // 2,
                                      pp + tag.height - 40 + 6))
        self.hook = hookimg
        self.hook_cyan = colorize(hookimg.getchannel("A"), CYAN, 0.7)
        self.hook_pink = colorize(hookimg.getchannel("A"), PINK, 0.7)
        self.qburst = self._burst("?") if hook.endswith("?") else None

        # end card
        q = self.cfg["question"].upper()
        qlines = wrap_words(q, F_HEAD, 118, 840)
        qs = 118 if len(qlines) <= 4 else 96
        qlines = wrap_words(q, F_HEAD, qs, 840)
        qsprs = [text_sprite(ln, F_HEAD, qs, WHITE if i < len(qlines) - 1 else PINK, glow=PURPLE,
                             glow_r=20, glow_mul=1.5) for i, ln in enumerate(qlines)]
        self.endq = stack(qsprs, gap=-int(qsprs[0].info["pad"] * 1.7))
        fol = text_sprite("FOLLOW @VicewireUK", F_BLACK, 48, INK)
        pfw = fol.width - 2 * fol.info["pad"] + 70
        pill, ppad = neon_panel(pfw, 96, border=CYAN, fill=CYAN + (255,), radius=48, bw=3)
        pill.alpha_composite(fol, ((pill.width - fol.width) // 2,
                                   (pill.height - fol.height) // 2))
        self.endfollow = pill
        self.endlogo = self.logo.resize((int(self.logo.width * 1.5),
                                         int(self.logo.height * 1.5)), Image.LANCZOS)

        # vignette + grain (numpy)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        r = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2)
        vig = 1.0 - 0.26 * np.clip(r - 0.55, 0, 1) ** 1.6 / (0.6 ** 1.6)
        self.vig16 = (np.clip(vig, 0.65, 1.0) * 256).astype(np.uint16)[..., None]
        nr = np.random.default_rng(3)
        self.grain = [nr.normal(0, 3.0, (H, W, 1)).astype(np.int16) for _ in range(6)]

    def _burst(self, ch):
        S = 260
        img = Image.new("RGBA", (S + 80, S + 80), (0, 0, 0, 0))
        c = (S + 80) / 2
        pts = []
        for k in range(24):
            r = S / 2 if k % 2 == 0 else S / 2 * 0.72
            a = math.pi * 2 * k / 24
            pts.append((c + r * math.cos(a), c + r * math.sin(a)))
        m = Image.new("L", img.size, 0)
        ImageDraw.Draw(m).polygon(pts, fill=255)
        img.alpha_composite(colorize(m.filter(ImageFilter.GaussianBlur(16)), PINK, 1.5))
        d = ImageDraw.Draw(img)
        d.polygon(pts, fill=PINK + (255,))
        d.text((c, c + 6), ch, font=font(F_HEAD, 170), fill=WHITE + (255,), anchor="mm",
               stroke_width=3, stroke_fill=INK + (255,))
        return img

    # -- captions
    def _build_captions(self):
        groups, cur = [], []
        for i, w in enumerate(self.words):
            cur.append(i)
            end_punct = w["raw"].rstrip('"”').endswith((".", ",", "?", "!", ":"))
            nxt_gap = (self.words[i + 1]["s"] - w["e"]) if i + 1 < len(self.words) else 9
            if len(cur) >= 3 or (end_punct and len(cur) >= 2) or nxt_gap > 0.5 \
                    or (end_punct and len(cur) == 1 and groups and len(groups[-1]) >= 3):
                groups.append(cur)
                cur = []
        if cur:
            groups.append(cur)
        # merge stray singles into the previous group when it has room (max 4)
        merged = []
        for g in groups:
            if len(g) == 1 and merged and len(merged[-1]) < 4 and \
                    self.words[g[0]]["s"] - self.words[merged[-1][-1]]["e"] < 0.35:
                merged[-1] = merged[-1] + g
            else:
                merged.append(g)
        self.cap_groups = []
        for k, g in enumerate(merged):
            s = self.words[g[0]]["s"]
            e = self.words[merged[k + 1][0]]["s"] if k + 1 < len(merged) else \
                self.words[g[-1]]["e"] + 0.4
            e = min(e, self.words[g[-1]]["e"] + 0.6)
            self.cap_groups.append((s, e, g))
        self._capcache = {}

    def _cap_word(self, i, hot):
        k = (i, hot)
        if k not in self._capcache:
            self._capcache[k] = text_sprite(self.words[i]["w"], F_HEAD, 104,
                                            PINK if hot else WHITE, stroke=9, stroke_fill=BLACK,
                                            shadow=6)
        return self._capcache[k]

    def draw_captions(self, img, t):
        if t >= self.end0:
            return
        for s, e, g in self.cap_groups:
            if s <= t < e:
                break
        else:
            return
        cur = None
        for i in g:
            if self.words[i]["s"] <= t:
                cur = i
        sprs = [self._cap_word(i, i == cur) for i in g]
        pads = [sp.info["pad"] for sp in sprs]
        space = 26
        widths = [sp.width - 2 * p for sp, p in zip(sprs, pads)]
        # per-word scale (current word pops), laid out so neighbours never overlap
        wsc = [1.0 + 0.14 * (1 - ease_out_cubic((t - self.words[i]["s"]) / 0.14))
               if i == cur else 1.0 for i in g]
        total_w = sum(w * k for w, k in zip(widths, wsc)) + space * (len(g) - 1)
        fit = min(1.0, 860 / total_w)
        pop = 0.55 + 0.45 * ease_out_back((t - s) / 0.16)
        base_scale = fit * pop
        cy = 1385
        x = SAFE_CX - total_w * base_scale / 2
        for sp, w, k in zip(sprs, widths, wsc):
            ww = w * k * base_scale
            place(img, sp, x + ww / 2, cy, base_scale * k)
            x += ww + space * base_scale

    # -- popups
    def _find(self, phrase):
        toks = [norm_tok(p) for p in phrase.split()]
        ns = [w["n"] for w in self.words]
        for i in range(len(ns) - len(toks) + 1):
            if ns[i:i + len(toks)] == toks:
                return self.words[i]["s"]
        raise SystemExit(f"popup anchor '{phrase}' not found in narration")

    def _card(self, p):
        kind = p["kind"]
        col = COLORS.get(p.get("color", "pink"), PINK)
        if kind == "stat":
            big = text_sprite(p["text"], F_HEAD, 150, WHITE, stroke=3, stroke_fill=col, glow=col,
                              glow_r=20, glow_mul=1.0)
            sub = text_sprite(p.get("sub", ""), F_BOLD, 34, WHITE)
            ic = icon(p.get("icon", "question"), 96, bg=PURPLE)
            bw = big.width - 2 * big.info["pad"]
            sw = sub.width - 2 * sub.info["pad"]
            inner_w = max(bw + 96 + 30, sw) + 60
            inner_h = big.height - 2 * big.info["pad"] + sub.height - 2 * sub.info["pad"] + 80
            panel, pp = neon_panel(inner_w, inner_h, border=col)
            top = pp + 26
            panel.alpha_composite(ic, (pp + 30, top + (big.height - 2 * big.info["pad"] - 96) // 2
                                       + 6))
            panel.alpha_composite(big, (pp + 30 + 96 + 24 - big.info["pad"],
                                        top - big.info["pad"]))
            panel.alpha_composite(sub, (pp + 30 - sub.info["pad"],
                                        top + big.height - 2 * big.info["pad"] + 16
                                        - sub.info["pad"]))
            return panel
        if kind == "quote":
            lines = wrap_words(p["text"], F_HEAD, 92, 560)
            ts = stack([text_sprite(ln, F_HEAD, 92, WHITE) for ln in lines], gap=-14)
            lab = text_sprite(p.get("label", ""), F_BLACK, 28, CYAN)
            inner_w = max(ts.width, lab.width) + 120
            inner_h = ts.height + lab.height + 30
            panel, pp = neon_panel(inner_w, inner_h, border=CYAN)
            panel.alpha_composite(lab, (pp + 90, pp + 18))
            panel.alpha_composite(ts, (pp + 86, pp + 18 + lab.height - 14))
            d = ImageDraw.Draw(panel)
            d.rounded_rectangle((pp + 34, pp + 26, pp + 50, pp + inner_h - 26), 8,
                                fill=PINK + (255,))
            return panel
        if kind == "badge":
            ic = icon(p.get("icon", "question"), 120, bg=col if col != PINK else PURPLE)
            t1 = text_sprite(p["text"], F_HEAD, 78, WHITE)
            rows = [t1]
            if p.get("sub"):
                rows.append(text_sprite(p["sub"], F_BOLD, 32, col))
            txt = stack(rows, gap=-12, align="left")
            inner_w = 120 + 28 + txt.width + 30
            inner_h = max(130, txt.height)
            panel, pp = neon_panel(inner_w, inner_h, border=col, radius=70)
            panel.alpha_composite(ic, (pp + 8, pp + (inner_h - 120) // 2))
            panel.alpha_composite(txt, (pp + 120 + 22, pp + (inner_h - txt.height) // 2))
            return panel
        if kind == "arrow":
            t1 = text_sprite(p["text"], F_HEAD, 72, INK)
            tw = t1.width - 2 * t1.info["pad"]
            lab, pp = neon_panel(tw + 50, 100, border=CYAN, fill=CYAN + (255,), radius=14)
            lab.alpha_composite(t1, ((lab.width - t1.width) // 2, (lab.height - t1.height) // 2))
            S = 220
            arr = Image.new("RGBA", (S + 60, S + 60), (0, 0, 0, 0))
            m = Image.new("L", arr.size, 0)
            pts = [(30, 30 + S * .38), (30 + S * .55, 30 + S * .38), (30 + S * .55, 30 + S * .12),
                   (30 + S, 30 + S * .5), (30 + S * .55, 30 + S * .88), (30 + S * .55, 30 + S * .62),
                   (30, 30 + S * .62)]
            ImageDraw.Draw(m).polygon(pts, fill=255)
            arr.alpha_composite(colorize(m.filter(ImageFilter.GaussianBlur(14)), PINK, 1.6))
            ImageDraw.Draw(arr).polygon(pts, fill=PINK + (255,))
            arr = arr.rotate(-35, resample=Image.BICUBIC, expand=True)
            out = stack([lab, arr], gap=-60)
            return out
        if kind == "tag":
            t1 = text_sprite(p["text"], F_HEAD, 86, INK)
            tw = t1.width - 2 * t1.info["pad"]
            panel, pp = neon_panel(tw + 60, 118, border=PINK, fill=CYAN + (255,), radius=10, bw=6)
            panel.alpha_composite(t1, ((panel.width - t1.width) // 2,
                                       (panel.height - t1.height) // 2))
            return panel.rotate(5, resample=Image.BICUBIC, expand=True)
        if kind == "source":
            return [self._source_card(im, p.get("label") if i == 0 else None, i)
                    for i, im in enumerate(p["images"])]
        raise SystemExit(f"unknown popup kind {kind}")

    def _source_card(self, spec, label, idx, width=820):
        """A real screenshot framed as a neon 'receipt' card with a SOURCE tag."""
        if isinstance(spec, str):
            spec = {"file": spec}
        shot = Image.open(ROOT / spec["file"]).convert("RGB")
        if spec.get("crop"):
            shot = shot.crop(tuple(spec["crop"]))
        shot = shot.resize((width, int(shot.height * width / shot.width)), Image.LANCZOS)
        r = 18
        mask = Image.new("L", shot.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, shot.width - 1, shot.height - 1), r,
                                               fill=255)
        border = CYAN if idx % 2 == 0 else PINK
        panel, pp = neon_panel(shot.width + 12, shot.height + 12, border=border,
                               fill=WHITE + (255,), bw=6, radius=r + 6, glow_r=20)
        panel.paste(shot, (pp + 6, pp + 6), mask)
        if not label:
            return panel
        tag = text_sprite("SOURCE  \u2022  " + label.upper(), F_BLACK, 30, WHITE)
        tw = tag.width - 2 * tag.info["pad"] + 44
        th = 62
        out = Image.new("RGBA", (panel.width, panel.height + th - 10), (0, 0, 0, 0))
        out.alpha_composite(panel, (0, th - 10))
        d = ImageDraw.Draw(out)
        d.polygon([(pp, pp - 10), (pp + tw + 18, pp - 10), (pp + tw, pp + th - 10),
                   (pp, pp + th - 10)], fill=INK + (255,))
        d.rectangle((pp, pp - 10, pp + 10, pp + th - 10), fill=PINK + (255,))
        out.alpha_composite(tag, (pp + 26 - tag.info["pad"],
                                  pp - 10 + (th - tag.height) // 2))
        return out

    def _build_popups(self):
        specs = list(self.cfg["popups"])
        try:
            self._find("My take")
            specs.append({"kind": "tag", "text": "MY TAKE", "at": "My take", "dur": 1.6})
        except SystemExit:
            pass
        slots = [("left", 690), ("right", 790), ("left", 760), ("right", 680), ("left", 720)]
        self.popups = []
        for k, p in enumerate(specs):
            t0 = self._find(p["at"]) + p.get("offset", 0.0) - 0.08
            dur = p.get("dur", 2.5)
            t1 = min(t0 + dur, self.end0 - 0.05)
            spr = self._card(p)
            if p["kind"] == "source":
                self.popups.append({"t0": t0, "t1": t1, "spr": spr, "cx": SAFE_CX + 8,
                                    "cy": p.get("y", 820), "side": "center", "kind": "source",
                                    "k": k, "rot": {}})
                continue
            if p["kind"] == "tag":
                side, cy = "center", 1130
            else:
                side, cy = slots[k % len(slots)]
            maxw = SAFE_R - SAFE_L + 60
            if spr.width > maxw:
                spr = spr.resize((maxw, int(spr.height * maxw / spr.width)), Image.LANCZOS)
            if side == "left":
                cx = SAFE_L - 30 + spr.width / 2
            elif side == "right":
                cx = SAFE_R + 30 - spr.width / 2
            else:
                cx = SAFE_CX
            self.popups.append({"t0": t0, "t1": t1, "spr": spr, "cx": cx, "cy": cy,
                                "side": side, "kind": p["kind"], "k": k})
        self.popup_times = [p["t0"] + 0.08 for p in self.popups]

    def draw_popups(self, img, t):
        for p in self.popups:
            if not (p["t0"] <= t < p["t1"]):
                continue
            a_in = (t - p["t0"]) / 0.28
            a_out = (p["t1"] - t) / 0.22
            dirn = -1 if p["side"] == "left" else 1
            bob = math.sin((t - p["t0"]) * 5.0 + p["k"]) * 6
            if p["kind"] == "source":
                self._draw_source(img, p, t)
                continue
            if p["kind"] == "tag":   # stamp
                sc = 1.0 + 0.7 * (1 - ease_out_cubic(a_in / 0.8))
                sc *= ease_out_cubic(a_out) * 0.3 + 0.7 if a_out < 1 else 1
                shake = (self.rng.uniform(-8, 8) if a_in < 1.4 else 0)
                place(img, p["spr"], p["cx"] + shake, p["cy"] + shake, sc,
                      clamp(a_in * 2) * clamp(a_out))
                continue
            if a_in < 1:
                sc = 0.35 + 0.65 * ease_out_back(a_in)
                dx = dirn * 160 * (1 - ease_out_cubic(a_in))
                al = clamp(a_in * 2.5)
            elif a_out < 1:
                sc = 0.85 + 0.15 * a_out
                dx = dirn * 240 * ease_in_cubic(1 - a_out)
                al = clamp(a_out)
            else:
                sc, dx, al = 1.0, 0.0, 1.0
            place(img, p["spr"], p["cx"] + dx, p["cy"] + bob, sc, al)

    def _draw_source(self, img, p, t):
        layers = p["spr"]
        n = len(layers)
        for i, spr in enumerate(layers):
            t0 = p["t0"] + 0.32 * i
            if t < t0:
                continue
            a_in = (t - t0) / 0.38
            a_out = (p["t1"] - t) / 0.24
            depth = n - 1 - i                      # older cards sit back
            base_rot = (-3.5 if i % 2 == 0 else 3.0) * (1 if n > 1 else 0.6)
            ox, oy = (-14 * depth, -370 * depth + 185 * (n - 1)) if n > 1 else (0, 0)
            hold = (t - t0) / max(0.1, p["t1"] - t0)
            sc = (0.97 + 0.04 * hold) * (1 - 0.04 * depth)
            if a_in < 1:
                e = ease_out_back(a_in, 1.4)
                rot = base_rot - 9 * (1 - e)
                dy = 260 * (1 - ease_out_cubic(a_in))
                al = clamp(a_in * 3)
                sc *= 0.8 + 0.2 * e
                place(img, spr, p["cx"] + ox, p["cy"] + oy + dy, sc, al, angle=rot)
                continue
            if a_out < 1:
                dx = -520 * ease_in_cubic(1 - a_out)
                place(img, spr, p["cx"] + ox + dx, p["cy"] + oy, sc, clamp(a_out),
                      angle=base_rot)
                continue
            key = i
            if key not in p["rot"]:
                p["rot"][key] = spr.rotate(base_rot, resample=Image.BICUBIC, expand=True)
            place(img, p["rot"][key], p["cx"] + ox, p["cy"] + oy + math.sin(t * 2.2 + i) * 4,
                  sc)

    # -- the rest
    def draw_static(self, img, t):
        # logo bug, whole video
        place(img, self.logo, SAFE_R - self.logo.width / 2 + 6, 205)
        # banner slides in
        a = (t - 0.25) / 0.4
        if a > 0:
            x = SAFE_L - 20 + self.banner.width / 2 - (1 - ease_out_cubic(a)) * 700
            place(img, self.banner, x, 300)
            if (t * 2) % 2 < 1.3:   # pulsing live dot
                bx = x - self.banner.width / 2 + self.banner_dot[0]
                by = 300 - self.banner.height / 2 + self.banner_dot[1]
                d = ImageDraw.Draw(img)
                d.ellipse((bx - 9, by - 9, bx + 9, by + 9), fill=WHITE)

    def draw_hook(self, img, t):
        if t >= HOOK_DUR:
            return
        cx, cy = SAFE_CX, 760
        a_in = t / 0.32
        if t > HOOK_DUR - 0.3:
            a = (HOOK_DUR - t) / 0.3
            place(img, self.hook, cx, cy, 1.0 + 0.18 * (1 - a), clamp(a))
            return
        glitch = 1 - ease_out_cubic(t / 0.45)
        slide = (1 - ease_out_cubic(a_in)) * -260
        sc = 0.9 + 0.1 * ease_out_back(a_in)
        if glitch > 0.05:
            off = int(28 * glitch) + self.rng.randint(0, 10)
            place(img, self.hook_cyan, cx + slide - off, cy, sc, 0.8)
            place(img, self.hook_pink, cx + slide + off, cy, sc, 0.8)
            # sliced jitter
            spr = self.hook
            if abs(sc - 1) > 0.004:
                spr = spr.resize((int(spr.width * sc), int(spr.height * sc)), Image.BICUBIC)
            x0 = int(cx + slide - spr.width / 2)
            y0 = int(cy - spr.height / 2)
            n = 7
            hstep = spr.height // n + 1
            for k in range(n):
                strip = spr.crop((0, k * hstep, spr.width, min(spr.height, (k + 1) * hstep)))
                jx = int(self.rng.uniform(-60, 60) * glitch)
                img.paste(strip, (x0 + jx, y0 + k * hstep), strip)
        else:
            flick = 0.85 if (int(t * 30) % 11 == 0) else 1.0
            place(img, self.hook, cx + slide, cy, sc, flick)
        if self.qburst is not None and t > 0.35:
            b = (t - 0.35) / 0.3
            place(img, self.qburst, SAFE_R - 90, cy - self.hook.height / 2 + 10,
                  0.75 * ease_out_back(b), 1.0, angle=12 * math.sin(t * 6))

    def draw_end(self, img, t):
        if t < self.end0:
            return
        a = (t - self.end0) / 0.35
        ov = Image.new("RGBA", (W, H), INK + (int(185 * ease_out_cubic(a)),))
        img.paste(ov, (0, 0), ov)
        place(img, self.endlogo, SAFE_CX, 520, ease_out_back(a), clamp(a * 2))
        qy = 860 + 80 * (1 - ease_out_cubic(a))
        place(img, self.endq, SAFE_CX, qy, 0.85 + 0.15 * ease_out_back(a), clamp(a * 2))
        b = (t - self.end0 - 0.3) / 0.35
        if b > 0:
            pulse = 1 + 0.04 * math.sin((t - self.end0) * 9)
            place(img, self.endfollow, SAFE_CX, 860 + self.endq.height / 2 + 110,
                  ease_out_back(b) * pulse, clamp(b * 2))

    def draw_progress(self, img, t):
        frac = clamp(t / self.T)
        x1 = int(W * frac)
        if x1 < 2:
            return
        d = ImageDraw.Draw(img)
        y0 = H - 12
        # gradient pink -> purple -> cyan
        segs = 24
        for k in range(segs):
            xa = int(x1 * k / segs)
            xb = int(x1 * (k + 1) / segs)
            u = k / (segs - 1)
            if u < .5:
                c = tuple(int(PINK[i] + (PURPLE[i] - PINK[i]) * u * 2) for i in range(3))
            else:
                c = tuple(int(PURPLE[i] + (CYAN[i] - PURPLE[i]) * (u - .5) * 2) for i in range(3))
            d.rectangle((xa, y0, xb, H - 4), fill=c)
        d.ellipse((x1 - 9, y0 - 5, x1 + 9, H + 1), fill=WHITE)

    def overlay(self, img, t):
        self.draw_static(img, t)
        self.draw_popups(img, t)
        self.draw_captions(img, t)
        self.draw_hook(img, t)
        self.draw_end(img, t)
        self.draw_progress(img, t)


# ----------------------------------------------------------------------------- render
class ClipReader:
    def __init__(self, path, start, nframes):
        self.n = nframes
        self.p = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-i", str(path), "-frames:v",
             str(nframes), "-vf", f"fps={FPS},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt",
             "rgb24", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.last = None

    def read(self):
        buf = self.p.stdout.read(W * H * 3)
        if len(buf) == W * H * 3:
            self.last = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        return self.last

    def close(self):
        self.p.stdout.close()
        self.p.wait()


def render(n, cfg, words, segs, total, audio, out_path, stills=False):
    g = Graphics(cfg, words, total)
    emph = set(norm_tok(e) for e in cfg.get("emphasis", []))
    punches = []
    for w in words:
        if w["n"] in emph and (not punches or w["s"] - punches[-1] > 0.6):
            punches.append(w["s"])
    punches += g.popup_times
    punches.sort()
    cut_frames = [round(s["t0"] * FPS) for s in segs[1:]]

    enc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-i", str(audio), "-map", "0:v", "-map", "1:a",
         "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
         "-profile:v", "high", "-level", "4.2", "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
         "-t", f"{total:.3f}", "-movflags", "+faststart", str(out_path)],
        stdin=subprocess.PIPE)

    nframes = int(round(total * FPS))
    still_at = {int(x * FPS) for x in (0.5, 1.2, total * 0.3, total * 0.55, total * 0.8,
                                       total - 1.0)} if stills else set()
    rng = np.random.default_rng(11)
    seg_i = -1
    reader = None
    clip_paths = {c: ROOT / "clean" / f"{c}_clean.mp4" for c in set(cfg["footage"])}
    for f in range(nframes):
        t = f / FPS
        while seg_i + 1 < len(segs) and t >= segs[seg_i + 1]["t0"] - 1e-6:
            seg_i += 1
            if reader:
                reader.close()
            s = segs[seg_i]
            reader = ClipReader(clip_paths[s["clip"]], s["src"],
                                int(math.ceil((s["t1"] - s["t0"]) * FPS)) + 2)
        s = segs[seg_i]
        frame = reader.read()
        lt = t - s["t0"]
        dur = s["t1"] - s["t0"]
        # a different camera move per shot (push in, pull out, pan, rise) + zoom punch
        # on emphasis words, so consecutive shots never move the same way
        pr = lt / dur
        pe = pr * pr * (3 - 2 * pr)
        amt = 0.08 if dur >= 3.0 else 0.05
        mv = s.get("move", "in")
        ox = oy = 0.0
        if mv == "in":
            push = amt * pe
        elif mv == "out":
            push = amt * (1 - pe) + 0.01
        elif mv in ("pan_l", "pan_r"):
            push = 0.10
            ox = (1 if mv == "pan_l" else -1) * (pe - 0.5) * 0.85
        else:  # rise
            push = 0.09
            oy = (0.5 - pe) * 0.85
        punch = 0.0
        for pt in punches:
            dt = t - pt
            if -0.05 <= dt < 0.45:
                punch += 0.075 * (min(1, (dt + 0.05) / 0.06)) * math.exp(-max(dt, 0) / 0.13)
        z = 1.0 + push + punch
        im = Image.fromarray(frame)
        if z > 1.001:
            cw, ch = W / z, H / z
            cx = W / 2 + ox * (W - cw) / 2
            cy = H / 2 + oy * (H - ch) / 2
            im = im.resize((W, H), Image.LANCZOS,
                           box=(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2))
        arr = np.asarray(im)
        # RGB-split glitch around cuts
        dcut = min((abs(f - cf) for cf in cut_frames), default=99)
        if dcut <= GLITCH_FRAMES:
            k = int(34 * (1 - dcut / (GLITCH_FRAMES + 1))) + 4
            arr = arr.copy()
            arr[:, :, 0] = np.roll(arr[:, :, 0], k, axis=1)
            arr[:, :, 2] = np.roll(arr[:, :, 2], -k, axis=1)
            for _ in range(5):
                y0 = int(rng.integers(0, H - 120))
                hh = int(rng.integers(20, 120))
                arr[y0:y0 + hh] = np.roll(arr[y0:y0 + hh], int(rng.integers(-80, 80)), axis=1)
            if dcut == 0:
                arr = np.clip(arr.astype(np.int16) + 40, 0, 255).astype(np.uint8)
        # vignette + grain
        a16 = (arr.astype(np.uint16) * g.vig16) >> 8
        gr = g.grain[f % len(g.grain)]
        arr = np.clip(a16.astype(np.int16) + gr, 0, 255).astype(np.uint8)
        img = Image.fromarray(arr)
        g.overlay(img, t)
        enc.stdin.write(img.tobytes())
        if f in still_at:
            (ROOT / "previews").mkdir(exist_ok=True)
            img.save(ROOT / "previews" / f"{n:02d}_{t:05.2f}s.jpg", quality=88)
        if f % 150 == 0:
            print(f"  frame {f}/{nframes}", flush=True)
    reader.close()
    enc.stdin.close()
    enc.wait()
    if enc.returncode:
        sys.exit("encode failed")
    fix_loudness(out_path)


def measure_lufs(path):
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "ebur128", "-f", "null",
                        "-"], capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", p.stderr)
    return float(m[-1])


def fix_loudness(path, target=-14.0):
    """AAC encoding shifts loudness a little; nudge the final file back to target."""
    lufs = measure_lufs(path)
    if abs(lufs - target) > 0.3:
        tmp = path.with_suffix(".tmp.mp4")
        run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-c:v", "copy", "-af",
             f"volume={target - lufs:.2f}dB,alimiter=limit=0.89:level=false", "-c:a", "aac",
             "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", str(tmp)])
        tmp.replace(path)
        lufs = measure_lufs(path)
    print(f"  loudness: {lufs:.1f} LUFS")


# ----------------------------------------------------------------------------- main
def write_captions():
    out = []
    for p in sorted((ROOT / "scripts").glob("*.json")):
        c = json.loads(p.read_text())
        num = int(p.stem)
        out.append(f"VICEWIRE_{num:02d}_{c['slug']}.mp4\n{c['post_caption']}\n"
                   f"{' '.join(c['hashtags'])}\n")
    (ROOT / "captions.txt").write_text("\n".join(out))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("num", nargs="?", type=int)
    ap.add_argument("--force-tts", action="store_true")
    ap.add_argument("--force-whisper", action="store_true")
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--captions", action="store_true")
    ap.add_argument("--project", default=".", help="project folder (default: current dir)")
    a = ap.parse_args()
    global ROOT
    ROOT = Path(a.project).resolve()
    write_captions()
    if a.captions or a.num is None:
        return
    n = a.num
    cfg = json.loads((ROOT / "scripts" / f"{n:02d}.json").read_text())
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    print(f"VICEWIRE #{n}: {cfg['hook']}")

    vo = ROOT / f"vo_{n}.mp3"
    if a.force_tts or not vo.exists():
        tts(cfg.get("tts_text") or cfg["narration"], vo)
    wcache = build / f"vo_{n}_whisper.json"
    if a.force_whisper or a.force_tts or not wcache.exists():
        ww = whisper_words(vo, wcache)
    else:
        ww = json.loads(wcache.read_text())
    words = align(cfg["narration"], ww)
    (build / f"vo_{n}_aligned.json").write_text(json.dumps(words, indent=1))

    vo_dur = ffprobe_duration(vo)
    total = round(vo_dur + TAIL, 3)
    norm = build / f"vo_{n}_norm.wav"
    loudnorm(vo, norm)

    clip_lens, lumas = {}, {}
    for c in set(cfg["footage"]):
        cp = ROOT / "clean" / f"{c}_clean.mp4"
        clip_lens[c] = ffprobe_duration(cp)
        lumas[c] = luma_profile(cp, build / f"{c}_luma.json")
    segs = plan_segments(cfg, total, words, clip_lens, lumas, random.Random(1000 + n))
    (build / f"{n:02d}_segments.json").write_text(json.dumps(segs, indent=1))
    print("  cuts: " + " ".join(f"{s['clip']}@{s['src']:.1f}s({s['t1'] - s['t0']:.1f})"
                                for s in segs))

    out = ROOT / f"VICEWIRE_{n:02d}_{cfg['slug']}.mp4"
    render(n, cfg, words, segs, total, norm, out, stills=a.stills)
    print(f"  done -> {out.name} ({total:.1f}s)")


if __name__ == "__main__":
    main()
