"""Grounded AI Learning Assistant service using Gemini 2.5 Flash + deterministic ML state."""

import asyncio
import logging
import os
import re
from uuid import UUID

from google import genai
from google.genai import types as genai_types
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.governance import DocumentPageChunk, UploadedDocument
from app.models.knowledge_graph import Concept, ConceptEdge, Domain
from app.models.learner_state import UserConceptState
from app.schemas.phase7 import (
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantCitationOut,
    AssistantGroundedStateOut,
)

logger = logging.getLogger("lifeskill.assistant")

BROAD_TOPIC_ALIASES = {
    "ai": "generative ai transformers llm neural networks machine learning nlp",
    "artificial intelligence": "generative ai transformers neural networks machine learning",
    "ml": "machine learning supervised regression classification evaluation",
    "dl": "deep learning neural networks cnn rnn transformers",
    "dsa": "arrays strings linked lists stacks queues trees graphs sorting searching dynamic programming",
    "dbms": "dbms relational normalization sql indexing transactions",
    "sql": "sql joins aggregations window functions relational",
    "os": "operating systems processes threads memory paging deadlocks",
    "cn": "computer networks tcp ip dns http tls",
    "oop": "object oriented programming oop inheritance polymorphism",
}


def _score_chunk_relevance(chunk_text: str, query_terms: set[str]) -> int:
    low = chunk_text.lower()
    return sum(1 for tok in query_terms if tok in low)


def _expand_query(question: str) -> str:
    q_low = question.lower().strip()
    tokens = re.findall(r"[a-z0-9+]+", q_low)
    expansions = [BROAD_TOPIC_ALIASES[t] for t in tokens if t in BROAD_TOPIC_ALIASES]
    for phrase, exp in BROAD_TOPIC_ALIASES.items():
        if " " in phrase and phrase in q_low:
            expansions.append(exp)
    return f"{question} {' '.join(expansions)}".strip()


def _rank_matching_concepts(
    question: str,
    concepts: dict[UUID, Concept],
    domains: dict[UUID, str],
) -> list[Concept]:
    """Match any user query (specific or broad) to the closest curated concepts via keyword + cosine similarity."""
    concept_list = list(concepts.values())
    if not concept_list:
        return []

    expanded_q = _expand_query(question)
    q_low = expanded_q.lower()
    q_tokens = {tok for tok in re.findall(r"[a-z0-9+]{2,}", q_low)}

    docs = [
        f"{c.name} {c.slug.replace('-', ' ')} {domains.get(c.domain_id, '')} {c.summary}"
        for c in concept_list
    ]
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
    matrix = vec.fit_transform(docs + [expanded_q])
    sims = cosine_similarity(matrix[-1], matrix[:-1]).flatten()

    scored: list[tuple[float, Concept]] = []
    for idx, c in enumerate(concept_list):
        name_low = c.name.lower()
        slug_words = c.slug.replace("-", " ").lower()
        kw_boost = 0.0
        if name_low in q_low or slug_words in q_low:
            kw_boost += 1.5
        c_tokens = set(re.findall(r"[a-z0-9+]{2,}", f"{name_low} {slug_words} {c.summary.lower()}"))
        overlap = len(q_tokens & c_tokens)
        kw_boost += 0.25 * overlap
        scored.append((float(sims[idx]) + kw_boost, c))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [c for _, c in scored[:3]]


def _plain_status_label(knowledge_state: str) -> str:
    if knowledge_state in ("Verified Mastery", "Practically Validated"):
        return "Strong"
    if knowledge_state in ("Fragile Mastery (High Risk)", "At-Risk / Decaying"):
        return "At Risk"
    if knowledge_state == "Partial Understanding":
        return "Needs Verification"
    return "Unassessed"


