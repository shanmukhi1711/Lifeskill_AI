"""Grounded AI Learning Assistant API routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_tenant_db
from app.models.user import User
from app.schemas.phase7 import AssistantChatRequest, AssistantChatResponse
from app.services import assistant_service

router = APIRouter(prefix="/assistant", tags=["ai-assistant"])


@router.post("/chat", response_model=AssistantChatResponse)
async def chat_with_assistant(
    payload: AssistantChatRequest,
    user: User = Depends(get_current_user),
    tenant_db: AsyncSession = Depends(get_tenant_db),
) -> AssistantChatResponse:
    """Socratic learning assistant strictly grounded in ML mastery state and reviewed PDFs."""
    return await assistant_service.chat_with_grounded_assistant(tenant_db, user.id, payload)
