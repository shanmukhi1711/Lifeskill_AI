"""Idempotent database seeder for domains, 70 curated concepts, edges, roles, and items."""

import asyncio
from uuid import NAMESPACE_URL, uuid5

import networkx as nx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session_factory
from app.models.assessment import AssessmentItem
from app.models.knowledge_graph import (
    Concept,
    ConceptEdge,
    Domain,
    RoleConceptRequirement,
    TargetRole,
)
from app.seed.catalog import (
    CONCEPTS,
    DIAGNOSTIC_ITEMS,
    DOMAINS,
    EDGES,
    ROLE_REQUIREMENTS,
    TARGET_ROLES,
)


def deterministic_uuid(kind: str, slug: str):
    """Generate stable deterministic UUIDv5 keys for curated seed entities."""
    return uuid5(NAMESPACE_URL, f"lifeskill.ai/{kind}/{slug}")


def validate_seed_dag() -> None:
    """Assert that expert_prerequisite seed edges form a valid cycle-free DAG."""
    graph = nx.DiGraph()
    concept_slugs = {c[0] for c in CONCEPTS}
    for src, tgt, kind, _ in EDGES:
        if src not in concept_slugs or tgt not in concept_slugs:
            raise ValueError(f"Unknown concept slug in edge ({src} -> {tgt})")
        if kind == "expert_prerequisite":
            graph.add_edge(src, tgt)
    if not nx.is_directed_acyclic_graph(graph):
        cycles = list(nx.simple_cycles(graph))
        raise ValueError(f"Seed prerequisite graph contains cycles: {cycles}")


async def seed_database(session: AsyncSession) -> dict[str, int]:
    """Idempotently populate domains, curated seed concepts, edges, roles, and items."""
    validate_seed_dag()

    domain_ids = {}
    for slug, name, desc, order in DOMAINS:
        d_id = deterministic_uuid("domain", slug)
        domain_ids[slug] = d_id
        existing = await session.get(Domain, d_id)
        if existing is None:
            session.add(Domain(id=d_id, slug=slug, name=name, description=desc, display_order=order))
        else:
            existing.name = name
            existing.description = desc
            existing.display_order = order

    await session.flush()

    concept_ids = {}
    for slug, name, domain_slug, summary, diff_prior, est_low, est_high in CONCEPTS:
        c_id = deterministic_uuid("concept", slug)
        concept_ids[slug] = c_id
        existing = await session.get(Concept, c_id)
        if existing is None:
            session.add(
                Concept(
                    id=c_id,
                    user_id=None,
                    domain_id=domain_ids[domain_slug],
                    slug=slug,
                    name=name,
                    summary=summary,
                    difficulty_prior=diff_prior,
                    est_minutes_low=est_low,
                    est_minutes_high=est_high,
                    is_seed=True,
                    review_status="curated_verified",
                )
            )
        else:
            existing.domain_id = domain_ids[domain_slug]
            existing.name = name
            existing.summary = summary
            existing.difficulty_prior = diff_prior
            existing.est_minutes_low = est_low
            existing.est_minutes_high = est_high

    await session.flush()

    # Remove obsolete seed concepts/edges from prior seed revisions if re-seeding an existing dev DB
    valid_seed_concept_ids = set(concept_ids.values())
    existing_seed_concepts = (
        await session.execute(select(Concept).where(Concept.is_seed.is_(True), Concept.user_id.is_(None)))
    ).scalars().all()
    for stale_c in existing_seed_concepts:
        if stale_c.id not in valid_seed_concept_ids:
            await session.delete(stale_c)
    await session.flush()

    valid_seed_edge_ids = set()
    for src_slug, tgt_slug, kind, weight in EDGES:
        e_id = deterministic_uuid("edge", f"{src_slug}->{tgt_slug}:{kind}")
        valid_seed_edge_ids.add(e_id)
        existing = await session.get(ConceptEdge, e_id)
        if existing is None:
            session.add(
                ConceptEdge(
                    id=e_id,
                    user_id=None,
                    source_concept_id=concept_ids[src_slug],
                    target_concept_id=concept_ids[tgt_slug],
                    edge_kind=kind,
                    weight=weight,
                    review_status="curated_verified",
                )
            )
        else:
            existing.weight = weight

    existing_seed_edges = (
        await session.execute(select(ConceptEdge).where(ConceptEdge.user_id.is_(None)))
    ).scalars().all()
    for stale_e in existing_seed_edges:
        if stale_e.id not in valid_seed_edge_ids:
            await session.delete(stale_e)
    await session.flush()

    role_ids = {}
    for slug, name, desc in TARGET_ROLES:
        r_id = deterministic_uuid("role", slug)
        role_ids[slug] = r_id
        existing = await session.get(TargetRole, r_id)
        if existing is None:
            session.add(TargetRole(id=r_id, slug=slug, name=name, description=desc))

    await session.flush()

    for role_slug, reqs in ROLE_REQUIREMENTS.items():
        r_id = role_ids[role_slug]
        for concept_slug, req_mastery, imp_weight in reqs:
            c_id = concept_ids[concept_slug]
            res = await session.execute(
                select(RoleConceptRequirement).where(
                    RoleConceptRequirement.role_id == r_id,
                    RoleConceptRequirement.concept_id == c_id,
                )
            )
            if res.scalar_one_or_none() is None:
                session.add(
                    RoleConceptRequirement(
                        role_id=r_id,
                        concept_id=c_id,
                        required_mastery=req_mastery,
                        importance_weight=imp_weight,
                    )
                )

    for idx, item in enumerate(DIAGNOSTIC_ITEMS):
        item_id = deterministic_uuid("item", f"{item['concept_slug']}-{idx}")
        if await session.get(AssessmentItem, item_id) is None:
            session.add(
                AssessmentItem(
                    id=item_id,
                    concept_id=concept_ids[item["concept_slug"]],
                    item_format=item["item_format"],
                    prompt_md=item["prompt_md"],
                    options_json=item["options_json"],
                    answer_key_json=item["answer_key_json"],
                    misconception_distractors_json=item["misconception_distractors_json"],
                    difficulty_b=item["difficulty_b"],
                    median_latency_ms=item["median_latency_ms"],
                )
            )

    await session.flush()
    return {
        "domains": len(DOMAINS),
        "concepts": len(CONCEPTS),
        "edges": len(EDGES),
        "roles": len(TARGET_ROLES),
        "items": len(DIAGNOSTIC_ITEMS),
    }


async def _main() -> None:
    factory = get_session_factory()
    async with factory() as session:
        counts = await seed_database(session)
        await session.commit()
        print(f"Seeded LIFESKILL AI Knowledge Universe: {counts}")


if __name__ == "__main__":
    asyncio.run(_main())
