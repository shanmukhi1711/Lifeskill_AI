"""Knowledge graph, concept, edge, and target role schemas."""

from uuid import UUID

from pydantic import BaseModel, Field


class DomainOut(BaseModel):
    id: UUID
    slug: str
    name: str
    description: str
    display_order: int


class ConceptOut(BaseModel):
    id: UUID
    slug: str
    name: str
    summary: str
    domain_id: UUID
    domain_slug: str
    domain_name: str
    difficulty_prior: float
    est_minutes_low: int
    est_minutes_high: int
    is_seed: bool
    review_status: str
    source_document_id: UUID | None = None
    source_page_start: int | None = None
    source_page_end: int | None = None
    extraction_confidence: float | None = None


class ConceptEdgeOut(BaseModel):
    id: UUID
    source_concept_id: UUID
    target_concept_id: UUID
    edge_kind: str
    weight: float
    review_status: str
    causal_assumption_doc: str | None = None
    source_document_id: UUID | None = None
    source_page: int | None = None
    extraction_confidence: float | None = None


class LearnerConceptStateOut(BaseModel):
    concept_id: UUID
    mastery_prob: float = Field(ge=0.0, le=1.0)
    epistemic_uncertainty: float = Field(ge=0.0, le=1.0)
    aleatoric_uncertainty: float | None = None
    ci_lower: float
    ci_upper: float
    fragile_risk_score: float
    knowledge_state: str
    model_name: str
    model_version: str


class KnowledgeGraphResponse(BaseModel):
    domains: list[DomainOut]
    concepts: list[ConceptOut]
    edges: list[ConceptEdgeOut]
    learner_states: list[LearnerConceptStateOut]
    epistemic_disclosure: str
    dag_verified: bool


class TargetRoleOut(BaseModel):
    id: UUID
    slug: str
    name: str
    description: str
    required_concept_count: int
