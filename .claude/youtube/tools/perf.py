#!/usr/bin/env python3
"""Compare each of YOUR videos against your channel's own median.

usage: perf.py studio_export.csv [--brand vicewire]

Input: YouTube Studio > Analytics > Advanced mode > Content > export (Table data.csv).
Only columns present in the export are used; nothing is estimated or invented.
With --brand, writes a dated copy of the report to brands/<brand>/performance/.
"""
import csv, datetime, os, statistics, sys

METRICS = {  # Studio column name -> short label
    "Views": "views", "Impressions": "impr",
    "Impressions click-through rate (%)": "ctr%",
    "Average view duration": "avd", "Average percentage viewed (%)": "avp%",
    "Subscribers gained": "subs+",
}

def num(s):
    s = (s or "").strip().replace(",", "")
    if ":" in s:  # h:mm:ss or m:ss
        p = [float(x) for x in s.split(":")]
        return sum(v * 60 ** i for i, v in enumerate(reversed(p)))
    try:
        return float(s)
    except ValueError:
        return None

def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__); return
    rows = [r for r in csv.DictReader(open(a[0], encoding="utf-8-sig"))
            if (r.get("Content") or "").lower() != "total"]
    cols = [c for c in METRICS if rows and c in rows[0]]
    if not cols:
        sys.exit("no known metric columns found - export from Studio Advanced mode")
    med = {c: statistics.median([v for v in (num(r[c]) for r in rows) if v is not None] or [0]) for c in cols}
    out = ["video".ljust(48) + "".join(METRICS[c].rjust(10) for c in cols)]
    out.append("MEDIAN".ljust(48) + "".join(f"{med[c]:10.1f}" for c in cols))
    for r in rows:
        title = (r.get("Video title") or r.get("Content") or "?")[:46]
        cells = []
        for c in cols:
            v = num(r[c])
            cells.append("-".rjust(10) if v is None or not med[c] else f"{v / med[c]:9.2f}x")
        out.append(title.ljust(48) + "".join(cells))
    out.append("\n>=1.5x = repeat the topic/packaging; <=0.5x = diagnose (ctr -> packaging, avp -> retention).")
    report = "\n".join(out)
    print(report)
    if "--brand" in a:
        d = os.path.join(os.path.dirname(__file__), "..", "brands", a[a.index("--brand") + 1], "performance")
        p = os.path.join(d, datetime.date.today().isoformat() + ".txt")
        open(p, "w").write(report + "\n")
        print("saved", os.path.normpath(p))

if __name__ == "__main__":
    main()
