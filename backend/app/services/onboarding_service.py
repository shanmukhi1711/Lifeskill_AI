"""Guided Onboarding service: saves career goal, initializes Bayesian priors, and builds diagnostic plan."""

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge_graph import (
    Concept,
    Domain,
    RoleConceptRequirement,
    TargetRole,
)
from app.models.learner_state import UserConceptState
from app.models.user import UserGoal
from app.schemas.onboarding import (
    DiagnosticPlanStep,
    OnboardingRequest,
    OnboardingResponse,
    PriorConceptSummary,
)

EXPERIENCE_OFFSET = {
    "beginner": -0.10,
    "career_switcher": -0.04,
    "intermediate": 0.04,
    "advanced": 0.12,
}


async def submit_onboarding(
    db: AsyncSession,
    user_id: UUID,
    payload: OnboardingRequest,
) -> OnboardingResponse:
    """Persist learner goal, compute weakly informative Bayesian priors, and generate diagnostic plan."""
    role_res = await db.execute(
        select(TargetRole).where(TargetRole.slug == payload.target_role_slug)
    )
    role = role_res.scalar_one_or_none()
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown target role slug: {payload.target_role_slug}",
        )

    goal_res = await db.execute(select(UserGoal).where(UserGoal.user_id == user_id))
    goal = goal_res.scalar_one_or_none()
    if goal is None:
        goal = UserGoal(
            user_id=user_id,
            target_role_id=role.id,
            experience_level=payload.experience_level,
            weekly_minutes_budget=payload.weekly_minutes_budget,
            target_deadline=payload.target_deadline,
        )
        db.add(goal)
    else:
        goal.target_role_id = role.id
        goal.experience_level = payload.experience_level
        goal.weekly_minutes_budget = payload.weekly_minutes_budget
        goal.target_deadline = payload.target_deadline
    await db.flush()

    domains = {
        d.id: d for d in (await db.execute(select(Domain))).scalars().all()
    }
    domain_conf_by_slug = {
        item.domain_slug: item.confidence_level for item in payload.domain_assessments
    }

    concepts = (
        await db.execute(
            select(Concept).where(Concept.is_seed.is_(True)).order_by(Concept.name)
        )
    ).scalars().all()

    role_reqs = {
        r.concept_id: r.importance_weight
        for r in (
            await db.execute(
                select(RoleConceptRequirement).where(
                    RoleConceptRequirement.role_id == role.id
                )
            )
        )
        .scalars()
        .all()
    }

    existing_states = {
        s.concept_id: s
        for s in (
            await db.execute(
                select(UserConceptState).where(UserConceptState.user_id == user_id)
            )
        )
        .scalars()
        .all()
    }

    exp_adj = EXPERIENCE_OFFSET.get(payload.experience_level, 0.0)
    priors_preview: list[PriorConceptSummary] = []
    initialized_count = 0

    for concept in concepts:
        domain = domains[concept.domain_id]
        self_conf = domain_conf_by_slug.get(domain.slug, 0.40)

        # Weakly informative Bayesian prior: self-report can never exceed 0.65
        # and always preserves high epistemic uncertainty (>= 0.72) until evidence arrives.
        diff_adj = -0.04 * concept.difficulty_prior
        prior_mastery = round(
            max(0.20, min(0.65, 0.25 + 0.35 * self_conf + exp_adj + diff_adj)),
            4,
        )
        init_u_epi = round(max(0.72, min(0.95, 0.90 - 0.16 * self_conf)), 4)

        state = existing_states.get(concept.id)
        if state is None:
            state = UserConceptState(
                user_id=user_id,
                concept_id=concept.id,
                mastery_prob=prior_mastery,
                epistemic_uncertainty=init_u_epi,
                ci_lower=0.0,
                ci_upper=1.0,
                fragile_risk_score=0.0,
                corroborated_fragile_count=0,
                knowledge_state="Uncertain / Unassessed",
                model_name="bkt_wilson_prior",
                model_version="0.3.0",
            )
            db.add(state)
            initialized_count += 1
        elif state.last_evidence_at is None:
            state.mastery_prob = prior_mastery
            state.epistemic_uncertainty = init_u_epi
            state.knowledge_state = "Uncertain / Unassessed"
            initialized_count += 1

        role_imp = role_reqs.get(concept.id, 0.20)
        priors_preview.append(
            PriorConceptSummary(
                concept_id=concept.id,
                concept_name=concept.name,
                domain_name=domain.name,
                prior_mastery=state.mastery_prob,
                epistemic_uncertainty=state.epistemic_uncertainty,
                knowledge_state=state.knowledge_state,
                role_importance=round(role_imp, 2),
            )
        )

    await db.flush()

    # Order diagnostic plan: high role importance * high uncertainty first
    concept_by_id = {c.id: c for c in concepts}
    ranked_for_plan = sorted(
        priors_preview,
        key=lambda p: (p.role_importance * p.epistemic_uncertainty, 1.0 - p.prior_mastery),
        reverse=True,
    )

    plan_steps = [
        DiagnosticPlanStep(
            rank=idx + 1,
            concept_id=item.concept_id,
            concept_name=item.concept_name,
            domain_name=item.domain_name,
            reason=(
                f"Role importance {int(item.role_importance * 100)}% with "
                f"{int(item.epistemic_uncertainty * 100)}% epistemic uncertainty"
            ),
            estimated_minutes_low=concept_by_id[item.concept_id].est_minutes_low,
            estimated_minutes_high=concept_by_id[item.concept_id].est_minutes_high,
        )
        for idx, item in enumerate(ranked_for_plan[:10])
    ]

    return OnboardingResponse(
        goal_id=goal.id,
        target_role_slug=role.slug,
        target_role_name=role.name,
        experience_level=goal.experience_level,
        weekly_minutes_budget=goal.weekly_minutes_budget,
        target_deadline=goal.target_deadline,
        initialized_concepts_count=initialized_count,
        priors_preview=sorted(
            priors_preview, key=lambda x: x.role_importance, reverse=True
        )[:12],
        diagnostic_plan=plan_steps,
        epistemic_note=(
            "Self-assessments generate weakly informative Bayesian priors bounded in [0.20, 0.65] "
            "with epistemic uncertainty >= 0.72. Verified mastery requires empirical diagnostic evidence."
        ),
    )


