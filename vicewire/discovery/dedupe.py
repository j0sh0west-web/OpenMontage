"""Duplicate removal: exact source key, cross-day ledger, and near-identical titles."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from .models import Candidate


def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", t.lower()).strip()


def dedupe(cands: list[Candidate], seen_keys: set[str] = frozenset(), title_ratio: float = 0.92) -> list[Candidate]:
    out: list[Candidate] = []
    keys = set(seen_keys)
    for c in cands:
        if c.key in keys or not c.url:
            continue
        nt = _norm(c.title)
        if nt and any(o.creator == c.creator and SequenceMatcher(None, nt, _norm(o.title)).ratio() >= title_ratio for o in out):
            continue
        keys.add(c.key)
        out.append(c)
    return out
