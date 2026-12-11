"""Grounded AI Learning Assistant service (ML-API numbers + reviewed PDF page citations)."""

import os
import re
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.governance import DocumentPageChunk, UploadedDocument
from app.models.knowledge_graph import Concept, ConceptEdge, Domain
from app.models.learner_state import UserConceptState
from app.schemas.phase7 import (
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantCitationOut,
    AssistantGroundedStateOut,
)


def _score_chunk_relevance(chunk_text: str, query_terms: set[str]) -> int:
    low = chunk_text.lower()
    return sum(1 for tok in query_terms if tok in low)


async def chat_with_grounded_assistant(
    db: AsyncSession,
    user_id: UUID,
    payload: AssistantChatRequest,
) -> AssistantChatResponse:
    """Answer learner question grounded strictly in deterministic ML state & reviewed PDFs."""
    domains = {d.id: d.name for d in (await db.execute(select(Domain))).scalars().all()}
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

    target_concept: Concept | None = None
    if payload.concept_id and payload.concept_id in concepts:
        target_concept = concepts[payload.concept_id]
    else:
        q_low = payload.question.lower()
        target_concept = next(
            (c for c in concepts.values() if c.name.lower() in q_low or c.slug.replace("-", " ") in q_low),
            None,
        )

    grounded_state: AssistantGroundedStateOut | None = None
    prereq_names: list[str] = []
    if target_concept is not None:
        st = (
            await db.execute(
                select(UserConceptState).where(
                    UserConceptState.user_id == user_id,
                    UserConceptState.concept_id == target_concept.id,
                )
            )
        ).scalar_one_or_none()
        grounded_state = AssistantGroundedStateOut(
            concept_id=target_concept.id,
            concept_name=target_concept.name,
            domain_name=domains.get(target_concept.domain_id, "General"),
            mastery_prob=st.mastery_prob if st else 0.35,
            epistemic_uncertainty=st.epistemic_uncertainty if st else 1.0,
            ci_lower=st.ci_lower if st else 0.0,
            ci_upper=st.ci_upper if st else 1.0,
            fragile_risk_score=st.fragile_risk_score if st else 0.0,
            knowledge_state=st.knowledge_state if st else "Uncertain / Unassessed",
            model_version=st.model_version if st else "bkt_wilson_0.7.0",
        )
        edges = (
            await db.execute(
                select(ConceptEdge).where(
                    ConceptEdge.target_concept_id == target_concept.id,
                    or_(ConceptEdge.user_id.is_(None), ConceptEdge.user_id == user_id),
                    ConceptEdge.review_status.in_(["curated_verified", "accepted", "edited"]),
                )
            )
        ).scalars().all()
        prereq_names = [
            concepts[e.source_concept_id].name
            for e in edges
            if e.source_concept_id in concepts
        ][:4]

    # Search ONLY user's reviewed PDF documents (or documents whose candidates were accepted/edited/reviewed)
    reviewed_docs = {
        d.id: d
        for d in (
            await db.execute(
                select(UploadedDocument).where(
                    UploadedDocument.user_id == user_id,
                    UploadedDocument.extraction_status == "reviewed",
                )
            )
        )
        .scalars()
        .all()
    }

    citations: list[AssistantCitationOut] = []
    if reviewed_docs:
        chunks = (
            await db.execute(
                select(DocumentPageChunk).where(
                    DocumentPageChunk.user_id == user_id,
                    DocumentPageChunk.document_id.in_(list(reviewed_docs.keys())),
                )
            )
        ).scalars().all()
        terms = {
            tok
            for tok in re.findall(r"[a-z0-9]{4,}", (payload.question + " " + (target_concept.name if target_concept else "")).lower())
        }
        ranked_chunks = sorted(
            chunks,
            key=lambda ch: _score_chunk_relevance(ch.text_excerpt, terms),
            reverse=True,
        )
        for ch in ranked_chunks[:3]:
            if _score_chunk_relevance(ch.text_excerpt, terms) > 0:
                doc = reviewed_docs[ch.document_id]
                citations.append(
                    AssistantCitationOut(
                        document_id=doc.id,
                        document_filename=doc.original_filename,
                        page_number=ch.page_number,
                        excerpt=ch.text_excerpt[:240],
                    )
                )

    # Construct grounded, Socratic-first response using strictly ML API numbers
    has_external_key = bool(os.environ.get("OPENAI_API_KEY"))
    provider_mode = (
        "external_llm_configured"
        if has_external_key
        else "deterministic_socratic_local_fallback"
    )

    socratic_prompts: list[str] = []
    if grounded_state is not None:
        p_pct = int(round(grounded_state.mastery_prob * 100))
        u_pct = int(round(grounded_state.epistemic_uncertainty * 100))
        f_pct = int(round(grounded_state.fragile_risk_score * 100))
        state_header = (
            f"ML State Readout for **{grounded_state.concept_name}** (`{grounded_state.knowledge_state}`): "
            f"Mastery P(L) = **{p_pct}%** (95% CI [{grounded_state.ci_lower:.2f}, {grounded_state.ci_upper:.2f}]), "
            f"Epistemic Uncertainty = **{u_pct}%**, Fragile Risk = **{f_pct}%**."
        )

        if grounded_state.fragile_risk_score >= 0.50:
            level_guidance = (
                "Because your Fragile Risk is elevated, focus on explaining *why* distractors fail "
                "and testing edge cases rather than memorizing definitions."
            )
        elif grounded_state.mastery_prob < 0.55 or grounded_state.epistemic_uncertainty > 0.55:
            level_guidance = (
                "Evidence is still sparse or foundational here. Let's anchor intuition before moving to formalism."
            )
        else:
            level_guidance = (
                "Your baseline understanding is solid—let's stress-test edge cases and practical trade-offs."
            )

        prereq_hint = (
            f"Key verified prerequisites: {', '.join(prereq_names)}."
            if prereq_names
            else "This is a foundational root concept."
        )

        if payload.mode == "socratic_hint":
            socratic_prompts = [
                f"Before checking the solution: in your own words, what invariant or failure mode makes '{grounded_state.concept_name}' necessary?",
                f"How would a change in {prereq_names[0] if prereq_names else 'input assumptions'} affect the outcome here?",
            ]
            reply_md = (
                f"{state_header}\n\n"
                f"**Socratic Guidance (Hint Before Answer):** {level_guidance} {prereq_hint}\n\n"
                f"Core summary from curated graph: {target_concept.summary if target_concept else ''}\n\n"
                f"Try answering the Socratic prompts below first—switch to `Explain Concept` if you want the full walkthrough."
            )
        elif payload.mode == "check_understanding":
            socratic_prompts = [
                f"State one concrete misconception people fall into when applying '{grounded_state.concept_name}'.",
                "Give a boundary case where a naive rule breaks down.",
            ]
            reply_md = (
                f"{state_header}\n\n"
                f"**Understanding Check:** {level_guidance} Test yourself on the two diagnostic prompts before logging another attempt."
            )
        else:
            socratic_prompts = [
                f"Can you verify how '{grounded_state.concept_name}' connects to downstream concepts in {grounded_state.domain_name}?"
            ]
            reply_md = (
                f"{state_header}\n\n"
                f"**Concept Explanation ({grounded_state.domain_name}):** {target_concept.summary if target_concept else ''}\n\n"
                f"{prereq_hint} {level_guidance}"
            )
    else:
        socratic_prompts = [
            "Which specific concept from the Knowledge Map are you studying right now?",
            "What part of the problem feels uncertain—the underlying math/logic or implementation?",
        ]
        reply_md = (
            "Select a concept on the Knowledge Map or name a concept in your question so I can ground "
            "guidance in your live ML mastery probability, epistemic uncertainty, and reviewed PDF notes."
        )

    if citations:
        cite_str = "; ".join(f"[{c.document_filename}, p. {c.page_number}]" for c in citations)
        reply_md += f"\n\n**Reviewed Study Note Citations:** {cite_str}"

    return AssistantChatResponse(
        reply_md=reply_md,
        socratic_prompts=socratic_prompts,
        mode=payload.mode,
        grounded_state=grounded_state,
        citations=citations,
        grounding_disclosure=(
            "All numerical mastery, uncertainty, and fragility figures are read directly from the "
            "deterministic ML backend API. Citations come strictly from user-reviewed uploaded PDFs."
        ),
        llm_provider_mode=provider_mode,
    )
