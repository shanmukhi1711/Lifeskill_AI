"""Learner mastery states, root-cause hypotheses, interventions, and retention schedules."""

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
    Integer,
    String,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime:
    return datetime.now(UTC)


class UserConceptState(Base):
    """Per-user concept mastery probability, epistemic/aleatoric uncertainty, and fragility."""

    __tablename__ = "user_concept_states"
    __table_args__ = (
        CheckConstraint("mastery_prob >= 0.0 AND mastery_prob <= 1.0", name="ck_ucs_mastery"),
        CheckConstraint(
            "epistemic_uncertainty >= 0.0 AND epistemic_uncertainty <= 1.0",
            name="ck_ucs_epistemic_unc",
        ),
        CheckConstraint(
            "aleatoric_uncertainty IS NULL OR (aleatoric_uncertainty >= 0.0 AND aleatoric_uncertainty <= 1.0)",
            name="ck_ucs_aleatoric_unc",
        ),
        CheckConstraint("fragile_risk_score >= 0.0 AND fragile_risk_score <= 1.0", name="ck_ucs_fragile"),
        CheckConstraint("corroborated_fragile_count >= 0", name="ck_ucs_fragile_count"),
        CheckConstraint(
            "knowledge_state IN ('Verified Mastery','Fragile Mastery (High Risk)','Partial Understanding','Uncertain / Unassessed','At-Risk / Decaying','Practically Validated')",
            name="ck_ucs_knowledge_state",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    concept_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("concepts.id", ondelete="CASCADE"), primary_key=True
    )
    mastery_prob: Mapped[float] = mapped_column(Float, nullable=False, default=0.35)
    epistemic_uncertainty: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    aleatoric_uncertainty: Mapped[float | None] = mapped_column(Float, nullable=True)
    ci_lower: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    ci_upper: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    fragile_risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    corroborated_fragile_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    knowledge_state: Mapped[str] = mapped_column(
        String(40), nullable=False, default="Uncertain / Unassessed"
    )
    stability_days: Mapped[float] = mapped_column(Float, nullable=False, default=7.0)
    last_evidence_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    practical_validated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False, default="bkt_wilson")
    model_version: Mapped[str] = mapped_column(String(64), nullable=False, default="0.2.0")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class RootCauseHypothesis(Base):
    """Ranked probabilistic prerequisite hypothesis (never treated as confirmed causal proof)."""

    __tablename__ = "root_cause_hypotheses"
    __table_args__ = (
        CheckConstraint("posterior_score >= 0.0 AND posterior_score <= 1.0", name="ck_rc_posterior"),
        CheckConstraint(
            "status IN ('hypothesis','probe_in_progress','supported_by_probe','refuted_by_probe')",
            name="ck_rc_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_concept_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False
    )
    candidate_ancestor_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False
    )
    rank_order: Mapped[int] = mapped_column(Integer, nullable=False)
    posterior_score: Mapped[float] = mapped_column(Float, nullable=False)
    evidence_summary: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="hypothesis")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class LearningIntervention(Base):
    """Tracked learning intervention with optional comparison condition."""

    __tablename__ = "learning_interventions"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    concept_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False
    )
    intervention_arm: Mapped[str] = mapped_column(String(64), nullable=False, default="primary_guided")
    is_randomized_assignment: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    baseline_mastery: Mapped[float] = mapped_column(Float, nullable=False)
    immediate_post_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class RetentionSchedule(Base):
    """7-day and 21-day delayed retention reassessment schedule."""

    __tablename__ = "retention_schedules"
    __table_args__ = (
        CheckConstraint(
            "status IN ('scheduled','due_7d','completed_7d','due_21d','completed_21d','missed')",
            name="ck_ret_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    intervention_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("learning_interventions.id", ondelete="SET NULL"), nullable=True
    )
    concept_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False
    )
    due_7d_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    retention_7d_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    due_21d_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    retention_21d_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="scheduled")
