"""Schemas for Phase 6: Revision Center, 7/21-Day Retention, Practice Lab, and Knowledge Passport."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.diagnostic import ConceptEpistemicSnapshot, DiagnosticItemOut


class LogInterventionRequest(BaseModel):
    concept_id: UUID
    immediate_post_score: float = Field(ge=0.0, le=1.0)
    randomize_arm: bool = False
    intervention_arm: str = Field(
        default="primary_guided",
        pattern="^(primary_guided|spaced_retrieval_alt|worked_examples)$",
    )


class RetentionScheduleOut(BaseModel):
    schedule_id: UUID
    concept_id: UUID
    concept_name: str
    domain_name: str
    intervention_arm: str
    is_randomized_assignment: bool
    baseline_mastery: float
    immediate_post_score: float | None
    due_7d_at: datetime
    retention_7d_score: float | None
    due_21d_at: datetime
    retention_21d_score: float | None
    status: str
    is_overdue: bool


class DecayRiskConceptOut(BaseModel):
    concept_id: UUID
    concept_name: str
    domain_name: str
    mastery_prob: float
    epistemic_uncertainty: float
    estimated_recall: float
    recall_ci_low: float
    recall_ci_high: float
    stability_days: float
    days_since_evidence: float
    knowledge_state: str
    is_due_for_review: bool


class ArmComparisonOut(BaseModel):
    intervention_arm: str
    count: int
    mean_baseline: float
    mean_immediate_post: float | None
    mean_7d_retention: float | None
    mean_21d_retention: float | None


class RevisionOverviewResponse(BaseModel):
    overdue_count: int
    due_soon_count: int
    schedules: list[RetentionScheduleOut]
    decay_risks: list[DecayRiskConceptOut]
    arm_comparisons: list[ArmComparisonOut]
    decay_disclosure: str
    retention_study_disclosure: str


class RescheduleRequest(BaseModel):
    due_7d_at: datetime | None = None
    due_21d_at: datetime | None = None


class RetentionReassessStartResponse(BaseModel):
    schedule_id: UUID
    session_id: UUID
    checkpoint_kind: str
    concept_id: UUID
    concept_name: str
    item: DiagnosticItemOut


class RetentionReassessSubmitRequest(BaseModel):
    session_id: UUID
    item_id: UUID
    answer_payload: dict[str, Any]
    self_confidence: float = Field(ge=0.0, le=1.0)
    response_latency_ms: int = Field(ge=0, le=3600000)


class RetentionReassessSubmitResponse(BaseModel):
    schedule_id: UUID
    checkpoint_kind: str
    is_correct: bool
    score: float
    feedback_summary: str
    updated_status: str
    after_state: ConceptEpistemicSnapshot


class PracticeTaskOut(BaseModel):
    task_slug: str
    concept_id: UUID
    concept_slug: str
    concept_name: str
    domain_name: str
    title: str
    task_format: str
    prompt_md: str
    starter_code: str
    rubric_criteria: list[str]
    test_cases_preview: list[dict[str, Any]]
    recommended_execution_mode: str


class PracticeSubmitRequest(BaseModel):
    task_slug: str
    submitted_code: str = Field(min_length=1, max_length=12000)
    self_confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    response_latency_ms: int = Field(default=45000, ge=0, le=3600000)
    execution_mode_requested: str = Field(
        default="server_container",
        pattern="^(server_container|client_pyodide_wasm|client_sqlite_wasm)$",
    )
    client_reported_passed: int | None = None
    client_reported_total: int | None = None


class PracticeTestResultOut(BaseModel):
    name: str
    passed: bool
    detail: str


class PracticeSubmitResponse(BaseModel):
    submission_id: UUID
    task_slug: str
    concept_name: str
    execution_mode_used: str
    execution_boundary_note: str
    passed_tests: int
    total_tests: int
    score: float
    runtime_ms: int
    rubric_passed: bool
    test_results: list[PracticeTestResultOut]
    updated_state: ConceptEpistemicSnapshot


class PassportSkillClaimOut(BaseModel):
    concept_name: str
    domain_name: str
    mastery_prob: float
    epistemic_uncertainty: float
    ci_lower: float
    ci_upper: float
    knowledge_state: str
    evidence_provenance: list[str]
    last_evidence_at: str | None


class PassportOut(BaseModel):
    passport_id: UUID
    payload_sha256: str
    signature_alg: str
    signature_b64: str
    signing_key_id: str
    model_version: str
    issued_at: datetime
    revoked_at: datetime | None
    share_token: str | None = None
    claims_count: int
    provenance_summary: dict[str, int]
    claims: list[PassportSkillClaimOut]
    accreditation_disclosure: str


class IssuePassportRequest(BaseModel):
    include_only_assessed: bool = True
    expires_days: int | None = Field(default=90, ge=1, le=365)


class PublicPassportVerifyResponse(BaseModel):
    passport_id: UUID
    verification_status: str
    is_revoked: bool
    sha256_verified: bool
    signature_valid: bool
    payload_sha256: str
    signature_alg: str
    signing_key_id: str
    public_key_pem: str
    model_version: str
    issued_at: datetime
    subject_pseudonym: str
    provenance_summary: dict[str, int]
    claims: list[PassportSkillClaimOut]
    accreditation_disclosure: str
