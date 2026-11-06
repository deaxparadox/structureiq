import asyncio
import os
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import AnalysisResult, Project, RateSheet, User
from app.pipeline.cost_estimate import estimate_costs
from app.report.generator import generate_report
from app.report.order_list_generator import generate_order_list_report

router = APIRouter(prefix="/api/projects", tags=["report"])


@router.get("/{project_id}/cost-estimate")
async def get_cost_estimate(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the preliminary cost estimate for a project using the user's saved rates."""
    result = await db.execute(
        select(Project).where(Project.id == project_id, Project.user_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project or project.status != "done":
        return {}

    ar_result = await db.execute(
        select(AnalysisResult).where(AnalysisResult.project_id == project_id)
    )
    analysis = ar_result.scalar_one_or_none()
    if not analysis:
        return {}

    rs_result = await db.execute(select(RateSheet).where(RateSheet.user_id == current_user.id))
    rate_sheet = rs_result.scalar_one_or_none()
    rates = rate_sheet.rates if rate_sheet else {}

    return estimate_costs(analysis.raw_json, rates)


@router.get("/{project_id}/report")
async def download_report(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Project).where(Project.id == project_id, Project.user_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.status != "done":
        raise HTTPException(status_code=400, detail="Analysis not complete")

    ar_result = await db.execute(
        select(AnalysisResult).where(AnalysisResult.project_id == project_id)
    )
    analysis = ar_result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis results not found")

    if not analysis.report_pdf_path or not os.path.exists(analysis.report_pdf_path):
        pdf_path = f"{project.pdf_path or project.dwg_path}_report.pdf"
        # Takeoff-only report (per Melvin 2026-06-23): pricing/labor intentionally
        # excluded — moved to a future per-trade pricing app. estimate_costs() and
        # the /cost-estimate endpoint remain available for that app.
        data = {**analysis.raw_json}
        data.setdefault("project", {"name": project.name})
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, generate_report, data, pdf_path)
        analysis.report_pdf_path = pdf_path
        await db.commit()
    else:
        pdf_path = analysis.report_pdf_path

    safe_name = re.sub(r"[^\w\-.]", "_", project.name) + "_estimate.pdf"
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=safe_name,
    )


@router.get("/{project_id}/order-list")
async def download_order_list(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Project).where(Project.id == project_id, Project.user_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.status != "done":
        raise HTTPException(status_code=400, detail="Analysis not complete")

    ar_result = await db.execute(
        select(AnalysisResult).where(AnalysisResult.project_id == project_id)
    )
    analysis = ar_result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis results not found")

    # No caching, unlike /report -- cheap to regenerate (pure rendering from
    # already-stored raw_json, no new API calls), so no new DB column needed.
    pdf_path = f"{project.pdf_path or project.dwg_path}_order_list.pdf"
    data = {**analysis.raw_json}
    data.setdefault("project", {"name": project.name})
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, generate_order_list_report, data, pdf_path)

    safe_name = re.sub(r"[^\w\-.]", "_", project.name) + "_order_list.pdf"
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=safe_name,
    )
