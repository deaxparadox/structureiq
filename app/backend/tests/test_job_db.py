import uuid

from sqlalchemy import create_engine, text

from app.database import Base
from app.pipeline import job_db


def _engine_with_project(tmp_path):
    """Seeds users/projects the same way the real ORM insert does: a real UUID,
    stored in sqlite's canonical no-dash hex form (what SQLAlchemy's Uuid type
    actually writes there -- this raw seed INSERT bypasses that type decorator,
    so the literal must already be in that form, not str(uuid))."""
    user_id = uuid.uuid4()
    project_id = uuid.uuid4()
    engine = create_engine(f"sqlite:///{tmp_path}/test.db")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text(
            f"INSERT INTO users (id, username, hashed_password) VALUES ('{user_id.hex}','m','x')"
        ))
        conn.execute(text(
            "INSERT INTO projects (id, user_id, name, original_filename, file_path, status) "
            f"VALUES ('{project_id.hex}','{user_id.hex}','Test','t.dwg','/tmp/t.dwg','pending')"
        ))
    return engine, str(project_id), project_id.hex


def test_write_event_inserts_row(tmp_path):
    """Also pins that project_id is stored in the row matching the ORM's own
    no-dash hex encoding of this Uuid column -- without the Uuid(as_uuid=False)
    bind type, this would silently store the dashed string instead, which a
    bare "SELECT ... FROM job_events" (no WHERE) wouldn't catch."""
    engine, project_id, pid_hex = _engine_with_project(tmp_path)
    job_db.write_event(engine, project_id, "started", "hello", 10)
    with engine.connect() as conn:
        row = conn.execute(text("SELECT project_id, step, message, progress_pct FROM job_events")).fetchone()
    assert row == (pid_hex, "started", "hello", 10)


def test_update_status_sets_completed_at_only_when_asked(tmp_path):
    """Regression test: update_status takes project_id in the dashed str(uuid)
    form the rest of the app uses (e.g. str(project.id)), which must still match
    the row even though sqlite stores it dash-free -- the exact mismatch that
    silently left every upload stuck at 'pending' before job_db bound :pid with
    an explicit Uuid(as_uuid=False) type. Caught by a real end-to-end upload, not
    a unit test, since this helper and dwg_worker's tests both previously used a
    non-UUID placeholder id that round-tripped as literal text and masked the bug."""
    engine, project_id, _pid_hex = _engine_with_project(tmp_path)
    job_db.update_status(engine, project_id, "processing")
    with engine.connect() as conn:
        row = conn.execute(text("SELECT status, completed_at FROM projects")).fetchone()
    assert row[0] == "processing" and row[1] is None

    job_db.update_status(engine, project_id, "done", set_completed=True)
    with engine.connect() as conn:
        row = conn.execute(text("SELECT status, completed_at FROM projects")).fetchone()
    assert row[0] == "done" and row[1] is not None


def test_save_result_round_trips_json_on_sqlite(tmp_path):
    """Regression test: the PDF worker's original INSERT used CAST(:json AS jsonb),
    which is a Postgres-only cast. On sqlite it silently corrupts the value instead
    of raising. save_result must store/retrieve the dict correctly on sqlite too,
    since that's what the test suite and local dev run against. Also pins
    project_id's stored form, same reasoning as test_write_event_inserts_row."""
    engine, project_id, pid_hex = _engine_with_project(tmp_path)
    job_db.save_result(engine, project_id, str(uuid.uuid4()), {"dwg_holdowns": [{"model": "HDU2", "qty": 22}]})
    with engine.connect() as conn:
        row = conn.execute(text("SELECT project_id, raw_json FROM analysis_results")).fetchone()
    import json
    assert row[0] == pid_hex
    stored = row[1] if isinstance(row[1], dict) else json.loads(row[1])
    assert stored == {"dwg_holdowns": [{"model": "HDU2", "qty": 22}]}
