"""Reproducible ML evaluation suite & MLflow tracking runner."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import mlflow
import pandas as pd

from ml_pipeline.datasets.adapters import (
    generate_semi_synthetic_cohort,
    get_license_docs,
)
from ml_pipeline.metrics import evaluate_predictions
from ml_pipeline.models.bkt import BKTResponseModel
from ml_pipeline.models.dkt import DataGatedDKTModel
from ml_pipeline.models.graph_propagation import GraphAwarePropagationModel
from ml_pipeline.models.irt_2pl import DataGated2PLIRT
from ml_pipeline.models.tabular import LogisticBaselineModel, XGBoostPredictorModel
from ml_pipeline.splits import split_learner_temporal

PIPELINE_ROOT = Path(__file__).resolve().parent
DEFAULT_ARTIFACT_PATH = PIPELINE_ROOT / "artifacts" / "latest_benchmark.json"


def run_benchmark_suite(
    *,
    n_learners: int = 220,
    interactions_per_learner: int = 28,
    n_items: int = 36,
    seed: int = 42,
    dataset_name: str = "lifeskill_semi_synthetic_v1",
    log_mlflow: bool = True,
    save_artifact: bool = True,
    external_df: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Run all Phase 4 models under zero-leakage learner + temporal splits."""
    df = (
        external_df.copy()
        if external_df is not None
        else generate_semi_synthetic_cohort(
            n_learners=n_learners,
            interactions_per_learner=interactions_per_learner,
            n_items=n_items,
            seed=seed,
        )
    )
    train_df, test_df = split_learner_temporal(df, test_size=0.25, seed=seed)

    # Fit & evaluate baseline + gated + transfer ablation models
    bkt = BKTResponseModel().fit(train_df)
    bkt_prob, bkt_u_epi, bkt_u_ale = bkt.predict_proba_with_uncertainty(test_df)

    lr_transfer = LogisticBaselineModel(enable_transfer=True).fit(train_df)
    lr_no_transfer = LogisticBaselineModel(enable_transfer=False).fit(train_df)
    xgb_transfer = XGBoostPredictorModel(enable_transfer=True).fit(train_df)
    irt_2pl = DataGated2PLIRT(min_learners=100, min_items=20, min_responses_per_item=20).fit(train_df)
    irt_prob, irt_u_epi, irt_u_ale = irt_2pl.predict_proba_with_uncertainty(test_df)

    graph_transfer = GraphAwarePropagationModel(enable_transfer=True).fit(train_df)
    graph_no_transfer = GraphAwarePropagationModel(enable_transfer=False).fit(train_df)
    dkt_model = DataGatedDKTModel(
        min_learners=500,
        min_events=10000,
        min_median_seq_len=15,
        min_auc_gain=0.01,
        seed=seed,
    ).fit(train_df)
    dkt_prob, dkt_u_epi, dkt_u_ale = dkt_model.predict_proba_with_uncertainty(test_df)

    model_specs = [
        (bkt.name, bkt_prob, False, bkt.metadata(), float(bkt_u_epi.mean()), float(bkt_u_ale.mean())),
        (lr_no_transfer.name, lr_no_transfer.predict_proba(test_df), False, lr_no_transfer.metadata(), None, None),
        (lr_transfer.name, lr_transfer.predict_proba(test_df), True, lr_transfer.metadata(), None, None),
        (xgb_transfer.name, xgb_transfer.predict_proba(test_df), True, xgb_transfer.metadata(), None, None),
        (irt_2pl.name, irt_prob, False, irt_2pl.metadata(), float(irt_u_epi.mean()), float(irt_u_ale.mean())),
        (graph_no_transfer.name, graph_no_transfer.predict_proba(test_df), False, graph_no_transfer.metadata(), None, None),
        (graph_transfer.name, graph_transfer.predict_proba(test_df), True, graph_transfer.metadata(), None, None),
        (dkt_model.name, dkt_prob, True, dkt_model.metadata(), float(dkt_u_epi.mean()), float(dkt_u_ale.mean())),
    ]

    mlruns_uri = (PIPELINE_ROOT / "mlruns").resolve().as_uri()
    if log_mlflow:
        mlflow.set_tracking_uri(mlruns_uri)
        mlflow.set_experiment("lifeskill_ai_phase4_benchmark")

    results: list[dict[str, Any]] = []
    for model_name, y_prob, is_transfer, meta, mean_u_epi, mean_u_ale in model_specs:
        metrics = evaluate_predictions(test_df, y_prob, seed=seed)
        run_record = {
            "model_name": model_name,
            "split_strategy": "learner_grouped_75_25_causal_prefix",
            "dataset_name": dataset_name,
            "sample_size": int(len(df)),
            "train_size": int(len(train_df)),
            "test_size": int(len(test_df)),
            "train_learners": int(train_df["learner_id"].nunique()),
            "test_learners": int(test_df["learner_id"].nunique()),
            "is_transfer_enabled": is_transfer,
            "mean_epistemic_uncertainty": round(mean_u_epi, 4) if mean_u_epi is not None else None,
            "mean_aleatoric_uncertainty": round(mean_u_ale, 4) if mean_u_ale is not None else None,
            "gate_metadata": meta,
            **metrics,
            "artifact_uri": mlruns_uri,
        }

        if log_mlflow:
            with mlflow.start_run(run_name=f"{model_name}_{dataset_name}"):
                mlflow.log_params(
                    {
                        "model_name": model_name,
                        "dataset_name": dataset_name,
                        "n_learners": int(df["learner_id"].nunique()),
                        "sample_size": int(len(df)),
                        "is_transfer_enabled": is_transfer,
                        "gate_passed": meta.get("gate_passed", True),
                    }
                )
                mlflow.log_metrics(
                    {
                        "roc_auc": metrics["roc_auc"],
                        "pr_auc": metrics["pr_auc"],
                        "log_loss": metrics["log_loss"],
                        "brier_score": metrics["brier_score"],
                        "ece": metrics["ece"],
                        "precision_at_k": metrics["precision_at_k"],
                        "ndcg_at_k": metrics["ndcg_at_k"],
                        "questions_to_target_uncertainty": metrics["questions_to_target_uncertainty"],
                    }
                )
                mlflow.log_dict(
                    {
                        "calibration_curve": metrics["calibration_curve"],
                        "bootstrap_cis": metrics["bootstrap_cis"],
                        "gate_metadata": meta,
                    },
                    "evaluation_details.json",
                )
                active_run = mlflow.active_run()
                if active_run is not None:
                    run_record["artifact_uri"] = active_run.info.artifact_uri

        results.append(run_record)

    summary = {
        "generated_at": datetime.now(UTC).isoformat(),
        "dataset_name": dataset_name,
        "cohort_stats": {
            "total_interactions": int(len(df)),
            "total_learners": int(df["learner_id"].nunique()),
            "train_interactions": int(len(train_df)),
            "test_interactions": int(len(test_df)),
            "train_learners": int(train_df["learner_id"].nunique()),
            "test_learners": int(test_df["learner_id"].nunique()),
        },
        "models": results,
        "dataset_licenses": get_license_docs(),
    }

    if save_artifact:
        DEFAULT_ARTIFACT_PATH.parent.mkdir(parents=True, exist_ok=True)
        DEFAULT_ARTIFACT_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    return summary


if __name__ == "__main__":
    output = run_benchmark_suite()
    print(f"Benchmark completed: {len(output['models'])} models logged to MLflow & {DEFAULT_ARTIFACT_PATH}")
    for row in output["models"]:
        print(
            f"  {row['model_name']:32s} | AUC={row['roc_auc']:.4f} | Brier={row['brier_score']:.4f} "
            f"| ECE={row['ece']:.4f} | Gate={row['gate_metadata'].get('gate_passed')}"
        )
