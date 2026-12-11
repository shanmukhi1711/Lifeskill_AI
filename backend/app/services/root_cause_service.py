"""Probabilistic Root-Cause Ranker (hypothesis-labeled) and 2-Question Diagnostic Probe."""

import math
from datetime import UTC, datetime
from uuid import UUID

import networkx as nx
from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assessment import AssessmentItem, DiagnosticSession, EvidenceEvent
from app.models.knowledge_graph import Concept, ConceptEdge, Domain
from app.models.learner_state import RootCauseHypothesis, UserConceptState
from app.schemas.diagnostic import ConceptEpistemicSnapshot, DiagnosticItemOut
from app.schemas.phase5 import (
    ProbeSessionResponse,
    ProbeSubmitRequest,
    ProbeSubmitResponse,
    RootCauseAnalysisResponse,
    RootCauseHypothesisOut,
)
from app.services.diagnostic_service import grade_item_response
from app.services.epistemic_engine import (
    compute_item_fragility_signal,
    recompute_concept_state,
)

EPISTEMIC_ROOT_CAUSE_DISCLOSURE = (
    "Probabilistic root-cause ranking uses observed learner evidence and verified prerequisite "
    "topology (not a causal Bayesian network). All ranked items are diagnostic hypotheses, never confirmed facts."
)

PROBE_DISCLOSURE = (
    "Targeted 2-question diagnostic probe: updates posterior evidence and hypothesis status, "
    "but does not constitute conclusive causal proof."
)


async def _load_verified_dag(
    db: AsyncSession, user_id: UUID
) -> tuple[nx.DiGraph, dict[UUID, Concept], dict[UUID, Domain], dict[UUID, UserConceptState]]:
    domains = {d.id: d for d in (await db.execute(select(Domain))).scalars().all()}
    concepts = {
        c.id: c
        for c in (
            await db.execute(
                select(Concept).where(
                    or_(Concept.user_id.is_(None), Concept.user_id == user_id),
                    Concept.review_status.in_(["curated_verified", "accepted", "edited"]),
                )
            )
        )
        .scalars()
        .all()
    }
    edges = (
        await db.execute(
            select(ConceptEdge).where(
                or_(ConceptEdge.user_id.is_(None), ConceptEdge.user_id == user_id),
                ConceptEdge.review_status.in_(["curated_verified", "accepted", "edited"]),
                ConceptEdge.edge_kind.in_(["expert_prerequisite", "transfer_link"]),
            )
        )
    ).scalars().all()

    dag = nx.DiGraph()
    for cid in concepts:
        dag.add_node(cid)
    for edge in edges:
        if edge.source_concept_id in concepts and edge.target_concept_id in concepts:
            # Cost in log-space for exact maximum-product attenuated path influence
            attenuated = max(0.05, min(0.95, 0.75 * edge.weight))
            dag.add_edge(
                edge.source_concept_id,
                edge.target_concept_id,
                weight=edge.weight,
                cost=-math.log(attenuated),
            )

    states = {
        s.concept_id: s
        for s in (
            await db.execute(select(UserConceptState).where(UserConceptState.user_id == user_id))
        )
        .scalars()
        .all()
    }
    return dag, concepts, domains, states


