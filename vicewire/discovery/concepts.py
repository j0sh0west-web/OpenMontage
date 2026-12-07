"""Content opportunity generation (template-based, zero token cost) plus a
claims linter so nothing implies a real place/vehicle is officially in GTA VI."""
from __future__ import annotations

import re

from .models import Candidate

FORMATS = {
    "vehicle": ["vehicle comparison", "real-life vs GTA comparison"],
    "environment": ["location comparison", "real-life vs GTA comparison"],
    "architecture": ["location comparison", "narrated mini-documentary"],
    "character": ["character/style comparison", "funny viral moment"],
    "lighting": ["GTA VI-inspired visual transformation", "location comparison"],
}

HOOKS = {
    "vehicle": ["This {thing} wouldn't look out of place in Leonida.",
                "Tell me this {thing} isn't straight out of the GTA 6 trailer.",
                "Rockstar, you seeing this {thing}? Real life, not a mod."],
    "environment": ["Tell me this isn't a GTA 6 location.",
                    "{place} is basically GTA 6 in real life.",
                    "The GTA 6 developers really weren't exaggerating about {place}."],
    "architecture": ["This building is pure Vice City energy.",
                     "Real {place} vs the GTA 6 trailer — spot the difference.",
                     "Why {place} looks exactly like GTA 6 (it's not a coincidence)."],
    "character": ["This looks like something straight out of GTA 6.",
                  "Every GTA 6 NPC is based on someone like this.",
                  "Florida really is a GTA 6 side mission."],
    "lighting": ["This sunset is literally the GTA 6 colour grade.",
                 "Real footage. Zero filters. Pure GTA 6.",
                 "If GTA 6 had a real-life loading screen, it'd be this."],
}

# Phrases that assert official inclusion. Comparison language is fine; claims are not.
BANNED = re.compile(r"\b(is|are|appears?|confirmed|featured|officially|actually)\b[^.]{0,30}\b(in|inside) (gta ?(6|vi)|leonida)\b"
                    r"|\bconfirmed (gta ?(6|vi) )?location\b|\b(rockstar|gta ?(6|vi)) (confirmed|used|scanned|based)\b", re.I)


def lint_claim(text: str) -> list[str]:
    return [m.group(0) for m in BANNED.finditer(text)]


def _place(c: Candidate) -> str:
    for p in ("Miami Beach", "Ocean Drive", "South Beach", "Miami", "the Florida Keys", "the Everglades", "Florida",
              "Las Vegas", "Los Angeles", "Dubai"):
        if p.lower().removeprefix("the ") in f"{c.title} {c.description} {c.query}".lower():
            return p
    return "this place"


def _thing(c: Candidate) -> str:
    t = f"{c.title} {c.query}".lower()
    for w in ("Charger", "Challenger", "Mustang", "Corvette", "lowrider", "airboat", "supercar", "police cruiser"):
        if w.lower().split()[0] in t:
            return w
    return "car"


def primary_axis(c: Candidate) -> str:
    s = c.score
    axes = {"vehicle": s.vehicle, "environment": s.environment, "architecture": s.architecture,
            "character": s.character, "lighting": s.lighting}
    if not any(axes.values()):
        return {"cars": "vehicle", "locations": "environment", "people": "character"}.get(c.category, c.category or "environment")
    return max(axes, key=axes.get)


def generate(c: Candidate) -> Candidate:
    axis = primary_axis(c)
    fill = {"place": _place(c), "thing": _thing(c)}
    c.hooks = [h.format(**fill) for h in HOOKS.get(axis, HOOKS["environment"])]
    c.formats = list(FORMATS.get(axis, FORMATS["environment"]))
    if c.score.overall >= 8.5:
        c.formats.append("narrated mini-documentary")
    if not c.comparison:
        c.comparison = {
            "vehicle": f"Split-screen the {fill['thing']} against the closest vehicle shown in official GTA VI trailers.",
            "environment": f"Match {fill['place']} shots to Leonida/Vice City scenes from the official trailers.",
            "architecture": f"Side-by-side {fill['place']} architecture vs Vice City buildings in the trailers.",
            "character": "Compare the look/energy to trailer NPCs — celebrate, don't mock, real people.",
            "lighting": "Match the real colour grade to trailer frames; then an original stylised 'GTA-grade' pass.",
        }[axis] if axis in HOOKS else ""
    bad = [x for t in (*c.hooks, c.comparison) for x in lint_claim(t)]
    if bad:
        raise ValueError(f"Concept for {c.uid} makes an official-inclusion claim: {bad}")
    return c
