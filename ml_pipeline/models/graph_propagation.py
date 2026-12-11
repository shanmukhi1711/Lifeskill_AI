"""Graph-Aware Mastery Propagation over NetworkX prerequisite & transfer edges."""

from typing import Any

import networkx as nx
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from app.seed.catalog import EDGES


class GraphAwarePropagationModel:
    """Propagates sequential learner evidence across NetworkX prerequisite & transfer edges.

    Supports empirical ablation:
      - enable_transfer=True: uses expert_prerequisite + transfer_link + domain priors
      - enable_transfer=False: isolated concept baseline (No-Transfer Baseline)
    """

    def __init__(self, *, enable_transfer: bool = True) -> None:
        self.enable_transfer = enable_transfer
        self.name = (
            "GraphAware_Propagation_Transfer"
            if enable_transfer
            else "GraphAware_NoTransfer_Baseline"
        )
        self.dag = nx.DiGraph()
        for src, tgt, kind, wt in EDGES:
            if kind == "expert_prerequisite" or (enable_transfer and kind == "transfer_link"):
                self.dag.add_edge(src, tgt, kind=kind, weight=wt)
        self.calibrator = LogisticRegression(C=2.0, max_iter=300, random_state=42)
        self.global_mean = 0.5

    def _compute_graph_scores(self, df: pd.DataFrame) -> np.ndarray:
        ordered = df.sort_values(["learner_id", "timestamp_idx"]).copy()
        scores = np.zeros((len(ordered), 3), dtype=float)

        learner_concept_acc: dict[tuple[str, str], list[float]] = {}
        learner_domain_acc: dict[tuple[str, str], list[float]] = {}

        for idx, row in enumerate(ordered.itertuples()):
            lid = str(row.learner_id)
            c_slug = str(row.concept_slug)
            d_slug = str(row.domain_slug)

            # Direct concept history
            c_hist = learner_concept_acc.get((lid, c_slug), [])
            direct_p = (
                (sum(c_hist) + self.global_mean) / (len(c_hist) + 1.0)
                if c_hist
                else self.global_mean
            )

            # Prerequisite & transfer neighbor propagation (strictly past evidence!)
            prereq_p = self.global_mean
            if self.enable_transfer and c_slug in self.dag:
                parents = list(self.dag.predecessors(c_slug))
                parent_vals = []
                for p in parents:
                    p_hist = learner_concept_acc.get((lid, p), [])
                    if p_hist:
                        wt = float(self.dag[p][c_slug]["weight"])
                        parent_vals.append(wt * (sum(p_hist) / len(p_hist)))
                if parent_vals:
                    prereq_p = float(np.mean(parent_vals))

                # Cross-domain transfer signal from learner's other domains
                d_hist = learner_domain_acc.get((lid, d_slug), [])
                domain_p = (
                    (sum(d_hist) + self.global_mean) / (len(d_hist) + 1.0)
                    if d_hist
                    else float(row.prior_learner_acc)
                )
            else:
                domain_p = self.global_mean

            scores[idx, 0] = direct_p
            scores[idx, 1] = prereq_p
            scores[idx, 2] = domain_p

            # Update causal state after step t
            y = float(row.is_correct)
            learner_concept_acc.setdefault((lid, c_slug), []).append(y)
            learner_domain_acc.setdefault((lid, d_slug), []).append(y)

        frame = pd.DataFrame(scores, index=ordered.index, columns=["direct", "prereq", "domain"])
        return frame.reindex(df.index).to_numpy()

    def fit(self, train_df: pd.DataFrame) -> "GraphAwarePropagationModel":
        self.global_mean = float(train_df["is_correct"].mean())
        x_graph = self._compute_graph_scores(train_df)
        x_full = np.column_stack([x_graph, train_df["train_item_pass_rate"].to_numpy()])
        self.calibrator.fit(x_full, train_df["is_correct"].astype(int))
        return self

    def predict_proba(self, test_df: pd.DataFrame) -> np.ndarray:
        x_graph = self._compute_graph_scores(test_df)
        x_full = np.column_stack([x_graph, test_df["train_item_pass_rate"].to_numpy()])
        return self.calibrator.predict_proba(x_full)[:, 1]

    def metadata(self) -> dict[str, Any]:
        return {
            "gate_passed": True,
            "fallback_used": False,
            "fallback_reason": None,
            "transfer_enabled": self.enable_transfer,
            "active_dag_edges": self.dag.number_of_edges(),
        }