async def diagnose_root_cause_hypotheses(
    db: AsyncSession,
    user_id: UUID,
    target_concept_id: UUID,
    top_k: int = 3,
) -> RootCauseAnalysisResponse:
    """Rank prerequisite ancestor deficiency hypotheses using observed evidence and topology."""
    dag, concepts, domains, states = await _load_verified_dag(db, user_id)
    target = concepts.get(target_concept_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found.")

    target_state = states.get(target_concept_id)
    ancestors = list(nx.ancestors(dag, target_concept_id))

    scored: list[dict] = []
    for anc_id in ancestors:
        anc = concepts[anc_id]
        st = states.get(anc_id)
        p_u = st.mastery_prob if st else 0.35
        u_u = st.epistemic_uncertainty if st else 1.0
        f_u = st.fragile_risk_score if st else 0.0
        k_state = st.knowledge_state if st else "Uncertain / Unassessed"

        d_u = max(0.0, min(1.0, (1.0 - p_u) * (0.5 + 0.5 * u_u) + 0.35 * f_u))
        try:
            min_cost = nx.shortest_path_length(dag, source=anc_id, target=target_concept_id, weight="cost")
            t_influence = math.exp(-min_cost)
        except nx.NetworkXNoPath:
            t_influence = 0.0

        raw_score = d_u * t_influence
        if raw_score <= 0.0:
            continue
        scored.append(
            {
                "anc_id": anc_id,
                "anc": anc,
                "domain_name": domains[anc.domain_id].name,
                "deficiency": round(d_u, 4),
                "influence": round(t_influence, 4),
                "raw": raw_score,
                "mastery": round(p_u, 4),
                "u_epi": round(u_u, 4),
                "fragile": round(f_u, 4),
                "k_state": k_state,
            }
        )

    scored.sort(key=lambda x: x["raw"], reverse=True)
    denom = sum(item["raw"] for item in scored) + 1e-8

    # Load existing hypotheses for target concept to preserve probe statuses if already challenged
    existing_rows = {
        h.candidate_ancestor_id: h
        for h in (
            await db.execute(
                select(RootCauseHypothesis).where(
                    RootCauseHypothesis.user_id == user_id,
                    RootCauseHypothesis.target_concept_id == target_concept_id,
                )
            )
        )
        .scalars()
        .all()
    }

    hypotheses_out: list[RootCauseHypothesisOut] = []
    for idx, entry in enumerate(scored[:top_k], start=1):
        posterior = round(min(1.0, entry["raw"] / denom), 4)
        rationale = (
            f"Hypothesis: '{entry['anc'].name}' has P(L)={int(entry['mastery']*100)}%, "
            f"U_epi={int(entry['u_epi']*100)}%, fragile={int(entry['fragile']*100)}% "
            f"with topological path weight {entry['influence']:.2f} toward '{target.name}'."
        )
        ev_summary = {
            "deficiency_prior": entry["deficiency"],
            "topological_influence": entry["influence"],
            "mastery_prob": entry["mastery"],
            "epistemic_uncertainty": entry["u_epi"],
            "fragile_risk_score": entry["fragile"],
            "rationale": rationale,
        }

        row = existing_rows.get(entry["anc_id"])
        if row is None:
            row = RootCauseHypothesis(
                user_id=user_id,
                target_concept_id=target_concept_id,
                candidate_ancestor_id=entry["anc_id"],
                rank_order=idx,
                posterior_score=posterior,
                evidence_summary=ev_summary,
                status="hypothesis",
            )
            db.add(row)
        else:
            row.rank_order = idx
            row.posterior_score = posterior
            row.evidence_summary = {**(row.evidence_summary or {}), **ev_summary}
        await db.flush()

        hypotheses_out.append(
            RootCauseHypothesisOut(
                hypothesis_id=row.id,
                target_concept_id=target_concept_id,
                target_concept_name=target.name,
                candidate_ancestor_id=entry["anc_id"],
                candidate_ancestor_name=entry["anc"].name,
                domain_name=entry["domain_name"],
                rank_order=idx,
                posterior_score=posterior,
                deficiency_prior=entry["deficiency"],
                topological_influence=entry["influence"],
                ancestor_mastery=entry["mastery"],
                ancestor_epistemic_uncertainty=entry["u_epi"],
                ancestor_fragile_risk=entry["fragile"],
                ancestor_knowledge_state=entry["k_state"],
                status=row.status,
                rationale=rationale,
                evidence_summary=row.evidence_summary or {},
            )
        )

    return RootCauseAnalysisResponse(
        target_concept_id=target_concept_id,
        target_concept_name=target.name,
        target_mastery=target_state.mastery_prob if target_state else 0.35,
        target_epistemic_uncertainty=target_state.epistemic_uncertainty if target_state else 1.0,
        target_fragile_risk=target_state.fragile_risk_score if target_state else 0.0,
        hypotheses=hypotheses_out,
        epistemic_disclosure=EPISTEMIC_ROOT_CAUSE_DISCLOSURE,
    )


async def _pick_probe_item(
    db: AsyncSession,
    user_id: UUID,
    session_id: UUID,
    ancestor_id: UUID,
) -> DiagnosticItemOut | None:
    """Select an unattempted item in this 2-question probe targeting ancestor_id (or nearest neighbor)."""
    domains = {d.id: d for d in (await db.execute(select(Domain))).scalars().all()}
    concepts = {c.id: c for c in (await db.execute(select(Concept))).scalars().all()}
    used_ids = {
        row[0]
        for row in (
            await db.execute(
                select(EvidenceEvent.item_id).where(
                    EvidenceEvent.session_id == session_id,
                    EvidenceEvent.user_id == user_id,
                )
            )
        ).all()
    }

    direct_items = (
        await db.execute(
            select(AssessmentItem).where(
                AssessmentItem.concept_id == ancestor_id,
                AssessmentItem.is_active.is_(True),
            )
        )
    ).scalars().all()
    available = [i for i in direct_items if i.id not in used_ids]

    if not available:
        # Fallback to direct prerequisite/child concept items if only 1 item existed directly
        edges = (
            await db.execute(
                select(ConceptEdge).where(
                    or_(
                        ConceptEdge.target_concept_id == ancestor_id,
                        ConceptEdge.source_concept_id == ancestor_id,
                    )
                )
            )
        ).scalars().all()
        neighbor_ids = [
            e.source_concept_id if e.target_concept_id == ancestor_id else e.target_concept_id
            for e in edges
        ]
        if neighbor_ids:
            neigh_items = (
                await db.execute(
                    select(AssessmentItem).where(
                        AssessmentItem.concept_id.in_(neighbor_ids),
                        AssessmentItem.is_active.is_(True),
                    )
                )
            ).scalars().all()
            available = [i for i in neigh_items if i.id not in used_ids]

    if not available:
        all_items = (
            await db.execute(select(AssessmentItem).where(AssessmentItem.is_active.is_(True)))
        ).scalars().all()
        available = [i for i in all_items if i.id not in used_ids]

    if not available:
        return None

    chosen = available[0]
    c = concepts[chosen.concept_id]
    return DiagnosticItemOut(
        item_id=chosen.id,
        concept_id=c.id,
        concept_name=c.name,
        domain_name=domains[c.domain_id].name,
        item_format=chosen.item_format,
        prompt_md=chosen.prompt_md,
        options_json=chosen.options_json,
        difficulty_b=chosen.difficulty_b,
        median_latency_ms=chosen.median_latency_ms,
    )


async def start_root_cause_probe(
    db: AsyncSession,
    user_id: UUID,
    hypothesis_id: UUID,
) -> ProbeSessionResponse:
    """Start a targeted 2-question diagnostic probe to challenge a root-cause hypothesis."""
    hyp = (
        await db.execute(
            select(RootCauseHypothesis).where(
                RootCauseHypothesis.id == hypothesis_id,
                RootCauseHypothesis.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if hyp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hypothesis not found.")

    ancestor = await db.get(Concept, hyp.candidate_ancestor_id)
    target = await db.get(Concept, hyp.target_concept_id)
    if ancestor is None or target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found.")

    hyp.status = "probe_in_progress"
    session = DiagnosticSession(
        user_id=user_id,
        session_kind="root_cause_probe",
        target_concept_id=hyp.candidate_ancestor_id,
        model_version="bkt_wilson_probe_0.5.0",
    )
    db.add(session)
    await db.flush()

    first_item = await _pick_probe_item(db, user_id, session.id, hyp.candidate_ancestor_id)
    return ProbeSessionResponse(
        session_id=session.id,
        hypothesis_id=hyp.id,
        candidate_ancestor_id=ancestor.id,
        candidate_ancestor_name=ancestor.name,
        target_concept_name=target.name,
        questions_total=2,
        questions_answered=0,
        current_item=first_item,
        hypothesis_status=hyp.status,
        probe_disclosure=PROBE_DISCLOSURE,
    )


async def submit_probe_answer(
    db: AsyncSession,
    user_id: UUID,
    hypothesis_id: UUID,
    session_id: UUID,
    payload: ProbeSubmitRequest,
) -> ProbeSubmitResponse:
    """Record one step of the 2-question probe and update hypothesis posterior & status."""
    hyp = (
        await db.execute(
            select(RootCauseHypothesis).where(
                RootCauseHypothesis.id == hypothesis_id,
                RootCauseHypothesis.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if hyp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hypothesis not found.")

    session = (
        await db.execute(
            select(DiagnosticSession).where(
                DiagnosticSession.id == session_id,
                DiagnosticSession.user_id == user_id,
                DiagnosticSession.session_kind == "root_cause_probe",
            )
        )
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Probe session not found.")

    item = await db.get(AssessmentItem, payload.item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment item not found.")

    concept = await db.get(Concept, item.concept_id)
    assert concept is not None

    state_row = (
        await db.execute(
            select(UserConceptState).where(
                UserConceptState.user_id == user_id,
                UserConceptState.concept_id == concept.id,
            )
        )
    ).scalar_one_or_none()

    prior_mastery = state_row.mastery_prob if state_row else 0.35
    before_snap = ConceptEpistemicSnapshot(
        concept_id=concept.id,
        concept_name=concept.name,
        mastery_prob=prior_mastery,
        epistemic_uncertainty=state_row.epistemic_uncertainty if state_row else 1.0,
        ci_lower=state_row.ci_lower if state_row else 0.0,
        ci_upper=state_row.ci_upper if state_row else 1.0,
        fragile_risk_score=state_row.fragile_risk_score if state_row else 0.0,
        corroborated_fragile_count=state_row.corroborated_fragile_count if state_row else 0,
        knowledge_state=state_row.knowledge_state if state_row else "Uncertain / Unassessed",
        n_effective=0.0,
    )

    is_correct, score, feedback, distractor_tag = grade_item_response(item, payload.answer_payload)
    _, frag_breakdown = compute_item_fragility_signal(
        score=score,
        self_confidence=payload.self_confidence,
        response_latency_ms=payload.response_latency_ms,
        median_latency_ms=item.median_latency_ms,
        latency_iqr_log=item.latency_iqr_log,
        difficulty_b=item.difficulty_b,
        selected_distractor_tag=distractor_tag,
    )

    now = datetime.now(UTC)
    ev = EvidenceEvent(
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
        question_selection_reason={"session_kind": "root_cause_probe", "hypothesis_id": str(hyp.id)},
        created_at=now,
    )
    db.add(ev)
    await db.flush()

    history_rows = (
        await db.execute(
            select(EvidenceEvent, AssessmentItem)
            .join(AssessmentItem, AssessmentItem.id == EvidenceEvent.item_id)
            .where(EvidenceEvent.user_id == user_id, EvidenceEvent.concept_id == concept.id)
            .order_by(EvidenceEvent.created_at)
        )
    ).all()

    updated = recompute_concept_state(
        prior_mastery=0.35 if state_row is None else min(0.65, max(0.20, prior_mastery)),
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
            model_version="0.5.0",
        )
        db.add(state_row)
    else:
        state_row.mastery_prob = updated.mastery_prob
        state_row.epistemic_uncertainty = updated.epistemic_uncertainty
        state_row.aleatoric_uncertainty = updated.aleatoric_uncertainty
        state_row.ci_lower = updated.ci_lower
        state_row.ci_upper = updated.ci_upper
        state_row.fragile_risk_score = updated.fragile_risk_score
        state_row.corroborated_fragile_count = updated.corroborated_fragile_count
        state_row.knowledge_state = updated.knowledge_state
        state_row.stability_days = updated.stability_days
        state_row.last_evidence_at = updated.last_evidence_at
    await db.flush()

    # Check how many questions answered in this probe session
    probe_events = (
        await db.execute(
            select(EvidenceEvent).where(
                EvidenceEvent.session_id == session.id,
                EvidenceEvent.user_id == user_id,
            )
        )
    ).scalars().all()
    q_answered = len(probe_events)

    next_item: DiagnosticItemOut | None = None
    probe_summary: str | None = None
    if q_answered < 2:
        next_item = await _pick_probe_item(db, user_id, session.id, hyp.candidate_ancestor_id)
    else:
        session.completed_at = now
        correct_in_probe = sum(1 for e in probe_events if e.is_correct)
        anc_state = (
            await db.execute(
                select(UserConceptState).where(
                    UserConceptState.user_id == user_id,
                    UserConceptState.concept_id == hyp.candidate_ancestor_id,
                )
            )
        ).scalar_one_or_none()
        anc_p = anc_state.mastery_prob if anc_state else updated.mastery_prob
        anc_frag = anc_state.fragile_risk_score if anc_state else updated.fragile_risk_score

        if correct_in_probe == 2 and anc_p >= 0.65 and anc_frag < 0.50:
            hyp.status = "refuted_by_probe"
            hyp.posterior_score = round(max(0.05, hyp.posterior_score * 0.35), 4)
            probe_summary = (
                f"2/2 probe items passed with calibrated confidence (P(L)={int(anc_p*100)}%). "
                "Root-cause hypothesis weakened / refuted by probe."
            )
        elif correct_in_probe == 0 or anc_p < 0.60 or anc_frag >= 0.55:
            hyp.status = "supported_by_probe"
            hyp.posterior_score = round(min(0.98, hyp.posterior_score * 1.25 + 0.12), 4)
            probe_summary = (
                f"Probe observed {correct_in_probe}/2 correct (P(L)={int(anc_p*100)}%, "
                f"fragile={int(anc_frag*100)}%). Evidence supports this prerequisite gap hypothesis."
            )
        else:
            hyp.status = "hypothesis"
            probe_summary = (
                f"Probe yielded mixed evidence ({correct_in_probe}/2 correct); hypothesis remains inconclusive."
            )
        hyp.evidence_summary = {
            **(hyp.evidence_summary or {}),
            "probe_questions_answered": q_answered,
            "probe_correct_count": correct_in_probe,
            "probe_summary": probe_summary,
        }
    await db.flush()

    after_snap = ConceptEpistemicSnapshot(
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
    )

    return ProbeSubmitResponse(
        hypothesis_id=hyp.id,
        hypothesis_status=hyp.status,
        posterior_score_after=hyp.posterior_score,
        questions_answered=q_answered,
        questions_total=2,
        is_correct=is_correct,
        score=score,
        feedback_summary=feedback,
        selected_distractor_tag=distractor_tag,
        before_state=before_snap,
        after_state=after_snap,
        fragility_breakdown=frag_breakdown,
        next_item=next_item,
        probe_summary=probe_summary,
        probe_disclosure=PROBE_DISCLOSURE,
    )
