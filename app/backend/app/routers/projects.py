import uuid
from concurrent.futures import Future
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import create_engine, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.models import Project, User
from app.pipeline import job_db
from app.pipeline.combined_worker import combined_pipeline_worker
from app.pipeline.dwg_worker import dwg_pipeline_worker
from app.pipeline.runner import pipeline_worker
from app.schemas import ProjectDetail, ProjectOut
from app.takeoff.overrides import Overrides, recompute
from app.takeoff.overrides import assumptions_for as takeoff_assumptions

router = APIRouter(prefix="/api/projects", tags=["projects"])
_executor = None  # initialized via lifespan in main.py


def _fail_project_if_worker_crashed(future: Future, project_id: str, db_sync_url: str) -> None:
    """Safety net for a worker process that dies without running its own exception
    handler -- e.g. OOM-killed by the kernel, which is a SIGKILL and bypasses
    Python's `except Exception` entirely. Without this, such a project is left at
    status='processing' forever with no operator-visible signal (2026-11-05
    incident). A worker that completes normally -- including one that already
    caught its own exception and set status='failed' itself -- never raises here,
    so this never double-writes a legitimate outcome."""
    try:
        future.result()
    except Exception as e:
        engine = create_engine(db_sync_url)
        try:
            job_db.update_status(engine, project_id, "failed")
            job_db.write_event(engine, project_id, "error", f"Worker process crashed: {e}", 0)
        finally:
            engine.dispose()


def _submit_pipeline(project_id: str, pdf_path: str, db_sync_url: str, openai_api_key: str, google_api_key: str = "") -> None:
    future = _executor.submit(
        pipeline_worker,
        project_id,
        pdf_path,
        settings.upload_dir,
        db_sync_url,
        openai_api_key,
        google_api_key,
    )
    future.add_done_callback(lambda f: _fail_project_if_worker_crashed(f, project_id, db_sync_url))


def _submit_dwg_pipeline(project_id: str, dwg_path: str, work_dir: str, db_sync_url: str) -> None:
    future = _executor.submit(
        dwg_pipeline_worker,
        project_id,
        dwg_path,
        work_dir,
        db_sync_url,
    )
    future.add_done_callback(lambda f: _fail_project_if_worker_crashed(f, project_id, db_sync_url))


def _submit_combined_pipeline(project_id: str, pdf_path: str, dwg_path: str, work_dir: str, db_sync_url: str, openai_api_key: str, google_api_key: str = "") -> None:
    future = _executor.submit(
        combined_pipeline_worker,
        project_id,
        pdf_path,
        dwg_path,
        work_dir,
        db_sync_url,
        openai_api_key,
        google_api_key,
    )
    future.add_done_callback(lambda f: _fail_project_if_worker_crashed(f, project_id, db_sync_url))


def _submit_takeoff(project_id: str, pdf_path: str, db_sync_url: str, openai_api_key: str, dwg_path: str | None, project_name: str) -> None:
    from app.takeoff.worker import takeoff_worker

    future = _executor.submit(
        takeoff_worker, project_id, pdf_path, db_sync_url, openai_api_key,
        dwg_path, settings.upload_dir, project_name, settings.takeoff_model, settings.google_api_key,
    )
    future.add_done_callback(lambda f: _fail_project_if_worker_crashed(f, project_id, db_sync_url))


