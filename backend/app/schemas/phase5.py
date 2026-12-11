"""Schemas for Phase 5: Root-Cause Hypotheses, 2-Q Probes, Career Skill Gaps, and What-If Path."""

from datetime import date
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.diagnostic import ConceptEpistemicSnapshot, DiagnosticItemOut


class RootCauseHypothesisOut(BaseModel):
    hypothesis_id: UUID
    target_concept_id: UUID
    target_concept_name: str
    candidate_ancestor_id: UUID
    candidate_ancestor_name: str
    domain_name: str
    rank_order: int
    posterior_score: float = Field(ge=0.0, le=1.0)
    deficiency_prior: float
    topological_influence: float
    ancestor_mastery: float
    ancestor_epistemic_uncertainty: float
    ancestor_fragile_risk: float
    ancestor_knowledge_state: str
    status: str
    rationale: str
    evidence_summary: dict[str, Any] = Field(default_factory=dict)


class RootCauseAnalysisResponse(BaseModel):
    target_concept_id: UUID
    target_concept_name: str
    target_mastery: float
    target_epistemic_uncertainty: float
    target_fragile_risk: float
    hypotheses: list[RootCauseHypothesisOut]
    epistemic_disclosure: str


class ProbeSessionResponse(BaseModel):
    session_id: UUID
    hypothesis_id: UUID
    candidate_ancestor_id: UUID
    candidate_ancestor_name: str
    target_concept_name: str
    questions_total: int = 2
    questions_answered: int
    current_item: DiagnosticItemOut | None
    hypothesis_status: str
    probe_disclosure: str


class ProbeSubmitRequest(BaseModel):
    item_id: UUID
    answer_payload: dict[str, Any]
    self_confidence: float = Field(ge=0.0, le=1.0)
    response_latency_ms: int = Field(ge=0, le=3600000)


class ProbeSubmitResponse(BaseModel):
    hypothesis_id: UUID
    hypothesis_status: str
    posterior_score_after: float
    questions_answered: int
    questions_total: int = 2
    is_correct: bool
    score: float
    feedback_summary: str
    selected_distractor_tag: str | None
    before_state: ConceptEpistemicSnapshot
    after_state: ConceptEpistemicSnapshot
    fragility_breakdown: dict[str, float]
    next_item: DiagnosticItemOut | None
    probe_summary: str | None
    probe_disclosure: str


class RoleGapConceptOut(BaseModel):
    concept_id: UUID
    concept_name: str
    domain_name: str
    required_mastery: float
    importance_weight: float
    current_mastery: float
    epistemic_uncertainty: float
    fragile_risk_score: float
    knowledge_state: str
    gap_amount: float
    est_minutes_low: int
    est_minutes_high: int
    transfer_prior_boost: float


class RoleReadinessSummaryOut(BaseModel):
    role_id: UUID
    role_slug: str
    role_name: str
    description: str
    required_concepts_count: int
    concepts_meeting_target: int
    readiness_score: float
    readiness_ci_low: float
    readiness_ci_high: float
    no_transfer_baseline_readiness: float
    transfer_prior_delta: float
    remaining_effort_hours_low: float
    remaining_effort_hours_high: float
    top_gaps: list[RoleGapConceptOut]


class CareerGapsResponse(BaseModel):
    roles: list[RoleReadinessSummaryOut]
    transfer_validation_note: str


class RoleComparisonResponse(BaseModel):
    role_a: RoleReadinessSummaryOut
    role_b: RoleReadinessSummaryOut
    shared_concepts_count: int
    only_role_a_gaps: list[RoleGapConceptOut]
    only_role_b_gaps: list[RoleGapConceptOut]
    shared_gaps: list[RoleGapConceptOut]
    transfer_validation_note: str


class WhatIfSimulateRequest(BaseModel):
    target_role_slug: str | None = None
    minutes_per_day: int = Field(default=45, ge=15, le=300)
    target_deadline: date | None = None
    prioritize_domain_slug: str | None = None
    weight_unlock: float = Field(default=0.30, ge=0.0, le=1.0)
    weight_gap: float = Field(default=0.25, ge=0.0, le=1.0)
    weight_role: float = Field(default=0.20, ge=0.0, le=1.0)
    weight_readiness: float = Field(default=0.15, ge=0.0, le=1.0)
    weight_effort: float = Field(default=0.10, ge=0.0, le=1.0)


class LearningPathStepOut(BaseModel):
    rank: int
    concept_id: UUID
    concept_name: str
    domain_slug: str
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
    projected_week: int
    mastery_prob: float
    epistemic_uncertainty: float
    knowledge_state: str
    rationale: str


class LearningPathResponse(BaseModel):
    target_role_name: str | None
    minutes_per_day: int
    weekly_minutes: int
    normalized_weights: dict[str, float]
    total_effort_hours_low: float
    total_effort_hours_high: float
    estimated_weeks_low: float
    estimated_weeks_high: float
    meets_deadline: bool | None
    steps: list[LearningPathStepOut]
    heuristic_disclosure: str
    scenario_disclosure: str
