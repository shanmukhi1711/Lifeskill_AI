"""Phase 5 Differentiating Intelligence tests: Root-Cause, 2-Q Probe, Career Gaps, and What-If Path."""

from datetime import date, timedelta
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assessment import AssessmentItem
from app.models.knowledge_graph import Concept


async def _register(client: AsyncClient, email: str, name: str) -> str:
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "display_name": name},
    )
    assert res.status_code == 201
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_root_cause_hypotheses_and_two_question_probe(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    token_a = await _register(client, "probe_a@lifeskill.ai", "Probe Learner")
    token_b = await _register(client, "probe_b@lifeskill.ai", "Other Learner")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    target = (
        await db_session.execute(
            select(Concept).where(Concept.slug == "backpropagation-autodiff")
        )
    ).scalar_one()

    rc_res = await client.get(f"/api/v1/root-cause/concepts/{target.id}", headers=headers_a)
    assert rc_res.status_code == 200
    rc = rc_res.json()
    assert "not a causal Bayesian network" in rc["epistemic_disclosure"]
    assert len(rc["hypotheses"]) >= 1
    assert all(h["status"] == "hypothesis" for h in rc["hypotheses"])
    assert sum(h["posterior_score"] for h in rc["hypotheses"]) <= 1.01

    hyp_id = rc["hypotheses"][0]["hypothesis_id"]

    # Cross-tenant isolation: User B cannot probe User A's hypothesis
    b_probe = await client.post(
        f"/api/v1/root-cause/hypotheses/{hyp_id}/probe", headers=headers_b
    )
    assert b_probe.status_code == 404

    # Start 2-question diagnostic probe for User A
    probe = await client.post(
        f"/api/v1/root-cause/hypotheses/{hyp_id}/probe", headers=headers_a
    )
    assert probe.status_code == 200
    p_data = probe.json()
    assert p_data["hypothesis_status"] == "probe_in_progress"
    assert p_data["questions_total"] == 2
    assert p_data["current_item"] is not None
    session_id = p_data["session_id"]

    # Submit 2 deliberately wrong overconfident answers -> supports gap hypothesis
    item1 = await db_session.get(AssessmentItem, UUID(p_data["current_item"]["item_id"]))
    assert item1 is not None
    wrong_payload_1 = (
        {"selected_id": "d"}
        if item1.item_format in ("mcq", "debugging", "scenario")
        else {"selected_ids": []}
        if item1.item_format == "multi_select"
        else {"value": -999.0}
        if item1.item_format == "numerical"
        else {"sql": "SELECT 1"}
        if item1.item_format == "sql"
        else {"code": "def f(x):\n    return -1\n"}
    )
    sub1 = await client.post(
        f"/api/v1/root-cause/hypotheses/{hyp_id}/probe/{session_id}/submit",
        headers=headers_a,
        json={
            "item_id": str(item1.id),
            "answer_payload": wrong_payload_1,
            "self_confidence": 0.95,
            "response_latency_ms": 14000,
        },
    )
    assert sub1.status_code == 200
    s1 = sub1.json()
    assert s1["questions_answered"] == 1
    assert s1["next_item"] is not None

    item2_id = UUID(s1["next_item"]["item_id"])
    item2 = await db_session.get(AssessmentItem, item2_id)
    assert item2 is not None
    wrong_payload_2 = (
        {"selected_id": "d"}
        if item2.item_format in ("mcq", "debugging", "scenario")
        else {"selected_ids": ["z"]}
        if item2.item_format == "multi_select"
        else {"value": -999.0}
        if item2.item_format == "numerical"
        else {"sql": "SELECT 1"}
        if item2.item_format == "sql"
        else {"code": "def f(x):\n    return -1\n"}
    )
    sub2 = await client.post(
        f"/api/v1/root-cause/hypotheses/{hyp_id}/probe/{session_id}/submit",
        headers=headers_a,
        json={
            "item_id": str(item2.id),
            "answer_payload": wrong_payload_2,
            "self_confidence": 0.95,
            "response_latency_ms": 12000,
        },
    )
    assert sub2.status_code == 200
    s2 = sub2.json()
    assert s2["questions_answered"] == 2
    assert s2["hypothesis_status"] == "supported_by_probe"
    assert s2["probe_summary"] is not None
    assert "not constitute conclusive causal proof" in s2["probe_disclosure"]


@pytest.mark.asyncio
async def test_career_gaps_8_roles_comparison_and_what_if_path(client: AsyncClient) -> None:
    token = await _register(client, "career_sim@lifeskill.ai", "Career Switcher")
    headers = {"Authorization": f"Bearer {token}"}

    # Initialize onboarding so user has active goal & priors
    onb = await client.post(
        "/api/v1/onboarding",
        headers=headers,
        json={
            "target_role_slug": "ml-engineer",
            "experience_level": "career_switcher",
            "weekly_minutes_budget": 315,
            "domain_assessments": [{"domain_slug": "prob-stats", "confidence_level": 0.3}],
        },
    )
    assert onb.status_code == 200

    # 1. Analyze all 8 career roles
    gaps_res = await client.get("/api/v1/gaps/roles", headers=headers)
    assert gaps_res.status_code == 200
    gaps = gaps_res.json()
    assert len(gaps["roles"]) == 8
    for role in gaps["roles"]:
        assert 0.0 <= role["readiness_ci_low"] <= role["readiness_score"] <= role["readiness_ci_high"] <= 1.0
        assert role["remaining_effort_hours_low"] <= role["remaining_effort_hours_high"]

    # 2. Side-by-side 2-role comparison
    cmp_res = await client.get(
        "/api/v1/gaps/compare?role_a=ml-engineer&role_b=backend-engineer", headers=headers
    )
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.json()
    assert cmp_data["role_a"]["role_slug"] == "ml-engineer"
    assert cmp_data["role_b"]["role_slug"] == "backend-engineer"
    assert cmp_data["shared_concepts_count"] >= 1

    # 3. What-If Learning Path Simulator (30 min/day vs 90 min/day)
    sim_slow = await client.post(
        "/api/v1/path/simulate",
        headers=headers,
        json={
            "target_role_slug": "ml-engineer",
            "minutes_per_day": 30,
            "target_deadline": (date.today() + timedelta(days=21)).isoformat(),
            "prioritize_domain_slug": "prob-stats",
            "weight_unlock": 0.4,
            "weight_gap": 0.25,
            "weight_role": 0.2,
            "weight_readiness": 0.1,
            "weight_effort": 0.05,
        },
    )
    assert sim_slow.status_code == 200
    slow = sim_slow.json()
    assert abs(sum(slow["normalized_weights"].values()) - 1.0) <= 0.01
    assert "decision-support heuristic" in slow["heuristic_disclosure"]
    assert "scenario estimates" in slow["scenario_disclosure"]
    for step in slow["steps"]:
        assert 0.0 <= step["priority_score"] <= 1.0
        assert 0.0 <= step["downstream_unlock_norm"] <= 1.0
        assert 0.0 <= step["gap_urgency_norm"] <= 1.0
        assert 0.0 <= step["role_relevance_norm"] <= 1.0
        assert 0.0 <= step["prereq_readiness_norm"] <= 1.0
        assert 0.0 <= step["inverse_effort_norm"] <= 1.0

    sim_fast = await client.post(
        "/api/v1/path/simulate",
        headers=headers,
        json={
            "target_role_slug": "ml-engineer",
            "minutes_per_day": 120,
            "prioritize_domain_slug": "prob-stats",
        },
    )
    assert sim_fast.status_code == 200
    fast = sim_fast.json()
    assert fast["estimated_weeks_high"] < slow["estimated_weeks_high"]
