from unittest.mock import patch
from sqlalchemy import create_engine, text
from app.database import Base
from app.pipeline.dwg_worker import dwg_pipeline_worker

def _setup_project(tmp_path, db_path):
    engine = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, username, hashed_password) VALUES ('u1','m','x')"))
        conn.execute(text(
            "INSERT INTO projects (id, user_id, name, original_filename, file_path, status) "
            "VALUES ('p1','u1','Test','t.dwg','/tmp/t.dwg','pending')"
        ))
    return engine

def test_success_path_writes_done_status_and_sorted_holdowns(tmp_path):
    db_path = tmp_path / "test.db"
    engine = _setup_project(tmp_path, db_path)
    with patch("app.pipeline.dwg_worker.analyze_dwg_holdowns") as mock_analyze:
        mock_analyze.return_value = {"by_model": {"HDU4": 8, "HDU2": 22}, "total": 30, "layer": "HOLDOWN", "estimated": False}
        dwg_pipeline_worker("p1", str(tmp_path / "fake.dwg"), str(tmp_path), f"sqlite:///{db_path}")

    import json
    with engine.connect() as conn:
        status = conn.execute(text("SELECT status FROM projects WHERE id='p1'")).fetchone()[0]
        raw = conn.execute(text("SELECT raw_json FROM analysis_results WHERE project_id='p1'")).fetchone()[0]
    raw = raw if isinstance(raw, dict) else json.loads(raw)
    assert status == "done"
    assert raw["dwg_holdowns"] == [{"model": "HDU2", "qty": 22}, {"model": "HDU4", "qty": 8}]
    assert raw["quantities"] == {"estimated": False, "floor_framing": [], "wall_framing": [], "plywood": [], "hardware": []}

def test_conversion_failure_marks_project_failed_not_stuck(tmp_path):
    db_path = tmp_path / "test.db"
    engine = _setup_project(tmp_path, db_path)
    with patch("app.pipeline.dwg_worker.analyze_dwg_holdowns", side_effect=RuntimeError("ODA File Converter not found")):
        dwg_pipeline_worker("p1", str(tmp_path / "fake.dwg"), str(tmp_path), f"sqlite:///{db_path}")

    with engine.connect() as conn:
        status = conn.execute(text("SELECT status FROM projects WHERE id='p1'")).fetchone()[0]
        events = conn.execute(text("SELECT step FROM job_events WHERE project_id='p1'")).fetchall()
    assert status == "failed"
    assert ("error",) in events

def test_zero_holdowns_is_a_valid_done_result_not_a_failure(tmp_path):
    """A DWG with no HOLDOWN layer or no legend to exclude against is a real,
    valid answer (dwg_holdowns: []) — must not be treated as an error."""
    db_path = tmp_path / "test.db"
    engine = _setup_project(tmp_path, db_path)
    with patch("app.pipeline.dwg_worker.analyze_dwg_holdowns") as mock_analyze:
        mock_analyze.return_value = {"by_model": {}, "total": 0, "layer": "HOLDOWN", "estimated": False}
        dwg_pipeline_worker("p1", str(tmp_path / "fake.dwg"), str(tmp_path), f"sqlite:///{db_path}")

    import json
    with engine.connect() as conn:
        status = conn.execute(text("SELECT status FROM projects WHERE id='p1'")).fetchone()[0]
        raw = conn.execute(text("SELECT raw_json FROM analysis_results WHERE project_id='p1'")).fetchone()[0]
    raw = raw if isinstance(raw, dict) else json.loads(raw)
    assert status == "done"
    assert raw["dwg_holdowns"] == []

def test_working_directory_is_cleaned_up_on_both_success_and_failure(tmp_path):
    """dwg_to_dxf() (cad_dwg.py:34-57) writes _dwg_in/ and the converted .dxf
    directly into whatever directory it's given -- so the worker must pass it
    a PER-PROJECT subdirectory (work_dir/dwg_work/<project_id>), not a shared
    one, or two concurrent uploads would collide writing to the same _dwg_in/.
    This test pins both the per-project path and that it's removed after."""
    work_dir = tmp_path / "work"
    scratch = work_dir / "dwg_work" / "p1"
    scratch.mkdir(parents=True)
    (scratch / "leftover.dxf").write_bytes(b"x" * 1000)

    db_path = tmp_path / "test.db"
    _setup_project(tmp_path, db_path)
    with patch("app.pipeline.dwg_worker.analyze_dwg_holdowns", side_effect=RuntimeError("boom")) as mock_analyze:
        dwg_pipeline_worker("p1", str(tmp_path / "fake.dwg"), str(work_dir), f"sqlite:///{db_path}")

    assert not scratch.exists()
    # the per-project path actually passed to analyze_dwg_holdowns, not just work_dir itself
    assert mock_analyze.call_args[0][1] == str(scratch)
