"""Private PDF-to-Knowledge-Graph extractor and human-in-the-loop review queue service."""

import io
import re
from pathlib import Path
from uuid import UUID, uuid4

import networkx as nx
from fastapi import HTTPException, status
from pypdf import PdfReader
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import sha256_hex
from app.models.governance import DocumentPageChunk, UploadedDocument
from app.models.knowledge_graph import Concept, ConceptEdge, Domain
from app.schemas.phase7 import (
    ExtractedConceptCandidateOut,
    ExtractedEdgeCandidateOut,
    PdfReviewQueueResponse,
    ReviewConceptRequest,
    ReviewEdgeRequest,
    UploadedDocumentOut,
)

MAX_PDF_BYTES = 25 * 1024 * 1024  # 25 MB
UPLOAD_ROOT = Path(__file__).resolve().parents[2] / ".uploads"

PREREQ_PATTERNS = [
    # "X requires Y" / "X depends on Y" / "X builds on Y" -> Y -> X
    re.compile(r"([A-Z][A-Za-z0-9 &/'-]{2,48}?)\s+(?:requires|depends on|builds on)\s+([A-Z][A-Za-z0-9 &/'-]{2,48})", re.IGNORECASE),
    # "Y is a prerequisite for X" / "Y leads to X" -> Y -> X
    re.compile(r"([A-Z][A-Za-z0-9 &/'-]{2,48}?)\s+(?:is a prerequisite for|leads to|unlocks)\s+([A-Z][A-Za-z0-9 &/'-]{2,48})", re.IGNORECASE),
]
CONCEPT_DEF_PATTERN = re.compile(
    r"(?:Concept|Topic|Definition)\s*:\s*([A-Za-z0-9 &/'()-]{3,80})(?:\s*[-–—]\s*(.{10,240}))?",
    re.IGNORECASE,
)


def _sanitize_filename(filename: str) -> str:
    base = Path(filename or "study_notes.pdf").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    if not cleaned:
        cleaned = "study_notes.pdf"
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    return cleaned[:180]


