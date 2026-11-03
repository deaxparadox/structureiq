"""DWG upload worker entry point. Parallel to pipeline_worker (runner.py) but
for the DWG/holdown-takeoff path -- no Vision/OCR/callout passes, just the
geometry-based holdown count from cad_dwg.py.
"""
import shutil
import uuid
from pathlib import Path

from sqlalchemy import create_engine

from app.pipeline import job_db
from app.pipeline.cad_dwg import analyze_dwg_quantities, holdowns_to_hardware_list


def dwg_pipeline_worker(project_id: str, dwg_path: str, work_dir: str, db_sync_url: str) -> None:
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
        write_event("started", "DWG analysis started", 0)

        result = analyze_dwg_quantities(dwg_path, scratch_dir)
        holdowns = result["holdowns"]
        shear_wall = result["shear_wall"]

        raw_json = {
            "dwg_holdowns": holdowns_to_hardware_list(holdowns["by_model"]),
            "dwg_shear_wall_lf": shear_wall,
            "quantities": {
                "estimated": False,
                "floor_framing": [],
                "wall_framing": [],
                "plywood": [],
                "hardware": [],
            },
            "_dwg_source": {
                "layer": holdowns["layer"],
                "estimated": holdowns["estimated"],
                "total": holdowns.get("total", 0),
                "note": holdowns.get("note"),
            },
        }
        # A nonzero total with an empty by_model means real markers exist but
        # couldn't be typed (e.g. no legend text to separate field markers from
        # the legend's own example) -- NOT the same as a verified zero. Surface
        # it as a top-level (non-"_"-prefixed) key so the generic results page
        # and report both show it, instead of silently rendering as "None".
        note = holdowns.get("note")
        if note:
            # `total` is every shape on the layer, including the legend's own example --
            # an upper bound on real field markers, not a confirmed count (CLAUDE.md rule 5).
            raw_json["dwg_warnings"] = [f"{note} (up to {holdowns.get('total', 0)} marker(s), includes legend icon, model undetermined)"]
        # shear_wall's own "warning" (if any) stays inside raw_json["dwg_shear_wall_lf"]
        # only -- it's rendered in the report's Shear Wall section, not mixed into the
        # Holdown section's dwg_warnings (that used to mislabel a shear-wall-only
        # problem as a holdown finding).

        result_id = str(uuid.uuid4())
        job_db.save_result(engine, project_id, result_id, raw_json)

        write_event("done", "DWG analysis complete", 100)
        update_status("done", set_completed=True)

    except Exception as e:
        try:
            write_event("error", f"DWG analysis failed: {e}", 0)
        except Exception:
            pass
        try:
            update_status("failed")
        except Exception:
            pass
    finally:
        shutil.rmtree(scratch_dir, ignore_errors=True)
        engine.dispose()
