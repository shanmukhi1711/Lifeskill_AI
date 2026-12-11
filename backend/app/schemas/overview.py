"""Schemas for Overview Insights Dashboard and Concept Node Inspector."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class StateDistributionOut(BaseModel):
    state: str
    count: int


class DomainCoverageOut(BaseModel):
    domain_id: UUID
    domain_slug: str
    domain_name: str
    total_concepts: int
    assessed_concepts: int
    mean_mastery: float
    mean_epistemic_uncertainty: float
    verified_count: int
    fragile_count: int


class BlastRadiusGapOut(BaseModel):
    concept_id: UUID
    concept_name: str
    domain_name: str
    priority_score: float
    downstream_unlock_norm: float
    gap_urgency_norm: float
    role_relevance_norm: float
    prereq_readiness_norm: float
    inverse_effort_norm: float
    unlocked_concept_names: list[str]
    est_minutes_low: int
    est_minutes_high: int
    mastery_prob: float
    epistemic_uncertainty: float
    knowledge_state: str
    rationale: str


class RecentActivityOut(BaseModel):
    event_id: UUID
    concept_id: UUID
    concept_name: str
    item_format: str
    is_correct: bool
    score: float
    self_confidence: float
    response_latency_ms: int
    created_at: datetime


class OverviewResponse(BaseModel):
    target_role_name: str | None
    total_concepts: int
    assessed_concepts: int
    evidence_events_count: int
    mean_mastery_assessed: float | None
    mean_epistemic_uncertainty: float
    state_distribution: list[StateDistributionOut]
    domain_coverage: list[DomainCoverageOut]
    top_blast_radius_gaps: list[BlastRadiusGapOut]
    fragile_and_decaying_alerts: list[BlastRadiusGapOut]
    recent_activity: list[RecentActivityOut]
    next_best_action: str
    heuristic_disclosure: str


class ConceptNeighborOut(BaseModel):
    concept_id: UUID
    name: str
    domain_name: str
    edge_kind: str
    weight: float
    review_status: str
    mastery_prob: float
    epistemic_uncertainty: float
    knowledge_state: str


class ConceptEvidenceHistoryOut(BaseModel):
    event_id: UUID
    item_format: str
    is_correct: bool
    score: float
    self_confidence: float
    response_latency_ms: int
    selected_distractor_tag: str | None
    created_at: datetime


class ConceptDetailResponse(BaseModel):
    concept_id: UUID
    slug: str
    name: str
    summary: str
    domain_name: str
    difficulty_prior: float
    est_minutes_low: int
    est_minutes_high: int
    review_status: str
    mastery_prob: float
    epistemic_uncertainty: float
    aleatoric_uncertainty: float | None
    ci_lower: float
    ci_upper: float
    fragile_risk_score: float
    corroborated_fragile_count: int
    knowledge_state: str
    upstream_prerequisites: list[ConceptNeighborOut]
    downstream_impacts: list[ConceptNeighborOut]
    evidence_history: list[ConceptEvidenceHistoryOut]
