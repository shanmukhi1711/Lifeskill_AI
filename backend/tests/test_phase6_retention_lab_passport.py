"""Phase 6 tests: 7/21-day retention, isolated Practice Lab, and Ed25519 Knowledge Passport."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assessment import AssessmentItem
from app.models.governance import KnowledgePassport
from app.models.knowledge_graph import Concept


async def _register(client: AsyncClient, email: str, name: str) -> str:
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "display_name": name},
    )
    assert res.status_code == 201
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_revision_center_7_21_day_scheduling_and_reassessment(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    token = await _register(client, "ret_user@lifeskill.ai", "Retention User")
    headers = {"Authorization": f"Bearer {token}"}

    bayes = (
        await db_session.execute(select(Concept).where(Concept.slug == "bayes-theorem"))
    ).scalar_one()

    # Log intervention -> schedules 7d and 21d checkpoints
    log_res = await client.post(
        "/api/v1/revision/interventions",
        headers=headers,
        json={
            "concept_id": str(bayes.id),
            "immediate_post_score": 0.85,
            "randomize_arm": True,
        },
    )
    assert log_res.status_code == 201
    sched = log_res.json()
    sched_id = sched["schedule_id"]
    assert sched["status"] == "scheduled"
    due_7 = datetime.fromisoformat(sched["due_7d_at"])
    due_21 = datetime.fromisoformat(sched["due_21d_at"])
    assert 6 <= (due_7 - datetime.now(UTC)).days <= 8
    assert 20 <= (due_21 - datetime.now(UTC)).days <= 22

    # Reschedule due_7d_at into the past -> triggers overdue alert
    past_dt = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    resched = await client.patch(
        f"/api/v1/revision/schedules/{sched_id}/reschedule",
        headers=headers,
        json={"due_7d_at": past_dt},
    )
    assert resched.status_code == 200
    assert resched.json()["is_overdue"] is True

    ov = await client.get("/api/v1/revision", headers=headers)
    assert ov.status_code == 200
    ov_data = ov.json()
    assert ov_data["overdue_count"] == 1
    assert "not a precise biological curve" in ov_data["decay_disclosure"]

    # Launch and submit 7-day delayed retention reassessment
    start_r = await client.post(
        f"/api/v1/revision/schedules/{sched_id}/reassess", headers=headers
    )
    assert start_r.status_code == 200
    r_data = start_r.json()
    assert r_data["checkpoint_kind"] == "retention_7d"

    item = await db_session.get(AssessmentItem, UUID(r_data["item"]["item_id"]))
    assert item is not None
    ans = (
        {"value": item.answer_key_json["value"]}
        if item.item_format == "numerical"
        else {"selected_id": item.answer_key_json["correct_id"]}
    )
    sub_r = await client.post(
        f"/api/v1/revision/schedules/{sched_id}/submit",
        headers=headers,
        json={
            "session_id": r_data["session_id"],
            "item_id": str(item.id),
            "answer_payload": ans,
            "self_confidence": 0.85,
            "response_latency_ms": 22000,
        },
    )
    assert sub_r.status_code == 200
    assert sub_r.json()["is_correct"] is True
    assert sub_r.json()["updated_status"] == "completed_7d"


@pytest.mark.asyncio
async def test_practice_lab_isolation_and_security_boundaries(client: AsyncClient) -> None:
    token = await _register(client, "lab_user@lifeskill.ai", "Lab User")
    headers = {"Authorization": f"Bearer {token}"}

    tasks_res = await client.get("/api/v1/lab/tasks")
    assert tasks_res.status_code == 200
    assert len(tasks_res.json()) == 4

    # 1. Valid Python solution passes in isolated subprocess
    ok_code = (
        "def two_sum(nums, target):\n"
        "    seen = {}\n"
        "    for idx, val in enumerate(nums):\n"
        "        need = target - val\n"
        "        if need in seen:\n"
        "            return [seen[need], idx]\n"
        "        seen[val] = idx\n"
        "    return []\n"
    )
    ok_res = await client.post(
        "/api/v1/lab/submit",
        headers=headers,
        json={
            "task_slug": "two-sum-hash-lab",
            "submitted_code": ok_code,
            "self_confidence": 0.85,
            "response_latency_ms": 30000,
            "execution_mode_requested": "server_container",
        },
    )
    assert ok_res.status_code == 200
    ok_data = ok_res.json()
    assert ok_data["rubric_passed"] is True
    assert ok_data["passed_tests"] == 3
    assert ok_data["execution_mode_used"] == "server_container"

    # 2. Malicious import is blocked by AST security gate
    bad_res = await client.post(
        "/api/v1/lab/submit",
        headers=headers,
        json={
            "task_slug": "two-sum-hash-lab",
            "submitted_code": "import os\ndef two_sum(a, b):\n    return os.listdir('.')\n",
            "execution_mode_requested": "server_container",
        },
    )
    assert bad_res.status_code == 200
    assert bad_res.json()["rubric_passed"] is False
    assert bad_res.json()["test_results"][0]["name"] == "ast_security_gate"

    # 3. SQL sandbox runs read-only window query and blocks DROP
    sql_ok = await client.post(
        "/api/v1/lab/submit",
        headers=headers,
        json={
            "task_slug": "sql-running-mastery-lab",
            "submitted_code": (
                "SELECT user_id, step_num, "
                "SUM(score) OVER (PARTITION BY user_id ORDER BY step_num) AS running_total "
                "FROM events ORDER BY user_id, step_num;"
            ),
            "execution_mode_requested": "client_sqlite_wasm",
        },
    )
    assert sql_ok.status_code == 200
    assert sql_ok.json()["rubric_passed"] is True
    assert "NOT a secure server-side sandbox" in sql_ok.json()["execution_boundary_note"]

    sql_drop = await client.post(
        "/api/v1/lab/submit",
        headers=headers,
        json={
            "task_slug": "sql-running-mastery-lab",
            "submitted_code": "DROP TABLE events;",
            "execution_mode_requested": "server_container",
        },
    )
    assert sql_drop.status_code == 200
    assert sql_drop.json()["rubric_passed"] is False


@pytest.mark.asyncio
async def test_knowledge_passport_crypto_verification_tamper_revocation_and_pdf(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    token_a = await _register(client, "alice_secret_email@lifeskill.ai", "Alice Secret")
    token_b = await _register(client, "bob@lifeskill.ai", "Bob")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Generate real practice evidence first
    await client.post(
        "/api/v1/lab/submit",
        headers=headers_a,
        json={
            "task_slug": "bayes-posterior-debugging-lab",
            "submitted_code": (
                "def bayes_posterior(prior, sensitivity, false_pos_rate):\n"
                "    tp = prior * sensitivity\n"
                "    fp = (1.0 - prior) * false_pos_rate\n"
                "    return round(tp / (tp + fp), 4)\n"
            ),
            "execution_mode_requested": "server_container",
        },
    )

    # Issue signed passport
    issue_res = await client.post(
        "/api/v1/passports",
        headers=headers_a,
        json={"include_only_assessed": True, "expires_days": 30},
    )
    assert issue_res.status_code == 201
    kp = issue_res.json()
    passport_id = kp["passport_id"]
    share_token = kp["share_token"]
    assert len(kp["payload_sha256"]) == 64
    assert kp["signature_alg"] == "Ed25519"
    assert kp["provenance_summary"]["Practice Lab"] >= 1
    assert share_token is not None

    # Public verification (no Authorization header) succeeds with zero PII exposure
    verify_res = await client.get(f"/api/v1/passports/verify/{share_token}")
    assert verify_res.status_code == 200
    v_data = verify_res.json()
    assert v_data["verification_status"] == "VERIFIED"
    assert v_data["sha256_verified"] is True
    assert v_data["signature_valid"] is True
    assert v_data["is_revoked"] is False
    assert "alice_secret_email@lifeskill.ai" not in verify_res.text
    assert "NOT represent external academic/industry accreditation" in v_data["accreditation_disclosure"]

    # PDF export returns valid PDF bytes; User B is blocked (404)
    pdf_res = await client.get(f"/api/v1/passports/{passport_id}/pdf", headers=headers_a)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-1.4")

    b_pdf = await client.get(f"/api/v1/passports/{passport_id}/pdf", headers=headers_b)
    assert b_pdf.status_code == 404
    b_rev = await client.post(f"/api/v1/passports/{passport_id}/revoke", headers=headers_b)
    assert b_rev.status_code == 404

    # Instant revocation invalidates public verification immediately
    rev_res = await client.post(f"/api/v1/passports/{passport_id}/revoke", headers=headers_a)
    assert rev_res.status_code == 200
    assert rev_res.json()["revoked_at"] is not None

    verify_rev = await client.get(f"/api/v1/passports/verify/{share_token}")
    assert verify_rev.status_code == 200
    assert verify_rev.json()["is_revoked"] is True
    assert verify_rev.json()["verification_status"] == "REVOKED"

    # Tamper detection test: mutating stored payload breaks SHA-256 + Ed25519 verification
    kp_row = await db_session.get(KnowledgePassport, UUID(passport_id))
    assert kp_row is not None
    kp_row.payload_json = {**(kp_row.payload_json or {}), "subject_pseudonym": "tampered-actor"}
    await db_session.commit()

    verify_tampered = await client.get(f"/api/v1/passports/verify/{share_token}")
    assert verify_tampered.status_code == 200
    assert verify_tampered.json()["sha256_verified"] is False
    assert verify_tampered.json()["signature_valid"] is False
