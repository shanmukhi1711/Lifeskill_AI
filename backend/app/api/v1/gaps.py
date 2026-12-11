"""Cross-Domain Career Skill Gap Analyzer API routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_tenant_db
from app.models.user import User
from app.schemas.phase5 import CareerGapsResponse, RoleComparisonResponse
from app.services import career_gap_service

router = APIRouter(prefix="/gaps", tags=["career-gaps"])


@router.get("/roles", response_model=CareerGapsResponse)
async def analyze_career_gaps(
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> CareerGapsResponse:
    """Benchmark current learner profile against all 8 target roles."""
    return await career_gap_service.analyze_all_career_gaps(tenant_db, current_user.id)


@router.get("/compare", response_model=RoleComparisonResponse)
async def compare_roles(
    role_a: str = Query(...),
    role_b: str = Query(...),
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> RoleComparisonResponse:
    """Compare two target career roles side-by-side."""
    return await career_gap_service.compare_two_roles(
        tenant_db, current_user.id, role_a, role_b
    )
