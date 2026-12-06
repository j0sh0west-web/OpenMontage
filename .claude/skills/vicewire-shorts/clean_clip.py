#!/usr/bin/env python3
"""
Turn a 16:9 stream clip (with facecam, alert bar, burned-in captions) into a clean
1080x1920 30fps gameplay plate: a 3:4 gameplay slice centred on the character,
over a zoomed + blurred copy of the gameplay. No audio (voiceover replaces it).

    python clean_clip.py raw/A_raw.mp4 clean/A_clean.mp4
    python clean_clip.py IN OUT --top 0.095 --bottom 0.88 --right-limit 0.675

Fractions are of the source frame. Defaults match thenornirishgamer's stream layout
(Dec 2026): alert bar across the top ~9%, facecam bottom-right from x=0.685 and
y=0.685, live captions centred at y~0.90-0.96. ALWAYS check frames first: extract
a few, look at them, and adjust the fractions if the overlay layout changed.
"""
import argparse
import subprocess


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--top", type=float, default=0.095, help="crop below alert bar")
    ap.add_argument("--bottom", type=float, default=0.88, help="crop above burned captions")
    ap.add_argument("--right-limit", type=float, default=0.675,
                    help="background fill never uses pixels right of this (facecam)")
    ap.add_argument("--slice-x", type=float, default=1 / 3,
                    help="left edge of the 1/3-width foreground slice")
    ap.add_argument("--crf", type=int, default=10, help="near-lossless intermediate")
    a = ap.parse_args()
    if a.slice_x + 1 / 3 > a.right_limit + 0.002:
        raise SystemExit("foreground slice would overlap the facecam area")
    h = a.bottom - a.top
    fc = (f"[0:v]fps=30,split[a][b];"
          f"[a]crop=iw*{a.right_limit}:ih*{h}:0:ih*{a.top},scale=-2:1920:flags=lanczos,"
          f"crop=1080:1920,boxblur=24:2,eq=brightness=-0.12:saturation=1.2[bg];"
          f"[b]crop=iw/3:ih*{h}:iw*{a.slice_x}:ih*{a.top},scale=1080:-2:flags=lanczos,"
          f"unsharp=5:5:0.6[fg];[bg][fg]overlay=0:(H-h)/2,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a.src, "-filter_complex", fc,
                    "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "slow", "-crf",
                    str(a.crf), a.dst], check=True)
    print(f"saved {a.dst}")


if __name__ == "__main__":
    main()
