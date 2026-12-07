"""Visual similarity scoring.

Two passes to keep token use low:
  1. keyword_prescore (free): ranks candidates from title/description so only
     the most promising ones get looked at.
  2. vision scoring: the agent views representative frames (platform thumbnail
     or storyboard for reference-only items; sampled frames via
     tools/analysis/frame_sampler.py for cleared footage) and records scores
     with `apply_vision_scores`. Only vision scores can shortlist.
"""
from __future__ import annotations

from .models import SCORE_AXES, Candidate, VisualScore

KEYWORDS = {
    "vehicle": ["charger", "challenger", "mustang", "corvette", "lowrider", "supercar", "lamborghini", "police",
                "cop", "airboat", "muscle", "hellcat", "trackhawk", "yacht", "jet ski", "motorcycle"],
    "environment": ["miami", "florida", "keys", "everglades", "beach", "palm", "gas station", "motel", "strip mall",
                    "highway", "swamp", "vice", "ocean drive", "south beach", "neon"],
    "architecture": ["art deco", "skyline", "tower", "villa", "mansion", "marina", "bridge", "hotel", "condo"],
    "character": ["florida man", "interview", "outfit", "fashion", "crowd", "spring break", "nightlife", "people"],
    "lighting": ["sunset", "night", "neon", "golden hour", "4k", "hdr", "drone", "pink", "purple"],
}

RUBRIC = """Score each axis 0-10 against GTA VI's official trailers/screenshots (Leonida / Vice City):
vehicle      - muscle cars, Florida police cruisers, airboats, exotic/modified cars, framing like in-game
environment  - Florida streetscapes, gas stations, strip malls, swamps, beaches, Keys highways
architecture - Miami Art Deco, pastel hotels, glass towers, marinas, villas, causeway bridges
character    - outfits, attitude and situations that read as GTA NPCs/protagonists (no mockery of private individuals)
lighting     - pink/orange sunsets, neon nights, saturated haze, the trailer's colour grade
overall      - holistic: would a viewer instantly say "that's GTA 6"? (not an average)
Shortlist only at overall >= 7. Note timestamps of the strongest moments."""


def keyword_prescore(c: Candidate) -> float:
    text = f"{c.title} {c.description} {c.query}".lower()
    total = 0.0
    for axis, words in KEYWORDS.items():
        hits = sum(1 for w in words if w in text)
        total += min(hits, 3) / 3
    c.score = VisualScore(method="keyword_prescore", overall=round(total / len(KEYWORDS) * 10, 1),
                          notes="keyword estimate — needs vision pass") if c.score.method != "vision" else c.score
    return total


def select_for_vision(cands: list[Candidate], n: int) -> list[Candidate]:
    pool = [c for c in cands if c.score.method != "vision"]
    for c in pool:
        keyword_prescore(c)
    return sorted(pool, key=lambda c: c.score.overall, reverse=True)[:n]


def apply_vision_scores(cands: list[Candidate], scores: dict[str, dict]) -> int:
    """scores: {uid: {vehicle, environment, architecture, character, lighting, overall,
    notes?, timestamps?, comparison?}}"""
    by_uid = {c.uid: c for c in cands}
    n = 0
    for uid, s in scores.items():
        c = by_uid.get(uid)
        if not c:
            continue
        vs = VisualScore(**{k: float(s.get(k, 0)) for k in (*SCORE_AXES, "overall")},
                         method="vision", notes=s.get("notes", ""))
        vs.validate()
        c.score = vs
        c.timestamps = s.get("timestamps", c.timestamps)
        c.comparison = s.get("comparison", c.comparison)
        c.status = "shortlisted" if c.shortlisted else "scored"
        n += 1
    return n
