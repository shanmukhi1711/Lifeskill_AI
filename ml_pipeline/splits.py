"""Leakage-free learner-grouped + causal-prefix temporal splitting utilities."""

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit


def add_causal_prefix_features(
    df: pd.DataFrame,
    *,
    train_item_stats: dict[str, float] | None = None,
    train_concept_stats: dict[str, float] | None = None,
    global_mean: float = 0.5,
) -> pd.DataFrame:
    """Compute strictly causal prefix features (using only interactions < t) per learner."""
    ordered = df.sort_values(["learner_id", "timestamp_idx"]).copy()

    # Learner cumulative accuracy & attempts strictly BEFORE current step t
    learner_grp = ordered.groupby("learner_id", sort=False)
    cum_correct = learner_grp["is_correct"].cumsum() - ordered["is_correct"]
    cum_count = learner_grp.cumcount()
    ordered["prior_learner_acc"] = np.where(
        cum_count > 0, (cum_correct + 1.0) / (cum_count + 2.0), global_mean
    )
    ordered["prior_learner_attempts_log"] = np.log1p(cum_count)

    # Concept-specific causal history per learner strictly BEFORE step t
    lc_grp = ordered.groupby(["learner_id", "concept_slug"], sort=False)
    lc_correct = lc_grp["is_correct"].cumsum() - ordered["is_correct"]
    lc_count = lc_grp.cumcount()
    ordered["prior_concept_acc"] = np.where(
        lc_count > 0, (lc_correct + 0.5) / (lc_count + 1.0), ordered["prior_learner_acc"]
    )
    ordered["prior_concept_attempts"] = lc_count

    # Domain-level causal accuracy (used for cross-domain / domain transfer features)
    ld_grp = ordered.groupby(["learner_id", "domain_slug"], sort=False)
    ld_correct = ld_grp["is_correct"].cumsum() - ordered["is_correct"]
    ld_count = ld_grp.cumcount()
    ordered["prior_domain_acc"] = np.where(
        ld_count > 0, (ld_correct + 1.0) / (ld_count + 2.0), ordered["prior_learner_acc"]
    )

    # Previous interaction latency & confidence (causal lag-1)
    prev_lat = learner_grp["response_latency_ms"].shift(1).fillna(30000.0)
    ordered["prev_latency_log"] = np.log1p(prev_lat)
    ordered["prev_confidence"] = learner_grp["self_confidence"].shift(1).fillna(0.5)

    # Item & concept priors computed ONLY from the training split (never from test!)
    item_map = train_item_stats or {}
    concept_map = train_concept_stats or {}
    ordered["train_item_pass_rate"] = ordered["item_id"].map(item_map).fillna(global_mean)
    ordered["train_concept_pass_rate"] = ordered["concept_slug"].map(concept_map).fillna(global_mean)

    return ordered


def split_learner_temporal(
    df: pd.DataFrame,
    *,
    test_size: float = 0.25,
    seed: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split interactions by disjoint learner_id AND compute train-only causal features."""
    splitter = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    train_idx, test_idx = next(splitter.split(df, df["is_correct"], groups=df["learner_id"]))

    train_raw = df.iloc[train_idx].copy()
    test_raw = df.iloc[test_idx].copy()

    assert_zero_leakage(train_raw, test_raw)

    # Fit item & concept empirical priors strictly on training learners
    global_mean = float(train_raw["is_correct"].mean())
    item_stats = (
        train_raw.groupby("item_id")["is_correct"]
        .agg(lambda s: (s.sum() + 2.0 * global_mean) / (len(s) + 2.0))
        .to_dict()
    )
    concept_stats = (
        train_raw.groupby("concept_slug")["is_correct"]
        .agg(lambda s: (s.sum() + 2.0 * global_mean) / (len(s) + 2.0))
        .to_dict()
    )

    train_feat = add_causal_prefix_features(
        train_raw,
        train_item_stats=item_stats,
        train_concept_stats=concept_stats,
        global_mean=global_mean,
    )
    test_feat = add_causal_prefix_features(
        test_raw,
        train_item_stats=item_stats,
        train_concept_stats=concept_stats,
        global_mean=global_mean,
    )
    return train_feat, test_feat


def assert_zero_leakage(train_df: pd.DataFrame, test_df: pd.DataFrame) -> None:
    """Assert zero learner overlap and monotonic timestamps within learner sequences."""
    train_learners = set(train_df["learner_id"].unique())
    test_learners = set(test_df["learner_id"].unique())
    overlap = train_learners & test_learners
    if overlap:
        raise AssertionError(f"Learner-level leakage detected: {len(overlap)} overlapping learners")

    for _, grp in test_df.groupby("learner_id", sort=False):
        if not grp["timestamp_idx"].is_monotonic_increasing:
            raise AssertionError("Temporal sequence order violated in test split")
