"""Schemas for Guided Onboarding and Bayesian prior initialization."""

from datetime import date
from uuid import UUID

from pydantic import BaseModel, Field


class DomainSelfAssessment(BaseModel):
    domain_slug: str
    confidence_level: float = Field(ge=0.0, le=1.0)


class OnboardingRequest(BaseModel):
    target_role_slug: str
    experience_level: str = Field(
        pattern="^(beginner|intermediate|advanced|career_switcher)$"
    )
    weekly_minutes_budget: int = Field(ge=30, le=4200)
    target_deadline: date | None = None
    domain_assessments: list[DomainSelfAssessment] = Field(default_factory=list)


class PriorConceptSummary(BaseModel):
    concept_id: UUID
    concept_name: str
    domain_name: str
    prior_mastery: float
    epistemic_uncertainty: float
    knowledge_state: str
    role_importance: float


class DiagnosticPlanStep(BaseModel):
    rank: int
    concept_id: UUID
    concept_name: str
    domain_name: str
    reason: str
    estimated_minutes_low: int
    estimated_minutes_high: int


class OnboardingResponse(BaseModel):
    goal_id: UUID
    target_role_slug: str
    target_role_name: str
    experience_level: str
    weekly_minutes_budget: int
    target_deadline: date | None
    initialized_concepts_count: int
    priors_preview: list[PriorConceptSummary]
    diagnostic_plan: list[DiagnosticPlanStep]
    epistemic_note: str
