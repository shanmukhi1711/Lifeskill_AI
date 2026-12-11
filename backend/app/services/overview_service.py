"""Overview insights aggregation and concept node inspection service."""

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assessment import AssessmentItem, EvidenceEvent
from app.models.knowledge_graph import (
    Concept,
    ConceptEdge,
    Domain,
    RoleConceptRequirement,
    TargetRole,
)
from app.models.learner_state import UserConceptState
from app.models.user import UserGoal
from app.schemas.overview import (
    BlastRadiusGapOut,
    ConceptDetailResponse,
    ConceptEvidenceHistoryOut,
    ConceptNeighborOut,
    DomainCoverageOut,
    OverviewResponse,
    RecentActivityOut,
    StateDistributionOut,
)
from app.services.epistemic_engine import rank_blast_radius_priorities

ALL_STATES = [
    "Verified Mastery",
    "Practically Validated",
    "Partial Understanding",
    "Fragile Mastery (High Risk)",
    "At-Risk / Decaying",
    "Uncertain / Unassessed",
]


async def get_overview_insights(db: AsyncSession, user_id: UUID) -> OverviewResponse:
    """Aggregate learner domain coverage, state breakdown, and blast-radius gaps without vanity scores."""
    domains = (await db.execute(select(Domain).order_by(Domain.display_order))).scalars().all()
    domain_names = {d.id: d.name for d in domains}

    concepts = (
        await db.execute(
            select(Concept).where(
                or_(Concept.user_id.is_(None), Concept.user_id == user_id),
                Concept.review_status.in_(["curated_verified", "accepted", "edited"]),
            )
        )
    ).scalars().all()
    concept_map = {c.id: c for c in concepts}

    edges = (
        await db.execute(
            select(ConceptEdge).where(
                or_(ConceptEdge.user_id.is_(None), ConceptEdge.user_id == user_id),
                ConceptEdge.review_status.in_(["curated_verified", "accepted", "edited"]),
            )
        )
    ).scalars().all()

    states = {
        s.concept_id: s
        for s in (
            await db.execute(select(UserConceptState).where(UserConceptState.user_id == user_id))
        )
        .scalars()
        .all()
    }

    goal = (await db.execute(select(UserGoal).where(UserGoal.user_id == user_id))).scalar_one_or_none()
    target_role_name: str | None = None
    role_weights: dict[UUID, float] = {}
    if goal and goal.target_role_id:
        role = await db.get(TargetRole, goal.target_role_id)
        if role:
            target_role_name = role.name
            reqs = (
                await db.execute(
                    select(RoleConceptRequirement).where(
                        RoleConceptRequirement.role_id == role.id
                    )
                )
            ).scalars().all()
            role_weights = {r.concept_id: r.importance_weight for r in reqs}

    events_count = (
        await db.execute(
            select(func.count(EvidenceEvent.id)).where(EvidenceEvent.user_id == user_id)
        )
    ).scalar_one()

    # Build explicit state counts
    state_counts = {state: 0 for state in ALL_STATES}
    assessed_masteries: list[float] = []
    uncertainties: list[float] = []

    mastery_by_id: dict[UUID, float] = {}
    unc_by_id: dict[UUID, float] = {}
    frag_by_id: dict[UUID, float] = {}
    state_by_id: dict[UUID, str] = {}

    for c in concepts:
        s = states.get(c.id)
        p_c = s.mastery_prob if s else 0.35
        u_c = s.epistemic_uncertainty if s else 1.0
        f_c = s.fragile_risk_score if s else 0.0
        st = s.knowledge_state if s else "Uncertain / Unassessed"
        mastery_by_id[c.id] = p_c
        unc_by_id[c.id] = u_c
        frag_by_id[c.id] = f_c
        state_by_id[c.id] = st
        state_counts[st] = state_counts.get(st, 0) + 1
        uncertainties.append(u_c)
        if s and s.last_evidence_at is not None:
            assessed_masteries.append(p_c)

    domain_cov: list[DomainCoverageOut] = []
    for d in domains:
        d_concepts = [c for c in concepts if c.domain_id == d.id]
        if not d_concepts:
            continue
        assessed_d = sum(
            1 for c in d_concepts if c.id in states and states[c.id].last_evidence_at is not None
        )
        mean_m = sum(mastery_by_id[c.id] for c in d_concepts) / len(d_concepts)
        mean_u = sum(unc_by_id[c.id] for c in d_concepts) / len(d_concepts)
        verified_d = sum(
            1
            for c in d_concepts
            if state_by_id[c.id] in ("Verified Mastery", "Practically Validated")
        )
        fragile_d = sum(
            1
            for c in d_concepts
            if state_by_id[c.id] in ("Fragile Mastery (High Risk)", "At-Risk / Decaying")
        )
        domain_cov.append(
            DomainCoverageOut(
                domain_id=d.id,
                domain_slug=d.slug,
                domain_name=d.name,
                total_concepts=len(d_concepts),
                assessed_concepts=assessed_d,
                mean_mastery=round(mean_m, 4),
                mean_epistemic_uncertainty=round(mean_u, 4),
                verified_count=verified_d,
                fragile_count=fragile_d,
            )
        )

    ranked_gaps = rank_blast_radius_priorities(
        concepts=concepts,
        domain_names=domain_names,
        edges=edges,
        mastery_by_concept=mastery_by_id,
        uncertainty_by_concept=unc_by_id,
        fragility_by_concept=frag_by_id,
        state_by_concept=state_by_id,
        role_weights=role_weights or None,
        top_k=12,
    )

    gap_outs = [BlastRadiusGapOut(**item.__dict__) for item in ranked_gaps[:6]]
    alerts = [
        BlastRadiusGapOut(**item.__dict__)
        for item in ranked_gaps
        if item.knowledge_state in ("Fragile Mastery (High Risk)", "At-Risk / Decaying")
        or frag_by_id.get(item.concept_id, 0.0) >= 0.45
    ][:5]

    recent_rows = (
        await db.execute(
            select(EvidenceEvent, AssessmentItem)
            .join(AssessmentItem, AssessmentItem.id == EvidenceEvent.item_id)
            .where(EvidenceEvent.user_id == user_id)
            .order_by(EvidenceEvent.created_at.desc())
            .limit(8)
        )
    ).all()
    recent_activity = [
        RecentActivityOut(
            event_id=ev.id,
            concept_id=ev.concept_id,
            concept_name=concept_map[ev.concept_id].name if ev.concept_id in concept_map else "Concept",
            item_format=item.item_format,
            is_correct=ev.is_correct,
            score=ev.score,
            self_confidence=ev.self_confidence,
            response_latency_ms=ev.response_latency_ms,
            created_at=ev.created_at,
        )
        for ev, item in recent_rows
    ]

    if target_role_name is None:
        next_action = "Complete Guided Onboarding to bind a target role and initialize Bayesian priors."
    elif gap_outs:
        top = gap_outs[0]
        next_action = (
            f"Run an Adaptive Diagnostic on '{top.concept_name}' "
            f"(Priority {top.priority_score:.2f}, epistemic uncertainty {int(top.epistemic_uncertainty * 100)}%)."
        )
    else:
        next_action = "All tracked concepts meet mastery thresholds; schedule retention verification."

    return OverviewResponse(
        target_role_name=target_role_name,
        total_concepts=len(concepts),
        assessed_concepts=len(assessed_masteries),
        evidence_events_count=int(events_count or 0),
        mean_mastery_assessed=(
            round(sum(assessed_masteries) / len(assessed_masteries), 4)
            if assessed_masteries
            else None
        ),
        mean_epistemic_uncertainty=round(
            sum(uncertainties) / max(len(uncertainties), 1), 4
        ),
        state_distribution=[
            StateDistributionOut(state=st, count=state_counts[st]) for st in ALL_STATES
        ],
        domain_coverage=domain_cov,
        top_blast_radius_gaps=gap_outs,
        fragile_and_decaying_alerts=alerts,
        recent_activity=recent_activity,
        next_best_action=next_action,
        heuristic_disclosure=(
            "Blast-Radius priority scores are normalized [0, 1] decision-support heuristics "
            "(0.30 unlock + 0.25 gap + 0.20 role + 0.15 readiness + 0.10 effort) and do not "
            "guarantee learning return per hour. Mastery and epistemic uncertainty are never collapsed into a single score."
        ),
    )