async def get_current_onboarding_summary(
    db: AsyncSession,
    user_id: UUID,
) -> OnboardingResponse | None:
    """Return existing user goal & diagnostic plan summary if onboarding was completed."""
    goal_res = await db.execute(select(UserGoal).where(UserGoal.user_id == user_id))
    goal = goal_res.scalar_one_or_none()
    if goal is None or goal.target_role_id is None:
        return None

    role = await db.get(TargetRole, goal.target_role_id)
    if role is None:
        return None

    domains = {d.id: d for d in (await db.execute(select(Domain))).scalars().all()}
    concepts = {
        c.id: c
        for c in (await db.execute(select(Concept).where(Concept.is_seed.is_(True)))).scalars().all()
    }
    role_reqs = {
        r.concept_id: r.importance_weight
        for r in (
            await db.execute(
                select(RoleConceptRequirement).where(
                    RoleConceptRequirement.role_id == role.id
                )
            )
        )
        .scalars()
        .all()
    }
    states = (
        await db.execute(
            select(UserConceptState).where(UserConceptState.user_id == user_id)
        )
    ).scalars().all()

    priors = [
        PriorConceptSummary(
            concept_id=s.concept_id,
            concept_name=concepts[s.concept_id].name,
            domain_name=domains[concepts[s.concept_id].domain_id].name,
            prior_mastery=s.mastery_prob,
            epistemic_uncertainty=s.epistemic_uncertainty,
            knowledge_state=s.knowledge_state,
            role_importance=round(role_reqs.get(s.concept_id, 0.2), 2),
        )
        for s in states
        if s.concept_id in concepts
    ]
    ranked = sorted(
        priors,
        key=lambda p: (p.role_importance * p.epistemic_uncertainty, 1.0 - p.prior_mastery),
        reverse=True,
    )
    plan_steps = [
        DiagnosticPlanStep(
            rank=idx + 1,
            concept_id=item.concept_id,
            concept_name=item.concept_name,
            domain_name=item.domain_name,
            reason=(
                f"Role importance {int(item.role_importance * 100)}% with "
                f"{int(item.epistemic_uncertainty * 100)}% epistemic uncertainty"
            ),
            estimated_minutes_low=concepts[item.concept_id].est_minutes_low,
            estimated_minutes_high=concepts[item.concept_id].est_minutes_high,
        )
        for idx, item in enumerate(ranked[:10])
    ]

    return OnboardingResponse(
        goal_id=goal.id,
        target_role_slug=role.slug,
        target_role_name=role.name,
        experience_level=goal.experience_level,
        weekly_minutes_budget=goal.weekly_minutes_budget,
        target_deadline=goal.target_deadline,
        initialized_concepts_count=len(priors),
        priors_preview=sorted(priors, key=lambda x: x.role_importance, reverse=True)[:12],
        diagnostic_plan=plan_steps,
        epistemic_note=(
            "Self-assessments generate weakly informative Bayesian priors bounded in [0.20, 0.65] "
            "with epistemic uncertainty >= 0.72. Verified mastery requires empirical diagnostic evidence."
        ),
    )
