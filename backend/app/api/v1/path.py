"""Blast-Radius Learning Path & What-If Simulator API routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_tenant_db
from app.models.user import User
from app.schemas.phase5 import LearningPathResponse, WhatIfSimulateRequest
from app.services import learning_path_service

router = APIRouter(prefix="/path", tags=["learning-path"])


@router.get("", response_model=LearningPathResponse)
async def read_default_path(
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> LearningPathResponse:
    """Return Blast-Radius prioritized learning roadmap for the user's active goal."""
    return await learning_path_service.simulate_learning_path(
        tenant_db, current_user.id, WhatIfSimulateRequest()
    )


@router.post("/simulate", response_model=LearningPathResponse)
async def simulate_what_if_path(
    payload: WhatIfSimulateRequest,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> LearningPathResponse:
    """Re-rank roadmap and estimate weekly scenario timelines under What-If sliders."""
    return await learning_path_service.simulate_learning_path(
        tenant_db, current_user.id, payload
    )
