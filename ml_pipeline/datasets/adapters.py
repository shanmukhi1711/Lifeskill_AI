"""Public educational dataset adapters, license governance, and semi-synthetic cohort generator."""

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import networkx as nx
import numpy as np
import pandas as pd

from app.seed.catalog import CONCEPTS, EDGES


@dataclass(frozen=True)
class DatasetLicenseSpec:
    dataset_key: str
    display_name: str
    license_terms: str
    commercial_allowed: bool
    bundled_in_repo: bool
    domain_gap_limitations: str
    canonical_adapter: str


PUBLIC_DATASET_LICENSES: list[DatasetLicenseSpec] = [
    DatasetLicenseSpec(
        dataset_key="assistments",
        display_name="ASSISTments (2009-2010 / 2012-2013 / 2017)",
        license_terms="Public academic research use (ASSISTments Research Terms; attribution required).",
        commercial_allowed=False,
        bundled_in_repo=False,
        domain_gap_limitations=(
            "K-12 middle/high-school math logs have higher skill granularity, shorter sessions, "
            "and different prior variance than adult software/ML engineering learners."
        ),
        canonical_adapter="load_assistments_csv",
    ),
    DatasetLicenseSpec(
        dataset_key="ednet_riiid",
        display_name="Riiid! Answer Correctness / EdNet",
        license_terms="EdNet CC BY-NC 4.0 (non-commercial research; Kaggle competition data rules).",
        commercial_allowed=False,
        bundled_in_repo=False,
        domain_gap_limitations=(
            "TOEIC English multiple-choice test-prep logs do not reflect multi-format coding, "
            "SQL, debugging, or prerequisite-graph engineering transfer."
        ),
        canonical_adapter="load_ednet_csv",
    ),
    DatasetLicenseSpec(
        dataset_key="pslc_datashop",
        display_name="PSLC DataShop (CMU)",
        license_terms="Per-dataset CMU DataShop Researcher Agreement & IRB attribution.",
        commercial_allowed=False,
        bundled_in_repo=False,
        domain_gap_limitations=(
            "Intelligent tutoring system logs are tightly scaffolded; transfer priors learned on "
            "academic tutors require empirical recalibration on working engineers."
        ),
        canonical_adapter="load_pslc_datashop_tsv",
    ),
    DatasetLicenseSpec(
        dataset_key="lifeskill_semi_synthetic",
        display_name="LIFESKILL Semi-Synthetic Seed-DAG Cohort",
        license_terms="Internal reproducible simulation grounded in curated 70-concept DAG (Apache/MIT project code).",
        commercial_allowed=True,
        bundled_in_repo=True,
        domain_gap_limitations=(
            "Simulated learners verify mathematical consistency, calibration, and leakage-free splits "
            "until real longitudinal adult-learner telemetry is collected."
        ),
        canonical_adapter="generate_semi_synthetic_cohort",
    ),
]


def get_license_docs() -> list[dict[str, Any]]:
    """Return serializable license and domain-gap documentation."""
    return [asdict(spec) for spec in PUBLIC_DATASET_LICENSES]


def load_assistments_csv(csv_path: str | Path) -> pd.DataFrame:
    """Adapt ASSISTments CSV columns into LIFESKILL canonical interaction schema."""
    raw = pd.read_csv(csv_path)
    required = {"user_id", "problem_id", "skill_name", "correct"}
    missing = required - set(raw.columns)
    if missing:
        raise ValueError(f"ASSISTments CSV missing required columns: {sorted(missing)}")
    ts_col = raw["order_id"] if "order_id" in raw.columns else raw.index
    lat_col = raw["ms_first_response"] if "ms_first_response" in raw.columns else 30000
    out = pd.DataFrame(
        {
            "learner_id": raw["user_id"].astype(str),
            "item_id": raw["problem_id"].astype(str),
            "concept_slug": raw["skill_name"].fillna("unknown").astype(str),
            "domain_slug": "k12-math",
            "is_correct": raw["correct"].astype(int).clip(0, 1),
            "response_latency_ms": pd.to_numeric(lat_col, errors="coerce").fillna(30000).clip(200, 600000).astype(int),
            "self_confidence": 0.5,
            "timestamp_idx": pd.Series(ts_col, index=raw.index).astype(int),
        }
    )
    return out.sort_values(["learner_id", "timestamp_idx"]).reset_index(drop=True)


def load_ednet_csv(csv_path: str | Path) -> pd.DataFrame:
    """Adapt Riiid!/EdNet CSV logs into LIFESKILL canonical interaction schema."""
    raw = pd.read_csv(csv_path)
    required = {"user_id", "content_id", "answered_correctly", "timestamp"}
    missing = required - set(raw.columns)
    if missing:
        raise ValueError(f"EdNet/Riiid CSV missing required columns: {sorted(missing)}")
    filtered = raw[raw["answered_correctly"].isin([0, 1])].copy()
    lat = filtered["prior_question_elapsed_time"] if "prior_question_elapsed_time" in filtered.columns else 25000
    out = pd.DataFrame(
        {
            "learner_id": filtered["user_id"].astype(str),
            "item_id": filtered["content_id"].astype(str),
            "concept_slug": filtered["content_id"].astype(str),
            "domain_slug": "ednet-prep",
            "is_correct": filtered["answered_correctly"].astype(int),
            "response_latency_ms": pd.to_numeric(lat, errors="coerce").fillna(25000).clip(200, 600000).astype(int),
            "self_confidence": 0.5,
            "timestamp_idx": filtered["timestamp"].astype("int64"),
        }
    )
    return out.sort_values(["learner_id", "timestamp_idx"]).reset_index(drop=True)


