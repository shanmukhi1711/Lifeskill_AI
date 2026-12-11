"""Interpretable Logistic Regression & XGBoost response predictors with data-sufficiency gates."""

from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

BASE_FEATURES = [
    "prior_concept_acc",
    "prior_concept_attempts",
    "train_item_pass_rate",
    "train_concept_pass_rate",
    "prev_latency_log",
    "prev_confidence",
]

TRANSFER_FEATURES = [
    "prior_learner_acc",
    "prior_learner_attempts_log",
    "prior_domain_acc",
]


class LogisticBaselineModel:
    """Data-gated Logistic Regression baseline over strictly causal prefix features."""

    def __init__(self, *, enable_transfer: bool = True) -> None:
        self.enable_transfer = enable_transfer
        self.name = "LogisticRegression_Transfer" if enable_transfer else "LogisticRegression_NoTransfer"
        self.features = BASE_FEATURES + (TRANSFER_FEATURES if enable_transfer else [])
        self.pipeline: Pipeline | None = None
        self.gate_passed = False
        self.fallback_reason: str | None = None
        self.fallback_prob = 0.5

    def fit(self, train_df: pd.DataFrame) -> "LogisticBaselineModel":
        n_events = len(train_df)
        n_learners = train_df["learner_id"].nunique()
        self.fallback_prob = float(train_df["is_correct"].mean())

        if n_events < 500 or n_learners < 30:
            self.gate_passed = False
            self.fallback_reason = (
                f"Sparse cohort ({n_events} events, {n_learners} learners; "
                "requires >= 500 events and >= 30 learners). Using empirical prior fallback."
            )
            return self

        self.gate_passed = True
        self.fallback_reason = None
        self.pipeline = Pipeline(
            [
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(C=1.0, max_iter=500, random_state=42)),
            ]
        )
        self.pipeline.fit(train_df[self.features], train_df["is_correct"].astype(int))
        return self

    def predict_proba(self, test_df: pd.DataFrame) -> np.ndarray:
        if not self.gate_passed or self.pipeline is None:
            return np.full(len(test_df), self.fallback_prob, dtype=float)
        return self.pipeline.predict_proba(test_df[self.features])[:, 1]

    def metadata(self) -> dict[str, Any]:
        return {
            "gate_passed": self.gate_passed,
            "fallback_used": not self.gate_passed,
            "fallback_reason": self.fallback_reason,
            "features_count": len(self.features),
        }


class XGBoostPredictorModel:
    """Data-gated XGBoost classifier over causal prefix + optional cross-domain transfer features."""

    def __init__(self, *, enable_transfer: bool = True) -> None:
        self.enable_transfer = enable_transfer
        self.name = "XGBoost_Transfer" if enable_transfer else "XGBoost_NoTransfer"
        self.features = BASE_FEATURES + (TRANSFER_FEATURES if enable_transfer else [])
        self.model: XGBClassifier | None = None
        self.fallback_lr: LogisticBaselineModel | None = None
        self.gate_passed = False
        self.fallback_reason: str | None = None

    def fit(self, train_df: pd.DataFrame) -> "XGBoostPredictorModel":
        n_events = len(train_df)
        n_learners = train_df["learner_id"].nunique()

        if n_events < 1500 or n_learners < 50:
            self.gate_passed = False
            self.fallback_reason = (
                f"Insufficient sample volume for XGBoost ({n_events} events, {n_learners} learners; "
                "requires >= 1500 events and >= 50 learners). Falling back to Logistic/Prior."
            )
            self.fallback_lr = LogisticBaselineModel(enable_transfer=self.enable_transfer).fit(train_df)
            return self

        self.gate_passed = True
        self.fallback_reason = None
        self.model = XGBClassifier(
            n_estimators=120,
            max_depth=3,
            learning_rate=0.06,
            subsample=0.85,
            colsample_bytree=0.85,
            reg_lambda=2.0,
            eval_metric="logloss",
            random_state=42,
        )
        self.model.fit(train_df[self.features], train_df["is_correct"].astype(int))
        return self

    def predict_proba(self, test_df: pd.DataFrame) -> np.ndarray:
        if not self.gate_passed or self.model is None:
            assert self.fallback_lr is not None
            return self.fallback_lr.predict_proba(test_df)
        return self.model.predict_proba(test_df[self.features])[:, 1]

    def metadata(self) -> dict[str, Any]:
        return {
            "gate_passed": self.gate_passed,
            "fallback_used": not self.gate_passed,
            "fallback_reason": self.fallback_reason,
            "features_count": len(self.features),
        }