async def get_concept_detail(
    db: AsyncSession,
    concept_id: UUID,
    user_id: UUID | None,
) -> ConceptDetailResponse:
    """Return concept metadata, upstream prerequisites, downstream impacts, and user evidence."""
    concept = await db.get(Concept, concept_id)
    if concept is None or (concept.user_id is not None and concept.user_id != user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found.")

    domains = {d.id: d.name for d in (await db.execute(select(Domain))).scalars().all()}
    concepts = {
        c.id: c
        for c in (
            await db.execute(
                select(Concept).where(
                    or_(Concept.user_id.is_(None), Concept.user_id == user_id)
                    if user_id
                    else Concept.user_id.is_(None)
                )
            )
        )
        .scalars()
        .all()
    }

    edges = (
        await db.execute(
            select(ConceptEdge).where(
                or_(ConceptEdge.source_concept_id == concept_id, ConceptEdge.target_concept_id == concept_id),
                or_(ConceptEdge.user_id.is_(None), ConceptEdge.user_id == user_id)
                if user_id
                else ConceptEdge.user_id.is_(None),
            )
        )
    ).scalars().all()

    states: dict[UUID, UserConceptState] = {}
    history: list[ConceptEvidenceHistoryOut] = []
    if user_id is not None:
        states = {
            s.concept_id: s
            for s in (
                await db.execute(select(UserConceptState).where(UserConceptState.user_id == user_id))
            )
            .scalars()
            .all()
        }
        ev_rows = (
            await db.execute(
                select(EvidenceEvent, AssessmentItem)
                .join(AssessmentItem, AssessmentItem.id == EvidenceEvent.item_id)
                .where(
                    EvidenceEvent.user_id == user_id,
                    EvidenceEvent.concept_id == concept_id,
                )
                .order_by(EvidenceEvent.created_at.desc())
                .limit(15)
            )
        ).all()
        history = [
            ConceptEvidenceHistoryOut(
                event_id=ev.id,
                item_format=item.item_format,
                is_correct=ev.is_correct,
                score=ev.score,
                self_confidence=ev.self_confidence,
                response_latency_ms=ev.response_latency_ms,
                selected_distractor_tag=ev.selected_distractor_tag,
                created_at=ev.created_at,
            )
            for ev, item in ev_rows
        ]

    def _neighbor(other_id: UUID, edge: ConceptEdge) -> ConceptNeighborOut:
        other = concepts[other_id]
        st = states.get(other_id)
        return ConceptNeighborOut(
            concept_id=other_id,
            name=other.name,
            domain_name=domains.get(other.domain_id, "General"),
            edge_kind=edge.edge_kind,
            weight=edge.weight,
            review_status=edge.review_status,
            mastery_prob=st.mastery_prob if st else 0.35,
            epistemic_uncertainty=st.epistemic_uncertainty if st else 1.0,
            knowledge_state=st.knowledge_state if st else "Uncertain / Unassessed",
        )

    upstream = [
        _neighbor(e.source_concept_id, e)
        for e in edges
        if e.target_concept_id == concept_id and e.source_concept_id in concepts
    ]
    downstream = [
        _neighbor(e.target_concept_id, e)
        for e in edges
        if e.source_concept_id == concept_id and e.target_concept_id in concepts
    ]

    st = states.get(concept_id)
    return ConceptDetailResponse(
        concept_id=concept.id,
        slug=concept.slug,
        name=concept.name,
        summary=concept.summary,
        domain_name=domains.get(concept.domain_id, "General"),
        difficulty_prior=concept.difficulty_prior,
        est_minutes_low=concept.est_minutes_low,
        est_minutes_high=concept.est_minutes_high,
        review_status=concept.review_status,
        mastery_prob=st.mastery_prob if st else 0.35,
        epistemic_uncertainty=st.epistemic_uncertainty if st else 1.0,
        aleatoric_uncertainty=st.aleatoric_uncertainty if st else None,
        ci_lower=st.ci_lower if st else 0.0,
        ci_upper=st.ci_upper if st else 1.0,
        fragile_risk_score=st.fragile_risk_score if st else 0.0,
        corroborated_fragile_count=st.corroborated_fragile_count if st else 0,
        knowledge_state=st.knowledge_state if st else "Uncertain / Unassessed",
        upstream_prerequisites=upstream,
        downstream_impacts=downstream,
        evidence_history=history,
    )
