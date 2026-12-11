"""Evaluation metrics, calibration curves, bootstrap CIs, and uncertainty-efficiency metrics."""

from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score


def compute_calibration_curve(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    n_bins: int = 10,
) -> tuple[float, list[dict[str, float | int]]]:
    """Compute Expected Calibration Error (ECE) and binned reliability curve."""
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    curve: list[dict[str, float | int]] = []
    n_total = len(y_true)

    for idx in range(n_bins):
        lo, hi = bins[idx], bins[idx + 1]
        if idx == n_bins - 1:
            mask = (y_prob >= lo) & (y_prob <= hi)
        else:
            mask = (y_prob >= lo) & (y_prob < hi)
        count = int(mask.sum())
        if count == 0:
            continue
        mean_pred = float(y_prob[mask].mean())
        empirical_acc = float(y_true[mask].mean())
        ece += (count / max(n_total, 1)) * abs(empirical_acc - mean_pred)
        curve.append(
            {
                "bin_low": round(float(lo), 2),
                "bin_high": round(float(hi), 2),
                "mean_predicted": round(mean_pred, 4),
                "empirical_accuracy": round(empirical_acc, 4),
                "count": count,
            }
        )
    return round(float(ece), 4), curve


def bootstrap_metric_ci(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    *,
    n_bootstrap: int = 200,
    seed: int = 42,
) -> dict[str, list[float]]:
    """Compute 95% bootstrap confidence intervals for ROC-AUC and Brier Score."""
    rng = np.random.default_rng(seed)
    n = len(y_true)
    aucs: list[float] = []
    briers: list[float] = []

    for _ in range(n_bootstrap):
        idx = rng.integers(0, n, size=n)
        yt = y_true[idx]
        yp = y_prob[idx]
        if len(np.unique(yt)) < 2:
            continue
        aucs.append(float(roc_auc_score(yt, yp)))
        briers.append(float(brier_score_loss(yt, yp)))

    auc_ci = (
        [round(float(np.percentile(aucs, 2.5)), 4), round(float(np.percentile(aucs, 97.5)), 4)]
        if aucs
        else [0.5, 0.5]
    )
    brier_ci = (
        [round(float(np.percentile(briers, 2.5)), 4), round(float(np.percentile(briers, 97.5)), 4)]
        if briers
        else [0.0, 1.0]
    )
    return {"roc_auc_ci95": auc_ci, "brier_ci95": brier_ci}


def compute_questions_to_target_uncertainty(
    df: pd.DataFrame,
    *,
    target_wilson_width: float = 0.55,
) -> float:
    """Estimate median item count per learner required to reach target epistemic uncertainty."""
    z = 1.96
    counts_needed: list[int] = []
    for _, grp in df.groupby("learner_id", sort=False):
        n_eff = 0
        k_eff = 0
        reached = len(grp)
        for step_idx, row in enumerate(grp.itertuples(), start=1):
            n_eff += 1
            k_eff += int(row.is_correct)
            p_hat = k_eff / n_eff
            z2_n = (z * z) / n_eff
            denom = 1.0 + z2_n
            half = (z * np.sqrt((p_hat * (1 - p_hat)) / n_eff + (z * z) / (4 * n_eff * n_eff))) / denom
            width = min(1.0, 2.0 * float(half))
            if width <= target_wilson_width:
                reached = step_idx
                break
        counts_needed.append(reached)
    return round(float(np.median(counts_needed)), 2) if counts_needed else 0.0


def compute_ranking_metrics(
    test_df: pd.DataFrame,
    y_prob: np.ndarray,
    *,
    k: int = 5,
) -> tuple[float, float]:
    """Compute Precision@K and NDCG@K for prioritizing struggled/gap interactions (1 - y_true)."""
    work = test_df[["learner_id", "is_correct"]].copy()
    work["gap_true"] = 1 - work["is_correct"].astype(int)
    work["gap_score"] = 1.0 - np.clip(y_prob, 1e-6, 1.0 - 1e-6)

    precisions: list[float] = []
    ndcgs: list[float] = []
    for _, grp in work.groupby("learner_id", sort=False):
        if len(grp) < k:
            continue
        ranked = grp.sort_values("gap_score", ascending=False).head(k)
        rels = ranked["gap_true"].to_numpy()
        precisions.append(float(rels.mean()))

        dcg = float(sum(rel / np.log2(idx + 2) for idx, rel in enumerate(rels)))
        ideal_rels = np.sort(grp["gap_true"].to_numpy())[::-1][:k]
        idcg = float(sum(rel / np.log2(idx + 2) for idx, rel in enumerate(ideal_rels)))
        ndcgs.append(dcg / idcg if idcg > 0 else 1.0)

    p_at_k = round(float(np.mean(precisions)), 4) if precisions else 0.0
    ndcg_at_k = round(float(np.mean(ndcgs)), 4) if ndcgs else 0.0
    return p_at_k, ndcg_at_k


def evaluate_predictions(
    test_df: pd.DataFrame,
    y_prob: np.ndarray,
    *,
    seed: int = 42,
) -> dict[str, Any]:
    """Compute complete classification, calibration, bootstrap CI, and ranking metrics."""
    y_true = test_df["is_correct"].to_numpy(dtype=int)
    y_p = np.clip(np.asarray(y_prob, dtype=float), 1e-5, 1.0 - 1e-5)

    roc_auc = round(float(roc_auc_score(y_true, y_p)), 4)
    pr_auc = round(float(average_precision_score(y_true, y_p)), 4)
    loss = round(float(log_loss(y_true, y_p)), 4)
    brier = round(float(brier_score_loss(y_true, y_p)), 4)
    ece, curve = compute_calibration_curve(y_true, y_p, n_bins=10)
    cis = bootstrap_metric_ci(y_true, y_p, n_bootstrap=200, seed=seed)
    p_at_5, ndcg_at_5 = compute_ranking_metrics(test_df, y_p, k=5)
    q_to_u = compute_questions_to_target_uncertainty(test_df, target_wilson_width=0.55)

    return {
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "log_loss": loss,
        "brier_score": brier,
        "ece": ece,
        "precision_at_k": p_at_5,
        "ndcg_at_k": ndcg_at_5,
        "questions_to_target_uncertainty": q_to_u,
        "bootstrap_cis": cis,
        "calibration_curve": curve,
    }
