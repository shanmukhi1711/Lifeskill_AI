"""Overview Insights Dashboard API route."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_tenant_db
from app.models.user import User
from app.schemas.overview import OverviewResponse
from app.services import overview_service

router = APIRouter(prefix="/overview", tags=["overview"])


@router.get("", response_model=OverviewResponse)
async def read_overview(
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> OverviewResponse:
    """Return domain coverage, epistemic state breakdown, and blast-radius gaps."""
    return await overview_service.get_overview_insights(tenant_db, current_user.id)
