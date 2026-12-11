"""Cryptographic Knowledge Passport API routes (issue, list, revoke, PDF, public verify)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_tenant_db
from app.core.database import get_db
from app.models.user import User
from app.schemas.phase6 import (
    IssuePassportRequest,
    PassportOut,
    PublicPassportVerifyResponse,
)
from app.services import passport_service

router = APIRouter(prefix="/passports", tags=["knowledge-passport"])


@router.get("", response_model=list[PassportOut])
async def list_my_passports(
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> list[PassportOut]:
    """List Knowledge Passports issued for the authenticated learner."""
    return await passport_service.list_user_passports(tenant_db, current_user.id)


@router.post("", response_model=PassportOut, status_code=status.HTTP_201_CREATED)
async def issue_passport(
    payload: IssuePassportRequest,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> PassportOut:
    """Issue a SHA-256 + Ed25519 signed Knowledge Passport with revocable share link."""
    return await passport_service.issue_knowledge_passport(
        tenant_db, current_user.id, payload
    )


@router.post("/{passport_id}/revoke", response_model=PassportOut)
async def revoke_passport(
    passport_id: UUID,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> PassportOut:
    """Instantly revoke a Knowledge Passport and all associated share tokens."""
    return await passport_service.revoke_passport(
        tenant_db, current_user.id, passport_id
    )


@router.get("/{passport_id}/pdf")
async def download_passport_pdf(
    passport_id: UUID,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> Response:
    """Export signed Knowledge Passport dossier as PDF."""
    kp = await passport_service.get_passport_for_pdf(
        tenant_db, current_user.id, passport_id
    )
    pdf_bytes = passport_service.build_passport_pdf_bytes(kp)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="lifeskill-passport-{passport_id}.pdf"'
        },
    )


@router.get("/verify/{token}", response_model=PublicPassportVerifyResponse)
async def verify_public_passport(
    token: str,
    db: AsyncSession = Depends(get_db),
) -> PublicPassportVerifyResponse:
    """Public read-only verification endpoint exposing zero PII or private answers."""
    return await passport_service.verify_public_token(db, token)