def _build_gemini_prompt(
    *,
    question: str,
    mode: str,
    target_concept: Concept | None,
    related_concepts: list[Concept],
    grounded_state: AssistantGroundedStateOut | None,
    weak_prereqs: list[str],
    prereq_names: list[str],
    citations: list[AssistantCitationOut],
) -> tuple[str, str]:
    mode_instruction = {
        "explain_concept": (
            "Mode: Calibrated Explanation. Give a clear, accurate, well-structured explanation with concrete "
            "examples tailored to the learner's current mastery status. Answer the learner's exact question directly."
        ),
        "socratic_hint": (
            "Mode: Socratic Hint. Give a concise conceptual nudge anchored in prerequisites, then ask 1-2 focused "
            "guiding questions BEFORE revealing a complete answer."
        ),
        "check_understanding": (
            "Mode: Check Understanding. Briefly frame the key idea, then pose 1 short diagnostic question or "
            "mini-problem (plus a follow-up self-check prompt) to verify true comprehension."
        ),
    }[mode]

    context_lines = [
        "You are LIFESKILL AI's Grounded Learning Assistant.",
        "STRICT RULES:",
        "1. Answer the learner's exact question naturally and clearly in Markdown.",
        "2. NEVER invent numerical mastery percentages, confidence intervals, or PDF citations not explicitly listed below.",
        "3. Cite reviewed PDF excerpts ONLY using exact filename and page number provided below.",
        "4. Do NOT output raw debug headers unless naturally helpful; focus on pedagogy tailored to their status.",
        mode_instruction,
        "",
        "VERIFIED ML LEARNER CONTEXT:",
    ]

    if grounded_state is not None:
        status_label = _plain_status_label(grounded_state.knowledge_state)
        context_lines.extend(
            [
                f"- Primary Matched Concept: {grounded_state.concept_name} (Domain: {grounded_state.domain_name})",
                f"- Curated Summary: {target_concept.summary if target_concept else ''}",
                f"- Learner Status: {status_label} (backend state: {grounded_state.knowledge_state})",
                f"- Verified Mastery Probability: {round(grounded_state.mastery_prob * 100)}%",
                f"- Verified Epistemic Uncertainty: {round(grounded_state.epistemic_uncertainty * 100)}%",
                f"- All Prerequisites: {', '.join(prereq_names) if prereq_names else 'None (foundational concept)'}",
                f"- Weak / Unassessed Prerequisites: {', '.join(weak_prereqs) if weak_prereqs else 'None identified'}",
            ]
        )
    if related_concepts:
        rel_str = "; ".join(f"{c.name}: {c.summary}" for c in related_concepts[:3])
        context_lines.append(f"- Closely Related Concepts in Knowledge Map: {rel_str}")

    if citations:
        context_lines.append("- Verified User-Reviewed PDF Excerpts (cite as [filename, p. N]):")
        for cit in citations:
            context_lines.append(f"  * [{cit.document_filename}, p. {cit.page_number}]: {cit.excerpt}")
    else:
        context_lines.append("- Verified User-Reviewed PDF Excerpts: None uploaded/reviewed for this topic.")

    return "\n".join(context_lines), question


def _call_gemini_sync(api_key: str, system_prompt: str, user_question: str) -> str:
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=user_question,
        config=genai_types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.35,
            max_output_tokens=700,
        ),
    )
    text = (response.text or "").strip()
    if not text:
        raise ValueError("Empty response from Gemini API.")
    return text


