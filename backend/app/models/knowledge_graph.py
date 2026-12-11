"""Knowledge graph domains, concepts, provenance-tracked edges, and target roles."""

from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Domain(Base):
    """High-level knowledge domain (e.g., Probability & Statistics, Backend)."""

    __tablename__ = "domains"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    concepts: Mapped[list["Concept"]] = relationship(back_populates="domain")


class Concept(Base):
    """Curated seed concept or private human-reviewed PDF-extracted concept."""

    __tablename__ = "concepts"
    __table_args__ = (
        CheckConstraint("difficulty_prior BETWEEN -4.0 AND 4.0", name="ck_concepts_difficulty_prior"),
        CheckConstraint("est_minutes_low > 0", name="ck_concepts_est_minutes_low"),
        CheckConstraint("est_minutes_high >= est_minutes_low", name="ck_concepts_est_minutes_high"),
        CheckConstraint(
            "extraction_confidence IS NULL OR (extraction_confidence >= 0.0 AND extraction_confidence <= 1.0)",
            name="ck_concepts_extraction_confidence",
        ),
        CheckConstraint(
            "review_status IN ('curated_verified','pending_review','accepted','edited','rejected')",
            name="ck_concepts_review_status",
        ),
        CheckConstraint(
            "(is_seed = TRUE AND user_id IS NULL AND review_status = 'curated_verified') "
            "OR (is_seed = FALSE AND user_id IS NOT NULL)",
            name="ck_concepts_seed_vs_user_provenance",
        ),
        Index("idx_concepts_domain", "domain_id"),
        Index("idx_concepts_user_status", "user_id", "review_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    domain_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("domains.id", ondelete="RESTRICT"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    difficulty_prior: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    est_minutes_low: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    est_minutes_high: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    is_seed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_document_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("uploaded_documents.id", ondelete="CASCADE"), nullable=True
    )
    source_page_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_page_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extraction_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="curated_verified"
    )

    domain: Mapped["Domain"] = relationship(back_populates="concepts")


class ConceptEdge(Base):
    """Directed graph edge with strict separation of expert, statistical, transfer, PDF, and causal links."""

    __tablename__ = "concept_edges"
    __table_args__ = (
        CheckConstraint("source_concept_id <> target_concept_id", name="ck_edges_no_self_loop"),
        CheckConstraint(
            "edge_kind IN ('expert_prerequisite','statistical_dependency','transfer_link','pdf_candidate','validated_causal')",
            name="ck_edges_kind",
        ),
        CheckConstraint(
            "edge_kind <> 'validated_causal' OR causal_assumption_doc IS NOT NULL",
            name="ck_edges_causal_requires_assumptions",
        ),
        CheckConstraint("weight >= 0.0 AND weight <= 1.0", name="ck_edges_weight"),
        CheckConstraint(
            "extraction_confidence IS NULL OR (extraction_confidence >= 0.0 AND extraction_confidence <= 1.0)",
            name="ck_edges_extraction_confidence",
        ),
        CheckConstraint(
            "review_status IN ('curated_verified','pending_review','accepted','edited','rejected')",
            name="ck_edges_review_status",
        ),
        CheckConstraint(
            "edge_kind = 'pdf_candidate' OR review_status <> 'pending_review'",
            name="ck_edges_only_pdf_pending",
        ),
        Index("idx_edges_source", "source_concept_id"),
        Index("idx_edges_target", "target_concept_id"),
        Index("idx_edges_user_status", "user_id", "review_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    source_concept_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False
    )
    target_concept_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False
    )
    edge_kind: Mapped[str] = mapped_column(
        String(40), nullable=False, default="expert_prerequisite"
    )
    causal_assumption_doc: Mapped[str | None] = mapped_column(Text, nullable=True)
    weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    extraction_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_document_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("uploaded_documents.id", ondelete="CASCADE"), nullable=True
    )
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="curated_verified"
    )


class TargetRole(Base):
    """Career role benchmark profile (e.g., ML Engineer, Backend Engineer)."""

    __tablename__ = "target_roles"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class RoleConceptRequirement(Base):
    """Concept mastery requirements and importance weights per target role."""

    __tablename__ = "role_concept_requirements"
    __table_args__ = (
        CheckConstraint(
            "required_mastery >= 0.0 AND required_mastery <= 1.0",
            name="ck_role_req_mastery",
        ),
        CheckConstraint(
            "importance_weight >= 0.0 AND importance_weight <= 1.0",
            name="ck_role_req_weight",
        ),
    )

    role_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("target_roles.id", ondelete="CASCADE"), primary_key=True
    )
    concept_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("concepts.id", ondelete="CASCADE"), primary_key=True
    )
    required_mastery: Mapped[float] = mapped_column(Float, nullable=False, default=0.75)
    importance_weight: Mapped[float] = mapped_column(Float, nullable=False, default=0.8)
