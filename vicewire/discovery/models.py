"""Core data model: candidates, visual scores, rights classes."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Optional

SCORE_AXES = ("vehicle", "environment", "architecture", "character", "lighting")
SHORTLIST_THRESHOLD = 7.0


class RightsClass(str, Enum):
    A_OWNED = "A"            # original VICEWIRE footage
    B_LICENSED_STOCK = "B"   # stock with commercial reuse licence
    C_CREATIVE_COMMONS = "C" # CC, exact licence verified
    D_PERMISSION = "D"       # creator granted explicit written permission
    E_NEEDS_PERMISSION = "E" # copyrighted, permission not yet granted
    F_REFERENCE_ONLY = "F"   # must never be republished

    @property
    def publishable(self) -> bool:
        return self.value in "ABCD"


@dataclass
class VisualScore:
    vehicle: float = 0
    environment: float = 0
    architecture: float = 0
    character: float = 0
    lighting: float = 0
    overall: float = 0          # judged holistically, NOT a mean
    method: str = "unscored"    # unscored | keyword_prescore | vision
    notes: str = ""

    def validate(self) -> None:
        for k in (*SCORE_AXES, "overall"):
            v = getattr(self, k)
            if not 0 <= v <= 10:
                raise ValueError(f"{k} score {v} outside 0-10")


@dataclass
class Rights:
    rights_class: RightsClass = RightsClass.E_NEEDS_PERMISSION
    licence: str = "unknown"          # e.g. "CC BY-SA 4.0", "Pixabay Content Licence"
    licence_url: str = ""
    attribution_text: str = ""
    conditions: list[str] = field(default_factory=list)  # e.g. ["attribution", "share-alike"]
    verified: bool = False            # a human/agent checked the licence page itself
    permission_ref: str = ""          # for D: link/path to written permission
    flags: list[str] = field(default_factory=list)       # uncertainties for the owner

    @property
    def publishable(self) -> bool:
        if not self.rights_class.publishable:
            return False
        if self.rights_class == RightsClass.C_CREATIVE_COMMONS:
            return self.verified and "noderivatives" not in self.conditions and "noncommercial" not in self.conditions
        if self.rights_class == RightsClass.D_PERMISSION:
            return bool(self.permission_ref)
        if self.rights_class == RightsClass.B_LICENSED_STOCK:
            return self.verified
        return True


@dataclass
class Candidate:
    source: str                 # youtube | tiktok | instagram | x | reddit | wikimedia | pixabay | pexels | manual
    source_id: str
    url: str
    title: str
    creator: str = ""
    creator_url: str = ""
    description: str = ""
    published_at: str = ""
    duration_s: Optional[float] = None
    thumbnail_url: str = ""
    media_url: str = ""         # direct file, only set by sources that license downloads
    query: str = ""
    category: str = ""          # cars | locations | people | architecture
    timestamps: list[str] = field(default_factory=list)  # "0:42-0:51 red Charger at gas station"
    score: VisualScore = field(default_factory=VisualScore)
    rights: Rights = field(default_factory=Rights)
    comparison: str = ""
    hooks: list[str] = field(default_factory=list)
    formats: list[str] = field(default_factory=list)
    status: str = "new"         # new | scored | shortlisted | rejected | approved | handed_off
    discovered_on: str = ""

    @property
    def key(self) -> str:
        return f"{self.source}:{self.source_id}"

    @property
    def uid(self) -> str:
        return hashlib.sha1(self.key.encode()).hexdigest()[:10]

    @property
    def shortlisted(self) -> bool:
        return self.score.method == "vision" and self.score.overall >= SHORTLIST_THRESHOLD

    def to_dict(self) -> dict:
        d = asdict(self)
        d["rights"]["rights_class"] = self.rights.rights_class.value
        d["uid"] = self.uid
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Candidate":
        d = dict(d)
        d.pop("uid", None)
        score = VisualScore(**d.pop("score", {}))
        r = dict(d.pop("rights", {}))
        r["rights_class"] = RightsClass(r.get("rights_class", "E"))
        return cls(score=score, rights=Rights(**r), **d)
