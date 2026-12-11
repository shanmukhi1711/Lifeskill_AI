"""ML Research & Evaluation Center service backed by real MLflow & ml_pipeline runs."""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.governance import ModelEvaluationRun
from app.schemas.research import (
    CalibrationBinOut,
    DatasetLicenseOut,
    ModelEvaluationRunOut,
    ResearchOverviewResponse,
    RunBenchmarkRequest,
    TransferAblationOut,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


DATA_SUFFICIENCY_GATES = [
    {
        "model": "BKT_Baseline",
        "threshold": "Always active (N >= 0)",
        "fallback": "None (always-available interpretable baseline)",
    },
    {
        "model": "LogisticRegression",
        "threshold": "N_events >= 500 and N_learners >= 30",
        "fallback": "Empirical training pass-rate / BKT prior",
    },
    {
        "model": "XGBoost",
        "threshold": "N_events >= 1500 and N_learners >= 50",
        "fallback": "Logistic Regression or BKT prior",
    },
    {
        "model": "IRT_2PL_DataGated",
        "threshold": "N_learners >= 100, N_items >= 20, min_responses_per_item >= 20, optimization convergence",
        "fallback": "1PL fixed discrimination (a=1.0) + BKT",
    },
    {
        "model": "PyTorch_DKT (Phase 7)",
        "threshold": "N_learners >= 500, N_events >= 10000, median seq_len >= 15, val AUC gain > 0.01 over XGBoost",
        "fallback": "XGBoost / BKT + Graph Propagation",
    },
]


def _persist_summary_runs(db: AsyncSession, summary: dict[str, Any]) -> None:
    """Queue ModelEvaluationRun ORM rows from a real ml_pipeline summary dictionary."""
    for m in summary.get("models", []):
        details = {
            "questions_to_target_uncertainty": m.get("questions_to_target_uncertainty"),
            "mean_epistemic_uncertainty": m.get("mean_epistemic_uncertainty"),
            "mean_aleatoric_uncertainty": m.get("mean_aleatoric_uncertainty"),
            "bootstrap_cis": m.get("bootstrap_cis", {}),
            "calibration_curve": m.get("calibration_curve", []),
            "gate_metadata": m.get("gate_metadata", {}),
            "cohort_stats": summary.get("cohort_stats", {}),
        }
        db.add(
            ModelEvaluationRun(
                model_name=m["model_name"],
                split_strategy=m["split_strategy"],
                dataset_name=m["dataset_name"],
                sample_size=int(m["sample_size"]),
                roc_auc=m.get("roc_auc"),
                pr_auc=m.get("pr_auc"),
                log_loss=m.get("log_loss"),
                brier_score=m.get("brier_score"),
                ece=m.get("ece"),
                precision_at_k=m.get("precision_at_k"),
                ndcg_at_k=m.get("ndcg_at_k"),
                is_transfer_enabled=bool(m.get("is_transfer_enabled", False)),
                artifact_uri=m.get("artifact_uri"),
                details_json=details,
            )
        )


def _compute_transfer_ablations(runs: list[ModelEvaluationRunOut]) -> list[TransferAblationOut]:
    """Compare Transfer vs No-Transfer pairs within the latest matching dataset run."""
    latest_by_key: dict[tuple[str, str], ModelEvaluationRunOut] = {}
    for run in runs:
        key = (run.dataset_name, run.model_name)
        if key not in latest_by_key:
            latest_by_key[key] = run

    pairs = [
        ("Tabular Causal Features", "LogisticRegression_Transfer", "LogisticRegression_NoTransfer"),
        ("NetworkX Graph Propagation", "GraphAware_Propagation_Transfer", "GraphAware_NoTransfer_Baseline"),
    ]
    ablations: list[TransferAblationOut] = []
    datasets = sorted({r.dataset_name for r in runs})
    for ds in datasets:
        for label, tr_name, base_name in pairs:
            tr = latest_by_key.get((ds, tr_name))
            base = latest_by_key.get((ds, base_name))
            if tr and base and tr.roc_auc is not None and base.roc_auc is not None:
                auc_d = round(tr.roc_auc - base.roc_auc, 4)
                brier_d = round((tr.brier_score or 0.0) - (base.brier_score or 0.0), 4)
                ll_d = round((tr.log_loss or 0.0) - (base.log_loss or 0.0), 4)
                interp = (
                    "Cross-domain transfer improved discrimination and calibration."
                    if auc_d > 0 and brier_d <= 0
                    else "Cross-domain transfer improved discrimination."
                    if auc_d > 0
                    else "No empirical lift over No-Transfer baseline on this split."
                )
                ablations.append(
                    TransferAblationOut(
                        pair_label=label,
                        transfer_model=tr_name,
                        baseline_model=base_name,
                        dataset_name=ds,
                        roc_auc_delta=auc_d,
                        brier_delta=brier_d,
                        log_loss_delta=ll_d,
                        interpretation=interp,
                    )
                )
    return ablations


async def get_research_overview(db: AsyncSession) -> ResearchOverviewResponse:
    """Return real persisted evaluation runs, ablations, and dataset license governance."""
    from ml_pipeline.datasets.adapters import get_license_docs

    artifact_path = REPO_ROOT / "ml_pipeline" / "artifacts" / "latest_benchmark.json"

    rows = (
        await db.execute(
            select(ModelEvaluationRun).order_by(
                ModelEvaluationRun.created_at.desc(), ModelEvaluationRun.model_name
            )
        )
    ).scalars().all()

    # Sync from latest real MLflow benchmark artifact if DB table is empty
    if not rows and artifact_path.exists():
        summary = json.loads(artifact_path.read_text(encoding="utf-8"))
        _persist_summary_runs(db, summary)
        await db.flush()
        rows = (
            await db.execute(
                select(ModelEvaluationRun).order_by(
                    ModelEvaluationRun.created_at.desc(), ModelEvaluationRun.model_name
                )
            )
        ).scalars().all()

    run_outs = [
        ModelEvaluationRunOut(
            id=r.id,
            model_name=r.model_name,
            split_strategy=r.split_strategy,
            dataset_name=r.dataset_name,
            sample_size=r.sample_size,
            roc_auc=r.roc_auc,
            pr_auc=r.pr_auc,
            log_loss=r.log_loss,
            brier_score=r.brier_score,
            ece=r.ece,
            precision_at_k=r.precision_at_k,
            ndcg_at_k=r.ndcg_at_k,
            is_transfer_enabled=r.is_transfer_enabled,
            artifact_uri=r.artifact_uri,
            questions_to_target_uncertainty=(r.details_json or {}).get("questions_to_target_uncertainty"),
            mean_epistemic_uncertainty=(r.details_json or {}).get("mean_epistemic_uncertainty"),
            mean_aleatoric_uncertainty=(r.details_json or {}).get("mean_aleatoric_uncertainty"),
            bootstrap_cis=(r.details_json or {}).get("bootstrap_cis", {}),
            calibration_curve=[
                CalibrationBinOut(**b) for b in (r.details_json or {}).get("calibration_curve", [])
            ],
            gate_metadata=(r.details_json or {}).get("gate_metadata", {}),
            created_at=r.created_at,
        )
        for r in rows
    ]

    return ResearchOverviewResponse(
        runs=run_outs,
        transfer_ablations=_compute_transfer_ablations(run_outs),
        dataset_licenses=[DatasetLicenseOut(**d) for d in get_license_docs()],
        leakage_policy_note=(
            "All runs enforce strict GroupShuffleSplit by learner_id (zero learner overlap) "
            "and strictly causal prefix features (interactions < t) with item/concept priors fit on train only."
        ),
        data_sufficiency_gates=DATA_SUFFICIENCY_GATES,
    )


async def trigger_benchmark_run(
    db: AsyncSession,
    payload: RunBenchmarkRequest,
) -> ResearchOverviewResponse:
    """Execute real ml_pipeline evaluation suite and persist logged runs."""
    from ml_pipeline.run_benchmark import run_benchmark_suite

    dataset_tag = (
        f"lifeskill_semi_synthetic_n{payload.n_learners}_s{payload.seed}"
    )
    summary = await asyncio.to_thread(
        run_benchmark_suite,
        n_learners=payload.n_learners,
        interactions_per_learner=payload.interactions_per_learner,
        n_items=36,
        seed=payload.seed,
        dataset_name=dataset_tag,
        log_mlflow=payload.log_mlflow,
        save_artifact=True,
    )
    _persist_summary_runs(db, summary)
    await db.flush()
    return await get_research_overview(db)
