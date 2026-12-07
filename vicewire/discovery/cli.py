"""python -m vicewire.discovery <command>

  plan [--n N]                 today's query slice (for the agent to run via connected tools)
  search [--sources wikimedia,pixabay,youtube] [--n N]
                               direct searches against keyed/keyless public APIs
  ingest FILE [--kind youtube|scrapecreators|manual]
                               normalise raw JSON saved from Composio/manual research
  prescore [--top K]           free keyword ranking; prints the K to vision-score with frame URLs
  score FILE                   apply vision scores JSON {uid: {...}}; generates concepts
  shortlist                    write shortlist.md + shortlist.html for today
  grant UID PERMISSION_REF     record written creator permission (class D)
  verify UID                   mark a CC/stock licence as checked on the source page
  reference UID                mark reference-only (class F)
  approve UID [--pipeline P]   gate check, then create the OpenMontage project
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

import yaml

from . import concepts, report, rights, scoring, sources, store
from .dedupe import dedupe

QFILE = Path(__file__).with_name("queries.yaml")
PAID_KINDS = {"scrapecreators"}


def _queries(n: int) -> list[tuple[str, str]]:
    cfg = yaml.safe_load(QFILE.read_text())
    flat = [(cat, q) for cat, qs in cfg["categories"].items() for q in qs]
    start = (dt.date.today().toordinal() * 6) % len(flat)  # stable daily slice
    return [flat[(start + i) % len(flat)] for i in range(n)]


def _merge(new: list) -> int:
    day = store.today()
    cands = store.load(day)
    for c in new:
        c.discovered_on = day
    fresh = dedupe(new, store.seen_keys(exclude_day=day) | {c.key for c in cands})
    store.save(cands + fresh, day)
    return len(fresh)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="vicewire.discovery")
    sp = p.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("plan"); a.add_argument("--n", type=int, default=6)
    a = sp.add_parser("search"); a.add_argument("--sources", default="wikimedia"); a.add_argument("--n", type=int, default=6)
    a.add_argument("--limit", type=int, default=5)
    a = sp.add_parser("ingest"); a.add_argument("file"); a.add_argument("--kind", default="youtube")
    a = sp.add_parser("prescore"); a.add_argument("--top", type=int, default=12)
    a = sp.add_parser("score"); a.add_argument("file")
    sp.add_parser("shortlist")
    a = sp.add_parser("grant"); a.add_argument("uid"); a.add_argument("ref"); a.add_argument("--terms", default="")
    a = sp.add_parser("verify"); a.add_argument("uid")
    a = sp.add_parser("reference"); a.add_argument("uid"); a.add_argument("--reason", default="")
    a = sp.add_parser("approve"); a.add_argument("uid"); a.add_argument("--pipeline", default="documentary-montage")
    a.add_argument("--no-download", action="store_true")
    ns = p.parse_args(argv)

    if ns.cmd == "plan":
        print(json.dumps([{"category": c, "query": q} for c, q in _queries(ns.n)], indent=1))
    elif ns.cmd == "search":
        found = []
        for src in ns.sources.split(","):
            for cat, q in _queries(ns.n):
                try:
                    found += sources.DIRECT[src](q, category=cat, limit=ns.limit)
                except Exception as e:  # missing key / blocked host: report, keep going
                    print(f"[{src}] {q}: {e}", file=sys.stderr)
                    if "not set" in str(e):
                        break
        print(f"{_merge(found)} new candidates")
    elif ns.cmd == "ingest":
        if ns.kind in PAID_KINDS and not yaml.safe_load(QFILE.read_text()).get("allow_paid_sources", False):
            print("REFUSED: paid source disabled (allow_paid_sources: false in queries.yaml). Free sources only.")
            return 3
        raw = json.loads(Path(ns.file).read_text())
        batches = raw if isinstance(raw, list) and raw and "items" in raw[0] else [raw]
        new = [c for b in batches for c in sources.INGEST[ns.kind](b)]
        print(f"{_merge(new)} new candidates")
    elif ns.cmd == "prescore":
        cands = store.load()
        top = scoring.select_for_vision(cands, ns.top)
        store.save(cands)
        print(scoring.RUBRIC + "\n")
        for c in top:
            print(f"{c.uid}  pre={c.score.overall}  [{c.category}] {c.title[:70]}\n    frame: {c.thumbnail_url}\n    {c.url}")
    elif ns.cmd == "score":
        cands = store.load()
        n = scoring.apply_vision_scores(cands, json.loads(Path(ns.file).read_text()))
        for c in cands:
            if c.shortlisted:
                concepts.generate(c)
        store.save(cands)
        print(f"{n} scored, {sum(c.shortlisted for c in cands)} shortlisted")
    elif ns.cmd == "shortlist":
        day = store.today(); cands = store.load(day); d = store.day_dir(day)
        (d / "shortlist.md").write_text(report.markdown(cands, day))
        (d / "shortlist.html").write_text(report.page(cands, day))
        print(d / "shortlist.html")
    else:
        day, cands, c = store.find(ns.uid)
        if ns.cmd == "grant":
            rights.grant_permission(c, ns.ref, ns.terms)
        elif ns.cmd == "verify":
            c.rights.verified = True
        elif ns.cmd == "reference":
            rights.mark_reference_only(c, ns.reason)
        elif ns.cmd == "approve":
            from .handoff import handoff
            ok, why = rights.gate(c)
            if not ok:
                print(f"BLOCKED: {why}\nSaved as idea only: {c.url}")
                return 2
            if not c.hooks:
                concepts.generate(c)
            print(handoff(c, ns.pipeline, download=not ns.no_download))
        store.save(cands, day)
        print(rights.gate(c)[1])
    return 0
