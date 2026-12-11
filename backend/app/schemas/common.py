"""Shared API response schemas."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    database_connected: bool
    rls_enforcement_mode: str


class ErrorResponse(BaseModel):
    detail: str
