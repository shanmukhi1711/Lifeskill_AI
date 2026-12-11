"""Phase 8 tests: Settings controls, JSON export, account deletion, and multi-tenant RLS audit."""

from pathlib import Path

import pytest
from backend.tests.test_phase7_advanced import _build_minimal_pdf
from httpx import AsyncClient


async def _register(client: AsyncClient, email: str, name: str) -> str:
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "display_name": name},
    )
    assert res.status_code == 201
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_settings_goal_export_bulk_revoke_and_account_deletion(
    client: AsyncClient, tmp_path: Path, monkeypatch
) -> None:
    import app.services.pdf_kg_service as pdf_svc

    monkeypatch.setattr(pdf_svc, "UPLOAD_ROOT", tmp_path / "uploads")

    tok_a = await _register(client, "settings_a@lifeskill.ai", "Alice Settings")
    tok_b = await _register(client, "settings_b@lifeskill.ai", "Bob Isolation")
    headers_a = {"Authorization": f"Bearer {tok_a}"}
    headers_b = {"Authorization": f"Bearer {tok_b}"}

    # 1. Read Settings overview & update goal preferences
    s0 = await client.get("/api/v1/settings", headers=headers_a)
    assert s0.status_code == 200
    roles = s0.json()["available_roles"]
    assert len(roles) == 8
    ml_role_id = next(r["id"] for r in roles if r["slug"] == "ml-engineer")

    upd = await client.patch(
        "/api/v1/settings/goal",
        headers=headers_a,
        json={
            "display_name": "Alice Updated",
            "target_role_id": ml_role_id,
            "experience_level": "advanced",
            "weekly_minutes_budget": 420,
        },
    )
    assert upd.status_code == 200
    assert upd.json()["display_name"] == "Alice Updated"
    assert upd.json()["goal"]["target_role_slug"] == "ml-engineer"
    assert upd.json()["goal"]["weekly_minutes_budget"] == 420

    # 2. Upload private PDF and issue Knowledge Passport for User A
    pdf_bytes = _build_minimal_pdf(["Bayes Theorem requires Conditional Probability."])
    up = await client.post(
        "/api/v1/pdfs/upload",
        headers=headers_a,
        files={"file": ("private_notes.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 200

    passport_res = await client.post(
        "/api/v1/passports",
        headers=headers_a,
        json={"include_only_assessed": False},
    )
    assert passport_res.status_code == 201
    share_token = passport_res.json()["share_token"]

    # User B issues own passport so export isolation can be verified
    await client.post(
        "/api/v1/passports",
        headers=headers_b,
        json={"include_only_assessed": False},
    )

    # 3. Export User A JSON archive: verify completeness and zero leakage of secrets or User B
    exp = await client.get("/api/v1/settings/export", headers=headers_a)
    assert exp.status_code == 200
    archive = exp.json()
    assert archive["profile"]["email"] == "settings_a@lifeskill.ai"
    assert "password_hash" not in archive["profile"]
    assert len(archive["uploaded_documents"]) == 1
    assert len(archive["knowledge_passports"]) == 1
    assert "settings_b@lifeskill.ai" not in str(archive)

    # 4. Bulk revoke shared links -> public verification returns REVOKED with zero PII
    rev_all = await client.post("/api/v1/settings/passports/revoke-all", headers=headers_a)
    assert rev_all.status_code == 200
    assert rev_all.json()["revoked_passports_count"] >= 1
    assert rev_all.json()["revoked_tokens_count"] >= 1

    pub = await client.get(f"/api/v1/passports/verify/{share_token}")
    assert pub.status_code == 200
    pub_json = pub.json()
    assert pub_json["verification_status"] == "REVOKED"
    assert "settings_a@lifeskill.ai" not in str(pub_json)
    assert "Alice Updated" not in str(pub_json)

    # 5. Account deletion rejects wrong confirmation phrase & wrong password
    bad_phrase = await client.post(
        "/api/v1/settings/delete-account",
        headers=headers_a,
        json={"password": "StrongPassword123!", "confirmation_phrase": "nope"},
    )
    assert bad_phrase.status_code == 400

    bad_pw = await client.post(
        "/api/v1/settings/delete-account",
        headers=headers_a,
        json={"password": "WrongPassword999!", "confirmation_phrase": "DELETE MY ACCOUNT"},
    )
    assert bad_pw.status_code == 403

    # 6. Valid account deletion removes uploaded files and invalidates JWT
    deleted = await client.post(
        "/api/v1/settings/delete-account",
        headers=headers_a,
        json={"password": "StrongPassword123!", "confirmation_phrase": "DELETE MY ACCOUNT"},
    )
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert deleted.json()["removed_upload_files"] >= 1

    stale = await client.get("/api/v1/auth/me", headers=headers_a)
    assert stale.status_code == 401

    # User B remains intact
    bob_ok = await client.get("/api/v1/auth/me", headers=headers_b)
    assert bob_ok.status_code == 200


def test_security_audit_rls_and_tenant_db_binding() -> None:
    api_dir = Path(__file__).resolve().parents[1] / "app" / "api" / "v1"
    tenant_router_files = [
        "onboarding.py",
        "diagnose.py",
        "overview.py",
        "root_cause.py",
        "gaps.py",
        "path.py",
        "revision.py",
        "passport.py",
        "pdfs.py",
        "assistant.py",
        "settings.py",
    ]
    for fname in tenant_router_files:
        src = (api_dir / fname).read_text(encoding="utf-8")
        assert "get_tenant_db" in src, f"{fname} must bind PostgreSQL RLS via get_tenant_db"

    mig_dir = Path(__file__).resolve().parents[1] / "alembic" / "versions"
    m0003 = (mig_dir / "0003_document_chunks.py").read_text(encoding="utf-8")
    assert "ENABLE ROW LEVEL SECURITY" in m0003
    assert "FORCE ROW LEVEL SECURITY" in m0003
    assert "tenant_isolation_document_page_chunks" in m0003
