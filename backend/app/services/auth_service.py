"""Authentication and multi-tenant user initialization service."""

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User, UserGoal
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserProfileResponse


async def register_user(db: AsyncSession, payload: RegisterRequest) -> TokenResponse:
    """Create a new user account and default goal record."""
    normalized_email = payload.email.strip().lower()
    existing = await db.execute(select(User).where(User.email == normalized_email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name.strip(),
        is_active=True,
    )
    db.add(user)
    await db.flush()

    default_goal = UserGoal(
        user_id=user.id,
        experience_level="intermediate",
        weekly_minutes_budget=300,
    )
    db.add(default_goal)
    await db.flush()

    token = create_access_token(user.id, user.email)
    return TokenResponse(
        access_token=token,
        user=UserProfileResponse(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            created_at=user.created_at,
        ),
    )


async def authenticate_user(db: AsyncSession, payload: LoginRequest) -> TokenResponse:
    """Validate credentials and mint a JWT access token."""
    normalized_email = payload.email.strip().lower()
    result = await db.execute(
        select(User).where(
            User.email == normalized_email,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
    )
    user = result.scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_access_token(user.id, user.email)
    return TokenResponse(
        access_token=token,
        user=UserProfileResponse(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            created_at=user.created_at,
        ),
    )


async def get_user_goals(db: AsyncSession, user_id: UUID) -> list[UserGoal]:
    """Fetch goals strictly scoped to the authenticated user_id."""
    result = await db.execute(select(UserGoal).where(UserGoal.user_id == user_id))
    return list(result.scalars().all())
