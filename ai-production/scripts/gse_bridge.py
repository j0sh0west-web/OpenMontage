#!/usr/bin/env python3
"""GSE AI Production Bridge - delegate work from Claude to the Gemini API.

Stdlib only. Key is read from GEMINI_API_KEY or GOOGLE_API_KEY (never stored).

  python ai-production/scripts/gse_bridge.py image enemies blighted_spud "Blighted Spud enemy, rotten potato with green mould"
  python ai-production/scripts/gse_bridge.py text docs "Write a README section for ..." --out ai-production/generated/x.md
  python ai-production/scripts/gse_bridge.py route artwork
  python ai-production/scripts/gse_bridge.py usage
  python ai-production/scripts/gse_bridge.py approve generated/enemies/blighted_spud_ab12cd34.png

Generated files land in ai-production/generated/<category>/ (review queue).
`approve` copies into assets/<category>/ and never overwrites: an existing
approved file is backed up to ai-production/approved/ first.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AP = ROOT / "ai-production"
CFG = json.loads((AP / "config.json").read_text())
MANIFEST = AP / "manifests" / "manifest.jsonl"
USAGE = AP / "logs" / "usage.jsonl"
ERRLOG = AP / "logs" / "errors.log"
API = "https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def append(path: Path, rec: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(rec) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()] if path.exists() else []


def log_error(msg: str) -> None:
    ERRLOG.parent.mkdir(parents=True, exist_ok=True)
    with ERRLOG.open("a") as f:
        f.write(f"{now()} {msg}\n")


def spent(month_only: bool = True) -> float:
    m = now()[:7]
    return sum(r.get("est_cost_usd", 0) for r in read_jsonl(USAGE) if not month_only or r["ts"][:7] == m)


def call_gemini(model: str, body: dict, retries: int = 4) -> dict:
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise SystemExit("No GEMINI_API_KEY / GOOGLE_API_KEY in environment.")
    cost = CFG["est_cost_usd"].get(model, 0.05)
    if spent() + cost > CFG["monthly_budget_usd"]:
        raise SystemExit(f"Budget cap ${CFG['monthly_budget_usd']} would be exceeded.")
    req = urllib.request.Request(
        API.format(m=model), data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                data = json.loads(r.read())
            usage = data.get("usageMetadata", {})
            append(USAGE, {"ts": now(), "model": model, "est_cost_usd": cost,
                           "in_tokens": usage.get("promptTokenCount"),
                           "out_tokens": usage.get("candidatesTokenCount")})
            return data
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:400]
            log_error(f"{model} HTTP {e.code}: {detail}")
            if e.code in (429, 500, 503) and attempt < retries - 1:
                time.sleep(2 ** attempt * 5)
                continue
            raise SystemExit(f"Gemini HTTP {e.code}: {detail}")
        except urllib.error.URLError as e:
            log_error(f"{model} network: {e}")
            if attempt < retries - 1:
                time.sleep(2 ** attempt * 3)
                continue
            raise SystemExit(f"Network error: {e}")
    raise SystemExit("unreachable")


def sniff(blob: bytes) -> str | None:
    if blob[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if blob[:3] == b"\xff\xd8\xff":
        return "jpg"
    if blob[:4] == b"RIFF" and blob[8:12] == b"WEBP":
        return "webp"
    return None


def cmd_image(a) -> None:
    if a.category not in CFG["asset_dirs"]:
        raise SystemExit(f"category must be one of {list(CFG['asset_dirs'])}")
    model = a.model or CFG["models"]["image"]
    prompt = f"{CFG['style_prefix']} Subject: {a.prompt}"
    h = hashlib.sha256(f"{model}|{prompt}".encode()).hexdigest()[:8]
    for r in read_jsonl(MANIFEST):
        if r.get("hash") == h and (ROOT / r["file"]).exists() and not a.force:
            print(f"DUPLICATE (skipped, no cost): {r['file']}")
            return
    (AP / "prompts").mkdir(parents=True, exist_ok=True)
    (AP / "prompts" / f"{a.name}_{h}.txt").write_text(prompt + "\n")
    data = call_gemini(model, {"contents": [{"parts": [{"text": prompt}]}],
                               "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]}})
    parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
    img = next((p.get("inlineData") or p.get("inline_data") for p in parts
                if p.get("inlineData") or p.get("inline_data")), None)
    if not img:
        log_error(f"no image returned for {a.name}: {json.dumps(data)[:400]}")
        raise SystemExit("No image in response (see logs/errors.log)")
    blob = base64.b64decode(img["data"])
    ext = sniff(blob)
    if not ext or len(blob) < 1024:
        log_error(f"invalid image bytes for {a.name} ({len(blob)} bytes)")
        raise SystemExit("Validation failed: not a valid image")
    out = AP / "generated" / a.category / f"{a.name}_{h}.{ext}"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(blob)
    rec = {"ts": now(), "type": "image", "name": a.name, "category": a.category, "model": model,
           "hash": h, "prompt": prompt, "file": str(out.relative_to(ROOT)), "bytes": len(blob),
           "format": ext, "status": "pending_review"}
    append(MANIFEST, rec)
    print(json.dumps(rec, indent=1))


def cmd_text(a) -> None:
    model = a.model or CFG["models"]["text"]
    data = call_gemini(model, {"contents": [{"parts": [{"text": a.prompt}]}]})
    parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts)
    out = Path(a.out) if a.out else AP / "generated" / "text" / f"{a.kind}_{int(time.time())}.txt"
    out = out if out.is_absolute() else ROOT / out
    if not str(out.resolve()).startswith(str((AP / "generated").resolve())):
        raise SystemExit("Delegated text output must stay inside ai-production/generated/ (Claude reviews, then integrates).")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    append(MANIFEST, {"ts": now(), "type": "text", "kind": a.kind, "model": model,
                      "file": str(out.relative_to(ROOT)), "status": "pending_review"})
    print(out.relative_to(ROOT))


def cmd_approve(a) -> None:
    src = (AP / a.file) if not Path(a.file).is_absolute() else Path(a.file)
    if not src.exists():
        raise SystemExit(f"not found: {src}")
    cat = src.parent.name
    if cat not in CFG["asset_dirs"]:
        raise SystemExit(f"approve is for image assets in generated/<category>/; got '{cat}'")
    dest = ROOT / CFG["asset_dirs"][cat] / (a.as_name or src.name)
    if dest.exists():
        bak = AP / "approved" / "backups" / f"{dest.stem}_{int(time.time())}{dest.suffix}"
        bak.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dest, bak)
        if not a.replace:
            raise SystemExit(f"{dest} exists (backed up to {bak}). Re-run with --replace to overwrite.")
    shutil.copy2(src, dest)
    shutil.copy2(src, AP / "approved" / src.name)
    append(MANIFEST, {"ts": now(), "type": "approval", "file": str(src.relative_to(ROOT)),
                      "dest": str(dest.relative_to(ROOT)), "status": "approved"})
    print(dest.relative_to(ROOT))


def cmd_route(a) -> None:
    route = CFG["routes"].get(a.task, "claude")
    if CFG["usage_mode"] == "ultra_low" and route == "claude" and a.task not in ("architecture", "critical_debugging", "integration"):
        route = "gemini_text"
    print(route)


def cmd_usage(_a) -> None:
    rows = read_jsonl(USAGE)
    print(f"calls={len(rows)} month_spend=${spent():.3f} total=${spent(False):.3f} budget=${CFG['monthly_budget_usd']} mode={CFG['usage_mode']}")


def main() -> None:
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    i = s.add_parser("image"); i.add_argument("category"); i.add_argument("name"); i.add_argument("prompt")
    i.add_argument("--model"); i.add_argument("--force", action="store_true"); i.set_defaults(f=cmd_image)
    t = s.add_parser("text"); t.add_argument("kind"); t.add_argument("prompt"); t.add_argument("--out")
    t.add_argument("--model"); t.set_defaults(f=cmd_text)
    ap = s.add_parser("approve"); ap.add_argument("file"); ap.add_argument("--as-name")
    ap.add_argument("--replace", action="store_true"); ap.set_defaults(f=cmd_approve)
    r = s.add_parser("route"); r.add_argument("task"); r.set_defaults(f=cmd_route)
    s.add_parser("usage").set_defaults(f=cmd_usage)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