def _norm_text(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", text.lower())).strip()


def _match_seed_concepts(text: str, seed_concepts: list[Concept]) -> list[Concept]:
    low = _norm_text(text)
    matched: list[Concept] = []
    for c in seed_concepts:
        name_norm = _norm_text(c.name)
        short_tokens = [
            _norm_text(tok)
            for tok in re.split(r"[,&/()]", c.name)
            if len(_norm_text(tok)) >= 5
        ]
        if name_norm in low or any(tok in low for tok in short_tokens):
            matched.append(c)
    return matched


async def upload_and_extract_pdf(
    db: AsyncSession,
    user_id: UUID,
    filename: str,
    content_type: str | None,
    raw_bytes: bytes,
) -> PdfReviewQueueResponse:
    """Validate untrusted PDF upload, store privately, extract page-cited candidates for review."""
    byte_size = len(raw_bytes)
    if byte_size == 0 or byte_size > MAX_PDF_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="PDF file size must be between 1 byte and 25 MB.",
        )
    if content_type and content_type.lower() not in ("application/pdf", "application/x-pdf", "application/octet-stream"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid MIME type; only application/pdf is accepted.",
        )
    if not raw_bytes.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content failed PDF magic-byte (%PDF-) validation.",
        )

    safe_name = _sanitize_filename(filename)
    doc_id = uuid4()
    user_dir = (UPLOAD_ROOT / str(user_id)).resolve()
    if UPLOAD_ROOT.resolve() not in user_dir.parents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage path.")
    user_dir.mkdir(parents=True, exist_ok=True)
    target_path = user_dir / f"{doc_id}.pdf"
    target_path.write_bytes(raw_bytes)

    try:
        reader = PdfReader(io.BytesIO(raw_bytes))
        pages_text = [(idx + 1, (page.extract_text() or "").strip()) for idx, page in enumerate(reader.pages)]
    except Exception as exc:
        target_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to parse PDF document: {type(exc).__name__}",
        ) from exc

    doc = UploadedDocument(
        id=doc_id,
        user_id=user_id,
        original_filename=safe_name,
        sanitized_storage_key=f"{user_id}/{doc_id}.pdf",
        sha256_hex=sha256_hex(raw_bytes),
        mime_type="application/pdf",
        byte_size=byte_size,
        page_count=len(pages_text),
        extraction_status="pending_review",
    )
    db.add(doc)
    await db.flush()

    seed_concepts = (
        await db.execute(select(Concept).where(Concept.is_seed.is_(True)))
    ).scalars().all()
    default_domain = (
        await db.execute(select(Domain).order_by(Domain.display_order).limit(1))
    ).scalar_one()

    # Load existing user concepts to avoid duplicate slug collisions
    existing_user_slugs = {
        row[0]
        for row in (
            await db.execute(select(Concept.slug).where(Concept.user_id == user_id))
        ).all()
    }
    created_edges_pairs: set[tuple[UUID, UUID]] = set()

    for page_num, page_text in pages_text:
        if not page_text:
            continue
        db.add(
            DocumentPageChunk(
                user_id=user_id,
                document_id=doc.id,
                page_number=page_num,
                text_excerpt=page_text[:4000],
            )
        )

        # 1. Extract explicit concept definition candidates
        page_new_concepts: list[Concept] = []
        for match in CONCEPT_DEF_PATTERN.finditer(page_text):
            raw_title = match.group(1).strip()
            raw_summary = (match.group(2) or f"Extracted from {safe_name}, page {page_num}.").strip()
            slug_base = re.sub(r"[^a-z0-9]+", "-", raw_title.lower()).strip("-")[:90] or f"pdf-concept-{page_num}"
            slug = f"pdf-{slug_base}-{str(doc.id)[:6]}"
            if slug in existing_user_slugs:
                continue
            existing_user_slugs.add(slug)
            new_c = Concept(
                user_id=user_id,
                domain_id=default_domain.id,
                slug=slug,
                name=raw_title[:180],
                summary=raw_summary[:500],
                difficulty_prior=0.0,
                est_minutes_low=25,
                est_minutes_high=50,
                is_seed=False,
                source_document_id=doc.id,
                source_page_start=page_num,
                source_page_end=page_num,
                extraction_confidence=0.76,
                review_status="pending_review",
            )
            db.add(new_c)
            page_new_concepts.append(new_c)

        await db.flush()

        matched_seed = _match_seed_concepts(page_text, list(seed_concepts))
        pool = matched_seed + page_new_concepts

        # 2. Extract directional prerequisite candidates from sentence patterns
        for pat_idx, pat in enumerate(PREREQ_PATTERNS):
            for m in pat.finditer(page_text):
                left_txt = _norm_text(m.group(1))
                right_txt = _norm_text(m.group(2))

                def _concept_matches(c: Concept, phrase: str) -> bool:
                    c_norm = _norm_text(c.name)
                    if phrase in c_norm or c_norm in phrase:
                        return True
                    toks = [
                        _norm_text(t)
                        for t in re.split(r"[,&/()]", c.name)
                        if len(_norm_text(t)) >= 5
                    ]
                    return any(t in phrase for t in toks)

                src_phrase = right_txt if pat_idx == 0 else left_txt
                tgt_phrase = left_txt if pat_idx == 0 else right_txt
                src_c = next((c for c in pool if _concept_matches(c, src_phrase)), None)
                tgt_c = next((c for c in pool if _concept_matches(c, tgt_phrase)), None)
                if src_c and tgt_c and src_c.id != tgt_c.id and (src_c.id, tgt_c.id) not in created_edges_pairs:
                    created_edges_pairs.add((src_c.id, tgt_c.id))
                    db.add(
                        ConceptEdge(
                            user_id=user_id,
                            source_concept_id=src_c.id,
                            target_concept_id=tgt_c.id,
                            edge_kind="pdf_candidate",
                            weight=0.75,
                            extraction_confidence=0.81,
                            source_document_id=doc.id,
                            source_page=page_num,
                            source_quote=m.group(0)[:280],
                            review_status="pending_review",
                        )
                    )

        # 3. Fallback co-occurrence candidate when page mentions >= 2 concepts without explicit pattern
        if len(pool) >= 2 and not any((a.id, b.id) in created_edges_pairs for a in pool for b in pool):
            src_c, tgt_c = pool[0], pool[1]
            if src_c.id != tgt_c.id:
                created_edges_pairs.add((src_c.id, tgt_c.id))
                db.add(
                    ConceptEdge(
                        user_id=user_id,
                        source_concept_id=src_c.id,
                        target_concept_id=tgt_c.id,
                        edge_kind="pdf_candidate",
                        weight=0.60,
                        extraction_confidence=0.54,
                        source_document_id=doc.id,
                        source_page=page_num,
                        source_quote=page_text[:240],
                        review_status="pending_review",
                    )
                )

    await db.flush()
    return await get_pdf_review_queue(db, user_id)


