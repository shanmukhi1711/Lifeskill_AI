"""Longitudinal Intervention Forensics with assumption-gated Interrupted Time-Series (ITS)."""

from uuid import UUID

import numpy as np
from scipy import stats
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assessment import EvidenceEvent
from app.models.knowledge_graph import Concept
from app.models.learner_state import LearningIntervention, RetentionSchedule
from app.schemas.phase7 import (
    ForensicsInterventionRowOut,
    InterruptedTimeSeriesOut,
    LongitudinalForensicsResponse,
)

EXPLORATORY_DISCLOSURE = (
    "Observed pre/post and 7d/21d improvements reflect correlation within learner trajectories. "
    "Interrupted time-series (ITS) modeling runs ONLY when sample-size and residual checks pass; "
    "unrandomized single-learner gains are strictly labeled exploratory."
)


def _compute_assumption_gated_its(
    pre_scores: list[float], post_scores: list[float]
) -> InterruptedTimeSeriesOut:
    """Evaluate statistical assumptions before running segmented OLS ITS regression."""
    n_pre = len(pre_scores)
    n_post = len(post_scores)
    unmet: list[str] = []

    if n_pre < 5:
        unmet.append(f"Need >= 5 pre-intervention observations (observed {n_pre}).")
    if n_post < 5:
        unmet.append(f"Need >= 5 post-intervention observations (observed {n_post}).")

    all_y = np.asarray(pre_scores + post_scores, dtype=float)
    if len(all_y) >= 4 and float(np.std(all_y)) < 1e-6:
        unmet.append("Zero outcome variance across observations; segmented regression is degenerate.")

    if unmet:
        return InterruptedTimeSeriesOut(
            its_gate_passed=False,
            pre_observations=n_pre,
            post_observations=n_post,
            unmet_assumptions=unmet,
            level_change_estimate=None,
            slope_change_estimate=None,
            p_value_exploratory=None,
            causal_claim_permitted=False,
            interpretation=(
                "ITS statistical assumptions are not met yet; displaying descriptive pre/post "
                "trajectories only (exploratory, non-causal)."
            ),
        )

    # Segmented linear model: y_t = b0 + b1*t + b2*intervention_t + b3*(t - t0)*intervention_t
    n_total = n_pre + n_post
    t_vec = np.arange(n_total, dtype=float)
    interv = np.concatenate([np.zeros(n_pre), np.ones(n_post)])
    time_after = np.concatenate([np.zeros(n_pre), np.arange(n_post, dtype=float)])
    design = np.column_stack([np.ones(n_total), t_vec, interv, time_after])

    beta, _, _, _ = np.linalg.lstsq(design, all_y, rcond=None)
    y_hat = design @ beta
    resid = all_y - y_hat

    # Durbin-Watson autocorrelation diagnostic check (flag extreme serial correlation)
    dw_num = float(np.sum(np.diff(resid) ** 2))
    dw_den = float(np.sum(resid ** 2))
    dw = dw_num / max(dw_den, 1e-8)
    if dw < 1.0 or dw > 3.0:
        unmet.append(f"Residual autocorrelation outside [1.0, 3.0] (Durbin-Watson={dw:.2f}).")

    df_resid = max(1, n_total - 4)
    sigma2 = float(np.sum(resid ** 2) / df_resid)
    xtx_inv = np.linalg.pinv(design.T @ design)
    se_level = float(np.sqrt(max(sigma2 * xtx_inv[2, 2], 1e-8)))
    t_stat = float(beta[2] / se_level)
    p_val = float(2.0 * stats.t.sf(abs(t_stat), df=df_resid))

    gate_ok = len(unmet) == 0
    return InterruptedTimeSeriesOut(
        its_gate_passed=gate_ok,
        pre_observations=n_pre,
        post_observations=n_post,
        unmet_assumptions=unmet,
        level_change_estimate=round(float(beta[2]), 4),
        slope_change_estimate=round(float(beta[3]), 4),
        p_value_exploratory=round(p_val, 4),
        causal_claim_permitted=False,
        interpretation=(
            f"Segmented ITS level change={beta[2]:+.3f}, slope change={beta[3]:+.3f} "
            f"(exploratory p={p_val:.3f}). Without randomized control confounding checks, "
            "this remains an associative trend rather than causal proof."
        ),
    )


async def get_longitudinal_forensics(
    db: AsyncSession, user_id: UUID
) -> LongitudinalForensicsResponse:
    """Aggregate intervention trajectories (baseline -> post -> 7d -> 21d) and gated ITS."""
    concepts = {c.id: c.name for c in (await db.execute(select(Concept))).scalars().all()}
    interventions = (
        await db.execute(
            select(LearningIntervention)
            .where(LearningIntervention.user_id == user_id)
            .order_by(LearningIntervention.created_at)
        )
    ).scalars().all()
    schedules_by_interv = {
        s.intervention_id: s
        for s in (
            await db.execute(
                select(RetentionSchedule).where(RetentionSchedule.user_id == user_id)
            )
        )
        .scalars()
        .all()
        if s.intervention_id is not None
    }

    rows: list[ForensicsInterventionRowOut] = []
    baselines: list[float] = []
    imms: list[float] = []
    r7s: list[float] = []
    r21s: list[float] = []

    for iv in interventions:
        sched = schedules_by_interv.get(iv.id)
        baselines.append(iv.baseline_mastery)
        if iv.immediate_post_score is not None:
            imms.append(iv.immediate_post_score)
        if sched and sched.retention_7d_score is not None:
            r7s.append(sched.retention_7d_score)
        if sched and sched.retention_21d_score is not None:
            r21s.append(sched.retention_21d_score)

        rows.append(
            ForensicsInterventionRowOut(
                intervention_id=iv.id,
                concept_name=concepts.get(iv.concept_id, "Concept"),
                intervention_arm=iv.intervention_arm,
                is_randomized_assignment=iv.is_randomized_assignment,
                baseline_mastery=round(iv.baseline_mastery, 4),
                immediate_post_score=iv.immediate_post_score,
                retention_7d_score=sched.retention_7d_score if sched else None,
                retention_21d_score=sched.retention_21d_score if sched else None,
                created_at=iv.created_at,
            )
        )

    # Split user's EvidenceEvent sequence around the first intervention timestamp for ITS gating
    events = (
        await db.execute(
            select(EvidenceEvent)
            .where(EvidenceEvent.user_id == user_id)
            .order_by(EvidenceEvent.created_at)
        )
    ).scalars().all()

    if interventions:
        cutoff = interventions[0].created_at
        pre_scores = [e.score for e in events if e.created_at < cutoff]
        post_scores = [e.score for e in events if e.created_at >= cutoff]
    else:
        pre_scores = [e.score for e in events]
        post_scores = []

    its = _compute_assumption_gated_its(pre_scores, post_scores)

    return LongitudinalForensicsResponse(
        total_interventions=len(rows),
        completed_7d_count=len(r7s),
        completed_21d_count=len(r21s),
        mean_baseline=round(sum(baselines) / len(baselines), 4) if baselines else None,
        mean_immediate_post=round(sum(imms) / len(imms), 4) if imms else None,
        mean_7d_retention=round(sum(r7s) / len(r7s), 4) if r7s else None,
        mean_21d_retention=round(sum(r21s) / len(r21s), 4) if r21s else None,
        trajectories=rows,
        its_analysis=its,
        exploratory_disclosure=EXPLORATORY_DISCLOSURE,
    )
