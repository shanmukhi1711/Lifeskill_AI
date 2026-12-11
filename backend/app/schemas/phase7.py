"""Schemas for Phase 7: PDF-to-KG Review, Grounded AI Assistant, and Intervention Forensics."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class UploadedDocumentOut(BaseModel):
    document_id: UUID
    original_filename: str
    sha256_hex: str
    byte_size: int
    page_count: int | None
    extraction_status: str
    created_at: datetime


class ExtractedConceptCandidateOut(BaseModel):
    concept_id: UUID
    name: str
    summary: str
    domain_name: str
    source_document_id: UUID | None
    document_filename: str | None
    source_page_start: int | None
    source_page_end: int | None
    extraction_confidence: float | None
    review_status: str


class ExtractedEdgeCandidateOut(BaseModel):
    edge_id: UUID
    source_concept_id: UUID
    source_concept_name: str
    target_concept_id: UUID
    target_concept_name: str
    edge_kind: str
    weight: float
    extraction_confidence: float | None
    source_document_id: UUID | None
    document_filename: str | None
    source_page: int | None
    source_quote: str | None
    review_status: str


class PdfReviewQueueResponse(BaseModel):
    documents: list[UploadedDocumentOut]
    extracted_concepts: list[ExtractedConceptCandidateOut]
    extracted_edges: list[ExtractedEdgeCandidateOut]
    governance_disclosure: str


class ReviewEdgeRequest(BaseModel):
    action: str = Field(pattern="^(accept|edit|reject)$")
    edge_kind: str | None = Field(
        default=None,
        pattern="^(expert_prerequisite|transfer_link|statistical_dependency)$",
    )
    weight: float | None = Field(default=None, ge=0.1, le=1.0)


class ReviewConceptRequest(BaseModel):
    action: str = Field(pattern="^(accept|edit|reject)$")
    name: str | None = Field(default=None, min_length=2, max_length=180)
    summary: str | None = Field(default=None, min_length=5, max_length=2000)


class AssistantChatRequest(BaseModel):
    concept_id: UUID | None = None
    question: str = Field(min_length=2, max_length=2000)
    mode: str = Field(
        default="socratic_hint",
        pattern="^(socratic_hint|explain_concept|check_understanding)$",
    )


class AssistantCitationOut(BaseModel):
    document_id: UUID
    document_filename: str
    page_number: int
    excerpt: str


class AssistantGroundedStateOut(BaseModel):
    concept_id: UUID
    concept_name: str
    domain_name: str
    mastery_prob: float
    epistemic_uncertainty: float
    ci_lower: float
    ci_upper: float
    fragile_risk_score: float
    knowledge_state: str
    model_version: str


class AssistantChatResponse(BaseModel):
    reply_md: str
    socratic_prompts: list[str]
    mode: str
    grounded_state: AssistantGroundedStateOut | None
    citations: list[AssistantCitationOut]
    grounding_disclosure: str
    llm_provider_mode: str


class ForensicsInterventionRowOut(BaseModel):
    intervention_id: UUID
    concept_name: str
    intervention_arm: str
    is_randomized_assignment: bool
    baseline_mastery: float
    immediate_post_score: float | None
    retention_7d_score: float | None
    retention_21d_score: float | None
    created_at: datetime


class InterruptedTimeSeriesOut(BaseModel):
    its_gate_passed: bool
    pre_observations: int
    post_observations: int
    unmet_assumptions: list[str]
    level_change_estimate: float | None
    slope_change_estimate: float | None
    p_value_exploratory: float | None
    causal_claim_permitted: bool
    interpretation: str


class LongitudinalForensicsResponse(BaseModel):
    total_interventions: int
    completed_7d_count: int
    completed_21d_count: int
    mean_baseline: float | None
    mean_immediate_post: float | None
    mean_7d_retention: float | None
    mean_21d_retention: float | None
    trajectories: list[ForensicsInterventionRowOut]
    its_analysis: InterruptedTimeSeriesOut
    exploratory_disclosure: str
