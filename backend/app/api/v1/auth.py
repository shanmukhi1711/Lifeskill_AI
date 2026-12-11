"""Authentication endpoints (register, login, profile, goals)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_tenant_db
from app.core.database import get_db
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserGoalResponse,
    UserProfileResponse,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Register a new learner account."""
    return await auth_service.register_user(db, payload)


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Authenticate with email and password."""
    return await auth_service.authenticate_user(db, payload)


@router.get("/me", response_model=UserProfileResponse)
async def me(current_user: User = Depends(get_current_user)) -> UserProfileResponse:
    """Return the authenticated user's profile."""
    return UserProfileResponse(
        id=current_user.id,
        email=current_user.email,
        display_name=current_user.display_name,
        created_at=current_user.created_at,
    )


@router.get("/goals", response_model=list[UserGoalResponse])
async def my_goals(
    current_user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> list[UserGoalResponse]:
    """Return goals owned by the current authenticated user (service + RLS scoped)."""
    goals = await auth_service.get_user_goals(tenant_db, current_user.id)
    return [
        UserGoalResponse(
            id=g.id,
            user_id=g.user_id,
            target_role_id=g.target_role_id,
            experience_level=g.experience_level,
            weekly_minutes_budget=g.weekly_minutes_budget,
        )
        for g in goals
    ]
