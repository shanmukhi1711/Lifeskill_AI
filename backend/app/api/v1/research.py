"""ML Research & Evaluation Center API routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_tenant_db
from app.core.database import get_db
from app.models.user import User
from app.schemas.phase7 import LongitudinalForensicsResponse
from app.schemas.research import ResearchOverviewResponse, RunBenchmarkRequest
from app.services import forensics_service, research_service

router = APIRouter(prefix="/research", tags=["ml-research"])


@router.get("/runs", response_model=ResearchOverviewResponse)
async def list_evaluation_runs(
    db: AsyncSession = Depends(get_db),
) -> ResearchOverviewResponse:
    """Return real persisted ML evaluation runs, calibration curves, and license governance."""
    return await research_service.get_research_overview(db)


@router.get("/forensics", response_model=LongitudinalForensicsResponse)
async def get_longitudinal_forensics(
    user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> LongitudinalForensicsResponse:
    """Return baseline -> immediate -> 7d -> 21d trajectories and assumption-gated ITS analysis."""
    return await forensics_service.get_longitudinal_forensics(tenant_db, user.id)


@router.post("/benchmark", response_model=ResearchOverviewResponse)
async def run_benchmark(
    payload: RunBenchmarkRequest,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResearchOverviewResponse:
    """Execute a reproducible zero-leakage benchmark run and persist MLflow results."""
    return await research_service.trigger_benchmark_run(db, payload)
