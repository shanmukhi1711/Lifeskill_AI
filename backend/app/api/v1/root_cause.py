"""Probabilistic Root-Cause Detector and 2-Question Diagnostic Probe API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_tenant_db
from app.models.user import User
from app.schemas.phase5 import (
    ProbeSessionResponse,
    ProbeSubmitRequest,
    ProbeSubmitResponse,
    RootCauseAnalysisResponse,
)
from app.services import root_cause_service

router = APIRouter(prefix="/root-cause", tags=["root-cause"])


@router.get("/concepts/{concept_id}", response_model=RootCauseAnalysisResponse)
async def get_root_cause_hypotheses(
    concept_id: UUID,
    top_k: int = Query(default=3, ge=1, le=5),
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> RootCauseAnalysisResponse:
    """Rank prerequisite root-cause hypotheses for a concept (labeled as hypotheses)."""
    return await root_cause_service.diagnose_root_cause_hypotheses(
        tenant_db, current_user.id, concept_id, top_k=top_k
    )


@router.post("/hypotheses/{hypothesis_id}/probe", response_model=ProbeSessionResponse)
async def start_probe(
    hypothesis_id: UUID,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> ProbeSessionResponse:
    """Start a targeted 2-question diagnostic probe challenging a root-cause hypothesis."""
    return await root_cause_service.start_root_cause_probe(
        tenant_db, current_user.id, hypothesis_id
    )


@router.post(
    "/hypotheses/{hypothesis_id}/probe/{session_id}/submit",
    response_model=ProbeSubmitResponse,
)
async def submit_probe(
    hypothesis_id: UUID,
    session_id: UUID,
    payload: ProbeSubmitRequest,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> ProbeSubmitResponse:
    """Submit a response in the 2-question diagnostic probe."""
    return await root_cause_service.submit_probe_answer(
        tenant_db, current_user.id, hypothesis_id, session_id, payload
    )
