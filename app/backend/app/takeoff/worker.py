"""ProcessPoolExecutor entry point for the takeoff engine (PDF, optional DWG).

raw_json shape (engine == "takeoff_v2"):
{
  "engine": "takeoff_v2",
  "project": {"name", "address"},
  "settings": ProjectSettings,
  "order": [Line...],            # Ganahl-format order lines, sorted by section
  "facts": [Fact...],            # evidence behind every line (page, quote, method)
  "settings_original": ProjectSettings,  # what the AI assumed (settings = effective, after corrections)
  "overrides": Overrides, "override_notes": [str],  # estimator corrections (Adjust assumptions)
  "assumptions": {...},          # per-level plate height / stud sizes, roof pitch -> the adjust panel
  "warnings": [str],             # NOT ORDERED / verify messages from the rules
  "summary": str, "stats": {...},
  "dwg": {...} | absent          # exact DWG hold-down counts, when a DWG was uploaded
}
"""
from __future__ import annotations

import logging
import shutil
import traceback
import uuid
from pathlib import Path

import pymupdf
from sqlalchemy import create_engine

from app.pipeline import job_db

from .agent import DEFAULT_MODEL, run_takeoff
from .overrides import recompute
from .tools import ToolBox

log = logging.getLogger(__name__)

_STEP_MSG = {
    "view": "Looking at sheet {page}",
    "read_text": "Reading notes/schedules on sheet {page}",
    "find_text": "Searching callouts",
    "member_lengths": "Measuring members on sheet {page}",
    "measure": "Measuring on sheet {page}",
    "symbol_census": "Counting plan symbols on sheet {page}",
    "measure_walls": "Measuring walls on sheet {page}",
    "plan_views": "Finding plan views on sheet {page}",
    "layers": "Reading CAD layers on sheet {page}",
    "delete_facts": "Correcting takeoff items",
    "list_facts": "Reviewing takeoff for duplicates",
    "record": "Recording takeoff items",
    "set_project": "Recording project settings",
    "finish": "Takeoff complete",
}


def run_takeoff_job(pdf_path: str, openai_api_key: str, model: str = DEFAULT_MODEL, on_progress=None, project_name: str = "",
                    google_api_key: str = "") -> dict:
    box = ToolBox(pymupdf.open(pdf_path))
    n = {"calls": 0}

    def ev(name, args, text):
        n["calls"] += 1
        if on_progress:
            pct = min(90, 5 + n["calls"])  # ~70-90 tool calls on a typical set
            msg = _STEP_MSG.get(name, name).format(page=args.get("page", ""))
            if name == "record":
                msg = f"Recorded takeoff items ({len(box.facts)} so far)"
            on_progress("takeoff", msg, pct)

    key = google_api_key if model.startswith("gemini") else openai_api_key
    stats = run_takeoff(box, model=model, api_key=key, on_event=ev,
                        project_hint=f"Project: {project_name}" if project_name else "")
    result = {
        "engine": "takeoff_v2",
        "model": model,
        "project": {"name": box.settings.name or project_name, "address": box.settings.address},
        "settings": box.settings.model_dump(),
        "facts": [f.model_dump() for f in box.facts],
        "summary": box.finished,
        "stats": {k: v for k, v in stats.__dict__.items() if k != "trace"},
    }
    # same code path as the estimator's 'Adjust assumptions' recompute: order, warnings,
    # settings_original, overrides (none yet) and the assumptions panel data
    return recompute(result)


def takeoff_worker(project_id: str, pdf_path: str, db_sync_url: str, openai_api_key: str,
                   dwg_path: str | None = None, work_dir: str | None = None, project_name: str = "",
                   model: str = DEFAULT_MODEL, google_api_key: str = "") -> None:
    engine = create_engine(db_sync_url)

    def write_event(step, message, pct):
        job_db.write_event(engine, project_id, step, message, pct)

    try:
        job_db.update_status(engine, project_id, "processing")
        write_event("started", "Takeoff started — reading the plan set", 1)
        result = run_takeoff_job(pdf_path, openai_api_key, model=model, on_progress=write_event, project_name=project_name,
                                 google_api_key=google_api_key)
        if dwg_path:
            write_event("dwg", "Reading exact hold-down counts from the DWG", 92)
            scratch = str(Path(work_dir or Path(dwg_path).parent) / "dwg_work" / project_id)
            try:
                from app.pipeline.cad_dwg import analyze_dwg_quantities
                result["dwg"] = analyze_dwg_quantities(dwg_path, scratch)
            except Exception as e:  # DWG is a cross-check; never fail the takeoff over it
                result["dwg_error"] = f"{type(e).__name__}: {e}"
            finally:
                shutil.rmtree(scratch, ignore_errors=True)
        job_db.save_result(engine, project_id, str(uuid.uuid4()), result)
        write_event("done", f"Takeoff complete — {len(result['order'])} order lines", 100)
        job_db.update_status(engine, project_id, "done", set_completed=True)
    except Exception as e:
        log.error("takeoff failed: %s", traceback.format_exc())
        try:
            write_event("error", f"Takeoff failed: {type(e).__name__}: {e}", 0)
            job_db.update_status(engine, project_id, "failed")
        except Exception:
            pass
    finally:
        engine.dispose()
