"""Knowledge graph and target role endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_optional_user
from app.core.database import get_db, set_rls_user_context
from app.models.user import User
from app.schemas.graph import KnowledgeGraphResponse, TargetRoleOut
from app.schemas.overview import ConceptDetailResponse
from app.services import graph_service, overview_service

router = APIRouter(prefix="/graph", tags=["knowledge-graph"])


@router.get("", response_model=KnowledgeGraphResponse)
async def read_knowledge_graph(
    domain_slug: str | None = Query(default=None),
    include_pending_pdf: bool = Query(default=False),
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeGraphResponse:
    """Return the curated seed graph plus the authenticated user's reviewed/private nodes."""
    if current_user is not None:
        await set_rls_user_context(db, current_user.id)
    return await graph_service.get_knowledge_graph(
        db=db,
        user_id=current_user.id if current_user else None,
        domain_slug=domain_slug,
        include_pending_pdf=include_pending_pdf if current_user else False,
    )


@router.get("/roles", response_model=list[TargetRoleOut])
async def read_target_roles(db: AsyncSession = Depends(get_db)) -> list[TargetRoleOut]:
    """List the 8 target career role benchmarks."""
    return await graph_service.list_target_roles(db)


@router.get("/concepts/{concept_id}", response_model=ConceptDetailResponse)
async def read_concept_detail(
    concept_id: UUID,
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> ConceptDetailResponse:
    """Return concept prerequisites, downstream impacts, and learner evidence history."""
    if current_user is not None:
        await set_rls_user_context(db, current_user.id)
    return await overview_service.get_concept_detail(
        db=db,
        concept_id=concept_id,
        user_id=current_user.id if current_user else None,
    )