def load_pslc_datashop_tsv(tsv_path: str | Path) -> pd.DataFrame:
    """Adapt CMU PSLC DataShop transaction export TSV into LIFESKILL canonical schema."""
    raw = pd.read_csv(tsv_path, sep="\t")
    required = {"Anon Student Id", "Problem Name", "Outcome"}
    missing = required - set(raw.columns)
    if missing:
        raise ValueError(f"PSLC DataShop TSV missing required columns: {sorted(missing)}")
    kc_col = "KC (Default)" if "KC (Default)" in raw.columns else "Problem Name"
    correct = (raw["Outcome"].astype(str).str.upper() == "OK").astype(int)
    out = pd.DataFrame(
        {
            "learner_id": raw["Anon Student Id"].astype(str),
            "item_id": raw["Problem Name"].astype(str),
            "concept_slug": raw[kc_col].fillna("unknown").astype(str),
            "domain_slug": "pslc-tutor",
            "is_correct": correct,
            "response_latency_ms": 30000,
            "self_confidence": 0.5,
            "timestamp_idx": np.arange(len(raw), dtype=int),
        }
    )
    return out.sort_values(["learner_id", "timestamp_idx"]).reset_index(drop=True)


def generate_semi_synthetic_cohort(
    *,
    n_learners: int = 220,
    interactions_per_learner: int = 28,
    n_items: int = 36,
    seed: int = 42,
) -> pd.DataFrame:
    """Generate a reproducible cross-domain cohort over the curated 70-concept DAG.

    Models latent learner ability, domain transfer correlations, prerequisite gating,
    2PL item discrimination/difficulty, and sequential learning progress.
    """
    rng = np.random.default_rng(seed)

    # Select an active subset of concepts connected in the seed DAG so item coverage supports 2PL IRT
    dag = nx.DiGraph()
    concept_meta = {c[0]: {"domain": c[2], "diff": c[4]} for c in CONCEPTS}
    for src, tgt, kind, wt in EDGES:
        dag.add_edge(src, tgt, kind=kind, weight=wt)

    ordered_concepts = list(nx.topological_sort(dag))
    active_concepts = ordered_concepts[: min(18, len(ordered_concepts))]
    active_domains = sorted({concept_meta[s]["domain"] for s in active_concepts})

    # Build item bank (>= n_items items distributed across active_concepts)
    items = []
    for idx in range(n_items):
        c_slug = active_concepts[idx % len(active_concepts)]
        base_diff = concept_meta[c_slug]["diff"]
        items.append(
            {
                "item_id": f"sim_item_{idx:03d}",
                "concept_slug": c_slug,
                "domain_slug": concept_meta[c_slug]["domain"],
                "a": float(np.clip(rng.normal(1.25, 0.35), 0.6, 2.2)),
                "b": float(np.clip(base_diff + rng.normal(0.0, 0.45), -2.0, 2.0)),
            }
        )

    rows: list[dict[str, Any]] = []
    for l_idx in range(n_learners):
        learner_id = f"sim_learner_{l_idx:04d}"
        global_theta = float(rng.normal(0.0, 0.85))
        domain_offset = {
            d: float(0.65 * global_theta + rng.normal(0.0, 0.55)) for d in active_domains
        }
        concept_mastery: dict[str, float] = {}
        for c_slug in active_concepts:
            dom = concept_meta[c_slug]["domain"]
            concept_mastery[c_slug] = float(
                np.clip(domain_offset[dom] + rng.normal(0.0, 0.30), -2.5, 2.5)
            )

        for step in range(interactions_per_learner):
            # Sample item with mild prerequisite progression
            item_idx = int((step * 7 + rng.integers(0, n_items)) % n_items)
            item = items[item_idx]
            c_slug = item["concept_slug"]

            # Prerequisite influence from immediate parents in seed DAG
            parents = [p for p in dag.predecessors(c_slug) if p in concept_mastery]
            prereq_boost = (
                float(np.mean([concept_mastery[p] for p in parents])) * 0.45
                if parents
                else 0.0
            )
            effective_theta = 0.75 * concept_mastery[c_slug] + 0.25 * prereq_boost

            # 2PL + mild guess/slip generative process
            logit = item["a"] * (effective_theta - item["b"])
            p_true = 1.0 / (1.0 + np.exp(-logit))
            p_obs = 0.08 + 0.87 * p_true
            y = int(rng.random() < p_obs)

            # Latency & self-confidence correlated with margin & calibration noise
            confidence = float(np.clip(p_true + rng.normal(0.0, 0.16), 0.05, 0.99))
            latency_ms = int(
                np.clip(32000 * np.exp(-0.25 * abs(logit) + rng.normal(0.0, 0.35)), 2000, 180000)
            )

            rows.append(
                {
                    "learner_id": learner_id,
                    "item_id": item["item_id"],
                    "concept_slug": c_slug,
                    "domain_slug": item["domain_slug"],
                    "is_correct": y,
                    "response_latency_ms": latency_ms,
                    "self_confidence": round(confidence, 3),
                    "timestamp_idx": step + 1,
                    "true_a": item["a"],
                    "true_b": item["b"],
                }
            )

            # Learning progression on concept & slight transfer to children
            gain = 0.16 if y == 1 else 0.07
            concept_mastery[c_slug] = min(2.8, concept_mastery[c_slug] + gain)

    return pd.DataFrame(rows)