async def get_pdf_review_queue(db: AsyncSession, user_id: UUID) -> PdfReviewQueueResponse:
    """List private uploaded PDFs and extracted concept/edge candidates for human review."""
    docs = (
        await db.execute(
            select(UploadedDocument)
            .where(UploadedDocument.user_id == user_id)
            .order_by(UploadedDocument.created_at.desc())
        )
    ).scalars().all()
    doc_names = {d.id: d.original_filename for d in docs}
    domains = {d.id: d.name for d in (await db.execute(select(Domain))).scalars().all()}

    all_visible_concepts = {
        c.id: c
        for c in (
            await db.execute(
                select(Concept).where(or_(Concept.user_id.is_(None), Concept.user_id == user_id))
            )
        )
        .scalars()
        .all()
    }

    user_concepts = [c for c in all_visible_concepts.values() if c.user_id == user_id]
    user_edges = (
        await db.execute(select(ConceptEdge).where(ConceptEdge.user_id == user_id))
    ).scalars().all()

    return PdfReviewQueueResponse(
        documents=[
            UploadedDocumentOut(
                document_id=d.id,
                original_filename=d.original_filename,
                sha256_hex=d.sha256_hex,
                byte_size=d.byte_size,
                page_count=d.page_count,
                extraction_status=d.extraction_status,
                created_at=d.created_at,
            )
            for d in docs
        ],
        extracted_concepts=[
            ExtractedConceptCandidateOut(
                concept_id=c.id,
                name=c.name,
                summary=c.summary,
                domain_name=domains.get(c.domain_id, "General"),
                source_document_id=c.source_document_id,
                document_filename=doc_names.get(c.source_document_id) if c.source_document_id else None,
                source_page_start=c.source_page_start,
                source_page_end=c.source_page_end,
                extraction_confidence=c.extraction_confidence,
                review_status=c.review_status,
            )
            for c in user_concepts
        ],
        extracted_edges=[
            ExtractedEdgeCandidateOut(
                edge_id=e.id,
                source_concept_id=e.source_concept_id,
                source_concept_name=all_visible_concepts[e.source_concept_id].name
                if e.source_concept_id in all_visible_concepts
                else "Concept",
                target_concept_id=e.target_concept_id,
                target_concept_name=all_visible_concepts[e.target_concept_id].name
                if e.target_concept_id in all_visible_concepts
                else "Concept",
                edge_kind=e.edge_kind,
                weight=e.weight,
                extraction_confidence=e.extraction_confidence,
                source_document_id=e.source_document_id,
                document_filename=doc_names.get(e.source_document_id) if e.source_document_id else None,
                source_page=e.source_page,
                source_quote=e.source_quote,
                review_status=e.review_status,
            )
            for e in user_edges
        ],
        governance_disclosure=(
            "Uploaded PDFs and extracted concepts/edges are strictly private per user. "
            "Unreviewed pdf_candidate edges are NEVER treated as verified expert knowledge until explicitly accepted or edited."
        ),
    )


