"""Phase 7 tests: Private PDF-to-KG review, Grounded AI Assistant, Data-Gated DKT, and ITS Forensics."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from httpx import AsyncClient
from ml_pipeline.datasets.adapters import generate_semi_synthetic_cohort
from ml_pipeline.models.dkt import DataGatedDKTModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge_graph import Concept
from app.models.learner_state import LearningIntervention, RetentionSchedule, UserConceptState
from app.models.user import User
from app.services.forensics_service import _compute_assumption_gated_its


def _build_minimal_pdf(pages: list[str]) -> bytes:
    """Construct a minimal syntactically valid multi-page PDF 1.4 in memory."""
    objects: list[bytes] = []
    # Object 1: Catalog, Object 2: Pages, Object 3: Font
    page_obj_nums = [4 + 2 * i for i in range(len(pages))]
    kids_str = " ".join(f"{n} 0 R" for n in page_obj_nums)
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [ {kids_str} ] /Count {len(pages)} >>\nendobj\n".encode())
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")

    for i, text in enumerate(pages):
        page_num = 4 + 2 * i
        content_num = 5 + 2 * i
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 50 720 Td ({escaped}) Tj ET".encode("latin-1", errors="ignore")
        objects.append(
            f"{page_num} 0 obj\n<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 3 0 R >> >> "
            f"/MediaBox [0 0 612 792] /Contents {content_num} 0 R >>\nendobj\n".encode()
        )
        objects.append(
            f"{content_num} 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode()
            + stream
            + b"\nendstream\nendobj\n"
        )

    buf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode())
    buf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )
    return bytes(buf)


async def _register(client: AsyncClient, email: str, name: str) -> str:
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "display_name": name},
    )
    assert res.status_code == 201
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_pdf_upload_validation_isolation_and_human_review(
    client: AsyncClient, tmp_path: Path, monkeypatch
) -> None:
    import app.services.pdf_kg_service as pdf_svc

    monkeypatch.setattr(pdf_svc, "UPLOAD_ROOT", tmp_path / "uploads")

    tok_a = await _register(client, "pdf_owner@lifeskill.ai", "Owner A")
    tok_b = await _register(client, "pdf_other@lifeskill.ai", "User B")
    headers_a = {"Authorization": f"Bearer {tok_a}"}
    headers_b = {"Authorization": f"Bearer {tok_b}"}

    # 1. Reject non-PDF magic bytes even with .pdf filename
    bad = await client.post(
        "/api/v1/pdfs/upload",
        headers=headers_a,
        files={"file": ("evil.pdf", b"#!/bin/sh\nrm -rf /", "application/pdf")},
    )
    assert bad.status_code == 400

    # 2. Reject invalid MIME type
    bad_mime = await client.post(
        "/api/v1/pdfs/upload",
        headers=headers_a,
        files={"file": ("notes.txt", b"%PDF-1.4\nhello", "text/plain")},
    )
    assert bad_mime.status_code == 400

    # 3. Upload valid PDF with prerequisite text & traversal filename -> sanitized + isolated
    pdf_bytes = _build_minimal_pdf(
        [
            "Bayes Theorem requires Conditional Probability to update posterior beliefs accurately.",
            "Concept: Calibrated Posterior Diagnostics - Combining prior odds with likelihood ratios.",
        ]
    )
    up = await client.post(
        "/api/v1/pdfs/upload",
        headers=headers_a,
        files={"file": ("../../etc/ml_notes.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 200
    q_a = up.json()
    assert len(q_a["documents"]) == 1
    assert q_a["documents"][0]["original_filename"] == "ml_notes.pdf"
    assert q_a["documents"][0]["page_count"] == 2
    assert len(q_a["extracted_edges"]) >= 1
    edge = q_a["extracted_edges"][0]
    assert edge["edge_kind"] == "pdf_candidate"
    assert edge["review_status"] == "pending_review"
    assert edge["source_page"] == 1

    # Before acceptance, unreviewed PDF edges do NOT leak into /api/v1/graph
    g_before = await client.get("/api/v1/graph", headers=headers_a)
    assert all(e["id"] != edge["edge_id"] for e in g_before.json()["edges"])

    # User B cannot see or review User A's extracted PDF or edge
    q_b = await client.get("/api/v1/pdfs", headers=headers_b)
    assert q_b.status_code == 200
    assert q_b.json()["documents"] == []
    forbid = await client.patch(
        f"/api/v1/pdfs/edges/{edge['edge_id']}/review",
        headers=headers_b,
        json={"action": "accept", "edge_kind": "transfer_link"},
    )
    assert forbid.status_code == 404

    # Grounded assistant MUST NOT cite unreviewed PDF before human acceptance
    chat_unrev = await client.post(
        "/api/v1/assistant/chat",
        headers=headers_a,
        json={"question": "How does Bayes Theorem update posterior beliefs?", "mode": "socratic_hint"},
    )
    assert chat_unrev.status_code == 200
    assert chat_unrev.json()["citations"] == []

    # User A accepts the edge and concept -> becomes visible to User A only + assistant cites page 1
    rev_edge = await client.patch(
        f"/api/v1/pdfs/edges/{edge['edge_id']}/review",
        headers=headers_a,
        json={"action": "edit", "edge_kind": "transfer_link", "weight": 0.72},
    )
    assert rev_edge.status_code == 200
    assert rev_edge.json()["review_status"] == "edited"
    assert rev_edge.json()["edge_kind"] == "transfer_link"

    if q_a["extracted_concepts"]:
        cid = q_a["extracted_concepts"][0]["concept_id"]
        rev_c = await client.patch(
            f"/api/v1/pdfs/concepts/{cid}/review",
            headers=headers_a,
            json={"action": "accept"},
        )
        assert rev_c.status_code == 200
        assert rev_c.json()["review_status"] == "accepted"

    g_after_a = await client.get("/api/v1/graph", headers=headers_a)
    assert any(e["id"] == edge["edge_id"] for e in g_after_a.json()["edges"])
    g_after_b = await client.get("/api/v1/graph", headers=headers_b)
    assert all(e["id"] != edge["edge_id"] for e in g_after_b.json()["edges"])

    # Grounded assistant handles broad queries ("what is ai") cleanly without blocking
    broad_res = await client.post(
        "/api/v1/assistant/chat",
        headers=headers_a,
        json={"question": "what is ai", "mode": "explain_concept"},
    )
    assert broad_res.status_code == 200
    broad_json = broad_res.json()
    assert broad_json["grounded_state"] is not None
    assert "Select a concept" not in broad_json["reply_md"]
    assert "GEMINI_API_KEY" in broad_json["reply_md"]

    # Grounded assistant now reads User A's real ML state & cites reviewed PDF page
    chat_rev = await client.post(
        "/api/v1/assistant/chat",
        headers=headers_a,
        json={"question": "How does Bayes Theorem relate to Conditional Probability?", "mode": "socratic_hint"},
    )
    assert chat_rev.status_code == 200
    body = chat_rev.json()
    assert body["grounded_state"] is not None
    assert "bayes" in body["grounded_state"]["concept_name"].lower()
    assert len(body["citations"]) >= 1
    assert body["citations"][0]["document_filename"] == "ml_notes.pdf"
    assert body["citations"][0]["page_number"] >= 1
    assert len(body["socratic_prompts"]) >= 2


def test_data_gated_pytorch_dkt_sparse_fallback_and_active_training() -> None:
    df_small = generate_semi_synthetic_cohort(n_learners=40, interactions_per_learner=12, n_items=18, seed=7)

    # 1. Production thresholds must trigger transparent fallback on sparse cohort
    dkt_sparse = DataGatedDKTModel(
        min_learners=500, min_events=10000, min_median_seq_len=15, min_auc_gain=0.01
    ).fit(df_small)
    assert dkt_sparse.gate_passed is False
    assert dkt_sparse.metadata()["fallback_used"] is True
    p_sparse, u_epi_s, u_ale_s = dkt_sparse.predict_proba_with_uncertainty(df_small)
    assert len(p_sparse) == len(df_small)
    assert p_sparse.min() >= 0.0 and p_sparse.max() <= 1.0
    assert u_epi_s.min() >= 0.0 and u_ale_s.min() >= 0.0

    # 2. Lowered gates verify PyTorch LSTM trains cleanly and outputs calibrated probs + MC spread
    dkt_active = DataGatedDKTModel(
        min_learners=20,
        min_events=100,
        min_median_seq_len=8,
        min_auc_gain=-1.0,
        epochs=3,
        seed=11,
    ).fit(df_small)
    assert dkt_active.gate_passed is True
    p_act, u_epi_a, u_ale_a = dkt_active.predict_proba_with_uncertainty(df_small)
    assert p_act.min() >= 0.01 and p_act.max() <= 0.99
    assert u_epi_a.mean() > 0.0
    assert u_ale_a.mean() > 0.0


@pytest.mark.asyncio
async def test_longitudinal_forensics_sparse_gate_and_its_regression(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    token = await _register(client, "forensics_user@lifeskill.ai", "Forensics Learner")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Empty / sparse user state fails ITS gate cleanly
    empty_res = await client.get("/api/v1/research/forensics", headers=headers)
    assert empty_res.status_code == 200
    f0 = empty_res.json()
    assert f0["total_interventions"] == 0
    assert f0["its_analysis"]["its_gate_passed"] is False
    assert f0["its_analysis"]["causal_claim_permitted"] is False
    assert len(f0["its_analysis"]["unmet_assumptions"]) >= 2

    # Log 1 intervention -> trajectory recorded, ITS still gated (< 5 pre/post)
    bayes = (await db_session.execute(select(Concept).where(Concept.slug == "bayes-theorem"))).scalar_one()
    user = (await db_session.execute(select(User).where(User.email == "forensics_user@lifeskill.ai"))).scalar_one()
    db_session.add(
        UserConceptState(
            user_id=user.id,
            concept_id=bayes.id,
            mastery_prob=0.45,
            epistemic_uncertainty=0.5,
            ci_lower=0.2,
            ci_upper=0.7,
            knowledge_state="Partial Understanding",
        )
    )
    interv = LearningIntervention(
        user_id=user.id,
        concept_id=bayes.id,
        intervention_arm="primary_guided",
        is_randomized_assignment=True,
        baseline_mastery=0.45,
        immediate_post_score=0.82,
    )
    db_session.add(interv)
    await db_session.flush()
    now = datetime.now(UTC)
    db_session.add(
        RetentionSchedule(
            user_id=user.id,
            concept_id=bayes.id,
            intervention_id=interv.id,
            due_7d_at=now + timedelta(days=7),
            due_21d_at=now + timedelta(days=21),
            retention_7d_score=0.78,
            status="completed_7d",
        )
    )
    await db_session.commit()

    one_res = await client.get("/api/v1/research/forensics", headers=headers)
    assert one_res.status_code == 200
    f1 = one_res.json()
    assert f1["total_interventions"] == 1
    assert f1["completed_7d_count"] == 1
    assert f1["mean_7d_retention"] == pytest.approx(0.78, abs=0.01)

    # 2. Pure ITS statistical helper passes assumptions when sufficient non-autocorrelated pre/post exist
    pre = [0.32, 0.35, 0.37, 0.34, 0.39, 0.41]
    post = [0.71, 0.74, 0.78, 0.75, 0.80, 0.83]
    its_ok = _compute_assumption_gated_its(pre, post)
    assert its_ok.its_gate_passed is True
    assert its_ok.causal_claim_permitted is False
    assert its_ok.level_change_estimate is not None and its_ok.level_change_estimate > 0.15
