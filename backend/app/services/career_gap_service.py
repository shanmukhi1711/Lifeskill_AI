"""Cross-Domain Career Skill Gap Analyzer across 8 roles with uncertainty & transfer validation."""

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge_graph import (
    Concept,
    ConceptEdge,
    Domain,
    RoleConceptRequirement,
    TargetRole,
)
from app.models.learner_state import UserConceptState
from app.schemas.phase5 import (
    CareerGapsResponse,
    RoleComparisonResponse,
    RoleGapConceptOut,
    RoleReadinessSummaryOut,
)

TRANSFER_VALIDATION_NOTE = (
    "Readiness uncertainty bands [CI_low, CI_high] reflect 95% Wilson epistemic intervals. "
    "Transfer Prior Delta compares readiness using cross-domain transfer_link priors on unassessed "
    "concepts against an isolated No-Transfer Baseline (prior=0.35)."
)


async def _compute_all_roles(
    db: AsyncSession, user_id: UUID
) -> list[RoleReadinessSummaryOut]:
    domains = {d.id: d.name for d in (await db.execute(select(Domain))).scalars().all()}
    concepts = {
        c.id: c
        for c in (await db.execute(select(Concept).where(Concept.is_seed.is_(True)))).scalars().all()
    }
    edges = (
        await db.execute(
            select(ConceptEdge).where(
                ConceptEdge.user_id.is_(None),
                ConceptEdge.edge_kind.in_(["transfer_link", "expert_prerequisite"]),
            )
        )
    ).scalars().all()
    roles = (await db.execute(select(TargetRole).order_by(TargetRole.name))).scalars().all()
    reqs_all = (await db.execute(select(RoleConceptRequirement))).scalars().all()
    states = {
        s.concept_id: s
        for s in (
            await db.execute(select(UserConceptState).where(UserConceptState.user_id == user_id))
        )
        .scalars()
        .all()
    }

    # Precompute cross-domain transfer neighbor signals for unassessed concepts
    inbound_edges: dict[UUID, list[ConceptEdge]] = {}
    for edge in edges:
        inbound_edges.setdefault(edge.target_concept_id, []).append(edge)

    transfer_boost_by_concept: dict[UUID, float] = {}
    for cid in concepts:
        st = states.get(cid)
        if st and st.last_evidence_at is not None:
            transfer_boost_by_concept[cid] = 0.0
            continue
        boosts = []
        for edge in inbound_edges.get(cid, []):
            src_st = states.get(edge.source_concept_id)
            if src_st and src_st.last_evidence_at is not None and src_st.mastery_prob >= 0.60:
                factor = 0.18 if edge.edge_kind == "transfer_link" else 0.12
                boosts.append(factor * edge.weight * (src_st.mastery_prob - 0.35))
        transfer_boost_by_concept[cid] = round(min(0.20, sum(boosts)), 4)

    reqs_by_role: dict[UUID, list[RoleConceptRequirement]] = {}
    for req in reqs_all:
        reqs_by_role.setdefault(req.role_id, []).append(req)

    summaries: list[RoleReadinessSummaryOut] = []
    for role in roles:
        reqs = reqs_by_role.get(role.id, [])
        if not reqs:
            continue

        total_w = 0.0
        weighted_ready_transfer = 0.0
        weighted_ready_no_transfer = 0.0
        weighted_ci_lo = 0.0
        weighted_ci_hi = 0.0
        meeting_count = 0
        effort_low_m = 0
        effort_high_m = 0
        gap_items: list[RoleGapConceptOut] = []

        for req in reqs:
            c = concepts.get(req.concept_id)
            if c is None:
                continue
            st = states.get(c.id)
            base_p = st.mastery_prob if st else 0.35
            u_epi = st.epistemic_uncertainty if st else 1.0
            frag = st.fragile_risk_score if st else 0.0
            k_state = st.knowledge_state if st else "Uncertain / Unassessed"
            t_boost = transfer_boost_by_concept.get(c.id, 0.0)

            p_with_transfer = min(0.85, base_p + t_boost)
            p_no_transfer = base_p if (st and st.last_evidence_at is not None) else 0.35

            ci_lo = st.ci_lower if (st and st.last_evidence_at is not None) else max(0.0, p_with_transfer - 0.45 * u_epi)
            ci_hi = st.ci_upper if (st and st.last_evidence_at is not None) else min(1.0, p_with_transfer + 0.45 * u_epi)

            w = req.importance_weight
            total_w += w
            ratio_tr = min(1.0, p_with_transfer / max(req.required_mastery, 0.1))
            ratio_no_tr = min(1.0, p_no_transfer / max(req.required_mastery, 0.1))
            weighted_ready_transfer += w * ratio_tr
            weighted_ready_no_transfer += w * ratio_no_tr
            weighted_ci_lo += w * min(1.0, ci_lo / max(req.required_mastery, 0.1))
            weighted_ci_hi += w * min(1.0, ci_hi / max(req.required_mastery, 0.1))

            gap_amt = max(0.0, req.required_mastery - p_with_transfer)
            if gap_amt <= 0.05 and frag < 0.50:
                meeting_count += 1
            else:
                scale = max(0.35, gap_amt / max(req.required_mastery, 0.1))
                effort_low_m += int(round(c.est_minutes_low * scale))
                effort_high_m += int(round(c.est_minutes_high * scale))

            gap_items.append(
                RoleGapConceptOut(
                    concept_id=c.id,
                    concept_name=c.name,
                    domain_name=domains.get(c.domain_id, "General"),
                    required_mastery=req.required_mastery,
                    importance_weight=req.importance_weight,
                    current_mastery=round(p_with_transfer, 4),
                    epistemic_uncertainty=round(u_epi, 4),
                    fragile_risk_score=round(frag, 4),
                    knowledge_state=k_state,
                    gap_amount=round(gap_amt, 4),
                    est_minutes_low=c.est_minutes_low,
                    est_minutes_high=c.est_minutes_high,
                    transfer_prior_boost=t_boost,
                )
            )

        gap_items.sort(key=lambda g: g.gap_amount * g.importance_weight, reverse=True)
        r_score = round(weighted_ready_transfer / max(total_w, 1e-8), 4)
        r_no_tr = round(weighted_ready_no_transfer / max(total_w, 1e-8), 4)

        summaries.append(
            RoleReadinessSummaryOut(
                role_id=role.id,
                role_slug=role.slug,
                role_name=role.name,
                description=role.description,
                required_concepts_count=len(reqs),
                concepts_meeting_target=meeting_count,
                readiness_score=r_score,
                readiness_ci_low=round(weighted_ci_lo / max(total_w, 1e-8), 4),
                readiness_ci_high=round(weighted_ci_hi / max(total_w, 1e-8), 4),
                no_transfer_baseline_readiness=r_no_tr,
                transfer_prior_delta=round(r_score - r_no_tr, 4),
                remaining_effort_hours_low=round(effort_low_m / 60.0, 1),
                remaining_effort_hours_high=round(effort_high_m / 60.0, 1),
                top_gaps=gap_items,
            )
        )

    summaries.sort(key=lambda s: s.readiness_score, reverse=True)
    return summaries


