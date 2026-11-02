import json
import uuid
from unittest.mock import patch

from sqlalchemy import create_engine, text

from app.database import Base
from app.pipeline.combined_worker import combined_pipeline_worker


def _setup_project(tmp_path, db_path):
    """Same pattern as test_dwg_worker.py's _setup_project -- real UUIDs in
    sqlite's canonical no-dash hex form, so the typed :pid bind in job_db
    actually matches rows (see job_db.py's _UUID_PID comment)."""
    user_id = uuid.uuid4()
    project_id = uuid.uuid4()
    engine = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text(
            f"INSERT INTO users (id, username, hashed_password) VALUES ('{user_id.hex}','m','x')"
        ))
        conn.execute(text(
            "INSERT INTO projects (id, user_id, name, pdf_filename, pdf_path, dwg_filename, dwg_path, status) "
            f"VALUES ('{project_id.hex}','{user_id.hex}','Test','t.pdf','/tmp/t.pdf','t.dwg','/tmp/t.dwg','pending')"
        ))
    return engine, str(project_id), project_id.hex


def _fetch(engine, pid_hex):
    with engine.connect() as conn:
        status = conn.execute(text("SELECT status FROM projects WHERE id=:pid"), {"pid": pid_hex}).fetchone()[0]
        row = conn.execute(text("SELECT raw_json FROM analysis_results WHERE project_id=:pid"), {"pid": pid_hex}).fetchone()
        events = conn.execute(text("SELECT step FROM job_events WHERE project_id=:pid"), {"pid": pid_hex}).fetchall()
    raw = None
    if row is not None:
        raw = row[0] if isinstance(row[0], dict) else json.loads(row[0])
    return status, raw, events


PDF_RESULT = {"simpson_hardware": [{"model": "A35", "qty": 10}], "quantities": {"estimated": True, "hardware": []}}
DWG_RESULT = {
    "holdowns": {"by_model": {"HDU2": 22}, "total": 22, "layer": "HOLDOWN", "estimated": False},
    "shear_wall": {"total_lf": 10.0, "segment_count": 5, "estimated": False, "warning": None},
}


def test_both_succeed_merges_pdf_and_dwg_keys(tmp_path):
    db_path = tmp_path / "test.db"
    engine, project_id, pid_hex = _setup_project(tmp_path, db_path)
    with patch("app.pipeline.combined_worker.run_pipeline_sync", return_value=dict(PDF_RESULT)) as mock_pdf, \
         patch("app.pipeline.combined_worker.run_ocr_passes") as mock_ocr, \
         patch("app.pipeline.combined_worker.run_callout_engine") as mock_callout, \
         patch("app.pipeline.combined_worker.analyze_dwg_quantities", return_value=DWG_RESULT) as mock_dwg:
        combined_pipeline_worker(
            project_id, str(tmp_path / "fake.pdf"), str(tmp_path / "fake.dwg"),
            str(tmp_path), f"sqlite:///{db_path}", "openai-key",
        )

    status, raw, _ = _fetch(engine, pid_hex)
    assert status == "done"
    assert mock_pdf.called and mock_ocr.called and mock_callout.called and mock_dwg.called
    # PDF-sourced keys present
    assert raw["simpson_hardware"] == [{"model": "A35", "qty": 10}]
    # DWG-sourced keys present
    assert raw["dwg_holdowns"] == [{"model": "HDU2", "qty": 22}]
    assert raw["dwg_shear_wall_lf"] == DWG_RESULT["shear_wall"]
    assert "dwg_warnings" not in raw


def test_dwg_half_fails_pdf_still_saved_as_done_with_warning(tmp_path):
    db_path = tmp_path / "test.db"
    engine, project_id, pid_hex = _setup_project(tmp_path, db_path)
    with patch("app.pipeline.combined_worker.run_pipeline_sync", return_value=dict(PDF_RESULT)), \
         patch("app.pipeline.combined_worker.run_ocr_passes"), \
         patch("app.pipeline.combined_worker.run_callout_engine"), \
         patch("app.pipeline.combined_worker.analyze_dwg_quantities", side_effect=RuntimeError("bad dwg")):
        combined_pipeline_worker(
            project_id, str(tmp_path / "fake.pdf"), str(tmp_path / "fake.dwg"),
            str(tmp_path), f"sqlite:///{db_path}", "openai-key",
        )

    status, raw, _ = _fetch(engine, pid_hex)
    assert status == "done"
    assert raw["simpson_hardware"] == [{"model": "A35", "qty": 10}]
    assert "dwg_warnings" in raw
    assert any("bad dwg" in w for w in raw["dwg_warnings"])
    assert "dwg_holdowns" not in raw
    assert "dwg_shear_wall_lf" not in raw


def test_pdf_half_fails_dwg_still_saved_as_done_with_warning(tmp_path):
    db_path = tmp_path / "test.db"
    engine, project_id, pid_hex = _setup_project(tmp_path, db_path)
    with patch("app.pipeline.combined_worker.run_pipeline_sync", side_effect=RuntimeError("bad pdf")), \
         patch("app.pipeline.combined_worker.run_ocr_passes") as mock_ocr, \
         patch("app.pipeline.combined_worker.run_callout_engine") as mock_callout, \
         patch("app.pipeline.combined_worker.analyze_dwg_quantities", return_value=DWG_RESULT):
        combined_pipeline_worker(
            project_id, str(tmp_path / "fake.pdf"), str(tmp_path / "fake.dwg"),
            str(tmp_path), f"sqlite:///{db_path}", "openai-key",
        )

    status, raw, _ = _fetch(engine, pid_hex)
    assert status == "done"
    assert raw["dwg_holdowns"] == [{"model": "HDU2", "qty": 22}]
    assert raw["dwg_shear_wall_lf"] == DWG_RESULT["shear_wall"]
    assert "dwg_warnings" in raw
    assert any("bad pdf" in w for w in raw["dwg_warnings"])
    # DWG-only empty stub, not the PDF's real quantities (PDF failed, never ran)
    assert raw["quantities"] == {"estimated": False, "floor_framing": [], "wall_framing": [], "plywood": [], "hardware": []}
    assert "simpson_hardware" not in raw
    # OCR/callout passes must not run against a PDF result that never existed
    assert not mock_ocr.called
    assert not mock_callout.called


def test_both_fail_marks_project_failed(tmp_path):
    db_path = tmp_path / "test.db"
    engine, project_id, pid_hex = _setup_project(tmp_path, db_path)
    with patch("app.pipeline.combined_worker.run_pipeline_sync", side_effect=RuntimeError("bad pdf")), \
         patch("app.pipeline.combined_worker.run_ocr_passes"), \
         patch("app.pipeline.combined_worker.run_callout_engine"), \
         patch("app.pipeline.combined_worker.analyze_dwg_quantities", side_effect=RuntimeError("bad dwg")):
        combined_pipeline_worker(
            project_id, str(tmp_path / "fake.pdf"), str(tmp_path / "fake.dwg"),
            str(tmp_path), f"sqlite:///{db_path}", "openai-key",
        )

    status, raw, events = _fetch(engine, pid_hex)
    assert status == "failed"
    assert raw is None
    assert ("error",) in events
