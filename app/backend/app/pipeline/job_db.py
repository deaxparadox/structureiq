"""Shared job-progress/status/result DB helpers for pipeline workers.

Workers run in a separate OS process (ProcessPoolExecutor) and can't share
the app's async engine, so these take a synchronous Engine and do raw SQL.
Used by both the PDF worker (runner.py) and the DWG worker.
"""
import json

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session


def write_event(engine: Engine, project_id: str, step: str, message: str, pct: int) -> None:
    with Session(engine) as session:
        session.execute(
            text(
                "INSERT INTO job_events (project_id, step, message, progress_pct) "
                "VALUES (:pid, :step, :msg, :pct)"
            ),
            {"pid": project_id, "step": step, "msg": message, "pct": pct},
        )
        session.commit()


def update_status(engine: Engine, project_id: str, status: str, set_completed: bool = False) -> None:
    with Session(engine) as session:
        if set_completed:
            session.execute(
                text("UPDATE projects SET status = :status, completed_at = CURRENT_TIMESTAMP WHERE id = :pid"),
                {"status": status, "pid": project_id},
            )
        else:
            session.execute(
                text("UPDATE projects SET status = :status WHERE id = :pid"),
                {"status": status, "pid": project_id},
            )
        session.commit()


def save_result(engine: Engine, project_id: str, result_id: str, raw_json: dict) -> None:
    # jsonb cast is Postgres-only; on sqlite (test suite, local dev) it silently
    # corrupts the value instead of raising, so only use it on postgres.
    json_expr = "CAST(:json AS jsonb)" if engine.dialect.name == "postgresql" else ":json"
    with Session(engine) as session:
        session.execute(
            text(f"INSERT INTO analysis_results (id, project_id, raw_json) VALUES (:id, :pid, {json_expr})"),
            {"id": result_id, "pid": project_id, "json": json.dumps(raw_json)},
        )
        session.commit()
