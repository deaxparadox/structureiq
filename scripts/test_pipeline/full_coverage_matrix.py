"""Corrected coverage matrix -- runs the REAL full 3-stage pipeline
(full_pipeline_run.run_full) against all 7 real PDFs, superseding
coverage_matrix.py which only ran stage 1 and under-measured concrete CY /
hold-downs / hardware as a result. Reuses existing stage-1 caches (free);
only the OCR + callout-engine stages are new work per PDF.
"""
from pathlib import Path

from full_pipeline_run import run_full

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
    f = result.get("foundation", {}) or {}
    anchor = f.get("anchor_bolts", {}) or {}
    sh = result.get("simpson_hardware", []) or []
    return {
        "total_lf": f.get("total_lf", 0) or 0,
        "concrete_cy": f.get("concrete_cubic_yards", 0) or 0,
        "anchor_qty": anchor.get("qty", 0) or 0,
        "hold_downs_n": len(f.get("hold_downs", []) or []),
        "simpson_hw_n": len(sh),
        "ocr_callout_n": sum(1 for h in sh if h.get("qty_source") == "ocr_callout"),
    }


if __name__ == "__main__":
    rows = []
    for pdf in PDFS:
        name = Path(pdf).stem
        print(f"\n=== {name} ===")
        result = run_full(pdf)
        rows.append((name, measure(result)))

    cols = list(rows[0][1].keys())
    print("\n\n=== FULL-PIPELINE COVERAGE MATRIX ===")
    print(f"{'project':<40}" + "".join(f"{c:>14}" for c in cols))
    for name, m in rows:
        print(f"{name:<40}" + "".join(f"{str(m[c]):>14}" for c in cols))

    print(f"\n=== SUMMARY (N of {len(rows)} nonzero) ===")
    for c in cols:
        nonzero = sum(1 for _, m in rows if m[c])
        print(f"  {c:<20} {nonzero}/{len(rows)}")
