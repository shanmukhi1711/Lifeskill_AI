"""Isolated Practice Lab API routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_tenant_db
from app.core.database import get_db
from app.models.user import User
from app.schemas.phase6 import (
    PracticeSubmitRequest,
    PracticeSubmitResponse,
    PracticeTaskOut,
)
from app.services import practice_lab_service

router = APIRouter(prefix="/lab", tags=["practice-lab"])


@router.get("/tasks", response_model=list[PracticeTaskOut])
async def get_lab_tasks(db: AsyncSession = Depends(get_db)) -> list[PracticeTaskOut]:
    """List interactive code, SQL, debugging, and ML evaluation Practice Lab tasks."""
    return await practice_lab_service.list_practice_tasks(db)


@router.post("/submit", response_model=PracticeSubmitResponse)
async def submit_lab_task(
    payload: PracticeSubmitRequest,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> PracticeSubmitResponse:
    """Evaluate untrusted code/SQL in an isolated runner and record practical validation."""
    return await practice_lab_service.submit_practice_solution(
        tenant_db, current_user.id, payload
    )
