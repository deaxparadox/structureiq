"""Combined PDF+DWG upload worker entry point. Runs both the PDF pipeline
(runner.py) and the DWG geometry pass (cad_dwg.py) for projects that got
both a PDF and a DWG, and merges their results.

Deliberate divergence from pipeline_worker/dwg_pipeline_worker: those mark
the project "failed" on ANY exception. Here, each half runs in its own
try/except -- the project only ends up "failed" if BOTH halves raise. A
single surviving half still produces a real "done" result, with the other
half's failure surfaced as a warning. Confirmed product decision, scoped to
this combined worker only; the single-file workers are untouched.
"""
import shutil
import uuid
from pathlib import Path

from sqlalchemy import create_engine

from app.pipeline import job_db
from app.pipeline.cad_dwg import analyze_dwg_quantities, holdowns_to_hardware_list
from app.pipeline.runner import run_callout_engine, run_ocr_passes, run_pipeline_sync

_EMPTY_QUANTITIES_STUB = {
    "estimated": False,
    "floor_framing": [],
    "wall_framing": [],
    "plywood": [],
    "hardware": [],
}


def combined_pipeline_worker(
    project_id: str,
    pdf_path: str,
    dwg_path: str,
    work_dir: str,
    db_sync_url: str,
    openai_api_key: str,
    google_api_key: str = "",
) -> None:
    """
    Entry point for ProcessPoolExecutor. Runs in a separate OS process.
    Creates its own synchronous DB connection -- cannot share the async engine.
    """
    engine = create_engine(db_sync_url)
    scratch_dir = str(Path(work_dir) / "dwg_work" / project_id)

    def write_event(step: str, message: str, pct: int) -> None:
        job_db.write_event(engine, project_id, step, message, pct)

    def update_status(status: str, set_completed: bool = False) -> None:
        job_db.update_status(engine, project_id, status, set_completed=set_completed)

    try:
        update_status("processing")
        write_event("started", "Combined PDF+DWG analysis started", 0)

        pdf_result = None
        pdf_error = None
        try:
            pdf_result = run_pipeline_sync(
                pdf_path=pdf_path,
                openai_api_key=openai_api_key,
                on_progress=write_event,
                google_api_key=google_api_key,
            )
            run_ocr_passes(pdf_path, pdf_result, write_event)
            run_callout_engine(pdf_path, pdf_result, google_api_key=google_api_key, on_progress=write_event)
        except Exception as e:
            pdf_error = f"{type(e).__name__}: {e}"

        dwg_result = None
        dwg_error = None
        try:
            dwg_result = analyze_dwg_quantities(dwg_path, scratch_dir)
        except Exception as e:
            dwg_error = f"{type(e).__name__}: {e}"

        if pdf_error and dwg_error:
            raise RuntimeError(f"PDF analysis failed: {pdf_error}; DWG analysis failed: {dwg_error}")

        raw_json = pdf_result if pdf_result is not None else {"quantities": dict(_EMPTY_QUANTITIES_STUB)}

        # Duplicated (not shared) from dwg_worker.py's dwg_warnings-building logic by
        # design: this task may only consume cad_dwg.py/dwg_worker.py, not edit them,
        # so there's nowhere to put a shared helper without touching an off-limits file.
        dwg_warnings = []
        if dwg_error:
            dwg_warnings.append(f"DWG analysis failed: {dwg_error}")
        if pdf_error:
            dwg_warnings.append(f"PDF analysis failed: {pdf_error}")

        if dwg_result is not None:
            holdowns = dwg_result["holdowns"]
            shear_wall = dwg_result["shear_wall"]
            raw_json["dwg_holdowns"] = holdowns_to_hardware_list(holdowns["by_model"])
            raw_json["dwg_shear_wall_lf"] = shear_wall
            raw_json["_dwg_source"] = {
                "layer": holdowns["layer"],
                "estimated": holdowns["estimated"],
                "total": holdowns.get("total", 0),
                "note": holdowns.get("note"),
            }
            note = holdowns.get("note")
            if note:
                dwg_warnings.append(
                    f"{note} (up to {holdowns.get('total', 0)} marker(s), includes legend icon, model undetermined)"
                )
            # shear_wall's own "warning" (if any) stays inside raw_json["dwg_shear_wall_lf"]
            # only -- see dwg_worker.py for why it's not mixed into dwg_warnings.

        if dwg_warnings:
            raw_json["dwg_warnings"] = dwg_warnings

        result_id = str(uuid.uuid4())
        job_db.save_result(engine, project_id, result_id, raw_json)

        write_event("done", "Combined analysis complete", 100)
        update_status("done", set_completed=True)

    except Exception as e:
        try:
            write_event("error", f"Combined analysis failed: {e}", 0)
        except Exception:
            pass
        try:
            update_status("failed")
        except Exception:
            pass
    finally:
        shutil.rmtree(scratch_dir, ignore_errors=True)
        engine.dispose()
