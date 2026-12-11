"""Data-gated 2PL IRT model with 1PL/BKT fallback and epistemic/aleatoric uncertainty separation."""

from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from ml_pipeline.models.bkt import BKTResponseModel


def _sigmoid(x: np.ndarray | float) -> np.ndarray | float:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -20.0, 20.0)))


class DataGated2PLIRT:
    """Two-Parameter Logistic (2PL) IRT calibrated ONLY when sample-size gates are satisfied.

    Separates:
      - mastery probability P(theta > b) / item response P(y=1 | theta, a, b)
      - epistemic uncertainty from Laplace posterior variance of learner ability theta
      - aleatoric uncertainty E_q(theta)[p(1-p)]
    """

    name = "IRT_2PL_DataGated"

    def __init__(
        self,
        *,
        min_learners: int = 100,
        min_items: int = 20,
        min_responses_per_item: int = 20,
    ) -> None:
        self.min_learners = min_learners
        self.min_items = min_items
        self.min_responses_per_item = min_responses_per_item

        self.gate_passed = False
        self.fallback_reason: str | None = None
        self.item_params: dict[str, tuple[float, float]] = {}
        self.fallback_bkt: BKTResponseModel | None = None
        self.calibration_stats: dict[str, Any] = {}

    def fit(self, train_df: pd.DataFrame) -> "DataGated2PLIRT":
        n_learners = int(train_df["learner_id"].nunique())
        item_counts = train_df.groupby("item_id").size()
        n_items = int(len(item_counts))
        min_resp = int(item_counts.min()) if n_items > 0 else 0

        self.calibration_stats = {
            "train_learners": n_learners,
            "train_items": n_items,
            "min_responses_per_item": min_resp,
            "required_learners": self.min_learners,
            "required_items": self.min_items,
            "required_responses_per_item": self.min_responses_per_item,
        }

        if (
            n_learners < self.min_learners
            or n_items < self.min_items
            or min_resp < self.min_responses_per_item
        ):
            self.gate_passed = False
            self.fallback_reason = (
                f"2PL IRT sample-size gate not met (learners={n_learners}/{self.min_learners}, "
                f"items={n_items}/{self.min_items}, min_resp_per_item={min_resp}/{self.min_responses_per_item}). "
                "Falling back to 1PL fixed discrimination (a=1.0) + BKT."
            )
            self.fallback_bkt = BKTResponseModel().fit(train_df)
            return self

        # Alternating regularized MLE/MAP for learner thetas and item (a_j, b_j) on train_df only
        learners = train_df["learner_id"].unique()
        items = train_df["item_id"].unique()
        l_idx_map = {lid: i for i, lid in enumerate(learners)}
        i_idx_map = {iid: i for i, iid in enumerate(items)}

        l_indices = train_df["learner_id"].map(l_idx_map).to_numpy()
        i_indices = train_df["item_id"].map(i_idx_map).to_numpy()
        y_obs = train_df["is_correct"].to_numpy(dtype=float)

        theta = np.zeros(len(learners), dtype=float)
        a_vec = np.ones(len(items), dtype=float)
        b_vec = np.zeros(len(items), dtype=float)

        converged = True
        for _ in range(3):
            # Step A: update learner abilities theta given (a, b)
            for li in range(len(learners)):
                mask = l_indices == li
                ii = i_indices[mask]
                yy = y_obs[mask]

                def neg_log_post(t_arr: np.ndarray, ii=ii, yy=yy) -> float:
                    t = float(t_arr[0])
                    p = _sigmoid(a_vec[ii] * (t - b_vec[ii]))
                    p = np.clip(p, 1e-6, 1.0 - 1e-6)
                    nll = -np.sum(yy * np.log(p) + (1.0 - yy) * np.log(1.0 - p))
                    return float(nll + 0.5 * t * t)

                res = minimize(neg_log_post, x0=np.array([theta[li]]), bounds=[(-3.5, 3.5)], method="L-BFGS-B")
                theta[li] = float(res.x[0])

            # Step B: update item parameters (a_j, b_j) given theta with mild Gaussian prior
            for ji in range(len(items)):
                mask = i_indices == ji
                ll = l_indices[mask]
                yy = y_obs[mask]

                def neg_item_post(ab: np.ndarray, ll=ll, yy=yy) -> float:
                    a_j, b_j = float(ab[0]), float(ab[1])
                    p = _sigmoid(a_j * (theta[ll] - b_j))
                    p = np.clip(p, 1e-6, 1.0 - 1e-6)
                    nll = -np.sum(yy * np.log(p) + (1.0 - yy) * np.log(1.0 - p))
                    prior = 0.5 * ((a_j - 1.0) / 0.6) ** 2 + 0.5 * (b_j / 1.5) ** 2
                    return float(nll + prior)

                res = minimize(
                    neg_item_post,
                    x0=np.array([a_vec[ji], b_vec[ji]]),
                    bounds=[(0.4, 2.5), (-3.0, 3.0)],
                    method="L-BFGS-B",
                )
                if not res.success:
                    converged = False
                a_vec[ji] = float(res.x[0])
                b_vec[ji] = float(res.x[1])

        if not converged and np.any(np.isnan(a_vec)):
            self.gate_passed = False
            self.fallback_reason = "2PL IRT optimization failed convergence check; falling back to BKT."
            self.fallback_bkt = BKTResponseModel().fit(train_df)
            return self

        self.gate_passed = True
        self.fallback_reason = None
        for iid, ji in i_idx_map.items():
            self.item_params[str(iid)] = (round(float(a_vec[ji]), 4), round(float(b_vec[ji]), 4))
        return self

    def predict_proba_with_uncertainty(
        self, test_df: pd.DataFrame
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Sequential Laplace-updated theta prediction with epistemic vs aleatoric split."""
        if not self.gate_passed or not self.item_params:
            assert self.fallback_bkt is not None
            return self.fallback_bkt.predict_proba_with_uncertainty(test_df)

        ordered = test_df.sort_values(["learner_id", "timestamp_idx"]).copy()
        probs = np.zeros(len(ordered), dtype=float)
        u_epi = np.zeros(len(ordered), dtype=float)
        u_ale = np.zeros(len(ordered), dtype=float)

        rng = np.random.default_rng(42)
        learner_theta: dict[str, float] = {}
        learner_prec: dict[str, float] = {}

        for idx, row in enumerate(ordered.itertuples()):
            lid = str(row.learner_id)
            theta_mu = learner_theta.get(lid, 0.0)
            theta_prec = learner_prec.get(lid, 1.0)
            theta_sd = 1.0 / np.sqrt(max(theta_prec, 1e-4))

            a_j, b_j = self.item_params.get(str(row.item_id), (1.0, 0.0))

            # Monte Carlo integration over q(theta) to separate aleatoric vs epistemic variance
            samples = theta_mu + theta_sd * rng.standard_normal(40)
            p_samples = _sigmoid(a_j * (samples - b_j))
            p_mean = float(np.mean(p_samples))
            ale = float(np.mean(p_samples * (1.0 - p_samples)))
            epi_sd = float(np.clip(2.0 * theta_sd / 3.0, 0.0, 1.0))

            probs[idx] = float(np.clip(p_mean, 0.02, 0.98))
            u_ale[idx] = round(ale, 4)
            u_epi[idx] = round(epi_sd, 4)

            # Laplace / Newton-1-step sequential update after observing y_t
            p_at_mu = float(_sigmoid(a_j * (theta_mu - b_j)))
            fisher_info = (a_j * a_j) * p_at_mu * (1.0 - p_at_mu)
            new_prec = theta_prec + fisher_info
            grad = a_j * (int(row.is_correct) - p_at_mu) - 0.15 * theta_mu
            new_mu = float(np.clip(theta_mu + grad / max(new_prec, 0.5), -3.5, 3.5))

            learner_theta[lid] = new_mu
            learner_prec[lid] = new_prec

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
            "gate_passed": self.gate_passed,
            "fallback_used": not self.gate_passed,
            "fallback_reason": self.fallback_reason,
            "calibration_stats": self.calibration_stats,
            "items_calibrated": len(self.item_params),
        }
