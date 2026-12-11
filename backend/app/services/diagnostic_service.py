"""Adaptive Diagnostic Engine: item selection with explainability, grading, and BKT/Wilson updates."""

import ast
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assessment import AssessmentItem, DiagnosticSession, EvidenceEvent
from app.models.knowledge_graph import (
    Concept,
    ConceptEdge,
    Domain,
    RoleConceptRequirement,
)
from app.models.learner_state import UserConceptState
from app.models.user import UserGoal
from app.schemas.diagnostic import (
    ConceptEpistemicSnapshot,
    DiagnosticItemOut,
    DiagnosticSessionStateResponse,
    SelectionExplainability,
    StartSessionRequest,
    SubmitAnswerRequest,
    SubmitAnswerResponse,
)
from app.services.epistemic_engine import (
    compute_item_fragility_signal,
    recompute_concept_state,
)

SAFE_BUILTINS = {
    "min": min,
    "max": max,
    "len": len,
    "range": range,
    "enumerate": enumerate,
    "dict": dict,
    "list": list,
    "tuple": tuple,
    "abs": abs,
    "float": float,
    "int": int,
    "sum": sum,
}

FORBIDDEN_AST_NODES = (
    ast.Import,
    ast.ImportFrom,
    ast.While,
    ast.With,
    ast.AsyncWith,
    ast.Try,
    ast.Raise,
    ast.Delete,
    ast.Global,
    ast.Nonlocal,
    ast.ClassDef,
)


def _grade_code_pure_ast(code_text: str, answer_key: dict[str, Any]) -> tuple[bool, float, str, str | None]:
    """Validate pure single-function Python code via strict AST allowlist (non-container Phase 3)."""
    if not code_text or len(code_text) > 4000:
        return False, 0.0, "Submitted code is empty or exceeds 4KB limit.", "empty_or_oversized"
    try:
        tree = ast.parse(code_text)
    except SyntaxError as exc:
        return False, 0.0, f"Python syntax error: {exc.msg}.", "syntax_error"

    for node in ast.walk(tree):
        if isinstance(node, FORBIDDEN_AST_NODES):
            return False, 0.0, "Unsupported construct in Phase 3 pure-function grader.", "disallowed_construct"
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            return False, 0.0, "Private attribute access is not permitted.", "disallowed_dunder"
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            return False, 0.0, "Dunder identifier access is not permitted.", "disallowed_dunder"

    fn_defs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    if len(fn_defs) != 1:
        return False, 0.0, "Define exactly one solution function matching the prompt.", "missing_function"

    fn_name = fn_defs[0].name
    local_ns: dict[str, Any] = {}
    try:
        compiled = compile(tree, filename="<phase3_declarative>", mode="exec")
        exec(compiled, {"__builtins__": SAFE_BUILTINS}, local_ns)  # noqa: S102
        fn = local_ns[fn_name]
        tests = answer_key.get("tests", [])
        passed = 0
        for case in tests:
            result = fn(*case["input"])
            expected = case["expected"]
            if isinstance(expected, list) and isinstance(result, tuple):
                result_norm: Any = list(result)
            else:
                result_norm = result
            if result_norm == expected:
                passed += 1
        if not tests:
            return False, 0.0, "No test cases configured for item.", None
        ratio = passed / len(tests)
        if ratio == 1.0:
            return True, 1.0, f"Passed all {len(tests)} pure-function test cases.", None
        return False, round(ratio, 3), f"Passed {passed}/{len(tests)} test cases.", "partial_or_wrong_output"
    except Exception as exc:
        return False, 0.0, f"Execution error: {type(exc).__name__}: {exc}", "runtime_error"


