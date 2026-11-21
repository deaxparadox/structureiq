import io
from concurrent.futures import Future
from unittest.mock import patch

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import create_user
from app.routers.projects import _fail_project_if_worker_crashed


@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient, db_session: AsyncSession):
    await create_user(db_session, "melvin", "pass123")
    await db_session.commit()
    r = await client.post("/api/auth/login", json={"username": "melvin", "password": "pass123"})
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_fail_project_if_worker_crashed_marks_failed_on_dead_worker():
    """Regression test for the 2026-11-05 incident: a worker process OOM-killed by
    the kernel is a SIGKILL -- it bypasses the worker's own `except Exception`
    entirely, so nothing marks the project 'failed'. The Future surfaces this as
    BrokenProcessPool (or similar) when awaited; this callback is the only place
    left that can catch it and stop the project being stuck at 'processing' forever."""
    future: Future = Future()
    future.set_exception(RuntimeError("worker process terminated abruptly"))

    with patch("app.routers.projects.create_engine") as mock_create_engine, \
         patch("app.routers.projects.job_db") as mock_job_db:
        fake_engine = mock_create_engine.return_value
        _fail_project_if_worker_crashed(future, "proj-123", "sqlite:///:memory:")

    mock_job_db.update_status.assert_called_once_with(fake_engine, "proj-123", "failed")


def test_fail_project_if_worker_crashed_does_nothing_on_success():
    """A worker that finished normally (including one that already handled its own
    exception and set status='failed' itself) must not be touched again here --
    this callback only reacts when the Future itself never got a result."""
    future: Future = Future()
    future.set_result(None)

    with patch("app.routers.projects.create_engine") as mock_create_engine, \
         patch("app.routers.projects.job_db") as mock_job_db:
        _fail_project_if_worker_crashed(future, "proj-123", "sqlite:///:memory:")

    mock_create_engine.assert_not_called()
    mock_job_db.update_status.assert_not_called()


@pytest.mark.asyncio
async def test_list_projects_empty(client: AsyncClient, auth_headers):
    r = await client.get("/api/projects", headers=auth_headers)
    assert r.status_code == 200
    assert r.json() == []


