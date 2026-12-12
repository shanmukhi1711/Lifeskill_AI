"""Seed Knowledge Graph DAG integrity, provenance, and endpoint tests."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.seed.catalog import CONCEPTS, DIAGNOSTIC_ITEMS, DOMAINS, EDGES, TARGET_ROLES
from app.seed.seed_data import seed_database, validate_seed_dag


def test_seed_catalog_counts_and_dag() -> None:
    assert 60 <= len(CONCEPTS) <= 80
    assert len(CONCEPTS) == 70
    assert len(DOMAINS) == 9
    assert len(TARGET_ROLES) == 8
    concept_slugs = {c[0] for c in CONCEPTS}
    covered_slugs = {d["concept_slug"] for d in DIAGNOSTIC_ITEMS}
    assert concept_slugs == covered_slugs
    item_formats = {item["item_format"] for item in DIAGNOSTIC_ITEMS}
    assert item_formats == {
        "mcq",
        "multi_select",
        "code",
        "sql",
        "debugging",
        "numerical",
        "scenario",
    }
    validate_seed_dag()


@pytest.mark.asyncio
async def test_seed_database_is_idempotent(db_session: AsyncSession) -> None:
    counts = await seed_database(db_session)
    assert counts["concepts"] == 70
    assert counts["edges"] == len(EDGES)


@pytest.mark.asyncio
async def test_graph_and_roles_endpoints(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/graph")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["domains"]) == 9
    assert len(data["concepts"]) == 70
    assert len(data["edges"]) == len(EDGES)
    assert data["dag_verified"] is True
    assert "not treated as causal Bayesian networks" in data["epistemic_disclosure"]
    assert all(c["review_status"] == "curated_verified" for c in data["concepts"])

    # Domain filtering works
    ml_resp = await client.get("/api/v1/graph?domain_slug=ml-fund")
    assert ml_resp.status_code == 200
    assert len(ml_resp.json()["concepts"]) == 9

    roles_resp = await client.get("/api/v1/graph/roles")
    assert roles_resp.status_code == 200
    assert len(roles_resp.json()) == 8
