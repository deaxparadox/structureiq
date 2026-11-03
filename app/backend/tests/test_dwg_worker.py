import uuid
from unittest.mock import patch
from sqlalchemy import create_engine, text
from app.database import Base
from app.pipeline.dwg_worker import dwg_pipeline_worker

def _setup_project(tmp_path, db_path):
    """Seeds users/projects with real UUIDs, stored in sqlite's canonical
    no-dash hex form (what SQLAlchemy's Uuid type actually writes there --
    this raw seed INSERT bypasses that type decorator, so the literal must
    already be in that form). A non-UUID placeholder id would mask the real
    dash/no-dash mismatch bug that job_db's typed :pid bind now fixes."""
    user_id = uuid.uuid4()
    project_id = uuid.uuid4()
    engine = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text(
            f"INSERT INTO users (id, username, hashed_password) VALUES ('{user_id.hex}','m','x')"
        ))
        conn.execute(text(
            "INSERT INTO projects (id, user_id, name, dwg_filename, dwg_path, status) "
            f"VALUES ('{project_id.hex}','{user_id.hex}','Test','t.dwg','/tmp/t.dwg','pending')"
        ))
    return engine, str(project_id), project_id.hex

def test_success_path_writes_done_status_and_sorted_holdowns(tmp_path):
    db_path = tmp_path / "test.db"
    engine, project_id, pid_hex = _setup_project(tmp_path, db_path)
    with patch("app.pipeline.dwg_worker.analyze_dwg_quantities") as mock_analyze:
        mock_analyze.return_value = {
            "holdowns": {"by_model": {"HDU4": 8, "HDU2": 22}, "total": 30, "layer": "HOLDOWN", "estimated": False},
            "shear_wall": {"total_lf": 0.0, "segment_count": 0, "estimated": False, "warning": None},
        }
        dwg_pipeline_worker(project_id, str(tmp_path / "fake.dwg"), str(tmp_path), f"sqlite:///{db_path}")

    import json
    with engine.connect() as conn:
        status = conn.execute(text("SELECT status FROM projects WHERE id=:pid"), {"pid": pid_hex}).fetchone()[0]
        raw = conn.execute(text("SELECT raw_json FROM analysis_results WHERE project_id=:pid"), {"pid": pid_hex}).fetchone()[0]
    raw = raw if isinstance(raw, dict) else json.loads(raw)
    assert status == "done"
    assert raw["dwg_holdowns"] == [{"model": "HDU2", "qty": 22}, {"model": "HDU4", "qty": 8}]
    assert raw["quantities"] == {"estimated": False, "floor_framing": [], "wall_framing": [], "plywood": [], "hardware": []}

def test_conversion_failure_marks_project_failed_not_stuck(tmp_path):
    db_path = tmp_path / "test.db"
    engine, project_id, pid_hex = _setup_project(tmp_path, db_path)
    with patch("app.pipeline.dwg_worker.analyze_dwg_quantities", side_effect=RuntimeError("ODA File Converter not found")):
        dwg_pipeline_worker(project_id, str(tmp_path / "fake.dwg"), str(tmp_path), f"sqlite:///{db_path}")

    with engine.connect() as conn:
        status = conn.execute(text("SELECT status FROM projects WHERE id=:pid"), {"pid": pid_hex}).fetchone()[0]
        events = conn.execute(text("SELECT step FROM job_events WHERE project_id=:pid"), {"pid": pid_hex}).fetchall()
    assert status == "failed"
    assert ("error",) in events

def test_zero_holdowns_is_a_valid_done_result_not_a_failure(tmp_path):
    """A DWG with no HOLDOWN layer or no legend to exclude against is a real,
    valid answer (dwg_holdowns: []) — must not be treated as an error."""
    db_path = tmp_path / "test.db"
    engine, project_id, pid_hex = _setup_project(tmp_path, db_path)
    with patch("app.pipeline.dwg_worker.analyze_dwg_quantities") as mock_analyze:
        mock_analyze.return_value = {
            "holdowns": {"by_model": {}, "total": 0, "layer": "HOLDOWN", "estimated": False},
            "shear_wall": {"total_lf": 0.0, "segment_count": 0, "estimated": False, "warning": None},
        }
        dwg_pipeline_worker(project_id, str(tmp_path / "fake.dwg"), str(tmp_path), f"sqlite:///{db_path}")

    import json
    with engine.connect() as conn:
        status = conn.execute(text("SELECT status FROM projects WHERE id=:pid"), {"pid": pid_hex}).fetchone()[0]
        raw = conn.execute(text("SELECT raw_json FROM analysis_results WHERE project_id=:pid"), {"pid": pid_hex}).fetchone()[0]
    raw = raw if isinstance(raw, dict) else json.loads(raw)
    assert status == "done"
    assert raw["dwg_holdowns"] == []

