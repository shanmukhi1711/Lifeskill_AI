"""Adaptive Diagnostic Engine API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_tenant_db
from app.models.user import User
from app.schemas.diagnostic import (
    DiagnosticSessionStateResponse,
    StartSessionRequest,
    SubmitAnswerRequest,
    SubmitAnswerResponse,
)
from app.services import diagnostic_service

router = APIRouter(prefix="/diagnose", tags=["diagnose"])


@router.post(
    "/sessions",
    response_model=DiagnosticSessionStateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def start_session(
    payload: StartSessionRequest,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> DiagnosticSessionStateResponse:
    """Start a new adaptive diagnostic session and return the first item + explainability."""
    return await diagnostic_service.start_diagnostic_session(
        tenant_db, current_user.id, payload
    )


@router.get("/sessions/{session_id}", response_model=DiagnosticSessionStateResponse)
async def read_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> DiagnosticSessionStateResponse:
    """Fetch an existing diagnostic session and next adaptive item."""
    return await diagnostic_service.get_diagnostic_session_state(
        tenant_db, current_user.id, session_id
    )


@router.post("/sessions/{session_id}/submit", response_model=SubmitAnswerResponse)
async def submit_answer(
    session_id: UUID,
    payload: SubmitAnswerRequest,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> SubmitAnswerResponse:
    """Submit a response with self-confidence & latency, updating epistemic state."""
    return await diagnostic_service.submit_diagnostic_answer(
        tenant_db, current_user.id, session_id, payload
    )
