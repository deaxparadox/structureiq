"""Runs the REAL full production pipeline (all 3 stages pipeline_worker() runs:
run_pipeline_sync -> run_ocr_passes -> run_callout_engine), unmodified, against
one real PDF. Earlier diagnostic scripts in this directory only called stage 1,
which silently skips the PaddleOCR footing-LF pass (feeds concrete_cubic_yards)
and the callout engine (feeds hardware/hold-down counts from detail sheets) --
this script closes that measurement gap.

Run: python full_pipeline_run.py "<path to pdf>"
Caches to output/<name>_full_results.json (separate from the stage-1-only cache
used by _run.py, since this is materially different data).
"""
import json
import sys
from pathlib import Path

from _run import OUTPUT_DIR, run_or_load  # noqa: F401 (also sets sys.path via _run)
import os
from app.pipeline.runner import run_callout_engine, run_ocr_passes


def run_full(pdf_path: str) -> dict:
    cache_path = OUTPUT_DIR / f"{Path(pdf_path).stem.replace(' ', '_')}_full_results.json"
    if cache_path.exists() and cache_path.stat().st_size > 0:
        print(f"[cache hit] {cache_path}")
        return json.loads(cache_path.read_text())

    def on_progress(step, message, pct):
        print(f"  [{pct:>3}%] {step}: {message}")

    # Stage 1 (vision extraction) reuses the existing _run.py cache -- free if
    # already run via coverage_matrix.py/check_*.py. Stages 2-3 (OCR LF + CY,
    # callout engine) were never run by those scripts and are NOT cached there.
    result = run_or_load(pdf_path)
    run_ocr_passes(pdf_path, result, on_progress)
    run_callout_engine(pdf_path, result, google_api_key=os.environ.get("GOOGLE_API_KEY", ""), on_progress=on_progress)

    cache_path.write_text(json.dumps(result, indent=2, default=str))
    print(f"[cached] {cache_path}")
    return result


if __name__ == "__main__":
    pdf = sys.argv[1]
    result = run_full(pdf)
    f = result.get("foundation", {})
    print("\n=== FULL PIPELINE RESULT (foundation) ===")
    print("total_lf:", f.get("total_lf"))
    print("concrete_cubic_yards:", f.get("concrete_cubic_yards"))
    print("anchor_bolts:", f.get("anchor_bolts"))
    print("hold_downs:", json.dumps(f.get("hold_downs"), indent=1))
    print("simpson_hardware (first 10):", json.dumps(result.get("simpson_hardware", [])[:10], indent=1))
