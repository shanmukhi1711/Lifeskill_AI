"""Health and readiness check endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(db: AsyncSession = Depends(get_db)) -> HealthResponse:
    """Verify API availability and live database connectivity."""
    settings = get_settings()
    db_ok = False
    rls_mode = "unavailable"
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
        dialect = db.bind.dialect.name if db.bind else "unknown"
        rls_mode = "postgresql_forced_rls" if dialect == "postgresql" else f"{dialect}_service_auth_only"
    except Exception:
        db_ok = False

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app_name=settings.app_name,
        version=settings.app_version,
        database_connected=db_ok,
        rls_enforcement_mode=rls_mode,
    )
