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
