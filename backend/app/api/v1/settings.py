"""User Settings, JSON Data Export, Bulk Revocation, and Account Deletion API routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_tenant_db
from app.models.user import User
from app.schemas.phase8 import (
    DeleteAccountRequest,
    DeleteAccountResponse,
    RevokeAllPassportsResponse,
    SettingsOverviewResponse,
    UpdateSettingsRequest,
    UserDataExportResponse,
)
from app.services import settings_service

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=SettingsOverviewResponse)
async def get_settings(
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> SettingsOverviewResponse:
    """Return user profile, learning goal settings, and privacy footprint counters."""
    return await settings_service.get_settings_overview(tenant_db, current_user)


@router.patch("/goal", response_model=SettingsOverviewResponse)
async def update_settings_goal(
    payload: UpdateSettingsRequest,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> SettingsOverviewResponse:
    """Update display name, target career role, experience level, weekly minutes, or deadline."""
    return await settings_service.update_settings_and_goal(tenant_db, current_user, payload)


@router.post("/passports/revoke-all", response_model=RevokeAllPassportsResponse)
async def revoke_all_passports(
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> RevokeAllPassportsResponse:
    """Immediately revoke every active Knowledge Passport and share link owned by the user."""
    return await settings_service.revoke_all_passports_and_tokens(tenant_db, current_user.id)


@router.get("/export", response_model=UserDataExportResponse)
async def export_user_data(
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> UserDataExportResponse:
    """Export complete learner profile, evidence, schedules, PDFs, and passports as JSON."""
    return await settings_service.export_user_data_archive(tenant_db, current_user)


@router.post("/delete-account", response_model=DeleteAccountResponse)
async def delete_account(
    payload: DeleteAccountRequest,
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> DeleteAccountResponse:
    """Verify password + confirmation phrase and permanently purge account and uploaded files."""
    return await settings_service.delete_user_account_and_files(tenant_db, current_user, payload)
