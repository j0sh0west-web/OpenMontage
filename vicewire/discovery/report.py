"""Daily shortlist rendering: Markdown (chat) and a phone-friendly HTML page."""
from __future__ import annotations

import base64
import html
import urllib.request

from .models import Candidate
from .rights import gate

BADGE = {"A": "Owned", "B": "Stock licence", "C": "Creative Commons", "D": "Permission granted",
         "E": "Needs permission", "F": "Reference only"}


def ranked(cands: list[Candidate]) -> list[Candidate]:
    return sorted((c for c in cands if c.shortlisted), key=lambda c: (gate(c)[0], c.score.overall), reverse=True)


def markdown(cands: list[Candidate], day: str) -> str:
    sl = ranked(cands)
    lines = [f"# VICEWIRE discovery — {day}",
             f"{len(cands)} candidates · {sum(c.score.method == 'vision' for c in cands)} vision-scored · {len(sl)} shortlisted (≥7/10)", ""]
    for i, c in enumerate(sl, 1):
        ok, why = gate(c)
        s = c.score
        lines += [f"## {i}. {c.title}  — **{s.overall}/10**  `{c.uid}`",
                  f"{c.url} · by {c.creator or 'unknown'} ({c.source})",
                  f"Vehicle {s.vehicle} · Environment {s.environment} · Architecture {s.architecture} · Character {s.character} · Lighting {s.lighting}",
                  f"Rights: **{c.rights.rights_class.value} – {BADGE[c.rights.rights_class.value]}** ({c.rights.licence}) → {'✅' if ok else '⛔'} {why}"]
        if c.timestamps:
            lines.append("Timestamps: " + "; ".join(c.timestamps))
        lines += [f"Comparison: {c.comparison}", "Hooks:"] + [f"- {h}" for h in c.hooks]
        lines += [f"Formats: {', '.join(c.formats)}"] + [f"⚠️ {f}" for f in c.rights.flags] + [""]
    return "\n".join(lines)


def _inline(url: str) -> str:
    """Artifact pages block remote images: embed the (small) thumbnail as a data URI."""
    if not url:
        return ""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "VicewireDiscovery/0.1"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return "data:image/jpeg;base64," + base64.b64encode(r.read()[:400_000]).decode()
    except Exception:
        return ""


def page(cands: list[Candidate], day: str, inline_images: bool = True) -> str:
    e = html.escape
    cards = []
    for i, c in enumerate(ranked(cands), 1):
        ok, why = gate(c)
        s = c.score
        rc = c.rights.rights_class.value
        cards.append(f"""<article class="card">
<div class="top"><span class="rank">#{i}</span><span class="score">{s.overall}<small>/10</small></span>
<span class="badge {'ok' if ok else 'no'}">{rc} · {BADGE[rc]}</span></div>
{(lambda src: f'<img src="{src}" alt="">' if src else '')(_inline(c.thumbnail_url) if inline_images else e(c.thumbnail_url))}
<h2><a href="{e(c.url)}" target="_blank" rel="noopener">{e(c.title)}</a></h2>
<p class="meta">{e(c.creator or 'unknown')} · {e(c.source)} · id <code>{c.uid}</code></p>
<p class="axes">🚗 {s.vehicle} · 🌴 {s.environment} · 🏛 {s.architecture} · 🕶 {s.character} · 🌅 {s.lighting}</p>
<p><b>Compare:</b> {e(c.comparison)}</p>
<ol class="hooks">{''.join(f'<li>{e(h)}</li>' for h in c.hooks)}</ol>
<p class="meta">{e(', '.join(c.formats))}{(' · ' + e('; '.join(c.timestamps))) if c.timestamps else ''}</p>
<p class="rights">{'✅' if ok else '⛔'} {e(why)}</p>
{''.join(f'<p class="flag">⚠️ {e(f)}</p>' for f in c.rights.flags)}
<p class="act">To proceed, tell Claude: <code>approve {c.uid}</code></p></article>""")
    body = "\n".join(cards) or "<p>No candidates reached 7/10 yet. The daily run fills this page; nothing is padded to hit targets.</p>"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>VICEWIRE Shortlist</title>
<style>
:root{{--bg:#fbf7f4;--fg:#1d1a1f;--mut:#6b6470;--card:#fff;--acc:#d6336c;--ok:#1f7a4d;--no:#a33;--line:#eadfe3}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--bg:#141217;--fg:#f2edf3;--mut:#a59cab;--card:#1e1b22;--acc:#ff6fa3;--ok:#4fc28a;--no:#ff7b7b;--line:#2e2933}}}}
:root[data-theme="dark"]{{--bg:#141217;--fg:#f2edf3;--mut:#a59cab;--card:#1e1b22;--acc:#ff6fa3;--ok:#4fc28a;--no:#ff7b7b;--line:#2e2933}}
body{{margin:0;background:var(--bg);color:var(--fg);font:16px/1.45 -apple-system,system-ui,sans-serif}}
main{{max-width:680px;margin:0 auto;padding:16px}}h1{{font-size:1.4rem;margin:.2em 0}}
.sum{{color:var(--mut);margin-bottom:16px}}.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px;margin:0 0 16px}}
.top{{display:flex;gap:10px;align-items:center}}.rank{{color:var(--mut)}}.score{{font-weight:700;font-size:1.3rem;color:var(--acc)}}
.badge{{margin-left:auto;font-size:.8rem;padding:3px 8px;border-radius:99px;border:1px solid}}.ok{{color:var(--ok)}}.no{{color:var(--no)}}
img{{width:100%;border-radius:10px;margin:10px 0;aspect-ratio:16/9;object-fit:cover}}h2{{font-size:1.05rem;margin:.3em 0}}
a{{color:inherit}}.meta,.flag{{color:var(--mut);font-size:.85rem}}.hooks{{padding-left:1.2em}}code{{font-size:.85em}}
.act{{border-top:1px solid var(--line);padding-top:8px;font-size:.9rem}}
</style></head><body><main><h1>VICEWIRE real-world GTA VI shortlist</h1>
<p class="sum">{day} · {len(cands)} found · {len(ranked(cands))} at 7/10 or higher · nothing gets published without your approval</p>
{body}</main></body></html>"""
