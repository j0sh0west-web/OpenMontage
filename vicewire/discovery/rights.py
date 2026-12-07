"""Rights classification A-F and the pipeline gate.

Defaults are deliberately conservative: anything not positively proven
publishable is E (needs permission) or F (reference only). Attribution,
cropping, filters, speed changes or captions never change the class.
"""
from __future__ import annotations

import re

from .models import Candidate, Rights, RightsClass

# Platforms whose terms do not grant third parties a reuse licence. Footage
# found here is E by default; owner can downgrade to F (never publish).
PERMISSION_PLATFORMS = {"youtube", "tiktok", "instagram", "x", "reddit", "facebook", "manual"}

CC_PATTERN = re.compile(r"\bCC[ -]?(BY|0|ZERO)([- ](SA|NC|ND))*([ -]\d\.\d)?\b|public domain|pdm", re.I)


def cc_conditions(licence: str) -> list[str]:
    l = licence.upper().replace("-", " ")
    conds = []
    if "BY" in l.split():
        conds.append("attribution")
    if " SA" in l:
        conds.append("share-alike")
    if " NC" in l:
        conds.append("noncommercial")
    if " ND" in l:
        conds.append("noderivatives")
    return conds


def classify(c: Candidate, licence_hint: str = "") -> Rights:
    """Best-effort initial classification from source metadata."""
    src = c.source.lower()
    hint = (licence_hint or "").strip()
    r = Rights()
    if src == "vicewire":
        r.rights_class, r.licence, r.verified = RightsClass.A_OWNED, "owned", True
        return r
    if src in ("pixabay", "pexels"):
        r.rights_class = RightsClass.B_LICENSED_STOCK
        r.licence = "Pixabay Content License" if src == "pixabay" else "Pexels License"
        r.licence_url = "https://pixabay.com/service/license-summary/" if src == "pixabay" else "https://www.pexels.com/license/"
        r.conditions = ["no-standalone-resale", "no-implied-endorsement", "check-identifiable-people-and-trademarks"]
        r.verified = True  # platform-wide licence; still flag people/brands
        r.flags.append("Stock licence excludes trademarks/likeness endorsement: no implying people or brands endorse VICEWIRE.")
        r.attribution_text = f"Footage: {c.creator or 'creator'} via {src.title()}"
        return r
    if src == "wikimedia" or (src == "youtube" and hint.lower() == "creativecommon"):
        if src == "youtube":
            hint = "CC BY 3.0"  # YouTube's only CC option
        if CC_PATTERN.search(hint):
            r.rights_class = RightsClass.C_CREATIVE_COMMONS
            r.licence = hint
            r.conditions = cc_conditions(hint)
            r.attribution_text = f"\"{c.title}\" by {c.creator or 'unknown'} — {hint} — {c.url}"
            r.verified = False  # must open the source page and confirm before use
            r.flags.append("Verify the uploader actually owns the footage (CC tags on re-uploads are invalid).")
            if "noderivatives" in r.conditions or "noncommercial" in r.conditions:
                r.flags.append(f"{hint} blocks commercial/derivative use: treat as reference only.")
            return r
        r.flags.append(f"Unrecognised licence '{hint}' — needs manual review.")
        return r
    if src in PERMISSION_PLATFORMS:
        r.rights_class = RightsClass.E_NEEDS_PERMISSION
        r.licence = "All rights reserved (platform default)"
        r.flags.append("Publicly viewable is not permission. Request written permission or keep as reference.")
        return r
    r.flags.append(f"Unknown source '{src}' — defaulting to E.")
    return r


def grant_permission(c: Candidate, permission_ref: str, terms: str = "") -> None:
    """Record explicit creator permission (class D). permission_ref = link/path to the written grant."""
    if not permission_ref:
        raise ValueError("Class D requires a reference to the written permission.")
    c.rights.rights_class = RightsClass.D_PERMISSION
    c.rights.permission_ref = permission_ref
    c.rights.licence = terms or "Written permission from creator"
    c.rights.verified = True


def mark_reference_only(c: Candidate, reason: str = "") -> None:
    c.rights.rights_class = RightsClass.F_REFERENCE_ONLY
    if reason:
        c.rights.flags.append(reason)


def gate(c: Candidate) -> tuple[bool, str]:
    """Can this candidate's footage enter the editing pipeline?"""
    r = c.rights
    if not r.rights_class.publishable:
        return False, f"Class {r.rights_class.value}: save URL + idea only; do not download or publish."
    if not r.publishable:
        if r.rights_class == RightsClass.C_CREATIVE_COMMONS and not r.verified:
            return False, "CC licence not yet verified on the source page."
        if r.rights_class == RightsClass.C_CREATIVE_COMMONS:
            return False, f"{r.licence} forbids commercial or derivative use."
        if r.rights_class == RightsClass.D_PERMISSION:
            return False, "No written permission reference recorded."
        return False, "Licence not verified."
    return True, "Cleared: " + (", ".join(r.conditions) or "no extra conditions")
