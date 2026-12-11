"""Phase 4 ML pipeline unit, leakage-prevention, data-gating, and Research API tests."""

from pathlib import Path

import pandas as pd
import pytest
from httpx import AsyncClient
from ml_pipeline.datasets.adapters import (
    generate_semi_synthetic_cohort,
    load_assistments_csv,
    load_ednet_csv,
    load_pslc_datashop_tsv,
)
from ml_pipeline.models.irt_2pl import DataGated2PLIRT
from ml_pipeline.models.tabular import XGBoostPredictorModel
from ml_pipeline.run_benchmark import run_benchmark_suite
from ml_pipeline.splits import assert_zero_leakage, split_learner_temporal


def test_zero_leakage_splits_and_overlap_guard() -> None:
    df = generate_semi_synthetic_cohort(n_learners=60, interactions_per_learner=15, n_items=24, seed=7)
    train_df, test_df = split_learner_temporal(df, test_size=0.25, seed=7)

    assert set(train_df["learner_id"]).isdisjoint(set(test_df["learner_id"]))
    assert_zero_leakage(train_df, test_df)

    # First interaction per test learner has zero concept attempts
    first_steps = test_df.sort_values(["learner_id", "timestamp_idx"]).groupby("learner_id").first()
    assert (first_steps["prior_concept_attempts"] == 0).all()

    # Overlap must fail loudly
    leaked_test = pd.concat([test_df, train_df.head(5)], ignore_index=True)
    with pytest.raises(AssertionError, match="Learner-level leakage"):
        assert_zero_leakage(train_df, leaked_test)


def test_data_sufficiency_gates_sparse_vs_sufficient() -> None:
    sparse_df = generate_semi_synthetic_cohort(n_learners=36, interactions_per_learner=16, n_items=24, seed=11)
    train_sparse, test_sparse = split_learner_temporal(sparse_df, test_size=0.25, seed=11)

    irt_sparse = DataGated2PLIRT(min_learners=100, min_items=20, min_responses_per_item=20).fit(train_sparse)
    assert irt_sparse.gate_passed is False
    assert irt_sparse.fallback_reason is not None
    p_s, u_epi_s, u_ale_s = irt_sparse.predict_proba_with_uncertainty(test_sparse)
    assert len(p_s) == len(test_sparse)
    assert (u_epi_s >= 0.0).all() and (u_ale_s >= 0.0).all()

    xgb_sparse = XGBoostPredictorModel(enable_transfer=True).fit(train_sparse)
    assert xgb_sparse.gate_passed is False
    assert xgb_sparse.metadata()["fallback_used"] is True

    # Sufficient cohort unlocks 2PL IRT and XGBoost
    full_df = generate_semi_synthetic_cohort(n_learners=200, interactions_per_learner=28, n_items=30, seed=12)
    train_full, test_full = split_learner_temporal(full_df, test_size=0.25, seed=12)

    irt_full = DataGated2PLIRT(min_learners=100, min_items=20, min_responses_per_item=20).fit(train_full)
    assert irt_full.gate_passed is True
    assert irt_full.metadata()["items_calibrated"] >= 20
    p_f, u_epi_f, u_ale_f = irt_full.predict_proba_with_uncertainty(test_full)
    assert len(p_f) == len(test_full)
    assert (u_epi_f >= 0.0).all() and (u_ale_f > 0.0).all()

    xgb_full = XGBoostPredictorModel(enable_transfer=True).fit(train_full)
    assert xgb_full.gate_passed is True


def test_public_dataset_adapters_canonical_schema(tmp_path: Path) -> None:
    assist_csv = tmp_path / "assist.csv"
    assist_csv.write_text(
        "user_id,problem_id,skill_name,correct,order_id,ms_first_response\n"
        "u1,p1,fractions,1,1,12000\n"
        "u1,p2,fractions,0,2,18000\n",
        encoding="utf-8",
    )
    a_df = load_assistments_csv(assist_csv)
    assert list(a_df.columns) == [
        "learner_id", "item_id", "concept_slug", "domain_slug",
        "is_correct", "response_latency_ms", "self_confidence", "timestamp_idx",
    ]
    assert len(a_df) == 2

    ednet_csv = tmp_path / "ednet.csv"
    ednet_csv.write_text(
        "user_id,content_id,answered_correctly,timestamp,prior_question_elapsed_time\n"
        "e1,q10,1,100,15000\n"
        "e1,q11,-1,200,15000\n",
        encoding="utf-8",
    )
    e_df = load_ednet_csv(ednet_csv)
    assert len(e_df) == 1

    pslc_tsv = tmp_path / "pslc.tsv"
    pslc_tsv.write_text(
        "Anon Student Id\tProblem Name\tOutcome\tKC (Default)\n"
        "s1\tprob_a\tOK\talg_1\n"
        "s1\tprob_b\tINCORRECT\talg_1\n",
        encoding="utf-8",
    )
    p_df = load_pslc_datashop_tsv(pslc_tsv)
    assert p_df["is_correct"].tolist() == [1, 0]


@pytest.mark.asyncio
async def test_research_api_benchmark_and_runs_endpoint(
    client: AsyncClient, tmp_path: Path, monkeypatch
) -> None:
    # Run lightweight benchmark directly without polluting repo mlruns/artifacts
    monkeypatch.setattr(
        "ml_pipeline.run_benchmark.DEFAULT_ARTIFACT_PATH",
        tmp_path / "latest_benchmark.json",
    )

    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "researcher@lifeskill.ai",
            "password": "StrongPassword123!",
            "display_name": "ML Researcher",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    # Trigger sparse benchmark via real API (tests data-gated fallback path end-to-end)
    bench = await client.post(
        "/api/v1/research/benchmark",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "n_learners": 60,
            "interactions_per_learner": 16,
            "seed": 19,
            "log_mlflow": False,
        },
    )
    assert bench.status_code == 200
    data = bench.json()
    assert len(data["models" if "models" in data else "runs"]) == 8
    assert len(data["transfer_ablations"]) == 2
    assert len(data["dataset_licenses"]) == 4

    irt_run = next(r for r in data["runs"] if r["model_name"] == "IRT_2PL_DataGated")
    assert irt_run["gate_metadata"]["gate_passed"] is False
    assert "fallback_reason" in irt_run["gate_metadata"]
    assert len(irt_run["calibration_curve"]) > 0
    assert "roc_auc_ci95" in irt_run["bootstrap_cis"]

    # Read persisted runs back via GET /research/runs
    listed = await client.get("/api/v1/research/runs")
    assert listed.status_code == 200
    assert len(listed.json()["runs"]) == 8

    # Also verify run_benchmark_suite works standalone cleanly
    standalone = run_benchmark_suite(
        n_learners=50,
        interactions_per_learner=15,
        seed=23,
        log_mlflow=False,
        save_artifact=False,
    )
    assert len(standalone["models"]) == 8
