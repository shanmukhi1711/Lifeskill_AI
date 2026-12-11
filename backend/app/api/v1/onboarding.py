"""Guided Onboarding API routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_tenant_db
from app.models.user import User
from app.schemas.onboarding import OnboardingRequest, OnboardingResponse
from app.services import onboarding_service

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


@router.get("", response_model=OnboardingResponse | None)
async def read_onboarding_state(
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> OnboardingResponse | None:
    """Return existing onboarding goal, priors, and diagnostic plan if set."""
    return await onboarding_service.get_current_onboarding_summary(tenant_db, current_user.id)


@router.post("", response_model=OnboardingResponse)
async def create_or_update_onboarding(
    payload: OnboardingRequest,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> OnboardingResponse:
    """Save career goal and initialize weakly informative Bayesian priors."""
    return await onboarding_service.submit_onboarding(tenant_db, current_user.id, payload)
