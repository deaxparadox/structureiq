"""Shared job-progress/status/result DB helpers for pipeline workers.

Workers run in a separate OS process (ProcessPoolExecutor) and can't share
the app's async engine, so these take a synchronous Engine and do raw SQL.
Used by both the PDF worker (runner.py) and the DWG worker.
"""
import json

from sqlalchemy import Engine, Uuid, bindparam, text
from sqlalchemy.orm import Session

# projects.id / job_events.project_id / analysis_results.id are all a SQLAlchemy
# Uuid column. On Postgres a plain string bind compares fine either way, but on
# sqlite the ORM stores Uuid columns as a 32-char hex string with no dashes,
# while a raw `text()` bind sends the dashed str(uuid) form unchanged -- so an
# un-typed `WHERE id = :pid` silently matches zero rows (UPDATE "succeeds" with
# nothing updated, no error). Binding these params with type_=Uuid(as_uuid=False)
# (these are plain `str`, not uuid.UUID objects) routes them through the same
# dialect-specific encoding the ORM used to store the row, on both dialects.
# Caught by running a real upload end-to-end against sqlite (the plan's own
# tests all used non-UUID placeholder ids, which happen to round-trip as
# literal text and mask this).
_UUID_PID = bindparam("pid", type_=Uuid(as_uuid=False))


def write_event(engine: Engine, project_id: str, step: str, message: str, pct: int) -> None:
    with Session(engine) as session:
        session.execute(
            text(
                "INSERT INTO job_events (project_id, step, message, progress_pct) "
                "VALUES (:pid, :step, :msg, :pct)"
            ).bindparams(_UUID_PID),
            {"pid": project_id, "step": step, "msg": message, "pct": pct},
        )
        session.commit()


def update_status(engine: Engine, project_id: str, status: str, set_completed: bool = False) -> None:
    with Session(engine) as session:
        if set_completed:
            stmt = text("UPDATE projects SET status = :status, completed_at = CURRENT_TIMESTAMP WHERE id = :pid")
        else:
            stmt = text("UPDATE projects SET status = :status WHERE id = :pid")
        session.execute(
            stmt.bindparams(_UUID_PID),
            {"status": status, "pid": project_id},
        )
        session.commit()


def save_result(engine: Engine, project_id: str, result_id: str, raw_json: dict) -> None:
    # jsonb cast is Postgres-only; on sqlite (test suite, local dev) it silently
    # corrupts the value instead of raising, so only use it on postgres.
    json_expr = "CAST(:json AS jsonb)" if engine.dialect.name == "postgresql" else ":json"
    with Session(engine) as session:
        session.execute(
            text(f"INSERT INTO analysis_results (id, project_id, raw_json) VALUES (:id, :pid, {json_expr})")
            .bindparams(bindparam("id", type_=Uuid(as_uuid=False)), _UUID_PID),
            {"id": result_id, "pid": project_id, "json": json.dumps(raw_json)},
        )
        session.commit()
