"""Interpretable Forgetting Risk & 7/21-Day Delayed Retention service."""

import math
import random
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assessment import AssessmentItem, DiagnosticSession, EvidenceEvent
from app.models.knowledge_graph import Concept, Domain
from app.models.learner_state import (
    LearningIntervention,
    RetentionSchedule,
    UserConceptState,
)
from app.schemas.diagnostic import ConceptEpistemicSnapshot, DiagnosticItemOut
from app.schemas.phase6 import (
    ArmComparisonOut,
    DecayRiskConceptOut,
    LogInterventionRequest,
    RescheduleRequest,
    RetentionReassessStartResponse,
    RetentionReassessSubmitRequest,
    RetentionReassessSubmitResponse,
    RetentionScheduleOut,
    RevisionOverviewResponse,
)
from app.services.diagnostic_service import grade_item_response
from app.services.epistemic_engine import recompute_concept_state

DECAY_DISCLOSURE = (
    "Retention estimates use an interpretable spaced-repetition exponential decay heuristic "
    "with uncertainty intervals widened by epistemic uncertainty—not a precise biological curve."
)

RETENTION_STUDY_DISCLOSURE = (
    "7-day and 21-day delayed retention checks track baseline, immediate post-learning, and "
    "delayed outcomes across optional comparison arms. Small-sample differences are labeled exploratory."
)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


async def log_intervention_and_schedule(
    db: AsyncSession,
    user_id: UUID,
    payload: LogInterventionRequest,
) -> RetentionScheduleOut:
    """Log a learning intervention and schedule 7-day and 21-day delayed retention checks."""
    concept = await db.get(Concept, payload.concept_id)
    if concept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found.")
    domain = await db.get(Domain, concept.domain_id)

    state = (
        await db.execute(
            select(UserConceptState).where(
                UserConceptState.user_id == user_id,
                UserConceptState.concept_id == concept.id,
            )
        )
    ).scalar_one_or_none()
    baseline = state.mastery_prob if state else 0.35

    arm = payload.intervention_arm
    if payload.randomize_arm:
        arm = random.choice(["primary_guided", "spaced_retrieval_alt"])

    now = datetime.now(UTC)
    intervention = LearningIntervention(
        user_id=user_id,
        concept_id=concept.id,
        intervention_arm=arm,
        is_randomized_assignment=payload.randomize_arm,
        baseline_mastery=baseline,
        immediate_post_score=payload.immediate_post_score,
        created_at=now,
    )
    db.add(intervention)
    await db.flush()

    schedule = RetentionSchedule(
        user_id=user_id,
        intervention_id=intervention.id,
        concept_id=concept.id,
        due_7d_at=now + timedelta(days=7),
        due_21d_at=now + timedelta(days=21),
        status="scheduled",
    )
    db.add(schedule)
    await db.flush()

    return RetentionScheduleOut(
        schedule_id=schedule.id,
        concept_id=concept.id,
        concept_name=concept.name,
        domain_name=domain.name if domain else "General",
        intervention_arm=arm,
        is_randomized_assignment=payload.randomize_arm,
        baseline_mastery=round(baseline, 4),
        immediate_post_score=payload.immediate_post_score,
        due_7d_at=schedule.due_7d_at,
        retention_7d_score=None,
        due_21d_at=schedule.due_21d_at,
        retention_21d_score=None,
        status=schedule.status,
        is_overdue=False,
    )