def grade_item_response(
    item: AssessmentItem,
    answer_payload: dict[str, Any],
) -> tuple[bool, float, str, str | None]:
    """Grade any of the 7 supported assessment formats."""
    fmt = item.item_format
    key = item.answer_key_json
    distractors = item.misconception_distractors_json or {}

    if fmt in ("mcq", "debugging", "scenario"):
        selected = str(answer_payload.get("selected_id", "")).strip()
        correct = str(key.get("correct_id", "")).strip()
        if not selected:
            return False, 0.0, "No option was selected.", None
        if selected == correct:
            return True, 1.0, "Correct reasoning verified.", None
        tag = distractors.get(selected)
        return False, 0.0, f"Incorrect option '{selected}'.", str(tag) if tag else None

    if fmt == "multi_select":
        selected_set = {str(x) for x in answer_payload.get("selected_ids", [])}
        correct_set = {str(x) for x in key.get("correct_ids", [])}
        if not selected_set:
            return False, 0.0, "No options selected.", None
        if selected_set == correct_set:
            return True, 1.0, "All correct choices selected with zero false positives.", None
        wrong_picked = selected_set - correct_set
        tag = next((str(distractors[w]) for w in wrong_picked if w in distractors), None)
        tp = len(selected_set & correct_set)
        fp = len(wrong_picked)
        partial = max(0.0, (tp - 0.5 * fp) / max(len(correct_set), 1))
        return False, round(min(0.85, partial), 3), "Partial selection mismatch.", tag

    if fmt == "numerical":
        raw_val = answer_payload.get("value")
        try:
            num = float(raw_val)
        except (TypeError, ValueError):
            return False, 0.0, "Invalid numerical value provided.", "non_numeric"
        target = float(key.get("value", 0.0))
        tol = float((item.options_json or {}).get("tolerance", 0.02))
        if abs(num - target) <= tol:
            return True, 1.0, f"Within tolerance ({target} +/- {tol}).", None
        for tag, bad_val in distractors.items():
            if isinstance(bad_val, (int, float)) and abs(num - float(bad_val)) <= tol:
                return False, 0.0, f"Value {num} matches misconception pattern ({tag}).", str(tag)
        return False, 0.0, f"Submitted {num}; expected {target} +/- {tol}.", None

    if fmt == "sql":
        sql_text = str(answer_payload.get("sql", "")).strip()
        upper = sql_text.upper()
        if any(bad in upper for bad in ("DROP ", "TRUNCATE ", "ALTER ", "DELETE ")):
            return False, 0.0, "Mutating SQL statements are disallowed.", "mutating_sql"
        required = [str(tok).upper() for tok in key.get("required_tokens", [])]
        missing = [tok for tok in required if tok not in upper]
        if not missing and "SELECT" in upper:
            return True, 1.0, "SQL structure contains all required analytical clauses.", None
        tag = "group_by_collapses_rows" if "GROUP BY" in upper and "OVER" in required and "OVER" not in upper else None
        score = round(max(0.0, (len(required) - len(missing)) / max(len(required), 1)) * 0.7, 3)
        return False, score, f"Missing SQL clause(s): {', '.join(missing) or 'SELECT'}.", tag

    if fmt == "code":
        return _grade_code_pure_ast(str(answer_payload.get("code", "")), key)

    return False, 0.0, f"Unsupported item format: {fmt}", None


