"""Private PDF Upload & Human-Reviewed Knowledge Graph Extraction routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_tenant_db
from app.models.user import User
from app.schemas.phase7 import (
    ExtractedConceptCandidateOut,
    ExtractedEdgeCandidateOut,
    PdfReviewQueueResponse,
    ReviewConceptRequest,
    ReviewEdgeRequest,
)
from app.services import pdf_kg_service

router = APIRouter(prefix="/pdfs", tags=["pdf-kg"])


@router.get("", response_model=PdfReviewQueueResponse)
async def get_review_queue(
    user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> PdfReviewQueueResponse:
    """List private uploaded PDFs and extracted concepts/edges awaiting human review."""
    return await pdf_kg_service.get_pdf_review_queue(tenant_db, user.id)


@router.post("/upload", response_model=PdfReviewQueueResponse)
async def upload_pdf(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> PdfReviewQueueResponse:
    """Upload a private PDF note, validate untrusted input, and extract page-cited candidates."""
    raw_bytes = await file.read()
    return await pdf_kg_service.upload_and_extract_pdf(
        db=tenant_db,
        user_id=user.id,
        filename=file.filename or "document.pdf",
        content_type=file.content_type,
        raw_bytes=raw_bytes,
    )


@router.patch("/edges/{edge_id}/review", response_model=ExtractedEdgeCandidateOut)
async def review_extracted_edge(
    edge_id: UUID,
    payload: ReviewEdgeRequest,
    user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> ExtractedEdgeCandidateOut:
    """Accept, edit, or reject an extracted PDF edge candidate owned by the current user."""
    return await pdf_kg_service.review_extracted_edge(tenant_db, user.id, edge_id, payload)


@router.patch("/concepts/{concept_id}/review", response_model=ExtractedConceptCandidateOut)
async def review_extracted_concept(
    concept_id: UUID,
    payload: ReviewConceptRequest,
    user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> ExtractedConceptCandidateOut:
    """Accept, edit, or reject an extracted PDF concept candidate owned by the current user."""
    return await pdf_kg_service.review_extracted_concept(tenant_db, user.id, concept_id, payload)
