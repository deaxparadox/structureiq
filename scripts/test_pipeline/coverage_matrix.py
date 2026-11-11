"""Measures how often concrete CY / anchor-bolt counts / hold-downs / posts /
headers / beam+rafter piece counts actually extract from real plan PDFs, run
through the real production pipeline (run_or_load -> run_pipeline_sync).
Reusable: just `python coverage_matrix.py`, no args -- it runs its own fixed
PDF list. Cached per-PDF by _run.py, so repeat runs are free.
"""
from pathlib import Path

from _run import run_or_load

PDFS = [
    "/home/lap-68/Downloads/2025_09-30 LHERT SONG CD Bid Set.pdf",
    "/home/lap-68/Downloads/13750 Fenton - SHRA - REV0  - compressed.pdf",
    "/home/lap-68/Downloads/508 Via De La Paz---STRUCT 1 Plans.pdf",
    "/home/lap-68/Downloads/St_George - Plans.pdf",
    "/home/lap-68/Downloads/2026-03-03 Whaleon Residence - CD Issue Set.pdf",
    "/home/lap-68/Downloads/2026-03-31_SVR_80% CD Set.pdf",
    "/home/lap-68/Downloads/4248 Woodlane Court - All Plans.pdf",
]


def measure(result: dict) -> dict:
    foundation = result.get("foundation", {}) or {}
    anchor = foundation.get("anchor_bolts", {}) or {}
    posts = result.get("floor_framing", {}).get("posts", []) or []
    beams = result.get("floor_framing", {}).get("beams", []) or []
    rafters = result.get("roof_framing", {}).get("rafters", []) or []
    headers = result.get("wall_framing", {}).get("headers", []) or []
    hold_downs = foundation.get("hold_downs", []) or []

    return {
        "concrete_cy": foundation.get("concrete_cubic_yards", 0) or 0,
        "anchor_size": bool(anchor.get("size")),
        "anchor_spacing": bool(anchor.get("spacing_in")),
        "anchor_qty": anchor.get("qty", 0) or 0,
        "hold_downs_n": len(hold_downs),
        "posts_n": len(posts),
        "posts_with_qty": sum(1 for p in posts if isinstance(p, dict) and p.get("qty")),
        "headers_n": len(headers),
        "beams_n": len(beams),
        "beams_with_qty": sum(1 for b in beams if isinstance(b, dict) and b.get("qty_pieces")),
        "rafters_n": len(rafters),
        "rafters_with_qty": sum(1 for r in rafters if isinstance(r, dict) and r.get("qty_pieces")),
    }


if __name__ == "__main__":
    rows = []
    for pdf in PDFS:
        name = Path(pdf).stem
        print(f"\n=== {name} ===")
        result = run_or_load(pdf)
        rows.append((name, measure(result)))

    cols = list(rows[0][1].keys())
    print("\n\n=== COVERAGE MATRIX ===")
    header = f"{'project':<40}" + "".join(f"{c:>16}" for c in cols)
    print(header)
    for name, m in rows:
        print(f"{name:<40}" + "".join(f"{str(m[c]):>16}" for c in cols))

    print("\n=== SUMMARY (N of {} projects with nonzero/nonempty) ===".format(len(rows)))
    for c in cols:
        nonzero = sum(1 for _, m in rows if m[c])
        print(f"  {c:<20} {nonzero}/{len(rows)}")
