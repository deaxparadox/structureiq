from sqlalchemy import create_engine, text

from app.database import Base
from app.pipeline import job_db


def _engine_with_project(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/test.db")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, username, hashed_password) VALUES ('u1','m','x')"))
        conn.execute(text(
            "INSERT INTO projects (id, user_id, name, original_filename, file_path, status) "
            "VALUES ('p1','u1','Test','t.dwg','/tmp/t.dwg','pending')"
        ))
    return engine


def test_write_event_inserts_row(tmp_path):
    engine = _engine_with_project(tmp_path)
    job_db.write_event(engine, "p1", "started", "hello", 10)
    with engine.connect() as conn:
        row = conn.execute(text("SELECT step, message, progress_pct FROM job_events")).fetchone()
    assert row == ("started", "hello", 10)


def test_update_status_sets_completed_at_only_when_asked(tmp_path):
    engine = _engine_with_project(tmp_path)
    job_db.update_status(engine, "p1", "processing")
    with engine.connect() as conn:
        row = conn.execute(text("SELECT status, completed_at FROM projects")).fetchone()
    assert row[0] == "processing" and row[1] is None

    job_db.update_status(engine, "p1", "done", set_completed=True)
    with engine.connect() as conn:
        row = conn.execute(text("SELECT status, completed_at FROM projects")).fetchone()
    assert row[0] == "done" and row[1] is not None


def test_save_result_round_trips_json_on_sqlite(tmp_path):
    """Regression test: the PDF worker's original INSERT used CAST(:json AS jsonb),
    which is a Postgres-only cast. On sqlite it silently corrupts the value instead
    of raising. save_result must store/retrieve the dict correctly on sqlite too,
    since that's what the test suite and local dev run against."""
    engine = _engine_with_project(tmp_path)
    job_db.save_result(engine, "p1", "r1", {"dwg_holdowns": [{"model": "HDU2", "qty": 22}]})
    with engine.connect() as conn:
        row = conn.execute(text("SELECT raw_json FROM analysis_results")).fetchone()
    import json
    stored = row[0] if isinstance(row[0], dict) else json.loads(row[0])
    assert stored == {"dwg_holdowns": [{"model": "HDU2", "qty": 22}]}
