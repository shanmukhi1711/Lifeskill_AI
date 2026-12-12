"""Core epistemic state estimator, fragility calibrator, and blast-radius heuristic."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

import networkx as nx

from app.models.assessment import AssessmentItem, EvidenceEvent
from app.models.knowledge_graph import Concept, ConceptEdge


def _clip(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def compute_item_fragility_signal(
    *,
    score: float,
    self_confidence: float,
    response_latency_ms: int,
    median_latency_ms: int,
    latency_iqr_log: float,
    difficulty_b: float,
    selected_distractor_tag: str | None,
) -> tuple[float, dict[str, float]]:
    """Compute calibrated item-level fragility signal without naive fast/slow rules."""
    m_overconfident_err = max(0.0, self_confidence - score)
    u_lucky_success = score * max(0.0, 0.55 - self_confidence) / 0.55
    d_misconception = 1.0 if selected_distractor_tag else 0.0

    z_lat = (
        math.log(max(response_latency_ms, 150)) - math.log(max(median_latency_ms or 45000, 500))
    ) / max(latency_iqr_log or 0.55, 0.25)

    a_lat = 0.0
    if difficulty_b > 0.5 and score >= 0.8 and z_lat < -1.5 and self_confidence < 0.75:
        a_lat = _clip((-z_lat - 1.5) / 1.5)
    elif score >= 0.8 and z_lat > 1.8 and self_confidence < 0.65:
        a_lat = 0.5 * _clip((z_lat - 1.8) / 2.0)

    r_item = _clip(
        0.40 * m_overconfident_err
        + 0.25 * d_misconception
        + 0.20 * u_lucky_success
        + 0.15 * a_lat
    )
    return r_item, {
        "z_latency": round(z_lat, 3),
        "overconfident_error": round(m_overconfident_err, 3),
        "lucky_success": round(u_lucky_success, 3),
        "misconception_hit": d_misconception,
        "latency_anomaly": round(a_lat, 3),
        "item_fragility_signal": round(r_item, 3),
    }


@dataclass(frozen=True)
class EpistemicUpdateResult:
    mastery_prob: float
    epistemic_uncertainty: float
    aleatoric_uncertainty: float | None
    ci_lower: float
    ci_upper: float
    fragile_risk_score: float
    corroborated_fragile_count: int
    knowledge_state: str
    stability_days: float
    n_effective: float
    last_evidence_at: datetime | None


def recompute_concept_state(
    *,
    prior_mastery: float,
    events_with_items: Sequence[tuple[EvidenceEvent, AssessmentItem]],
    practical_validated: bool = False,
    now: datetime | None = None,
) -> EpistemicUpdateResult:
    """Recompute P(L), Wilson-interval U_epi, fragility, and state from ordered evidence."""
    ref_now = _ensure_utc(now or datetime.now(UTC))
    if not events_with_items:
        return EpistemicUpdateResult(
            mastery_prob=_clip(prior_mastery),
            epistemic_uncertainty=1.0,
            aleatoric_uncertainty=None,
            ci_lower=0.0,
            ci_upper=1.0,
            fragile_risk_score=0.0,
            corroborated_fragile_count=0,
            knowledge_state="Uncertain / Unassessed",
            stability_days=7.0,
            n_effective=0.0,
            last_evidence_at=None,
        )

    ordered = sorted(events_with_items, key=lambda pair: _ensure_utc(pair[0].created_at))

    # 1. Sequential BKT posterior with temporal stability decay
    p_l = _clip(prior_mastery, 0.05, 0.95)
    peak_p = p_l
    stability_days = 7.0
    prev_ts: datetime | None = None

    n_eff = 0.0
    k_eff = 0.0
    fragile_weighted_sum = 0.0
    fragile_weight_total = 0.0
    corroborated_fragile = 0

    for event, item in ordered:
        ev_ts = _ensure_utc(event.created_at)
        if prev_ts is not None:
            dt_days = max(0.0, (ev_ts - prev_ts).total_seconds() / 86400.0)
            p_l = prior_mastery + (p_l - prior_mastery) * math.exp(-dt_days / stability_days)

        guess = 0.22 if item.item_format in ("mcq", "debugging", "scenario") else 0.08
        slip = 0.10
        transition = 0.18

        y = _clip(event.score)
        if y >= 0.5:
            denom = p_l * (1.0 - slip) + (1.0 - p_l) * guess
            p_post = (p_l * (1.0 - slip)) / max(denom, 1e-8)
            stability_days = min(60.0, stability_days * 1.45)
        else:
            denom = p_l * slip + (1.0 - p_l) * (1.0 - guess)
            p_post = (p_l * slip) / max(denom, 1e-8)
            stability_days = max(4.0, stability_days * 0.75)

        p_l = _clip(p_post + (1.0 - p_post) * transition, 0.02, 0.96)
        peak_p = max(peak_p, p_l)
        prev_ts = ev_ts

        # 2. Evidence weighting for Wilson-score epistemic uncertainty
        age_days = max(0.0, (ref_now - ev_ts).total_seconds() / 86400.0)
        recency_w = math.exp(-age_days / 45.0)
        disc_w = _clip(item.discrimination_a, 0.5, 2.0) if item.discrimination_a else 1.0
        w_i = recency_w * disc_w
        n_eff += w_i
        k_eff += w_i * y

        # 3. Fragile mastery signal + corroboration count
        r_i, _ = compute_item_fragility_signal(
            score=event.score,
            self_confidence=event.self_confidence,
            response_latency_ms=event.response_latency_ms,
            median_latency_ms=item.median_latency_ms or 45000,
            latency_iqr_log=item.latency_iqr_log or 0.55,
            difficulty_b=item.difficulty_b if item.difficulty_b is not None else 0.0,
            selected_distractor_tag=event.selected_distractor_tag,
        )
        fragile_weighted_sum += recency_w * r_i
        fragile_weight_total += recency_w
        if r_i >= 0.45:
            corroborated_fragile += 1

    # Decay up to current timestamp; cap single-evidence concepts at <= 0.75 until corroborated
    last_ts = _ensure_utc(ordered[-1][0].created_at)
    tail_days = max(0.0, (ref_now - last_ts).total_seconds() / 86400.0)
    decayed_p = _clip(prior_mastery + (p_l - prior_mastery) * math.exp(-tail_days / stability_days), 0.02, 0.96)
    if n_eff < 2.0:
        decayed_p = min(decayed_p, 0.75)

    # Wilson 95% confidence interval for epistemic uncertainty
    if n_eff <= 1e-6:
        ci_lower, ci_upper = 0.0, 1.0
    else:
        z = 1.96
        p_hat = _clip(k_eff / n_eff)
        z2_n = (z * z) / n_eff
        denom = 1.0 + z2_n
        center = (p_hat + z2_n / 2.0) / denom
        half_width = (
            z * math.sqrt((p_hat * (1.0 - p_hat)) / n_eff + (z * z) / (4.0 * n_eff * n_eff))
        ) / denom
        ci_lower = _clip(center - half_width)
        ci_upper = _clip(center + half_width)

    u_epi = _clip(ci_upper - ci_lower)
    fragile_risk = _clip(fragile_weighted_sum / max(fragile_weight_total, 1e-8))

    # Aleatoric uncertainty only populated when at least one item has calibrated 2PL IRT parameters
    calibrated_items = [item for _, item in ordered if item.irt_calibrated]
    u_ale: float | None = None
    if calibrated_items:
        u_ale = round(_clip(decayed_p * (1.0 - decayed_p)), 4)

    # Knowledge state classification
    # Corroborated fragility (>= 2 signals) surfaces immediately; Verified Mastery remains strictly gated by u_epi.
    if fragile_risk >= 0.60 and corroborated_fragile >= 2:
        state = "Fragile Mastery (High Risk)"
    elif n_eff < 1.5 or u_epi > 0.55:
        state = "Uncertain / Unassessed"
    elif (peak_p >= 0.70 and decayed_p < 0.65) or tail_days > stability_days * 1.5:
        state = "At-Risk / Decaying"
    elif decayed_p >= 0.80 and u_epi <= 0.35 and fragile_risk < 0.40:
        state = "Practically Validated" if practical_validated else "Verified Mastery"
    else:
        state = "Partial Understanding"

    return EpistemicUpdateResult(
        mastery_prob=round(decayed_p, 4),
        epistemic_uncertainty=round(u_epi, 4),
        aleatoric_uncertainty=u_ale,
        ci_lower=round(ci_lower, 4),
        ci_upper=round(ci_upper, 4),
        fragile_risk_score=round(fragile_risk, 4),
        corroborated_fragile_count=corroborated_fragile,
        knowledge_state=state,
        stability_days=round(stability_days, 2),
        n_effective=round(n_eff, 3),
        last_evidence_at=last_ts,
    )


@dataclass(frozen=True)
class BlastRadiusItem:
    concept_id: UUID
    concept_name: str
    domain_name: str
    priority_score: float
    downstream_unlock_norm: float
    gap_urgency_norm: float
    role_relevance_norm: float
    prereq_readiness_norm: float
    inverse_effort_norm: float
    unlocked_concept_names: list[str]
    est_minutes_low: int
    est_minutes_high: int
    mastery_prob: float
    epistemic_uncertainty: float
    knowledge_state: str
    rationale: str


def rank_blast_radius_priorities(
    *,
    concepts: Sequence[Concept],
    domain_names: dict[UUID, str],
    edges: Sequence[ConceptEdge],
    mastery_by_concept: dict[UUID, float],
    uncertainty_by_concept: dict[UUID, float],
    fragility_by_concept: dict[UUID, float],
    state_by_concept: dict[UUID, str],
    role_weights: dict[UUID, float] | None = None,
    top_k: int = 8,
) -> list[BlastRadiusItem]:
    """Compute normalized [0, 1] Blast-Radius decision-support priority ranking."""
    graph = nx.DiGraph()
    concept_map = {c.id: c for c in concepts}
    for c in concepts:
        graph.add_node(c.id)
    for e in edges:
        if e.source_concept_id in concept_map and e.target_concept_id in concept_map:
            if e.review_status in ("curated_verified", "accepted", "edited"):
                graph.add_edge(e.source_concept_id, e.target_concept_id, weight=e.weight)

    candidates = [c for c in concepts if mastery_by_concept.get(c.id, 0.35) < 0.80]
    if not candidates:
        return []

    raw_unlock: dict[UUID, float] = {}
    unlocked_names_map: dict[UUID, list[str]] = {}
    for c in candidates:
        lengths = nx.single_source_shortest_path_length(graph, c.id)
        score = 0.0
        unlocked: list[str] = []
        for target_id, dist in lengths.items():
            if dist == 0:
                continue
            target_p = mastery_by_concept.get(target_id, 0.35)
            if target_p < 0.80:
                score += (1.0 - target_p) * (0.75 ** (dist - 1))
                unlocked.append(concept_map[target_id].name)
        raw_unlock[c.id] = score
        unlocked_names_map[c.id] = unlocked[:5]

    max_unlock = max(raw_unlock.values(), default=0.0)
    efforts = [0.5 * (c.est_minutes_low + c.est_minutes_high) for c in candidates]
    e_min = min(efforts)
    e_max = max(efforts)

    ranked: list[BlastRadiusItem] = []
    for c in candidates:
        p_c = mastery_by_concept.get(c.id, 0.35)
        u_c = uncertainty_by_concept.get(c.id, 1.0)
        f_c = fragility_by_concept.get(c.id, 0.0)
        s_c = state_by_concept.get(c.id, "Uncertain / Unassessed")

        d_unlock = _clip(raw_unlock[c.id] / (max_unlock + 1e-8)) if max_unlock > 0 else 0.0
        g_gap = _clip((1.0 - p_c) + 0.35 * f_c)

        if role_weights:
            r_role = _clip(role_weights.get(c.id, 0.15))
        else:
            r_role = _clip(0.35 + 0.65 * d_unlock)

        parents = list(graph.predecessors(c.id))
        q_ready = (
            _clip(sum(mastery_by_concept.get(p, 0.35) for p in parents) / len(parents))
            if parents
            else 1.0
        )

        mid_effort = 0.5 * (c.est_minutes_low + c.est_minutes_high)
        e_inv = _clip(1.0 - (mid_effort - e_min) / (e_max - e_min + 1e-8)) if e_max > e_min else 1.0

        priority = _clip(
            0.30 * d_unlock
            + 0.25 * g_gap
            + 0.20 * r_role
            + 0.15 * q_ready
            + 0.10 * e_inv
        )

        unlocked = unlocked_names_map[c.id]
        rationale_parts = [f"Prerequisite readiness {int(q_ready * 100)}%"]
        if unlocked:
            rationale_parts.append(f"unlocks {len(unlocked)}+ downstream skills")
        if u_c > 0.55:
            rationale_parts.append("high epistemic uncertainty needs diagnostic evidence")
        if f_c >= 0.45:
            rationale_parts.append("elevated fragile mastery risk")

        ranked.append(
            BlastRadiusItem(
                concept_id=c.id,
                concept_name=c.name,
                domain_name=domain_names.get(c.domain_id, "General"),
                priority_score=round(priority, 4),
                downstream_unlock_norm=round(d_unlock, 3),
                gap_urgency_norm=round(g_gap, 3),
                role_relevance_norm=round(r_role, 3),
                prereq_readiness_norm=round(q_ready, 3),
                inverse_effort_norm=round(e_inv, 3),
                unlocked_concept_names=unlocked,
                est_minutes_low=c.est_minutes_low,
                est_minutes_high=c.est_minutes_high,
                mastery_prob=round(p_c, 4),
                epistemic_uncertainty=round(u_c, 4),
                knowledge_state=s_c,
                rationale="; ".join(rationale_parts),
            )
        )

    ranked.sort(key=lambda item: item.priority_score, reverse=True)
    return ranked[:top_k]
