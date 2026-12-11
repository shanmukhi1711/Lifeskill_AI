"""Normalized [0, 1] Blast-Radius Learning Path & Interactive What-If Scenario Simulator."""

from datetime import date
from uuid import UUID

import networkx as nx
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge_graph import (
    Concept,
    ConceptEdge,
    Domain,
    RoleConceptRequirement,
    TargetRole,
)
from app.models.learner_state import UserConceptState
from app.models.user import UserGoal
from app.schemas.phase5 import (
    LearningPathResponse,
    LearningPathStepOut,
    WhatIfSimulateRequest,
)

HEURISTIC_DISCLOSURE = (
    "Blast-Radius priority scores normalize all 5 factors to [0, 1] and combine them linearly. "
    "This ranking is an interpretable decision-support heuristic—not a causal ROI guarantee."
)

SCENARIO_DISCLOSURE = (
    "Timeline and weekly roadmap projections are scenario estimates derived from your simulated "
    "study minutes/day and effort intervals [low, high], not guaranteed completion dates."
)


def _clip(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


async def simulate_learning_path(
    db: AsyncSession,
    user_id: UUID,
    params: WhatIfSimulateRequest,
) -> LearningPathResponse:
    """Compute normalized Blast-Radius priority roadmap under user What-If parameters."""
    domains = {d.id: d for d in (await db.execute(select(Domain))).scalars().all()}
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

    role_obj: TargetRole | None = None
    if params.target_role_slug:
        role_obj = (
            await db.execute(select(TargetRole).where(TargetRole.slug == params.target_role_slug))
        ).scalar_one_or_none()
    else:
        goal = (
            await db.execute(select(UserGoal).where(UserGoal.user_id == user_id))
        ).scalar_one_or_none()
        if goal and goal.target_role_id:
            role_obj = await db.get(TargetRole, goal.target_role_id)

    role_weights: dict[UUID, float] = {}
    if role_obj:
        reqs = (
            await db.execute(
                select(RoleConceptRequirement).where(
                    RoleConceptRequirement.role_id == role_obj.id
                )
            )
        ).scalars().all()
        role_weights = {r.concept_id: r.importance_weight for r in reqs}

    # Normalize custom heuristic weights so they sum strictly to 1.0
    raw_weights = {
        "unlock": params.weight_unlock,
        "gap": params.weight_gap,
        "role": params.weight_role,
        "readiness": params.weight_readiness,
        "effort": params.weight_effort,
    }
    w_sum = sum(raw_weights.values())
    if w_sum <= 1e-8:
        norm_weights = {
            "unlock": 0.30,
            "gap": 0.25,
            "role": 0.20,
            "readiness": 0.15,
            "effort": 0.10,
        }
    else:
        norm_weights = {k: round(v / w_sum, 4) for k, v in raw_weights.items()}

    dag = nx.DiGraph()
    for c in concepts:
        dag.add_node(c.id)
    for e in edges:
        if e.source_concept_id in concept_map and e.target_concept_id in concept_map:
            dag.add_edge(e.source_concept_id, e.target_concept_id)

    # Filter unmastered/fragile concepts (in role scope when role is active, else all)
    candidates = []
    for c in concepts:
        st = states.get(c.id)
        p_c = st.mastery_prob if st else 0.35
        frag_c = st.fragile_risk_score if st else 0.0
        if p_c >= 0.80 and frag_c < 0.45:
            continue
        if role_weights and c.id not in role_weights:
            continue
        candidates.append(c)

    if not candidates:
        candidates = [c for c in concepts if (states.get(c.id).mastery_prob if c.id in states else 0.35) < 0.80][:12]

    raw_unlock: dict[UUID, float] = {}
    unlocked_names: dict[UUID, list[str]] = {}
    for c in candidates:
        lengths = nx.single_source_shortest_path_length(dag, c.id)
        score = 0.0
        names: list[str] = []
        for tgt_id, dist in lengths.items():
            if dist == 0:
                continue
            tgt_p = states[tgt_id].mastery_prob if tgt_id in states else 0.35
            if tgt_p < 0.80:
                score += (1.0 - tgt_p) * (0.75 ** (dist - 1))
                names.append(concept_map[tgt_id].name)
        raw_unlock[c.id] = score
        unlocked_names[c.id] = names[:5]

    max_unlock = max(raw_unlock.values(), default=0.0)
    efforts = [0.5 * (c.est_minutes_low + c.est_minutes_high) for c in candidates] or [30.0]
    e_min, e_max = min(efforts), max(efforts)

    scored: list[dict] = []
    for c in candidates:
        st = states.get(c.id)
        p_c = st.mastery_prob if st else 0.35
        u_c = st.epistemic_uncertainty if st else 1.0
        f_c = st.fragile_risk_score if st else 0.0
        k_state = st.knowledge_state if st else "Uncertain / Unassessed"
        dom = domains[c.domain_id]

        d_unlock = _clip(raw_unlock[c.id] / (max_unlock + 1e-8)) if max_unlock > 0 else 0.0
        g_gap = _clip((1.0 - p_c) + 0.35 * f_c)
        r_role = _clip(role_weights.get(c.id, 0.35 + 0.65 * d_unlock))

        parents = list(dag.predecessors(c.id))
        q_ready = (
            _clip(sum((states[p].mastery_prob if p in states else 0.35) for p in parents) / len(parents))
            if parents
            else 1.0
        )

        mid_eff = 0.5 * (c.est_minutes_low + c.est_minutes_high)
        e_inv = _clip(1.0 - (mid_eff - e_min) / (e_max - e_min + 1e-8)) if e_max > e_min else 1.0

        priority = _clip(
            norm_weights["unlock"] * d_unlock
            + norm_weights["gap"] * g_gap
            + norm_weights["role"] * r_role
            + norm_weights["readiness"] * q_ready
            + norm_weights["effort"] * e_inv
        )

        # Scenario domain focus boost (bounded cleanly in [0, 1])
        is_boosted = bool(params.prioritize_domain_slug and dom.slug == params.prioritize_domain_slug)
        scenario_score = _clip(priority + (0.12 if is_boosted else 0.0))

        reasons = [f"readiness {int(q_ready*100)}%"]
        if unlocked_names[c.id]:
            reasons.append(f"unlocks {len(unlocked_names[c.id])}+ downstream skills")
        if is_boosted:
            reasons.append(f"What-If domain boost ({dom.name})")
        if f_c >= 0.45:
            reasons.append("fragile risk remediation")

        scored.append(
            {
                "concept": c,
                "dom": dom,
                "priority": round(priority, 4),
                "scenario_score": scenario_score,
                "d_unlock": round(d_unlock, 3),
                "g_gap": round(g_gap, 3),
                "r_role": round(r_role, 3),
                "q_ready": round(q_ready, 3),
                "e_inv": round(e_inv, 3),
                "unlocked": unlocked_names[c.id],
                "p_c": round(p_c, 4),
                "u_c": round(u_c, 4),
                "k_state": k_state,
                "rationale": "; ".join(reasons),
            }
        )

    scored.sort(key=lambda x: x["scenario_score"], reverse=True)

    weekly_minutes = params.minutes_per_day * 7
    cum_mid_minutes = 0.0
    total_low_m = 0
    total_high_m = 0
    steps: list[LearningPathStepOut] = []

    for idx, item in enumerate(scored[:15], start=1):
        c: Concept = item["concept"]
        total_low_m += c.est_minutes_low
        total_high_m += c.est_minutes_high
        cum_mid_minutes += 0.5 * (c.est_minutes_low + c.est_minutes_high)
        week_num = max(1, int((cum_mid_minutes - 1) // max(weekly_minutes, 1)) + 1)

        steps.append(
            LearningPathStepOut(
                rank=idx,
                concept_id=c.id,
                concept_name=c.name,
                domain_slug=item["dom"].slug,
                domain_name=item["dom"].name,
                priority_score=item["priority"],
                downstream_unlock_norm=item["d_unlock"],
                gap_urgency_norm=item["g_gap"],
                role_relevance_norm=item["r_role"],
                prereq_readiness_norm=item["q_ready"],
                inverse_effort_norm=item["e_inv"],
                unlocked_concept_names=item["unlocked"],
                est_minutes_low=c.est_minutes_low,
                est_minutes_high=c.est_minutes_high,
                projected_week=week_num,
                mastery_prob=item["p_c"],
                epistemic_uncertainty=item["u_c"],
                knowledge_state=item["k_state"],
                rationale=item["rationale"],
            )
        )

    est_weeks_low = round(total_low_m / max(weekly_minutes, 1), 1)
    est_weeks_high = round(total_high_m / max(weekly_minutes, 1), 1)

    meets_deadline: bool | None = None
    if params.target_deadline is not None:
        days_left = max(1, (params.target_deadline - date.today()).days)
        weeks_left = days_left / 7.0
        meets_deadline = est_weeks_high <= weeks_left

    return LearningPathResponse(
        target_role_name=role_obj.name if role_obj else None,
        minutes_per_day=params.minutes_per_day,
        weekly_minutes=weekly_minutes,
        normalized_weights=norm_weights,
        total_effort_hours_low=round(total_low_m / 60.0, 1),
        total_effort_hours_high=round(total_high_m / 60.0, 1),
        estimated_weeks_low=est_weeks_low,
        estimated_weeks_high=est_weeks_high,
        meets_deadline=meets_deadline,
        steps=steps,
        heuristic_disclosure=HEURISTIC_DISCLOSURE,
        scenario_disclosure=SCENARIO_DISCLOSURE,
    )