async def chat_with_grounded_assistant(
    db: AsyncSession,
    user_id: UUID,
    payload: AssistantChatRequest,
) -> AssistantChatResponse:
    """Answer learner question grounded strictly in deterministic ML state, weak prerequisites & reviewed PDFs."""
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

    user_states = {
        s.concept_id: s
        for s in (
            await db.execute(select(UserConceptState).where(UserConceptState.user_id == user_id))
        )
        .scalars()
        .all()
    }

    ranked_matches = _rank_matching_concepts(payload.question, concepts, domains)
    target_concept: Concept | None = None
    if payload.concept_id and payload.concept_id in concepts:
        target_concept = concepts[payload.concept_id]
        related_concepts = [target_concept] + [c for c in ranked_matches if c.id != target_concept.id][:2]
    else:
        target_concept = ranked_matches[0] if ranked_matches else None
        related_concepts = ranked_matches

    grounded_state: AssistantGroundedStateOut | None = None
    prereq_names: list[str] = []
    weak_prereqs: list[str] = []

    if target_concept is not None:
        st = user_states.get(target_concept.id)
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
        for e in edges[:6]:
            if e.source_concept_id in concepts:
                p_concept = concepts[e.source_concept_id]
                prereq_names.append(p_concept.name)
                p_state = user_states.get(p_concept.id)
                if p_state is None or p_state.mastery_prob < 0.60 or p_state.epistemic_uncertainty > 0.55:
                    weak_prereqs.append(p_concept.name)

    # Search ONLY user's reviewed PDF documents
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
            for tok in re.findall(
                r"[a-z0-9]{4,}",
                (payload.question + " " + (target_concept.name if target_concept else "")).lower(),
            )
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

    socratic_prompts: list[str]
    if grounded_state is not None:
        anchor_prereq = weak_prereqs[0] if weak_prereqs else (prereq_names[0] if prereq_names else "foundational input assumptions")
        if payload.mode == "socratic_hint":
            socratic_prompts = [
                f"In your own words, what problem does {grounded_state.concept_name} solve that simpler tools cannot?",
                f"How does {anchor_prereq} influence the behavior or edge cases of {grounded_state.concept_name}?",
            ]
        elif payload.mode == "check_understanding":
            socratic_prompts = [
                f"Can you describe one realistic edge case or failure mode when applying {grounded_state.concept_name}?",
                f"If someone misapplies {anchor_prereq}, what error would show up here?",
            ]
        else:
            socratic_prompts = [
                f"How would you test your intuition on {grounded_state.concept_name} with a small concrete example?",
                f"Which prerequisite feels clearest right now: {', '.join(prereq_names[:2]) if prereq_names else grounded_state.domain_name}?",
            ]
    else:
        socratic_prompts = [
            "Which core domain would you like to explore first?",
            "Would you like a high-level intuition check or a short diagnostic problem?",
        ]

    # Try live Gemini 2.5 Flash if GEMINI_API_KEY is configured cleanly
    settings = get_settings()
    raw_key = (settings.gemini_api_key or os.environ.get("GEMINI_API_KEY") or "").strip()

    provider_mode = "deterministic_socratic_local_fallback"
    reply_md: str | None = None

    if raw_key:
        sys_prompt, user_msg = _build_gemini_prompt(
            question=payload.question,
            mode=payload.mode,
            target_concept=target_concept,
            related_concepts=related_concepts,
            grounded_state=grounded_state,
            weak_prereqs=weak_prereqs,
            prereq_names=prereq_names,
            citations=citations,
        )
        try:
            reply_md = await asyncio.to_thread(_call_gemini_sync, raw_key, sys_prompt, user_msg)
            provider_mode = "gemini-2.5-flash"
        except Exception as exc:
            logger.warning("Gemini request failed, falling back to local summary: %s", type(exc).__name__)
            reply_md = None

    if reply_md is None:
        setup_notice = (
            "> Add `GEMINI_API_KEY` to `backend/.env` to enable live AI tutoring.\n\n"
            if not raw_key
            else "> Live AI service temporarily unavailable — showing grounded concept guidance.\n\n"
        )
        if target_concept is not None and grounded_state is not None:
            status_label = _plain_status_label(grounded_state.knowledge_state)
            prereq_line = (
                f"Recommended prerequisite focus: {', '.join(weak_prereqs)}."
                if weak_prereqs
                else (
                    f"Connected prerequisites: {', '.join(prereq_names)}."
                    if prereq_names
                    else "This is a foundational root concept."
                )
            )
            if payload.mode == "socratic_hint":
                reply_md = (
                    f"{setup_notice}"
                    f"**Topic Matched:** {target_concept.name} ({grounded_state.domain_name} · Status: {status_label})\n\n"
                    f"**Conceptual Nudge:** {target_concept.summary}\n\n"
                    f"{prereq_line} Try working through the two guiding questions below before checking a full walkthrough."
                )
            elif payload.mode == "check_understanding":
                reply_md = (
                    f"{setup_notice}"
                    f"**Quick Understanding Check — {target_concept.name} ({status_label}):**\n\n"
                    f"{target_concept.summary}\n\n"
                    f"Answer the two check questions below to test whether edge cases are solid, or launch a diagnostic session for live feedback."
                )
            else:
                related_names = ", ".join(c.name for c in related_concepts[1:3])
                rel_note = f"\n\n**Related Concepts:** {related_names}" if related_names else ""
                reply_md = (
                    f"{setup_notice}"
                    f"**{target_concept.name}** ({grounded_state.domain_name} · Status: {status_label})\n\n"
                    f"{target_concept.summary}\n\n"
                    f"{prereq_line}{rel_note}"
                )
        else:
            reply_md = (
                f"{setup_notice}"
                "Ask about any skill across our 9 domains (Programming Fundamentals, Data Structures & Algorithms, "
                "Math, Probability & Statistics, Databases & SQL, CS Fundamentals, Machine Learning, Deep Learning & AI, "
                "or Software Engineering & Deployment)."
            )

        if citations:
            cite_str = "; ".join(f"[{c.document_filename}, p. {c.page_number}]" for c in citations)
            reply_md += f"\n\n**Reviewed Study Notes:** {cite_str}"

    return AssistantChatResponse(
        reply_md=reply_md,
        socratic_prompts=socratic_prompts,
        mode=payload.mode,
        grounded_state=grounded_state,
        citations=citations,
        grounding_disclosure=(
            "Every concept status and model metric is computed by the deterministic ML backend—never invented by the LLM. "
            "PDF citations come strictly from your human-reviewed uploads."
        ),
        llm_provider_mode=provider_mode,
    )
