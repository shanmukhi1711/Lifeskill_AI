"""Schemas for ML Research & Evaluation Center."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class CalibrationBinOut(BaseModel):
    bin_low: float
    bin_high: float
    mean_predicted: float
    empirical_accuracy: float
    count: int


class ModelEvaluationRunOut(BaseModel):
    id: UUID
    model_name: str
    split_strategy: str
    dataset_name: str
    sample_size: int
    roc_auc: float | None
    pr_auc: float | None
    log_loss: float | None
    brier_score: float | None
    ece: float | None
    precision_at_k: float | None
    ndcg_at_k: float | None
    is_transfer_enabled: bool
    artifact_uri: str | None
    questions_to_target_uncertainty: float | None = None
    mean_epistemic_uncertainty: float | None = None
    mean_aleatoric_uncertainty: float | None = None
    bootstrap_cis: dict[str, list[float]] = Field(default_factory=dict)
    calibration_curve: list[CalibrationBinOut] = Field(default_factory=list)
    gate_metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class TransferAblationOut(BaseModel):
    pair_label: str
    transfer_model: str
    baseline_model: str
    dataset_name: str
    roc_auc_delta: float
    brier_delta: float
    log_loss_delta: float
    interpretation: str


class DatasetLicenseOut(BaseModel):
    dataset_key: str
    display_name: str
    license_terms: str
    commercial_allowed: bool
    bundled_in_repo: bool
    domain_gap_limitations: str
    canonical_adapter: str


class RunBenchmarkRequest(BaseModel):
    n_learners: int = Field(default=220, ge=30, le=500)
    interactions_per_learner: int = Field(default=26, ge=10, le=50)
    seed: int = Field(default=42, ge=1, le=99999)
    log_mlflow: bool = True


class ResearchOverviewResponse(BaseModel):
    runs: list[ModelEvaluationRunOut]
    transfer_ablations: list[TransferAblationOut]
    dataset_licenses: list[DatasetLicenseOut]
    leakage_policy_note: str
    data_sufficiency_gates: list[dict[str, Any]]
