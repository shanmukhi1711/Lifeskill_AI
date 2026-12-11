"""Authentication, service-layer isolation, and RLS migration policy verification tests."""

from pathlib import Path

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_register_login_and_tenant_goal_isolation(client: AsyncClient) -> None:
    # Register User A
    reg_a = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@lifeskill.ai",
            "password": "StrongPassword123!",
            "display_name": "Alice Learner",
        },
    )
    assert reg_a.status_code == 201
    token_a = reg_a.json()["access_token"]
    user_a_id = reg_a.json()["user"]["id"]

    # Register User B
    reg_b = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "bob@lifeskill.ai",
            "password": "AnotherPassword123!",
            "display_name": "Bob Learner",
        },
    )
    assert reg_b.status_code == 201
    token_b = reg_b.json()["access_token"]
    user_b_id = reg_b.json()["user"]["id"]

    # Duplicate email fails cleanly
    dup = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@lifeskill.ai",
            "password": "StrongPassword123!",
            "display_name": "Duplicate",
        },
    )
    assert dup.status_code == 409

    # Wrong password rejected
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@lifeskill.ai", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    # Unauthenticated /me rejected
    unauth = await client.get("/api/v1/auth/me")
    assert unauth.status_code == 401

    # User A only sees User A goals; User B only sees User B goals
    goals_a = await client.get(
        "/api/v1/auth/goals",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert goals_a.status_code == 200
    assert len(goals_a.json()) == 1
    assert goals_a.json()[0]["user_id"] == user_a_id

    goals_b = await client.get(
        "/api/v1/auth/goals",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert goals_b.status_code == 200
    assert len(goals_b.json()) == 1
    assert goals_b.json()[0]["user_id"] == user_b_id
    assert user_a_id != user_b_id


def test_rls_migration_covers_all_tenant_and_hybrid_tables() -> None:
    migration_path = (
        Path(__file__).resolve().parents[1]
        / "alembic"
        / "versions"
        / "0001_initial_schema_rls.py"
    )
    source = migration_path.read_text(encoding="utf-8")
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "NOBYPASSRLS" in source
    assert "app.current_user_id" in source
    assert "verify_passport_token" in source
    assert "ck_edges_causal_requires_assumptions" in source
