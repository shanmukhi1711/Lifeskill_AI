"""Schemas for Adaptive Diagnostic sessions, explainability, and answer submission."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class SelectionExplainability(BaseModel):
    target_concept_id: UUID
    target_concept_name: str
    domain_name: str
    reason_summary: str
    current_mastery: float
    current_epistemic_uncertainty: float
    expected_uncertainty_reduction: float
    role_relevance: float
    prerequisite_readiness: float


class DiagnosticItemOut(BaseModel):
    item_id: UUID
    concept_id: UUID
    concept_name: str
    domain_name: str
    item_format: str
    prompt_md: str
    options_json: dict[str, Any] | list[Any]
    difficulty_b: float
    median_latency_ms: int


class StartSessionRequest(BaseModel):
    session_kind: str = Field(
        default="adaptive_diagnose",
        pattern="^(onboarding|adaptive_diagnose|root_cause_probe)$",
    )
    target_concept_id: UUID | None = None


class DiagnosticSessionStateResponse(BaseModel):
    session_id: UUID
    session_kind: str
    model_version: str
    answered_count: int
    current_item: DiagnosticItemOut | None
    explainability: SelectionExplainability | None
    epistemic_disclosure: str


class SubmitAnswerRequest(BaseModel):
    item_id: UUID
    answer_payload: dict[str, Any]
    self_confidence: float = Field(ge=0.0, le=1.0)
    response_latency_ms: int = Field(ge=0, le=3600000)


class ConceptEpistemicSnapshot(BaseModel):
    concept_id: UUID
    concept_name: str
    mastery_prob: float
    epistemic_uncertainty: float
    ci_lower: float
    ci_upper: float
    fragile_risk_score: float
    corroborated_fragile_count: int
    knowledge_state: str
    n_effective: float


class SubmitAnswerResponse(BaseModel):
    event_id: UUID
    is_correct: bool
    score: float
    feedback_summary: str
    selected_distractor_tag: str | None
    before_state: ConceptEpistemicSnapshot
    after_state: ConceptEpistemicSnapshot
    uncertainty_reduction: float
    mastery_delta: float
    fragility_breakdown: dict[str, float]
    next_item: DiagnosticItemOut | None
    next_explainability: SelectionExplainability | None
    recorded_at: datetime
