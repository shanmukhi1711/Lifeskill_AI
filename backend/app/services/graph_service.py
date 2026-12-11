"""Knowledge graph query and NetworkX DAG verification service."""

from uuid import UUID

import networkx as nx
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge_graph import (
    Concept,
    ConceptEdge,
    Domain,
    RoleConceptRequirement,
    TargetRole,
)
from app.models.learner_state import UserConceptState
from app.schemas.graph import (
    ConceptEdgeOut,
    ConceptOut,
    DomainOut,
    KnowledgeGraphResponse,
    LearnerConceptStateOut,
    TargetRoleOut,
)


def verify_prerequisite_dag(edges: list[ConceptEdge]) -> bool:
    """Verify that curated prerequisite edges form a cycle-free DAG."""
    graph = nx.DiGraph()
    for edge in edges:
        if edge.edge_kind == "expert_prerequisite" and edge.review_status in (
            "curated_verified",
            "accepted",
            "edited",
        ):
            graph.add_edge(str(edge.source_concept_id), str(edge.target_concept_id))
    return nx.is_directed_acyclic_graph(graph)


async def get_knowledge_graph(
    db: AsyncSession,
    user_id: UUID | None = None,
    domain_slug: str | None = None,
    include_pending_pdf: bool = False,
) -> KnowledgeGraphResponse:
    """Return curated seed graph plus optional tenant-owned concepts/edges."""
    domains_res = await db.execute(select(Domain).order_by(Domain.display_order, Domain.name))
    domains = list(domains_res.scalars().all())
    domain_map = {d.id: d for d in domains}

    concept_stmt = select(Concept)
    if user_id is None:
        concept_stmt = concept_stmt.where(Concept.user_id.is_(None), Concept.is_seed.is_(True))
    else:
        concept_stmt = concept_stmt.where(
            or_(Concept.user_id.is_(None), Concept.user_id == user_id)
        )
    if not include_pending_pdf:
        concept_stmt = concept_stmt.where(
            Concept.review_status.in_(["curated_verified", "accepted", "edited"])
        )
    if domain_slug:
        matching_domain = next((d for d in domains if d.slug == domain_slug), None)
        if matching_domain is not None:
            concept_stmt = concept_stmt.where(Concept.domain_id == matching_domain.id)
        else:
            concept_stmt = concept_stmt.where(Concept.domain_id.is_(None))  # empty match

    concepts_res = await db.execute(concept_stmt.order_by(Concept.name))
    concepts = list(concepts_res.scalars().all())
    visible_ids = {c.id for c in concepts}

    edge_stmt = select(ConceptEdge)
    if user_id is None:
        edge_stmt = edge_stmt.where(ConceptEdge.user_id.is_(None))
    else:
        edge_stmt = edge_stmt.where(
            or_(ConceptEdge.user_id.is_(None), ConceptEdge.user_id == user_id)
        )
    if not include_pending_pdf:
        edge_stmt = edge_stmt.where(
            ConceptEdge.review_status.in_(["curated_verified", "accepted", "edited"])
        )
    edges_res = await db.execute(edge_stmt)
    edges = [
        e
        for e in edges_res.scalars().all()
        if e.source_concept_id in visible_ids and e.target_concept_id in visible_ids
    ]

    learner_states: list[LearnerConceptStateOut] = []
    if user_id is not None and visible_ids:
        states_res = await db.execute(
            select(UserConceptState).where(
                UserConceptState.user_id == user_id,
                UserConceptState.concept_id.in_(visible_ids),
            )
        )
        learner_states = [
            LearnerConceptStateOut(
                concept_id=s.concept_id,
                mastery_prob=s.mastery_prob,
                epistemic_uncertainty=s.epistemic_uncertainty,
                aleatoric_uncertainty=s.aleatoric_uncertainty,
                ci_lower=s.ci_lower,
                ci_upper=s.ci_upper,
                fragile_risk_score=s.fragile_risk_score,
                knowledge_state=s.knowledge_state,
                model_name=s.model_name,
                model_version=s.model_version,
            )
            for s in states_res.scalars().all()
        ]

    return KnowledgeGraphResponse(
        domains=[
            DomainOut(
                id=d.id,
                slug=d.slug,
                name=d.name,
                description=d.description,
                display_order=d.display_order,
            )
            for d in domains
        ],
        concepts=[
            ConceptOut(
                id=c.id,
                slug=c.slug,
                name=c.name,
                summary=c.summary,
                domain_id=c.domain_id,
                domain_slug=domain_map[c.domain_id].slug,
                domain_name=domain_map[c.domain_id].name,
                difficulty_prior=c.difficulty_prior,
                est_minutes_low=c.est_minutes_low,
                est_minutes_high=c.est_minutes_high,
                is_seed=c.is_seed,
                review_status=c.review_status,
                source_document_id=c.source_document_id,
                source_page_start=c.source_page_start,
                source_page_end=c.source_page_end,
                extraction_confidence=c.extraction_confidence,
            )
            for c in concepts
        ],
        edges=[
            ConceptEdgeOut(
                id=e.id,
                source_concept_id=e.source_concept_id,
                target_concept_id=e.target_concept_id,
                edge_kind=e.edge_kind,
                weight=e.weight,
                review_status=e.review_status,
                causal_assumption_doc=e.causal_assumption_doc,
                source_document_id=e.source_document_id,
                source_page=e.source_page,
                extraction_confidence=e.extraction_confidence,
            )
            for e in edges
        ],
        learner_states=learner_states,
        epistemic_disclosure=(
            "Edges distinguish expert-defined prerequisites, transfer links, statistical dependencies, "
            "and human-reviewed PDF edges. Prerequisite graphs are not treated as causal Bayesian networks."
        ),
        dag_verified=verify_prerequisite_dag(edges),
    )


async def list_target_roles(db: AsyncSession) -> list[TargetRoleOut]:
    """Return curated career target roles and mapped concept counts."""
    stmt = (
        select(
            TargetRole,
            func.count(RoleConceptRequirement.concept_id).label("req_count"),
        )
        .outerjoin(RoleConceptRequirement, RoleConceptRequirement.role_id == TargetRole.id)
        .group_by(TargetRole.id)
        .order_by(TargetRole.name)
    )
    rows = await db.execute(stmt)
    return [
        TargetRoleOut(
            id=role.id,
            slug=role.slug,
            name=role.name,
            description=role.description,
            required_concept_count=int(req_count or 0),
        )
        for role, req_count in rows.all()
    ]
