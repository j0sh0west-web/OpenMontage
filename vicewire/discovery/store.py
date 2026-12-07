"""On-disk state under projects/vicewire-discovery/ (gitignored, like all project output)."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from .models import Candidate

ROOT = Path(__file__).resolve().parents[2] / "projects" / "vicewire-discovery"


def today() -> str:
    return dt.date.today().isoformat()


def day_dir(day: str | None = None) -> Path:
    p = ROOT / "days" / (day or today())
    (p / "raw").mkdir(parents=True, exist_ok=True)
    return p


def load(day: str | None = None) -> list[Candidate]:
    f = day_dir(day) / "candidates.json"
    return [Candidate.from_dict(d) for d in json.loads(f.read_text())] if f.exists() else []


def save(cands: list[Candidate], day: str | None = None) -> Path:
    f = day_dir(day) / "candidates.json"
    f.write_text(json.dumps([c.to_dict() for c in cands], indent=1, ensure_ascii=False))
    _update_ledger(cands)
    return f


def _ledger_path() -> Path:
    ROOT.mkdir(parents=True, exist_ok=True)
    return ROOT / "ledger.json"


def seen_keys(exclude_day: str | None = None) -> set[str]:
    p = _ledger_path()
    if not p.exists():
        return set()
    led = json.loads(p.read_text())
    return {k for k, v in led.items() if v.get("day") != exclude_day}


def _update_ledger(cands: list[Candidate]) -> None:
    p = _ledger_path()
    led = json.loads(p.read_text()) if p.exists() else {}
    for c in cands:
        led.setdefault(c.key, {"day": c.discovered_on, "url": c.url})
        led[c.key]["status"] = c.status
    p.write_text(json.dumps(led, indent=0))


def find(uid: str) -> tuple[str, list[Candidate], Candidate]:
    for d in sorted((ROOT / "days").glob("*"), reverse=True):
        cands = load(d.name)
        for c in cands:
            if c.uid == uid:
                return d.name, cands, c
    raise KeyError(f"No candidate {uid}")
