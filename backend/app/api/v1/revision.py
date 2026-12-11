"""Revision Center & 7/21-Day Delayed Retention API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_tenant_db
from app.models.user import User
from app.schemas.phase6 import (
    LogInterventionRequest,
    RescheduleRequest,
    RetentionReassessStartResponse,
    RetentionReassessSubmitRequest,
    RetentionReassessSubmitResponse,
    RetentionScheduleOut,
    RevisionOverviewResponse,
)
from app.services import retention_service

router = APIRouter(prefix="/revision", tags=["revision-retention"])


@router.get("", response_model=RevisionOverviewResponse)
async def read_revision_overview(
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> RevisionOverviewResponse:
    """Return retention schedules, overdue alerts, decay risk, and arm comparison metrics."""
    return await retention_service.get_revision_overview(tenant_db, current_user.id)


@router.post(
    "/interventions",
    response_model=RetentionScheduleOut,
    status_code=status.HTTP_201_CREATED,
)
async def log_intervention(
    payload: LogInterventionRequest,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> RetentionScheduleOut:
    """Log a learning intervention and automatically schedule 7-day and 21-day checks."""
    return await retention_service.log_intervention_and_schedule(
        tenant_db, current_user.id, payload
    )


@router.patch("/schedules/{schedule_id}/reschedule", response_model=RetentionScheduleOut)
async def reschedule(
    schedule_id: UUID,
    payload: RescheduleRequest,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> RetentionScheduleOut:
    """Reschedule a 7-day or 21-day retention reassessment."""
    return await retention_service.reschedule_retention(
        tenant_db, current_user.id, schedule_id, payload
    )


@router.post(
    "/schedules/{schedule_id}/reassess",
    response_model=RetentionReassessStartResponse,
)
async def start_reassessment(
    schedule_id: UUID,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> RetentionReassessStartResponse:
    """Launch a 7-day or 21-day delayed retention verification micro-quiz."""
    return await retention_service.start_retention_reassessment(
        tenant_db, current_user.id, schedule_id
    )


@router.post(
    "/schedules/{schedule_id}/submit",
    response_model=RetentionReassessSubmitResponse,
)
async def submit_reassessment(
    schedule_id: UUID,
    payload: RetentionReassessSubmitRequest,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> RetentionReassessSubmitResponse:
    """Submit a delayed retention micro-quiz response."""
    return await retention_service.submit_retention_reassessment(
        tenant_db, current_user.id, schedule_id, payload
    )