async def analyze_all_career_gaps(db: AsyncSession, user_id: UUID) -> CareerGapsResponse:
    """Analyze learner profile across all 8 career roles."""
    roles = await _compute_all_roles(db, user_id)
    return CareerGapsResponse(
        roles=roles,
        transfer_validation_note=TRANSFER_VALIDATION_NOTE,
    )


async def compare_two_roles(
    db: AsyncSession,
    user_id: UUID,
    role_a_slug: str,
    role_b_slug: str,
) -> RoleComparisonResponse:
    """Side-by-side comparison of two target career roles."""
    roles = await _compute_all_roles(db, user_id)
    by_slug = {r.role_slug: r for r in roles}
    role_a = by_slug.get(role_a_slug)
    role_b = by_slug.get(role_b_slug)
    if role_a is None or role_b is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="One or both target roles not found.")

    a_map = {g.concept_id: g for g in role_a.top_gaps}
    b_map = {g.concept_id: g for g in role_b.top_gaps}
    shared_ids = set(a_map) & set(b_map)

    return RoleComparisonResponse(
        role_a=role_a,
        role_b=role_b,
        shared_concepts_count=len(shared_ids),
        only_role_a_gaps=[g for cid, g in a_map.items() if cid not in shared_ids and g.gap_amount > 0.05],
        only_role_b_gaps=[g for cid, g in b_map.items() if cid not in shared_ids and g.gap_amount > 0.05],
        shared_gaps=[a_map[cid] for cid in shared_ids if a_map[cid].gap_amount > 0.05 or b_map[cid].gap_amount > 0.05],
        transfer_validation_note=TRANSFER_VALIDATION_NOTE,
    )