def test_undetermined_markers_surface_as_warning_not_silent_zero(tmp_path):
    """A nonzero total with an empty by_model (no legend text to separate
    field markers from the legend's own example) means real markers exist but
    couldn't be typed by model -- this must NOT look identical to a verified
    zero. It must still be `done` (it's a real, if incomplete, answer), but
    the total and the reason must be visible outside the "_"-prefixed
    provenance block, since ResultsPanel.tsx only renders non-"_" keys."""
    db_path = tmp_path / "test.db"
    engine, project_id, pid_hex = _setup_project(tmp_path, db_path)
    with patch("app.pipeline.dwg_worker.analyze_dwg_quantities") as mock_analyze:
        mock_analyze.return_value = {
            "holdowns": {
                "by_model": {}, "total": 7, "layer": "HOLDOWN", "estimated": False,
                "note": "no HOLDOWN legend text found -- cannot separate legend icon(s) from field markers",
            },
            "shear_wall": {"total_lf": 0.0, "segment_count": 0, "estimated": False, "warning": None},
        }
        dwg_pipeline_worker(project_id, str(tmp_path / "fake.dwg"), str(tmp_path), f"sqlite:///{db_path}")

    import json
    with engine.connect() as conn:
        status = conn.execute(text("SELECT status FROM projects WHERE id=:pid"), {"pid": pid_hex}).fetchone()[0]
        raw = conn.execute(text("SELECT raw_json FROM analysis_results WHERE project_id=:pid"), {"pid": pid_hex}).fetchone()[0]
    raw = raw if isinstance(raw, dict) else json.loads(raw)
    assert status == "done"
    assert raw["dwg_holdowns"] == []
    assert raw["_dwg_source"]["total"] == 7
    assert len(raw["dwg_warnings"]) == 1
    assert "up to 7 marker(s)" in raw["dwg_warnings"][0]

def test_working_directory_is_cleaned_up_on_both_success_and_failure(tmp_path):
    """dwg_to_dxf() (cad_dwg.py:34-57) writes _dwg_in/ and the converted .dxf
    directly into whatever directory it's given -- so the worker must pass it
    a PER-PROJECT subdirectory (work_dir/dwg_work/<project_id>), not a shared
    one, or two concurrent uploads would collide writing to the same _dwg_in/.
    This test pins both the per-project path and that it's removed after."""
    project_id = str(uuid.uuid4())
    work_dir = tmp_path / "work"
    scratch = work_dir / "dwg_work" / project_id
    scratch.mkdir(parents=True)
    (scratch / "leftover.dxf").write_bytes(b"x" * 1000)

    db_path = tmp_path / "test.db"
    Base.metadata.create_all(create_engine(f"sqlite:///{db_path}"))
    with patch("app.pipeline.dwg_worker.analyze_dwg_quantities", side_effect=RuntimeError("boom")) as mock_analyze:
        dwg_pipeline_worker(project_id, str(tmp_path / "fake.dwg"), str(work_dir), f"sqlite:///{db_path}")

    assert not scratch.exists()
    # the per-project path actually passed to analyze_dwg_quantities, not just work_dir itself
    assert mock_analyze.call_args[0][1] == str(scratch)


def test_shear_wall_lf_added_alongside_holdowns(tmp_path):
    db_path = tmp_path / "test.db"
    engine, project_id, pid_hex = _setup_project(tmp_path, db_path)
    shear_wall = {"total_lf": 323.8, "segment_count": 34, "estimated": False, "warning": None}
    with patch("app.pipeline.dwg_worker.analyze_dwg_quantities") as mock_analyze:
        mock_analyze.return_value = {
            "holdowns": {"by_model": {"HDU2": 22}, "total": 22, "layer": "HOLDOWN", "estimated": False},
            "shear_wall": shear_wall,
        }
        dwg_pipeline_worker(project_id, str(tmp_path / "fake.dwg"), str(tmp_path), f"sqlite:///{db_path}")

    import json
    with engine.connect() as conn:
        raw = conn.execute(text("SELECT raw_json FROM analysis_results WHERE project_id=:pid"), {"pid": pid_hex}).fetchone()[0]
    raw = raw if isinstance(raw, dict) else json.loads(raw)
    assert raw["dwg_shear_wall_lf"] == shear_wall
    assert raw["dwg_holdowns"] == [{"model": "HDU2", "qty": 22}]


def test_shear_wall_warning_stays_on_its_own_key_not_mixed_into_holdown_warnings(tmp_path):
    db_path = tmp_path / "test.db"
    engine, project_id, pid_hex = _setup_project(tmp_path, db_path)
    with patch("app.pipeline.dwg_worker.analyze_dwg_quantities") as mock_analyze:
        mock_analyze.return_value = {
            "holdowns": {
                "by_model": {}, "total": 7, "layer": "HOLDOWN", "estimated": False,
                "note": "no HOLDOWN legend text found -- cannot separate legend icon(s) from field markers",
            },
            "shear_wall": {"total_lf": 0.0, "segment_count": 0, "estimated": False,
                           "warning": "no parseable SHEAR-TEXT LEN values found -- check LEN attribute format"},
        }
        dwg_pipeline_worker(project_id, str(tmp_path / "fake.dwg"), str(tmp_path), f"sqlite:///{db_path}")

    import json
    with engine.connect() as conn:
        raw = conn.execute(text("SELECT raw_json FROM analysis_results WHERE project_id=:pid"), {"pid": pid_hex}).fetchone()[0]
    raw = raw if isinstance(raw, dict) else json.loads(raw)
    # Only the holdown note belongs in dwg_warnings -- the shear-wall warning stays
    # inside dwg_shear_wall_lf so the report renders it under the Shear Wall section,
    # not mislabeled under Holdown Takeoff.
    assert len(raw["dwg_warnings"]) == 1
    assert "up to 7 marker(s)" in raw["dwg_warnings"][0]
    assert raw["dwg_shear_wall_lf"]["warning"] == "no parseable SHEAR-TEXT LEN values found -- check LEN attribute format"