async def get_revision_overview(db: AsyncSession, user_id: UUID) -> RevisionOverviewResponse:
    """Return retention schedules, overdue alerts, decay estimates, and arm comparison summary."""
    now = datetime.now(UTC)
    domains = {d.id: d.name for d in (await db.execute(select(Domain))).scalars().all()}
    concepts = {c.id: c for c in (await db.execute(select(Concept))).scalars().all()}

    interventions = {
        i.id: i
        for i in (
            await db.execute(
                select(LearningIntervention).where(LearningIntervention.user_id == user_id)
            )
        )
        .scalars()
        .all()
    }
    schedules_rows = (
        await db.execute(
            select(RetentionSchedule)
            .where(RetentionSchedule.user_id == user_id)
            .order_by(RetentionSchedule.due_7d_at)
        )
    ).scalars().all()

    overdue_count = 0
    due_soon_count = 0
    schedule_outs: list[RetentionScheduleOut] = []
    arm_buckets: dict[str, list[tuple[LearningIntervention, RetentionSchedule]]] = {}

    for sched in schedules_rows:
        c = concepts.get(sched.concept_id)
        if c is None:
            continue
        interv = interventions.get(sched.intervention_id) if sched.intervention_id else None
        arm = interv.intervention_arm if interv else "primary_guided"

        due_7d = _ensure_utc(sched.due_7d_at)
        due_21d = _ensure_utc(sched.due_21d_at)
        is_overdue = False
        if sched.retention_7d_score is None and due_7d <= now:
            is_overdue = True
        elif sched.retention_7d_score is not None and sched.retention_21d_score is None and due_21d <= now:
            is_overdue = True

        if is_overdue:
            overdue_count += 1
        elif (
            (sched.retention_7d_score is None and due_7d <= now + timedelta(days=3))
            or (sched.retention_7d_score is not None and sched.retention_21d_score is None and due_21d <= now + timedelta(days=3))
        ):
            due_soon_count += 1

        if interv:
            arm_buckets.setdefault(arm, []).append((interv, sched))

        schedule_outs.append(
            RetentionScheduleOut(
                schedule_id=sched.id,
                concept_id=c.id,
                concept_name=c.name,
                domain_name=domains.get(c.domain_id, "General"),
                intervention_arm=arm,
                is_randomized_assignment=interv.is_randomized_assignment if interv else False,
                baseline_mastery=round(interv.baseline_mastery, 4) if interv else 0.35,
                immediate_post_score=interv.immediate_post_score if interv else None,
                due_7d_at=sched.due_7d_at,
                retention_7d_score=sched.retention_7d_score,
                due_21d_at=sched.due_21d_at,
                retention_21d_score=sched.retention_21d_score,
                status=sched.status,
                is_overdue=is_overdue,
            )
        )

    # Compute interpretable decay estimates for assessed concepts
    states = (
        await db.execute(
            select(UserConceptState).where(
                UserConceptState.user_id == user_id,
                UserConceptState.last_evidence_at.is_not(None),
            )
        )
    ).scalars().all()

    decay_risks: list[DecayRiskConceptOut] = []
    for st in states:
        c = concepts.get(st.concept_id)
        if c is None or st.last_evidence_at is None:
            continue
        days_elapsed = max(0.0, (now - _ensure_utc(st.last_evidence_at)).total_seconds() / 86400.0)
        stability = max(4.0, st.stability_days)
        est_recall = max(0.05, min(0.99, math.exp(-days_elapsed / stability)))
        half_band = 0.25 * st.epistemic_uncertainty + 0.05
        decay_risks.append(
            DecayRiskConceptOut(
                concept_id=c.id,
                concept_name=c.name,
                domain_name=domains.get(c.domain_id, "General"),
                mastery_prob=st.mastery_prob,
                epistemic_uncertainty=st.epistemic_uncertainty,
                estimated_recall=round(est_recall, 4),
                recall_ci_low=round(max(0.0, est_recall - half_band), 4),
                recall_ci_high=round(min(1.0, est_recall + half_band), 4),
                stability_days=round(stability, 1),
                days_since_evidence=round(days_elapsed, 1),
                knowledge_state=st.knowledge_state,
                is_due_for_review=est_recall < 0.78 or st.knowledge_state in ("At-Risk / Decaying", "Fragile Mastery (High Risk)"),
            )
        )
    decay_risks.sort(key=lambda d: d.estimated_recall)

    arm_comparisons: list[ArmComparisonOut] = []
    for arm_name, pairs in sorted(arm_buckets.items()):
        baselines = [p[0].baseline_mastery for p in pairs]
        imms = [p[0].immediate_post_score for p in pairs if p[0].immediate_post_score is not None]
        r7s = [p[1].retention_7d_score for p in pairs if p[1].retention_7d_score is not None]
        r21s = [p[1].retention_21d_score for p in pairs if p[1].retention_21d_score is not None]
        arm_comparisons.append(
            ArmComparisonOut(
                intervention_arm=arm_name,
                count=len(pairs),
                mean_baseline=round(sum(baselines) / len(baselines), 4),
                mean_immediate_post=round(sum(imms) / len(imms), 4) if imms else None,
                mean_7d_retention=round(sum(r7s) / len(r7s), 4) if r7s else None,
                mean_21d_retention=round(sum(r21s) / len(r21s), 4) if r21s else None,
            )
        )

    return RevisionOverviewResponse(
        overdue_count=overdue_count,
        due_soon_count=due_soon_count,
        schedules=schedule_outs,
        decay_risks=decay_risks,
        arm_comparisons=arm_comparisons,
        decay_disclosure=DECAY_DISCLOSURE,
        retention_study_disclosure=RETENTION_STUDY_DISCLOSURE,
    )