async def review_extracted_edge(
    db: AsyncSession,
    user_id: UUID,
    edge_id: UUID,
    payload: ReviewEdgeRequest,
) -> ExtractedEdgeCandidateOut:
    """Accept, edit, or reject a private PDF-extracted prerequisite edge."""
    edge = (
        await db.execute(
            select(ConceptEdge).where(ConceptEdge.id == edge_id, ConceptEdge.user_id == user_id)
        )
    ).scalar_one_or_none()
    if edge is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Extracted edge not found.")

    if payload.action == "reject":
        edge.review_status = "rejected"
    else:
        target_kind = payload.edge_kind or "expert_prerequisite"
        # Ensure accepting prerequisite edge does not create a cycle in user's active DAG
        if target_kind == "expert_prerequisite":
            active_edges = (
                await db.execute(
                    select(ConceptEdge).where(
                        or_(ConceptEdge.user_id.is_(None), ConceptEdge.user_id == user_id),
                        ConceptEdge.review_status.in_(["curated_verified", "accepted", "edited"]),
                        ConceptEdge.edge_kind == "expert_prerequisite",
                    )
                )
            ).scalars().all()
            dag = nx.DiGraph()
            for ae in active_edges:
                dag.add_edge(ae.source_concept_id, ae.target_concept_id)
            dag.add_edge(edge.source_concept_id, edge.target_concept_id)
            if not nx.is_directed_acyclic_graph(dag):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Accepting this prerequisite edge would introduce a cycle in the DAG.",
                )

        edge.edge_kind = target_kind
        if payload.weight is not None:
            edge.weight = payload.weight
        edge.review_status = "accepted" if payload.action == "accept" else "edited"

        # Auto-accept private endpoint concepts if they were pending review
        for cid in (edge.source_concept_id, edge.target_concept_id):
            c = await db.get(Concept, cid)
            if c and c.user_id == user_id and c.review_status == "pending_review":
                c.review_status = "accepted"

    await db.flush()

    if edge.source_document_id:
        pending_left = (
            await db.execute(
                select(ConceptEdge).where(
                    ConceptEdge.user_id == user_id,
                    ConceptEdge.source_document_id == edge.source_document_id,
                    ConceptEdge.review_status == "pending_review",
                )
            )
        ).scalars().all()
        if not pending_left:
            doc = await db.get(UploadedDocument, edge.source_document_id)
            if doc and doc.user_id == user_id:
                doc.extraction_status = "reviewed"
                await db.flush()

    src = await db.get(Concept, edge.source_concept_id)
    tgt = await db.get(Concept, edge.target_concept_id)
    doc = await db.get(UploadedDocument, edge.source_document_id) if edge.source_document_id else None
    return ExtractedEdgeCandidateOut(
        edge_id=edge.id,
        source_concept_id=edge.source_concept_id,
        source_concept_name=src.name if src else "Concept",
        target_concept_id=edge.target_concept_id,
        target_concept_name=tgt.name if tgt else "Concept",
        edge_kind=edge.edge_kind,
        weight=edge.weight,
        extraction_confidence=edge.extraction_confidence,
        source_document_id=edge.source_document_id,
        document_filename=doc.original_filename if doc else None,
        source_page=edge.source_page,
        source_quote=edge.source_quote,
        review_status=edge.review_status,
    )


async def review_extracted_concept(
    db: AsyncSession,
    user_id: UUID,
    concept_id: UUID,
    payload: ReviewConceptRequest,
) -> ExtractedConceptCandidateOut:
    """Accept, edit, or reject a private PDF-extracted concept candidate."""
    concept = (
        await db.execute(
            select(Concept).where(Concept.id == concept_id, Concept.user_id == user_id)
        )
    ).scalar_one_or_none()
    if concept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Extracted concept not found.")

    if payload.action == "reject":
        concept.review_status = "rejected"
    else:
        if payload.name:
            concept.name = payload.name.strip()
        if payload.summary:
            concept.summary = payload.summary.strip()
        concept.review_status = "accepted" if payload.action == "accept" else "edited"
    await db.flush()

    if concept.source_document_id:
        pending_edges = (
            await db.execute(
                select(ConceptEdge).where(
                    ConceptEdge.user_id == user_id,
                    ConceptEdge.source_document_id == concept.source_document_id,
                    ConceptEdge.review_status == "pending_review",
                )
            )
        ).scalars().all()
        pending_concepts = (
            await db.execute(
                select(Concept).where(
                    Concept.user_id == user_id,
                    Concept.source_document_id == concept.source_document_id,
                    Concept.review_status == "pending_review",
                )
            )
        ).scalars().all()
        if not pending_edges and not pending_concepts:
            doc_rec = await db.get(UploadedDocument, concept.source_document_id)
            if doc_rec and doc_rec.user_id == user_id:
                doc_rec.extraction_status = "reviewed"
                await db.flush()

    dom = await db.get(Domain, concept.domain_id)
    doc = (
        await db.get(UploadedDocument, concept.source_document_id)
        if concept.source_document_id
        else None
    )
    return ExtractedConceptCandidateOut(
        concept_id=concept.id,
        name=concept.name,
        summary=concept.summary,
        domain_name=dom.name if dom else "General",
        source_document_id=concept.source_document_id,
        document_filename=doc.original_filename if doc else None,
        source_page_start=concept.source_page_start,
        source_page_end=concept.source_page_end,
        extraction_confidence=concept.extraction_confidence,
        review_status=concept.review_status,
    )