@pytest.mark.asyncio
async def test_upload_creates_project(client: AsyncClient, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setattr("app.routers.projects._executor", None)
    monkeypatch.setattr("app.routers.projects._submit_pipeline", lambda *a, **kw: None)
    monkeypatch.setattr("app.routers.projects._submit_takeoff", lambda *a, **kw: None)
    monkeypatch.setattr("app.config.settings.upload_dir", str(tmp_path))

    pdf_bytes = b"%PDF-1.4 fake pdf content"
    r = await client.post(
        "/api/projects/upload",
        headers=auth_headers,
        data={"name": "Test Project"},
        files={"file": ("test.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "pending"
    assert data["name"] == "Test Project"
    assert "id" in data


@pytest.mark.asyncio
async def test_upload_dwg_creates_project(client: AsyncClient, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setattr("app.routers.projects._executor", None)
    monkeypatch.setattr("app.routers.projects._submit_dwg_pipeline", lambda *a, **kw: None)
    monkeypatch.setattr("app.config.settings.upload_dir", str(tmp_path))

    r = await client.post(
        "/api/projects/upload",
        headers=auth_headers,
        data={"name": "DWG Test"},
        files={"file": ("test.dwg", io.BytesIO(b"fake dwg content"), "application/octet-stream")},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "pending"


@pytest.mark.asyncio
async def test_upload_rejects_unsupported_extension(client: AsyncClient, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setattr("app.config.settings.upload_dir", str(tmp_path))
    r = await client.post(
        "/api/projects/upload",
        headers=auth_headers,
        data={"name": "Bad"},
        files={"file": ("test.txt", io.BytesIO(b"not a plan"), "text/plain")},
    )
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_upload_combined_pdf_and_dwg_creates_project(client: AsyncClient, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setattr("app.routers.projects._executor", None)
    monkeypatch.setattr("app.routers.projects._submit_combined_pipeline", lambda *a, **kw: None)
    monkeypatch.setattr("app.routers.projects._submit_takeoff", lambda *a, **kw: None)
    monkeypatch.setattr("app.config.settings.upload_dir", str(tmp_path))

    r = await client.post(
        "/api/projects/upload",
        headers=auth_headers,
        data={"name": "Combined"},
        files={
            "file": ("test.pdf", io.BytesIO(b"%PDF-1.4 x"), "application/pdf"),
            "file2": ("test.dwg", io.BytesIO(b"fake dwg"), "application/octet-stream"),
        },
    )
    assert r.status_code == 200
    assert r.json()["status"] == "pending"


@pytest.mark.asyncio
async def test_upload_combined_file_order_independent(client: AsyncClient, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setattr("app.routers.projects._executor", None)
    monkeypatch.setattr("app.routers.projects._submit_combined_pipeline", lambda *a, **kw: None)
    monkeypatch.setattr("app.routers.projects._submit_takeoff", lambda *a, **kw: None)
    monkeypatch.setattr("app.config.settings.upload_dir", str(tmp_path))

    r = await client.post(
        "/api/projects/upload",
        headers=auth_headers,
        data={"name": "Combined Reversed"},
        files={
            "file": ("test.dwg", io.BytesIO(b"fake dwg"), "application/octet-stream"),
            "file2": ("test.pdf", io.BytesIO(b"%PDF-1.4 x"), "application/pdf"),
        },
    )
    assert r.status_code == 200
    assert r.json()["status"] == "pending"


@pytest.mark.asyncio
async def test_upload_rejects_two_files_same_extension(client: AsyncClient, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setattr("app.config.settings.upload_dir", str(tmp_path))
    r = await client.post(
        "/api/projects/upload",
        headers=auth_headers,
        data={"name": "Bad"},
        files={
            "file": ("a.pdf", io.BytesIO(b"x"), "application/pdf"),
            "file2": ("b.pdf", io.BytesIO(b"y"), "application/pdf"),
        },
    )
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_get_project_not_found(client: AsyncClient, auth_headers):
    r = await client.get("/api/projects/00000000-0000-0000-0000-000000000000", headers=auth_headers)
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_requires_auth(client: AsyncClient):
    r = await client.get("/api/projects")
    assert r.status_code in (401, 403)


async def _done_project(db_session, raw, report_pdf_path=None, name="508 Via"):
    from sqlalchemy import select

    from app.models import AnalysisResult, Project, User

    user = (await db_session.execute(select(User).where(User.username == "melvin"))).scalar_one()
    p = Project(user_id=user.id, name=name, status="done")
    db_session.add(p)
    await db_session.flush()
    db_session.add(AnalysisResult(project_id=p.id, raw_json=raw, report_pdf_path=report_pdf_path))
    await db_session.commit()
    return p


def _takeoff_raw():
    from app.takeoff.schema import Fact, ProjectSettings

    wall = Fact(kind="wall", level="2ND FLOOR", size="2x6", lf=100, height_ft=9, exterior=True,
                page=1, method="measured", evidence="test", confidence=0.9)
    return {"engine": "takeoff_v2", "facts": [wall.model_dump()], "order": [],
            "settings": ProjectSettings(levels=["2ND FLOOR"], plate_height_ft={"2ND FLOOR": 9}).model_dump()}


@pytest.mark.asyncio
async def test_recompute_rebuilds_the_order_from_saved_facts(client: AsyncClient, auth_headers, db_session, tmp_path):
    old_pdf = tmp_path / "old_order.pdf"
    old_pdf.write_bytes(b"%PDF-1.4 stale")
    p = await _done_project(db_session, _takeoff_raw(), str(old_pdf))

    # results saved before the panel existed still get their assumptions on GET
    r = await client.get(f"/api/projects/{p.id}", headers=auth_headers)
    assert r.json()["raw_json"]["assumptions"]["levels"][0]["plate_height_ft"] == 9

    r = await client.post(f"/api/projects/{p.id}/recompute", headers=auth_headers,
                          json={"plate_height_ft": {"2ND FLOOR": 8}})
    assert r.status_code == 200
    raw = r.json()["raw_json"]
    assert any(o["size"] == "2 X 6-92 1/4" for o in raw["order"])
    assert raw["overrides"]["plate_height_ft"] == {"2ND FLOOR": 8} and raw["override_notes"]
    assert not old_pdf.exists()  # stale order PDF dropped -> regenerated on next download

    r = await client.get(f"/api/projects/{p.id}", headers=auth_headers)
    assert r.json()["raw_json"]["overrides"]["plate_height_ft"] == {"2ND FLOOR": 8}  # persisted

    r = await client.post(f"/api/projects/{p.id}/recompute", headers=auth_headers, json={"exterior_stud": {"2ND FLOOR": "2x5"}})
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_recompute_rejects_legacy_results_and_unknown_projects(client: AsyncClient, auth_headers, db_session):
    import uuid

    p = await _done_project(db_session, {"pages": []}, name="legacy")
    r = await client.post(f"/api/projects/{p.id}/recompute", headers=auth_headers, json={})
    assert r.status_code == 400
    r = await client.post(f"/api/projects/{uuid.uuid4()}/recompute", headers=auth_headers, json={})
    assert r.status_code == 404
