"""Data-gated PyTorch Deep Knowledge Tracing (DKT) with sparse-data fallback."""

from typing import Any

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupShuffleSplit

from ml_pipeline.models.bkt import BKTResponseModel
from ml_pipeline.models.tabular import XGBoostPredictorModel


class _DKTLSTMNet(nn.Module):
    """Compact LSTM knowledge tracing network predicting next-concept probabilities."""

    def __init__(self, n_concepts: int, emb_dim: int = 24, hidden_dim: int = 48) -> None:
        super().__init__()
        # Token 0 = start/padding; 1..C = concept incorrect; C+1..2C = concept correct
        self.embedding = nn.Embedding(2 * n_concepts + 1, emb_dim, padding_idx=0)
        self.dropout = nn.Dropout(p=0.15)
        self.lstm = nn.LSTM(emb_dim, hidden_dim, batch_first=True)
        self.head = nn.Linear(hidden_dim, n_concepts)

    def forward(self, prev_tokens: torch.Tensor) -> torch.Tensor:
        emb = self.dropout(self.embedding(prev_tokens))
        out, _ = self.lstm(emb)
        out = self.dropout(out)
        return self.head(out)


class DataGatedDKTModel:
    """PyTorch LSTM DKT gated behind strict learner, event, sequence-length, and gain checks.

    Gates (Rule 7):
      - n_learners >= min_learners (default 500)
      - n_events >= min_events (default 10000)
      - median sequence length per learner >= min_median_seq_len (default 15)
      - validation ROC-AUC gain over XGBoost > min_auc_gain (default 0.01)

    When any gate fails, falls back transparently to XGBoost (or BKT when tabular data is sparse).
    """

    name = "PyTorch_DKT_DataGated"

    def __init__(
        self,
        *,
        min_learners: int = 500,
        min_events: int = 10000,
        min_median_seq_len: int = 15,
        min_auc_gain: float = 0.01,
        epochs: int = 10,
        seed: int = 42,
    ) -> None:
        self.min_learners = min_learners
        self.min_events = min_events
        self.min_median_seq_len = min_median_seq_len
        self.min_auc_gain = min_auc_gain
        self.epochs = epochs
        self.seed = seed

        self.gate_passed = False
        self.fallback_reason: str | None = None
        self.gate_stats: dict[str, Any] = {}

        self.concept_to_idx: dict[str, int] = {}
        self.net: _DKTLSTMNet | None = None
        self.fallback_xgb: XGBoostPredictorModel | None = None
        self.fallback_bkt: BKTResponseModel | None = None

    def _build_sequences(
        self, df: pd.DataFrame
    ) -> tuple[list[tuple[np.ndarray, np.ndarray, np.ndarray, pd.Index]], int]:
        """Build strictly causal per-learner interaction sequences."""
        ordered = df.sort_values(["learner_id", "timestamp_idx"]).copy()
        n_concepts = len(self.concept_to_idx)
        seqs: list[tuple[np.ndarray, np.ndarray, np.ndarray, pd.Index]] = []

        for _, grp in ordered.groupby("learner_id", sort=False):
            c_indices = np.array(
                [self.concept_to_idx.get(str(c), 0) for c in grp["concept_slug"]],
                dtype=np.int64,
            )
            ys = grp["is_correct"].to_numpy(dtype=np.float32)

            # Input token at step t encodes ONLY (concept_{t-1}, y_{t-1}); token_0 = 0
            prev_tokens = np.zeros(len(grp), dtype=np.int64)
            if len(grp) > 1:
                prev_tokens[1:] = (
                    1 + c_indices[:-1] + (ys[:-1].astype(np.int64) * n_concepts)
                )
            seqs.append((prev_tokens, c_indices, ys, grp.index))
        return seqs, n_concepts

    def _train_network(
        self, train_df: pd.DataFrame
    ) -> tuple[_DKTLSTMNet, dict[str, int]]:
        torch.manual_seed(self.seed)
        np.random.seed(self.seed)

        concepts = sorted(train_df["concept_slug"].astype(str).unique().tolist())
        self.concept_to_idx = {slug: idx for idx, slug in enumerate(concepts)}
        seqs, n_concepts = self._build_sequences(train_df)

        net = _DKTLSTMNet(n_concepts=max(n_concepts, 1))
        optimizer = torch.optim.AdamW(net.parameters(), lr=3e-3, weight_decay=1e-4)
        loss_fn = nn.BCEWithLogitsLoss()

        net.train()
        batch_size = 32
        for _ in range(self.epochs):
            perm = np.random.permutation(len(seqs))
            for start in range(0, len(perm), batch_size):
                batch_ids = perm[start : start + batch_size]
                max_len = max(len(seqs[i][0]) for i in batch_ids)
                tok_pad = np.zeros((len(batch_ids), max_len), dtype=np.int64)
                tgt_idx = np.zeros((len(batch_ids), max_len), dtype=np.int64)
                tgt_y = np.zeros((len(batch_ids), max_len), dtype=np.float32)
                mask = np.zeros((len(batch_ids), max_len), dtype=bool)

                for b_i, s_i in enumerate(batch_ids):
                    p_tok, c_idx, y_arr, _ = seqs[s_i]
                    seq_len = len(p_tok)
                    tok_pad[b_i, :seq_len] = p_tok
                    tgt_idx[b_i, :seq_len] = c_idx
                    tgt_y[b_i, :seq_len] = y_arr
                    mask[b_i, :seq_len] = True

                optimizer.zero_grad()
                logits_all = net(torch.from_numpy(tok_pad))
                gathered = logits_all.gather(
                    dim=2, index=torch.from_numpy(tgt_idx).unsqueeze(-1)
                ).squeeze(-1)
                mask_t = torch.from_numpy(mask)
                loss = loss_fn(gathered[mask_t], torch.from_numpy(tgt_y)[mask_t])
                loss.backward()
                optimizer.step()

        return net, self.concept_to_idx

    def _predict_net(
        self, net: _DKTLSTMNet, df: pd.DataFrame, *, mc_samples: int = 8
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        seqs, _ = self._build_sequences(df)
        preds = np.zeros(len(df), dtype=float)
        u_epi = np.zeros(len(df), dtype=float)
        u_ale = np.zeros(len(df), dtype=float)

        pos_map = {idx_val: i for i, idx_val in enumerate(df.index)}

        # Deterministic mean prediction in eval mode
        net.eval()
        with torch.no_grad():
            for p_tok, c_idx, _, grp_idx in seqs:
                tok_t = torch.from_numpy(p_tok).unsqueeze(0)
                c_t = torch.from_numpy(c_idx).view(1, -1, 1)
                logits = net(tok_t).gather(2, c_t).squeeze(0).squeeze(-1)
                prob_vec = torch.sigmoid(logits).cpu().numpy()
                prob_vec = np.clip(prob_vec, 0.02, 0.98)
                for local_i, df_idx in enumerate(grp_idx):
                    out_i = pos_map[df_idx]
                    p = float(prob_vec[local_i])
                    preds[out_i] = p
                    u_ale[out_i] = float(p * (1.0 - p))

        # Epistemic spread via MC Dropout passes
        if mc_samples > 1:
            net.train()
            with torch.no_grad():
                for p_tok, c_idx, _, grp_idx in seqs:
                    tok_t = torch.from_numpy(p_tok).unsqueeze(0).repeat(mc_samples, 1)
                    c_t = torch.from_numpy(c_idx).view(1, -1, 1).repeat(mc_samples, 1, 1)
                    logits = net(tok_t).gather(2, c_t).squeeze(-1)
                    probs_mc = torch.sigmoid(logits).cpu().numpy()
                    # Map std onto [0, 1] scale consistently with uncertainty bands
                    ep_spread = np.clip(probs_mc.std(axis=0) * 4.0, 0.02, 1.0)
                    for local_i, df_idx in enumerate(grp_idx):
                        u_epi[pos_map[df_idx]] = float(ep_spread[local_i])
            net.eval()

        return preds, u_epi, u_ale

    def fit(self, train_df: pd.DataFrame) -> "DataGatedDKTModel":
        n_events = int(len(train_df))
        n_learners = int(train_df["learner_id"].nunique())
        seq_lengths = train_df.groupby("learner_id").size()
        median_seq_len = float(seq_lengths.median()) if len(seq_lengths) > 0 else 0.0

        self.gate_stats = {
            "train_learners": n_learners,
            "train_events": n_events,
            "median_seq_len": round(median_seq_len, 2),
            "required_learners": self.min_learners,
            "required_events": self.min_events,
            "required_median_seq_len": self.min_median_seq_len,
            "required_auc_gain": self.min_auc_gain,
            "dkt_val_auc": None,
            "xgb_val_auc": None,
        }

        if (
            n_learners < self.min_learners
            or n_events < self.min_events
            or median_seq_len < self.min_median_seq_len
        ):
            self.gate_passed = False
            self.fallback_reason = (
                f"DKT volume/sequence gate not met (learners={n_learners}/{self.min_learners}, "
                f"events={n_events}/{self.min_events}, median_seq={median_seq_len:.1f}/{self.min_median_seq_len}). "
                "Falling back transparently to XGBoost / BKT baseline."
            )
            self.fallback_xgb = XGBoostPredictorModel(enable_transfer=True).fit(train_df)
            self.fallback_bkt = BKTResponseModel().fit(train_df)
            return self

        # Gate 4: verify out-of-sample AUC gain over XGBoost on internal learner holdout
        splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=self.seed)
        tr_idx, val_idx = next(splitter.split(train_df, groups=train_df["learner_id"]))
        sub_tr = train_df.iloc[tr_idx]
        sub_val = train_df.iloc[val_idx]

        xgb_val_model = XGBoostPredictorModel(enable_transfer=True).fit(sub_tr)
        xgb_val_prob = xgb_val_model.predict_proba(sub_val)
        xgb_auc = float(roc_auc_score(sub_val["is_correct"].astype(int), xgb_val_prob))

        val_net, _ = self._train_network(sub_tr)
        dkt_val_prob, _, _ = self._predict_net(val_net, sub_val, mc_samples=1)
        dkt_auc = float(roc_auc_score(sub_val["is_correct"].astype(int), dkt_val_prob))

        self.gate_stats["xgb_val_auc"] = round(xgb_auc, 4)
        self.gate_stats["dkt_val_auc"] = round(dkt_auc, 4)
        auc_gain = dkt_auc - xgb_auc

        if auc_gain <= self.min_auc_gain:
            self.gate_passed = False
            self.fallback_reason = (
                f"DKT validation AUC gain gate not met (DKT={dkt_auc:.4f} vs XGBoost={xgb_auc:.4f}, "
                f"gain={auc_gain:+.4f} <= required {self.min_auc_gain:+.4f}). "
                "Falling back transparently to simpler XGBoost / BKT baseline."
            )
            self.fallback_xgb = XGBoostPredictorModel(enable_transfer=True).fit(train_df)
            self.fallback_bkt = BKTResponseModel().fit(train_df)
            return self

        self.net, _ = self._train_network(train_df)
        self.gate_passed = True
        self.fallback_reason = None
        return self

    def predict_proba_with_uncertainty(
        self, test_df: pd.DataFrame
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        if not self.gate_passed or self.net is None:
            assert self.fallback_xgb is not None and self.fallback_bkt is not None
            probs = self.fallback_xgb.predict_proba(test_df)
            _, u_epi, _ = self.fallback_bkt.predict_proba_with_uncertainty(test_df)
            u_ale = probs * (1.0 - probs)
            return probs, u_epi, u_ale
        return self._predict_net(self.net, test_df, mc_samples=8)

    def predict_proba(self, test_df: pd.DataFrame) -> np.ndarray:
        probs, _, _ = self.predict_proba_with_uncertainty(test_df)
        return probs

    def metadata(self) -> dict[str, Any]:
        return {
            "gate_passed": self.gate_passed,
            "fallback_used": not self.gate_passed,
            "fallback_reason": self.fallback_reason,
            **self.gate_stats,
        }