@router.post("/upload", response_model=ProjectOut)
async def upload_project(
    name: str = Form(...),
    file: UploadFile = File(...),
    file2: UploadFile | None = File(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)

    uploads = [file] + ([file2] if file2 is not None else [])
    exts = [Path(f.filename).suffix.lower() for f in uploads]
    for ext in exts:
        if ext not in {".pdf", ".dwg"}:
            raise HTTPException(status_code=400, detail="Only PDF or DWG files are accepted")
    if len(uploads) == 2 and exts[0] == exts[1]:
        raise HTTPException(status_code=400, detail="Upload one PDF and one DWG, not two of the same type")

    project_id = uuid.uuid4()
    paths_by_ext: dict[str, tuple[Path, str]] = {}
    for upload, ext in zip(uploads, exts):
        safe_filename = f"{project_id}_{Path(upload.filename).name}"
        file_path = upload_dir / safe_filename
        content = await upload.read()
        file_path.write_bytes(content)
        paths_by_ext[ext] = (file_path, upload.filename)

    project = Project(
        id=project_id,
        user_id=current_user.id,
        name=name,
        status="pending",
    )
    pdf_path = paths_by_ext.get(".pdf", (None, None))[0]
    dwg_path = paths_by_ext.get(".dwg", (None, None))[0]
    if pdf_path is not None:
        project.pdf_path = str(pdf_path)
        project.pdf_filename = paths_by_ext[".pdf"][1]
    if dwg_path is not None:
        project.dwg_path = str(dwg_path)
        project.dwg_filename = paths_by_ext[".dwg"][1]
    db.add(project)
    await db.commit()
    await db.refresh(project)

    if pdf_path is not None and settings.takeoff_engine:
        _submit_takeoff(
            project_id=str(project.id),
            pdf_path=str(pdf_path),
            db_sync_url=settings.database_sync_url,
            openai_api_key=settings.openai_api_key,
            dwg_path=str(dwg_path) if dwg_path is not None else None,
            project_name=name,
        )
    elif pdf_path is not None and dwg_path is not None:
        _submit_combined_pipeline(
            project_id=str(project.id),
            pdf_path=str(pdf_path),
            dwg_path=str(dwg_path),
            work_dir=settings.upload_dir,
            db_sync_url=settings.database_sync_url,
            openai_api_key=settings.openai_api_key,
            google_api_key=settings.google_api_key,
        )
    elif pdf_path is not None:
        _submit_pipeline(
            project_id=str(project.id),
            pdf_path=str(pdf_path),
            db_sync_url=settings.database_sync_url,
            openai_api_key=settings.openai_api_key,
            google_api_key=settings.google_api_key,
        )
    else:
        _submit_dwg_pipeline(
            project_id=str(project.id),
            dwg_path=str(dwg_path),
            work_dir=settings.upload_dir,
            db_sync_url=settings.database_sync_url,
        )

    return project


@router.get("", response_model=list[ProjectOut])
async def list_projects(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Project)
        .where(Project.user_id == current_user.id)
        .order_by(Project.created_at.desc())
    )
    return result.scalars().all()


@router.get("/{project_id}", response_model=ProjectDetail)
async def get_project(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Project)
        .options(selectinload(Project.result))
        .where(Project.id == project_id, Project.user_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    out = ProjectDetail.model_validate(project)

    if project.result:
        raw = project.result.raw_json
        if isinstance(raw, dict) and raw.get("engine") == "takeoff_v2" and "assumptions" not in raw:
            # results saved before the 'Adjust assumptions' panel existed: derive it on the fly
            try:
                raw = {**raw, "assumptions": takeoff_assumptions(raw)}
            except Exception:  # never block showing a finished takeoff over this
                pass
        out.raw_json = raw
        out.report_pdf_url = f"/api/projects/{project_id}/report"

    return out


@router.post("/{project_id}/recompute", response_model=ProjectDetail)
async def recompute_order(
    project_id: uuid.UUID,
    body: Overrides,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Re-apply the estimator's corrections (plate heights, stud sizes, roof pitch,
    typical hardware) to the recorded takeoff facts and rebuild the order. Pure rules —
    no AI call, so it is instant and free."""
    result = await db.execute(
        select(Project)
        .options(selectinload(Project.result))
        .where(Project.id == project_id, Project.user_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.status != "done" or not project.result:
        raise HTTPException(status_code=400, detail="Analysis not complete")
    raw = project.result.raw_json or {}
    if raw.get("engine") != "takeoff_v2":
        raise HTTPException(status_code=400, detail="Adjusting assumptions is only available for material takeoff results")

    new_raw = recompute(raw, body)
    old_pdf = project.result.report_pdf_path
    project.result.raw_json = new_raw
    project.result.report_pdf_path = None  # the order changed: regenerate the PDF on next download
    out = ProjectDetail.model_validate(project)
    await db.commit()
    if old_pdf:
        Path(old_pdf).unlink(missing_ok=True)
    out.raw_json = new_raw
    out.report_pdf_url = f"/api/projects/{project_id}/report"
    return out


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Project)
        .options(selectinload(Project.result))
        .where(Project.id == project_id, Project.user_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.pdf_path:
        Path(project.pdf_path).unlink(missing_ok=True)
    if project.dwg_path:
        Path(project.dwg_path).unlink(missing_ok=True)
    if project.result and project.result.report_pdf_path:
        Path(project.result.report_pdf_path).unlink(missing_ok=True)

    await db.delete(project)
    await db.commit()