async def _select_next_item(
    db: AsyncSession,
    user_id: UUID,
    session: DiagnosticSession,
) -> tuple[DiagnosticItemOut | None, SelectionExplainability | None]:
    """Select the next adaptive item maximizing expected uncertainty reduction + role relevance."""
    domains = {d.id: d for d in (await db.execute(select(Domain))).scalars().all()}
    concepts = {
        c.id: c
        for c in (await db.execute(select(Concept).where(Concept.is_seed.is_(True)))).scalars().all()
    }
    edges = (await db.execute(select(ConceptEdge).where(ConceptEdge.user_id.is_(None)))).scalars().all()
    items = (
        await db.execute(select(AssessmentItem).where(AssessmentItem.is_active.is_(True)))
    ).scalars().all()
    if not items:
        return None, None

    # Exclude items already answered in this diagnostic session
    session_item_ids = {
        row[0]
        for row in (
            await db.execute(
                select(EvidenceEvent.item_id).where(
                    EvidenceEvent.session_id == session.id,
                    EvidenceEvent.user_id == user_id,
                )
            )
        ).all()
    }
    candidate_items = [i for i in items if i.id not in session_item_ids]
    if not candidate_items:
        candidate_items = list(items)

    states = {
        s.concept_id: s
        for s in (
            await db.execute(select(UserConceptState).where(UserConceptState.user_id == user_id))
        )
        .scalars()
        .all()
    }

    goal = (
        await db.execute(select(UserGoal).where(UserGoal.user_id == user_id))
    ).scalar_one_or_none()
    role_weights: dict[UUID, float] = {}
    if goal and goal.target_role_id:
        reqs = (
            await db.execute(
                select(RoleConceptRequirement).where(
                    RoleConceptRequirement.role_id == goal.target_role_id
                )
            )
        ).scalars().all()
        role_weights = {r.concept_id: r.importance_weight for r in reqs}

    parents_map: dict[UUID, list[UUID]] = {}
    for edge in edges:
        if edge.edge_kind == "expert_prerequisite":
            parents_map.setdefault(edge.target_concept_id, []).append(edge.source_concept_id)

    # Filter to target_concept_id if explicitly focused and unattempted items exist
    if session.target_concept_id:
        focused = [i for i in candidate_items if i.concept_id == session.target_concept_id]
        if focused:
            candidate_items = focused

    best_score = -1.0
    best_item: AssessmentItem | None = None
    best_explain: SelectionExplainability | None = None

    for item in candidate_items:
        concept = concepts.get(item.concept_id)
        if concept is None:
            continue
        state = states.get(concept.id)
        p_c = state.mastery_prob if state else 0.35
        u_c = state.epistemic_uncertainty if state else 1.0
        expected_u_red = round(min(0.45, u_c * 0.32), 4)
        role_rel = role_weights.get(concept.id, 0.35)

        parent_ids = parents_map.get(concept.id, [])
        if parent_ids:
            readiness = sum(
                states[pid].mastery_prob if pid in states else 0.35 for pid in parent_ids
            ) / len(parent_ids)
        else:
            readiness = 1.0

        # Information match bonus when item difficulty aligns with current mastery logit
        target_diff = (p_c - 0.5) * 2.0
        diff_fit = max(0.0, 1.0 - abs(item.difficulty_b - target_diff) / 3.0)

        acq_score = 0.40 * u_c + 0.30 * role_rel + 0.20 * readiness + 0.10 * diff_fit
        if acq_score > best_score:
            best_score = acq_score
            best_item = item
            domain_name = domains[concept.domain_id].name
            best_explain = SelectionExplainability(
                target_concept_id=concept.id,
                target_concept_name=concept.name,
                domain_name=domain_name,
                reason_summary=(
                    f"Selected to reduce {int(u_c * 100)}% epistemic uncertainty on '{concept.name}' "
                    f"({int(role_rel * 100)}% role relevance, {int(readiness * 100)}% prerequisite readiness)."
                ),
                current_mastery=round(p_c, 4),
                current_epistemic_uncertainty=round(u_c, 4),
                expected_uncertainty_reduction=expected_u_red,
                role_relevance=round(role_rel, 3),
                prerequisite_readiness=round(readiness, 3),
            )

    if best_item is None or best_explain is None:
        return None, None

    concept = concepts[best_item.concept_id]
    return (
        DiagnosticItemOut(
            item_id=best_item.id,
            concept_id=concept.id,
            concept_name=concept.name,
            domain_name=domains[concept.domain_id].name,
            item_format=best_item.item_format,
            prompt_md=best_item.prompt_md,
            options_json=best_item.options_json,
            difficulty_b=best_item.difficulty_b,
            median_latency_ms=best_item.median_latency_ms,
        ),
        best_explain,
    )


async def start_diagnostic_session(
    db: AsyncSession,
    user_id: UUID,
    payload: StartSessionRequest,
) -> DiagnosticSessionStateResponse:
    """Create a new diagnostic session and return the first adaptively selected item."""
    session = DiagnosticSession(
        user_id=user_id,
        session_kind=payload.session_kind,
        target_concept_id=payload.target_concept_id,
        model_version="bkt_wilson_0.3.0",
    )
    db.add(session)
    await db.flush()

    item_out, explain = await _select_next_item(db, user_id, session)
    return DiagnosticSessionStateResponse(
        session_id=session.id,
        session_kind=session.session_kind,
        model_version=session.model_version,
        answered_count=0,
        current_item=item_out,
        explainability=explain,
        epistemic_disclosure=(
            "Diagnostic updates separate mastery probability P(L), 95% Wilson epistemic uncertainty, "
            "and latency/confidence-calibrated fragile risk. One answer never yields Verified Mastery."
        ),
    )


