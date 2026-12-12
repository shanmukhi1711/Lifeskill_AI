"""Phase 3 end-to-end vertical slice & epistemic invariant tests."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assessment import AssessmentItem, EvidenceEvent
from app.models.knowledge_graph import Concept
from app.services.diagnostic_service import grade_item_response
from app.services.epistemic_engine import recompute_concept_state


async def _register(client: AsyncClient, email: str, name: str) -> str:
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "display_name": name},
    )
    assert res.status_code == 201
    return res.json()["access_token"]


def test_multiformat_grader_and_ast_sandbox_safety() -> None:
    # Code AST grader accepts pure function and blocks imports
    code_item = AssessmentItem(
        id=uuid4(),
        concept_id=uuid4(),
        item_format="code",
        prompt_md="clamp",
        options_json={},
        answer_key_json={"tests": [{"input": [-0.2], "expected": 0.0}, {"input": [1.5], "expected": 1.0}]},
        misconception_distractors_json={},
    )
    ok, score, _, _ = grade_item_response(
        code_item,
        {"code": "def clamp_prob(x):\n    return max(0.0, min(1.0, x))\n"},
    )
    assert ok is True and score == 1.0

    blocked, b_score, _, b_tag = grade_item_response(
        code_item,
        {"code": "import os\ndef hack(x):\n    return os.getcwd()\n"},
    )
    assert blocked is False and b_score == 0.0 and b_tag == "disallowed_construct"

    # SQL grader rejects DROP and validates window clauses
    sql_item = AssessmentItem(
        id=uuid4(),
        concept_id=uuid4(),
        item_format="sql",
        prompt_md="window",
        options_json={},
        answer_key_json={"required_tokens": ["SUM(", "OVER", "PARTITION BY", "ORDER BY"]},
        misconception_distractors_json={},
    )
    sql_ok, _, _, _ = grade_item_response(
        sql_item,
        {"sql": "SELECT user_id, SUM(score) OVER (PARTITION BY user_id ORDER BY created_at) FROM evidence_events"},
    )
    assert sql_ok is True
    sql_bad, _, _, sql_tag = grade_item_response(
        sql_item, {"sql": "DROP TABLE evidence_events;"}
    )
    assert sql_bad is False and sql_tag == "mutating_sql"


def test_epistemic_never_verified_from_one_item_and_fragility_corroboration() -> None:
    item = AssessmentItem(
        id=uuid4(),
        concept_id=uuid4(),
        item_format="mcq",
        prompt_md="q",
        options_json=[],
        answer_key_json={"correct_id": "a"},
        misconception_distractors_json={"b": "bad_model"},
        difficulty_b=0.2,
        median_latency_ms=40000,
    )
    now = datetime.now(UTC)
    ev1 = EvidenceEvent(
        id=uuid4(),
        user_id=uuid4(),
        session_id=uuid4(),
        item_id=item.id,
        concept_id=item.concept_id,
        is_correct=True,
        score=1.0,
        response_latency_ms=35000,
        self_confidence=0.85,
        selected_distractor_tag=None,
        execution_provenance="declarative_grader",
        question_selection_reason={},
        created_at=now,
    )
    res_one = recompute_concept_state(prior_mastery=0.65, events_with_items=[(ev1, item)], now=now)
    assert res_one.mastery_prob <= 0.75
    assert res_one.epistemic_uncertainty > 0.55
    assert res_one.knowledge_state == "Uncertain / Unassessed"

    # 1 overconfident misconception does NOT immediately trigger Fragile Mastery (corroboration gate)
    ev_err1 = EvidenceEvent(
        id=uuid4(),
        user_id=ev1.user_id,
        session_id=ev1.session_id,
        item_id=item.id,
        concept_id=item.concept_id,
        is_correct=False,
        score=0.0,
        response_latency_ms=15000,
        self_confidence=0.95,
        selected_distractor_tag="bad_model",
        execution_provenance="declarative_grader",
        question_selection_reason={},
        created_at=now,
    )
    res_single_err = recompute_concept_state(
        prior_mastery=0.4, events_with_items=[(ev_err1, item)], now=now
    )
    assert res_single_err.corroborated_fragile_count == 1
    assert res_single_err.knowledge_state != "Fragile Mastery (High Risk)"

    # 2 corroborating overconfident errors DO trigger Fragile Mastery (High Risk)
    ev_err2 = EvidenceEvent(
        id=uuid4(),
        user_id=ev1.user_id,
        session_id=ev1.session_id,
        item_id=item.id,
        concept_id=item.concept_id,
        is_correct=False,
        score=0.0,
        response_latency_ms=12000,
        self_confidence=0.95,
        selected_distractor_tag="bad_model",
        execution_provenance="declarative_grader",
        question_selection_reason={},
        created_at=now,
    )
    res_corroborated = recompute_concept_state(
        prior_mastery=0.4, events_with_items=[(ev_err1, item), (ev_err2, item)], now=now
    )
    assert res_corroborated.corroborated_fragile_count >= 2
    assert res_corroborated.fragile_risk_score >= 0.60
    assert res_corroborated.knowledge_state == "Fragile Mastery (High Risk)"


@pytest.mark.asyncio
async def test_full_phase3_vertical_slice_end_to_end(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    token_a = await _register(client, "vertical_a@lifeskill.ai", "Vertical A")
    token_b = await _register(client, "vertical_b@lifeskill.ai", "Vertical B")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # 1. Guided Onboarding with high self-report still preserves epistemic uncertainty >= 0.72
    onb = await client.post(
        "/api/v1/onboarding",
        headers=headers_a,
        json={
            "target_role_slug": "ml-engineer",
            "experience_level": "advanced",
            "weekly_minutes_budget": 420,
            "domain_assessments": [
                {"domain_slug": "ml-fund", "confidence_level": 1.0},
                {"domain_slug": "prob-stats", "confidence_level": 0.9},
            ],
        },
    )
    assert onb.status_code == 200
    onb_data = onb.json()
    assert onb_data["initialized_concepts_count"] == 70
    assert len(onb_data["diagnostic_plan"]) == 10
    for prior in onb_data["priors_preview"]:
        assert 0.20 <= prior["prior_mastery"] <= 0.65
        assert prior["epistemic_uncertainty"] >= 0.72
        assert prior["knowledge_state"] == "Uncertain / Unassessed"

    # GET onboarding persists state
    onb_get = await client.get("/api/v1/onboarding", headers=headers_a)
    assert onb_get.status_code == 200
    assert onb_get.json()["target_role_slug"] == "ml-engineer"

    # 2. Start Adaptive Diagnostic session
    sess_res = await client.post(
        "/api/v1/diagnose/sessions",
        headers=headers_a,
        json={"session_kind": "adaptive_diagnose"},
    )
    assert sess_res.status_code == 201
    sess = sess_res.json()
    session_id = sess["session_id"]
    item = sess["current_item"]
    assert item is not None
    assert sess["explainability"] is not None

    # Tenant isolation: User B cannot read or submit to User A's session
    b_read = await client.get(f"/api/v1/diagnose/sessions/{session_id}", headers=headers_b)
    assert b_read.status_code == 404

    # 3. Submit answer for selected item (fetch answer key from test DB to simulate real answer)
    db_item = await db_session.get(AssessmentItem, uuid4() if not item["item_id"] else __import__("uuid").UUID(item["item_id"]))
    assert db_item is not None
    payload_ans = (
        {"selected_id": db_item.answer_key_json["correct_id"]}
        if db_item.item_format in ("mcq", "debugging", "scenario")
        else {"selected_ids": db_item.answer_key_json.get("correct_ids", [])}
        if db_item.item_format == "multi_select"
        else {"value": db_item.answer_key_json.get("value", 0)}
        if db_item.item_format == "numerical"
        else {"sql": "SELECT user_id, SUM(score) OVER (PARTITION BY user_id ORDER BY created_at) FROM evidence_events"}
        if db_item.item_format == "sql"
        else {"code": "def clamp_prob(x):\n    return max(0.0, min(1.0, x))\n"}
    )

    sub = await client.post(
        f"/api/v1/diagnose/sessions/{session_id}/submit",
        headers=headers_a,
        json={
            "item_id": item["item_id"],
            "answer_payload": payload_ans,
            "self_confidence": 0.8,
            "response_latency_ms": 28000,
        },
    )
    assert sub.status_code == 200
    sub_data = sub.json()
    assert sub_data["uncertainty_reduction"] > 0
    assert sub_data["after_state"]["epistemic_uncertainty"] < sub_data["before_state"]["epistemic_uncertainty"]

    # 4. Overview Dashboard returns separated domain coverage & blast-radius heuristics
    ov = await client.get("/api/v1/overview", headers=headers_a)
    assert ov.status_code == 200
    ov_data = ov.json()
    assert ov_data["total_concepts"] == 70
    assert ov_data["assessed_concepts"] >= 1
    assert ov_data["evidence_events_count"] == 1
    assert len(ov_data["domain_coverage"]) == 9
    assert len(ov_data["top_blast_radius_gaps"]) > 0
    assert all(0.0 <= g["priority_score"] <= 1.0 for g in ov_data["top_blast_radius_gaps"])

    # 5. Concept Node Inspector returns upstream/downstream & evidence history
    c_row = (await db_session.execute(select(Concept).where(Concept.id == __import__("uuid").UUID(item["concept_id"])))).scalar_one()
    detail = await client.get(f"/api/v1/graph/concepts/{c_row.id}", headers=headers_a)
    assert detail.status_code == 200
    detail_data = detail.json()
    assert detail_data["concept_id"] == str(c_row.id)
    assert len(detail_data["evidence_history"]) == 1