async def reschedule_retention(
    db: AsyncSession,
    user_id: UUID,
    schedule_id: UUID,
    payload: RescheduleRequest,
) -> RetentionScheduleOut:
    """Allow learner to reschedule 7-day or 21-day delayed retention check."""
    sched = (
        await db.execute(
            select(RetentionSchedule).where(
                RetentionSchedule.id == schedule_id,
                RetentionSchedule.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retention schedule not found.")

    if payload.due_7d_at is not None:
        sched.due_7d_at = payload.due_7d_at
    if payload.due_21d_at is not None:
        sched.due_21d_at = payload.due_21d_at
    await db.flush()

    concept = await db.get(Concept, sched.concept_id)
    domain = await db.get(Domain, concept.domain_id) if concept else None
    interv = await db.get(LearningIntervention, sched.intervention_id) if sched.intervention_id else None
    now = datetime.now(UTC)
    is_overdue = (
        (sched.retention_7d_score is None and _ensure_utc(sched.due_7d_at) <= now)
        or (sched.retention_7d_score is not None and sched.retention_21d_score is None and _ensure_utc(sched.due_21d_at) <= now)
    )

    return RetentionScheduleOut(
        schedule_id=sched.id,
        concept_id=sched.concept_id,
        concept_name=concept.name if concept else "Concept",
        domain_name=domain.name if domain else "General",
        intervention_arm=interv.intervention_arm if interv else "primary_guided",
        is_randomized_assignment=interv.is_randomized_assignment if interv else False,
        baseline_mastery=interv.baseline_mastery if interv else 0.35,
        immediate_post_score=interv.immediate_post_score if interv else None,
        due_7d_at=sched.due_7d_at,
        retention_7d_score=sched.retention_7d_score,
        due_21d_at=sched.due_21d_at,
        retention_21d_score=sched.retention_21d_score,
        status=sched.status,
        is_overdue=is_overdue,
    )


async def start_retention_reassessment(
    db: AsyncSession,
    user_id: UUID,
    schedule_id: UUID,
) -> RetentionReassessStartResponse:
    """Start a 7-day or 21-day delayed retention verification micro-quiz."""
    sched = (
        await db.execute(
            select(RetentionSchedule).where(
                RetentionSchedule.id == schedule_id,
                RetentionSchedule.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retention schedule not found.")

    checkpoint = "retention_7d" if sched.retention_7d_score is None else "retention_21d"
    concept = await db.get(Concept, sched.concept_id)
    assert concept is not None
    domain = await db.get(Domain, concept.domain_id)

    items = (
        await db.execute(
            select(AssessmentItem).where(
                AssessmentItem.concept_id == concept.id,
                AssessmentItem.is_active.is_(True),
            )
        )
    ).scalars().all()
    if not items:
        items = (
            await db.execute(select(AssessmentItem).where(AssessmentItem.is_active.is_(True)).limit(1))
        ).scalars().all()
    if not items:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No assessment items available.")

    chosen = items[0]
    session = DiagnosticSession(
        user_id=user_id,
        session_kind=checkpoint,
        target_concept_id=concept.id,
        model_version="bkt_wilson_retention_0.6.0",
    )
    db.add(session)
    await db.flush()

    return RetentionReassessStartResponse(
        schedule_id=sched.id,
        session_id=session.id,
        checkpoint_kind=checkpoint,
        concept_id=concept.id,
        concept_name=concept.name,
        item=DiagnosticItemOut(
            item_id=chosen.id,
            concept_id=concept.id,
            concept_name=concept.name,
            domain_name=domain.name if domain else "General",
            item_format=chosen.item_format,
            prompt_md=chosen.prompt_md,
            options_json=chosen.options_json,
            difficulty_b=chosen.difficulty_b,
            median_latency_ms=chosen.median_latency_ms,
        ),
    )


async def submit_retention_reassessment(
    db: AsyncSession,
    user_id: UUID,
    schedule_id: UUID,
    payload: RetentionReassessSubmitRequest,
) -> RetentionReassessSubmitResponse:
    """Grade delayed retention micro-quiz, record 7d/21d score, and update epistemic state."""
    sched = (
        await db.execute(
            select(RetentionSchedule).where(
                RetentionSchedule.id == schedule_id,
                RetentionSchedule.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retention schedule not found.")

    session = (
        await db.execute(
            select(DiagnosticSession).where(
                DiagnosticSession.id == payload.session_id,
                DiagnosticSession.user_id == user_id,
                DiagnosticSession.session_kind.in_(["retention_7d", "retention_21d"]),
            )
        )
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retention session not found.")

    item = await db.get(AssessmentItem, payload.item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment item not found.")

    concept = await db.get(Concept, sched.concept_id)
    assert concept is not None

    is_correct, score, feedback, distractor_tag = grade_item_response(item, payload.answer_payload)
    now = datetime.now(UTC)

    event = EvidenceEvent(
        user_id=user_id,
        session_id=session.id,
        item_id=item.id,
        concept_id=concept.id,
        is_correct=is_correct,
        score=score,
        response_latency_ms=payload.response_latency_ms,
        self_confidence=payload.self_confidence,
        selected_distractor_tag=distractor_tag,
        execution_provenance="declarative_grader",
        question_selection_reason={"session_kind": session.session_kind, "schedule_id": str(sched.id)},
        created_at=now,
    )
    db.add(event)
    session.completed_at = now

    if session.session_kind == "retention_7d":
        sched.retention_7d_score = score
        sched.status = "completed_7d"
    else:
        sched.retention_21d_score = score
        sched.status = "completed_21d"
    await db.flush()

    history_rows = (
        await db.execute(
            select(EvidenceEvent, AssessmentItem)
            .join(AssessmentItem, AssessmentItem.id == EvidenceEvent.item_id)
            .where(EvidenceEvent.user_id == user_id, EvidenceEvent.concept_id == concept.id)
            .order_by(EvidenceEvent.created_at)
        )
    ).all()

    state_row = (
        await db.execute(
            select(UserConceptState).where(
                UserConceptState.user_id == user_id,
                UserConceptState.concept_id == concept.id,
            )
        )
    ).scalar_one_or_none()

    updated = recompute_concept_state(
        prior_mastery=0.35 if state_row is None else min(0.65, max(0.20, state_row.mastery_prob)),
        events_with_items=history_rows,
        practical_validated=state_row.practical_validated if state_row else False,
        now=now,
    )
    if state_row is None:
        state_row = UserConceptState(
            user_id=user_id,
            concept_id=concept.id,
            mastery_prob=updated.mastery_prob,
            epistemic_uncertainty=updated.epistemic_uncertainty,
            aleatoric_uncertainty=updated.aleatoric_uncertainty,
            ci_lower=updated.ci_lower,
            ci_upper=updated.ci_upper,
            fragile_risk_score=updated.fragile_risk_score,
            corroborated_fragile_count=updated.corroborated_fragile_count,
            knowledge_state=updated.knowledge_state,
            stability_days=updated.stability_days,
            last_evidence_at=updated.last_evidence_at,
            model_name="bkt_wilson",
            model_version="0.6.0",
        )
        db.add(state_row)
    else:
        state_row.mastery_prob = updated.mastery_prob
        state_row.epistemic_uncertainty = updated.epistemic_uncertainty
        state_row.ci_lower = updated.ci_lower
        state_row.ci_upper = updated.ci_upper
        state_row.fragile_risk_score = updated.fragile_risk_score
        state_row.corroborated_fragile_count = updated.corroborated_fragile_count
        state_row.knowledge_state = updated.knowledge_state
        state_row.stability_days = updated.stability_days
        state_row.last_evidence_at = updated.last_evidence_at
    await db.flush()

    return RetentionReassessSubmitResponse(
        schedule_id=sched.id,
        checkpoint_kind=session.session_kind,
        is_correct=is_correct,
        score=score,
        feedback_summary=feedback,
        updated_status=sched.status,
        after_state=ConceptEpistemicSnapshot(
            concept_id=concept.id,
            concept_name=concept.name,
            mastery_prob=updated.mastery_prob,
            epistemic_uncertainty=updated.epistemic_uncertainty,
            ci_lower=updated.ci_lower,
            ci_upper=updated.ci_upper,
            fragile_risk_score=updated.fragile_risk_score,
            corroborated_fragile_count=updated.corroborated_fragile_count,
            knowledge_state=updated.knowledge_state,
            n_effective=updated.n_effective,
        ),
    )
