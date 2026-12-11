"""Diagnostic assessment items, sessions, and learner evidence events."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime:
    return datetime.now(UTC)


class AssessmentItem(Base):
    """Multi-format diagnostic item calibrated to a knowledge graph concept."""

    __tablename__ = "assessment_items"
    __table_args__ = (
        CheckConstraint(
            "item_format IN ('mcq','multi_select','code','sql','debugging','numerical','scenario')",
            name="ck_items_format",
        ),
        CheckConstraint("median_latency_ms > 0", name="ck_items_median_latency"),
        CheckConstraint("calibration_sample_n >= 0", name="ck_items_sample_n"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    concept_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_format: Mapped[str] = mapped_column(String(32), nullable=False)
    prompt_md: Mapped[str] = mapped_column(Text, nullable=False)
    options_json: Mapped[dict[str, Any] | list[Any]] = mapped_column(JSONVariant, nullable=False, default=dict)
    answer_key_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False, default=dict)
    misconception_distractors_json: Mapped[dict[str, Any]] = mapped_column(
        JSONVariant, nullable=False, default=dict
    )
    difficulty_b: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    discrimination_a: Mapped[float | None] = mapped_column(Float, nullable=True)
    guess_c: Mapped[float] = mapped_column(Float, nullable=False, default=0.25)
    median_latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=45000)
    latency_iqr_log: Mapped[float] = mapped_column(Float, nullable=False, default=0.55)
    calibration_sample_n: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    irt_calibrated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class DiagnosticSession(Base):
    """Learner assessment or probe session."""

    __tablename__ = "diagnostic_sessions"
    __table_args__ = (
        CheckConstraint(
            "session_kind IN ('onboarding','adaptive_diagnose','root_cause_probe','retention_7d','retention_21d','practice')",
            name="ck_sessions_kind",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    session_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    target_concept_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True
    )
    model_version: Mapped[str] = mapped_column(String(64), nullable=False, default="bkt-v1")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvidenceEvent(Base):
    """Immutable learner response record with latency, confidence, and execution provenance."""

    __tablename__ = "evidence_events"
    __table_args__ = (
        CheckConstraint("score >= 0.0 AND score <= 1.0", name="ck_evidence_score"),
        CheckConstraint("response_latency_ms >= 0", name="ck_evidence_latency"),
        CheckConstraint(
            "self_confidence >= 0.0 AND self_confidence <= 1.0",
            name="ck_evidence_confidence",
        ),
        CheckConstraint(
            "execution_provenance IN ('server_sandbox','client_pyodide_wasm','client_sqlite_wasm','declarative_grader')",
            name="ck_evidence_exec_provenance",
        ),
        Index("idx_evidence_user_concept_time", "user_id", "concept_id", "created_at"),
        Index("idx_evidence_item_time", "item_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    session_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("diagnostic_sessions.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("assessment_items.id", ondelete="RESTRICT"), nullable=False
    )
    concept_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False
    )
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    response_latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    self_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    selected_distractor_tag: Mapped[str | None] = mapped_column(String(120), nullable=True)
    execution_provenance: Mapped[str] = mapped_column(
        String(32), nullable=False, default="declarative_grader"
    )
    question_selection_reason: Mapped[dict[str, Any]] = mapped_column(
        JSONVariant, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
