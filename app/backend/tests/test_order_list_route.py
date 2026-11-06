import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import create_user
from app.models import AnalysisResult, Project


@pytest.mark.asyncio
async def test_order_list_route_returns_pdf(client: AsyncClient, db_session: AsyncSession, tmp_path):
    user = await create_user(db_session, "melvin2", "pass123")
    project = Project(user_id=user.id, name="Test Proj", status="done",
                       pdf_path=str(tmp_path / "plan.pdf"))
    db_session.add(project)
    await db_session.flush()
    db_session.add(AnalysisResult(project_id=project.id, raw_json={
        "project": {"name": "Test Proj", "total_sqft": 2000},
        "lumber_specs": [], "foundation": {},
        "floor_framing": {"joists": [], "beams": [], "posts": []},
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": []},
        "roof_framing": {"rafters": []}, "hardware_by_phase": {},
    }))
    await db_session.commit()

    r = await client.post("/api/auth/login", json={"username": "melvin2", "password": "pass123"})
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    resp = await client.get(f"/api/projects/{project.id}/order-list", headers=headers)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content[:4] == b"%PDF"


@pytest.mark.asyncio
async def test_get_project_includes_order_list_pdf_url(client: AsyncClient, db_session: AsyncSession, tmp_path):
    user = await create_user(db_session, "melvin4", "pass123")
    project = Project(user_id=user.id, name="Test Proj", status="done",
                       pdf_path=str(tmp_path / "plan.pdf"))
    db_session.add(project)
    await db_session.flush()
    db_session.add(AnalysisResult(project_id=project.id, raw_json={
        "project": {"name": "Test Proj", "total_sqft": 2000},
        "lumber_specs": [], "foundation": {},
        "floor_framing": {"joists": [], "beams": [], "posts": []},
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": []},
        "roof_framing": {"rafters": []}, "hardware_by_phase": {},
    }))
    await db_session.commit()

    r = await client.post("/api/auth/login", json={"username": "melvin4", "password": "pass123"})
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    resp = await client.get(f"/api/projects/{project.id}", headers=headers)
    assert resp.json()["order_list_pdf_url"] == f"/api/projects/{project.id}/order-list"


@pytest.mark.asyncio
async def test_order_list_route_400_when_not_done(client: AsyncClient, db_session: AsyncSession):
    user = await create_user(db_session, "melvin3", "pass123")
    project = Project(user_id=user.id, name="Test Proj", status="processing")
    db_session.add(project)
    await db_session.commit()
    r = await client.post("/api/auth/login", json={"username": "melvin3", "password": "pass123"})
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    resp = await client.get(f"/api/projects/{project.id}/order-list", headers=headers)
    assert resp.status_code == 400
