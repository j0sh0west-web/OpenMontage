"""Hand an approved, rights-cleared opportunity to the existing OpenMontage pipeline.

Creates a normal project (documentary-montage by default; clip-factory for
single long sources) and writes a vicewire_brief.json the director skills read.
Footage is downloaded only here, only for gate-cleared candidates, and only
from the licensed media URL (never ripped from a platform page).
"""
from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

from .models import Candidate
from .rights import gate
from .sources._http import UA

EDIT_REQUIREMENTS = [
    "Original VICEWIRE narration/commentary throughout — no silent reposts.",
    "Meaningful GTA VI comparison (split-screen vs official trailer stills where rights allow; otherwise original recreation/graphics).",
    "Original captions, on-screen explanations and transitions.",
    "Distinctive opening hook in the first 2 seconds.",
    "Source footage is supporting material, not the whole video; add new editorial value.",
    "Never claim a real place/vehicle is officially in GTA VI; use comparison language.",
    "Credit line per licence conditions in description and, where required, on screen.",
    "Final review against YouTube reused-content and destination platform policies before PostSyncer scheduling.",
]


def _slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:48] or "vicewire-clip"


def handoff(c: Candidate, pipeline: str = "documentary-montage", download: bool = True) -> Path:
    ok, why = gate(c)
    if not ok:
        raise PermissionError(f"{c.uid} blocked: {why}")
    from lib.checkpoint import init_project  # existing OpenMontage infrastructure

    pid = f"vicewire-{_slug(c.title)}-{c.uid[:4]}"
    proj = init_project(pid, title=f"VICEWIRE: {c.hooks[0] if c.hooks else c.title}", pipeline_type=pipeline,
                        series="vicewire")
    src = None
    if download and c.media_url:
        dest = proj / "assets" / "video" / f"source_{c.uid}{Path(c.media_url.split('?')[0]).suffix or '.mp4'}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(c.media_url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
            f.write(r.read())
        src = str(dest.relative_to(proj))
    brief = {
        "kind": "vicewire_brief", "candidate": c.to_dict(), "gate": why, "source_file": src,
        "needs_manual_source": src is None,
        "attribution": c.rights.attribution_text, "licence_conditions": c.rights.conditions,
        "edit_requirements": EDIT_REQUIREMENTS,
        "downstream": {"clip_extraction": "clip-factory / OpusClip MCP", "ai_editor": "ai-editor repo",
                       "graphics": "Canva / Picsart MCP if connected", "processing": "FFmpeg tools",
                       "publishing": "PostSyncer — draft only, owner approves"},
    }
    (proj / "artifacts").mkdir(exist_ok=True)
    (proj / "artifacts" / "vicewire_brief.json").write_text(json.dumps(brief, indent=1, ensure_ascii=False))
    c.status = "handed_off"
    return proj
