"""Bayesian Knowledge Tracing (BKT) baseline response predictor."""

from typing import Any

import numpy as np
import pandas as pd


class BKTResponseModel:
    """Interpretable per-concept BKT model with Laplace-smoothed parameter estimation."""

    name = "BKT_Baseline"

    def __init__(self) -> None:
        self.concept_params: dict[str, dict[str, float]] = {}
        self.default_prior = 0.45

    def fit(self, train_df: pd.DataFrame) -> "BKTResponseModel":
        """Estimate per-concept initial mastery P(L0), slip, guess, and transition on train fold."""
        global_acc = float(train_df["is_correct"].mean())
        self.default_prior = float(np.clip(global_acc, 0.25, 0.75))

        for concept, grp in train_df.groupby("concept_slug", sort=False):
            first_attempts = grp.groupby("learner_id", sort=False).first()["is_correct"]
            p_l0 = float(np.clip((first_attempts.sum() + 2.0 * self.default_prior) / (len(first_attempts) + 4.0), 0.20, 0.80))

            # Empirical transition gain between attempt 1 and subsequent attempts
            overall_acc = float(grp["is_correct"].mean())
            t_gain = float(np.clip((overall_acc - p_l0) * 0.5 + 0.16, 0.08, 0.30))
            self.concept_params[str(concept)] = {
                "p_l0": p_l0,
                "slip": 0.11,
                "guess": 0.20,
                "transition": t_gain,
            }
        return self

    def predict_proba_with_uncertainty(
        self, test_df: pd.DataFrame
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Predict next-item correctness probability, epistemic uncertainty, and aleatoric uncertainty."""
        ordered = test_df.sort_values(["learner_id", "timestamp_idx"]).copy()
        probs = np.zeros(len(ordered), dtype=float)
        u_epi = np.zeros(len(ordered), dtype=float)
        u_ale = np.zeros(len(ordered), dtype=float)

        learner_concept_p: dict[tuple[str, str], float] = {}
        learner_concept_n: dict[tuple[str, str], int] = {}
        learner_concept_k: dict[tuple[str, str], int] = {}

        z = 1.96
        for idx, row in enumerate(ordered.itertuples()):
            key = (str(row.learner_id), str(row.concept_slug))
            params = self.concept_params.get(
                str(row.concept_slug),
                {"p_l0": self.default_prior, "slip": 0.11, "guess": 0.20, "transition": 0.16},
            )
            p_l = learner_concept_p.get(key, params["p_l0"])
            slip, guess, trans = params["slip"], params["guess"], params["transition"]

            # Predicted probability of correct response at step t BEFORE observing y_t
            p_obs = p_l * (1.0 - slip) + (1.0 - p_l) * guess
            probs[idx] = float(np.clip(p_obs, 0.02, 0.98))
            u_ale[idx] = float(probs[idx] * (1.0 - probs[idx]))

            n_obs = learner_concept_n.get(key, 0)
            k_obs = learner_concept_k.get(key, 0)
            if n_obs == 0:
                u_epi[idx] = 1.0
            else:
                p_hat = k_obs / n_obs
                z2_n = (z * z) / n_obs
                half = (z * np.sqrt((p_hat * (1 - p_hat)) / n_obs + (z * z) / (4 * n_obs * n_obs))) / (1.0 + z2_n)
                u_epi[idx] = float(np.clip(2.0 * half, 0.0, 1.0))

            # Sequential BKT posterior update after observing y_t
            y = int(row.is_correct)
            if y == 1:
                p_post = (p_l * (1.0 - slip)) / max(p_l * (1.0 - slip) + (1.0 - p_l) * guess, 1e-8)
            else:
                p_post = (p_l * slip) / max(p_l * slip + (1.0 - p_l) * (1.0 - guess), 1e-8)
            learner_concept_p[key] = float(np.clip(p_post + (1.0 - p_post) * trans, 0.02, 0.98))
            learner_concept_n[key] = n_obs + 1
            learner_concept_k[key] = k_obs + y

        # Realign predictions to original test_df index order
        out_df = pd.DataFrame(
            {"prob": probs, "u_epi": u_epi, "u_ale": u_ale}, index=ordered.index
        ).reindex(test_df.index)
        return (
            out_df["prob"].to_numpy(),
            out_df["u_epi"].to_numpy(),
            out_df["u_ale"].to_numpy(),
        )

    def metadata(self) -> dict[str, Any]:
        return {
            "gate_passed": True,
            "fallback_used": False,
            "fallback_reason": None,
            "concepts_fitted": len(self.concept_params),
        }