async def get_diagnostic_session_state(
    db: AsyncSession,
    user_id: UUID,
    session_id: UUID,
) -> DiagnosticSessionStateResponse:
    """Fetch an existing diagnostic session strictly scoped to user_id."""
    session = (
        await db.execute(
            select(DiagnosticSession).where(
                DiagnosticSession.id == session_id,
                DiagnosticSession.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Diagnostic session not found.")

    answered_count = (
        await db.execute(
            select(func.count(EvidenceEvent.id)).where(
                EvidenceEvent.session_id == session.id,
                EvidenceEvent.user_id == user_id,
            )
        )
    ).scalar_one()

    item_out, explain = await _select_next_item(db, user_id, session)
    return DiagnosticSessionStateResponse(
        session_id=session.id,
        session_kind=session.session_kind,
        model_version=session.model_version,
        answered_count=int(answered_count or 0),
        current_item=item_out,
        explainability=explain,
        epistemic_disclosure=(
            "Diagnostic updates separate mastery probability P(L), 95% Wilson epistemic uncertainty, "
            "and latency/confidence-calibrated fragile risk."
        ),
    )


async def submit_diagnostic_answer(
    db: AsyncSession,
    user_id: UUID,
    session_id: UUID,
    payload: SubmitAnswerRequest,
) -> SubmitAnswerResponse:
    """Grade answer, persist EvidenceEvent, recompute epistemic state, and select next item."""
    session = (
        await db.execute(
            select(DiagnosticSession).where(
                DiagnosticSession.id == session_id,
                DiagnosticSession.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Diagnostic session not found.")

    item = await db.get(AssessmentItem, payload.item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment item not found.")

    concept = await db.get(Concept, item.concept_id)
    if concept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found.")

    # Snapshot before state
    state_row = (
        await db.execute(
            select(UserConceptState).where(
                UserConceptState.user_id == user_id,
                UserConceptState.concept_id == concept.id,
            )
        )
    ).scalar_one_or_none()

    prior_mastery = state_row.mastery_prob if state_row else 0.35
    before_snapshot = ConceptEpistemicSnapshot(
        concept_id=concept.id,
        concept_name=concept.name,
        mastery_prob=state_row.mastery_prob if state_row else 0.35,
        epistemic_uncertainty=state_row.epistemic_uncertainty if state_row else 1.0,
        ci_lower=state_row.ci_lower if state_row else 0.0,
        ci_upper=state_row.ci_upper if state_row else 1.0,
        fragile_risk_score=state_row.fragile_risk_score if state_row else 0.0,
        corroborated_fragile_count=state_row.corroborated_fragile_count if state_row else 0,
        knowledge_state=state_row.knowledge_state if state_row else "Uncertain / Unassessed",
        n_effective=0.0,
    )

    is_correct, score, feedback, distractor_tag = grade_item_response(item, payload.answer_payload)
    _, fragility_breakdown = compute_item_fragility_signal(
        score=score,
        self_confidence=payload.self_confidence,
        response_latency_ms=payload.response_latency_ms,
        median_latency_ms=item.median_latency_ms,
        latency_iqr_log=item.latency_iqr_log,
        difficulty_b=item.difficulty_b,
        selected_distractor_tag=distractor_tag,
    )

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
        question_selection_reason={"session_kind": session.session_kind},
        created_at=now,
    )
    db.add(event)
    await db.flush()

    # Load all historical evidence for this user + concept to recompute rigorously
    history_rows = (
        await db.execute(
            select(EvidenceEvent, AssessmentItem)
            .join(AssessmentItem, AssessmentItem.id == EvidenceEvent.item_id)
            .where(
                EvidenceEvent.user_id == user_id,
                EvidenceEvent.concept_id == concept.id,
            )
            .order_by(EvidenceEvent.created_at)
        )
    ).all()

    base_prior = 0.35 if state_row is None else min(0.65, max(0.20, state_row.mastery_prob if len(history_rows) <= 1 else 0.35))
    updated = recompute_concept_state(
        prior_mastery=base_prior,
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
            model_version="0.3.0",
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
        state_row.model_name = "bkt_wilson"
        state_row.model_version = "0.3.0"

    await db.flush()

    after_snapshot = ConceptEpistemicSnapshot(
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

    next_item, next_explain = await _select_next_item(db, user_id, session)

    return SubmitAnswerResponse(
        event_id=event.id,
        is_correct=is_correct,
        score=score,
        feedback_summary=feedback,
        selected_distractor_tag=distractor_tag,
        before_state=before_snapshot,
        after_state=after_snapshot,
        uncertainty_reduction=round(
            before_snapshot.epistemic_uncertainty - after_snapshot.epistemic_uncertainty,
            4,
        ),
        mastery_delta=round(after_snapshot.mastery_prob - prior_mastery, 4),
        fragility_breakdown=fragility_breakdown,
        next_item=next_item,
        next_explainability=next_explain,
        recorded_at=now,
    )
