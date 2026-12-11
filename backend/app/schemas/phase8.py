"""Phase 8 schemas: Settings preferences, bulk link revocation, JSON export, account deletion."""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class SettingsGoalOut(BaseModel):
    target_role_id: UUID | None
    target_role_slug: str | None
    target_role_name: str | None
    experience_level: str
    weekly_minutes_budget: int
    target_deadline: date | None


class SettingsRoleOptionOut(BaseModel):
    id: UUID
    slug: str
    name: str


class SettingsOverviewResponse(BaseModel):
    user_id: UUID
    email: str
    display_name: str
    created_at: datetime
    goal: SettingsGoalOut
    available_roles: list[SettingsRoleOptionOut]
    active_passports_count: int
    active_share_tokens_count: int
    uploaded_documents_count: int
    evidence_events_count: int
    privacy_disclosure: str


class UpdateSettingsRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=120)
    target_role_id: UUID | None = None
    experience_level: str | None = Field(
        default=None,
        pattern="^(beginner|intermediate|advanced|career_switcher)$",
    )
    weekly_minutes_budget: int | None = Field(default=None, ge=30, le=4200)
    target_deadline: date | None = None


class RevokeAllPassportsResponse(BaseModel):
    revoked_passports_count: int
    revoked_tokens_count: int
    message: str


class UserDataExportResponse(BaseModel):
    exported_at: datetime
    schema_version: str
    profile: dict[str, Any]
    goals: list[dict[str, Any]]
    concept_states: list[dict[str, Any]]
    diagnostic_sessions: list[dict[str, Any]]
    evidence_events: list[dict[str, Any]]
    root_cause_hypotheses: list[dict[str, Any]]
    learning_interventions: list[dict[str, Any]]
    retention_schedules: list[dict[str, Any]]
    code_submissions: list[dict[str, Any]]
    uploaded_documents: list[dict[str, Any]]
    document_page_chunks: list[dict[str, Any]]
    private_concepts: list[dict[str, Any]]
    private_edges: list[dict[str, Any]]
    knowledge_passports: list[dict[str, Any]]


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=200)
    confirmation_phrase: str = Field(min_length=1, max_length=64)


class DeleteAccountResponse(BaseModel):
    deleted: bool
    removed_upload_files: int
    message: str
