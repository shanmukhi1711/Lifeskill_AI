const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

export interface UserProfile {
  id: string;
  email: string;
  display_name: string;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}

export interface DomainOut {
  id: string;
  slug: string;
  name: string;
  description: string;
  display_order: number;
}

export interface ConceptOut {
  id: string;
  slug: string;
  name: string;
  summary: string;
  domain_id: string;
  domain_slug: string;
  domain_name: string;
  difficulty_prior: number;
  est_minutes_low: number;
  est_minutes_high: number;
  is_seed: boolean;
  review_status: string;
  source_document_id?: string | null;
  source_page_start?: number | null;
  source_page_end?: number | null;
  extraction_confidence?: number | null;
}

export interface ConceptEdgeOut {
  id: string;
  source_concept_id: string;
  target_concept_id: string;
  edge_kind: string;
  weight: number;
  review_status: string;
  causal_assumption_doc?: string | null;
  source_document_id?: string | null;
  source_page?: number | null;
  extraction_confidence?: number | null;
}

export interface LearnerConceptStateOut {
  concept_id: string;
  mastery_prob: number;
  epistemic_uncertainty: number;
  aleatoric_uncertainty: number | null;
  ci_lower: number;
  ci_upper: number;
  fragile_risk_score: number;
  knowledge_state: string;
  model_name: string;
  model_version: string;
}

export interface KnowledgeGraphResponse {
  domains: DomainOut[];
  concepts: ConceptOut[];
  edges: ConceptEdgeOut[];
  learner_states: LearnerConceptStateOut[];
  epistemic_disclosure: string;
  dag_verified: boolean;
}

export interface TargetRoleOut {
  id: string;
  slug: string;
  name: string;
  description: string;
  required_concept_count: number;
}

export interface ConceptNeighborOut {
  concept_id: string;
  name: string;
  domain_name: string;
  edge_kind: string;
  weight: number;
  review_status: string;
  mastery_prob: number;
  epistemic_uncertainty: number;
  knowledge_state: string;
}

export interface ConceptEvidenceHistoryOut {
  event_id: string;
  item_format: string;
  is_correct: boolean;
  score: number;
  self_confidence: number;
  response_latency_ms: number;
  selected_distractor_tag: string | null;
  created_at: string;
}

export interface ConceptDetailResponse {
  concept_id: string;
  slug: string;
  name: string;
  summary: string;
  domain_name: string;
  difficulty_prior: number;
  est_minutes_low: number;
  est_minutes_high: number;
  review_status: string;
  mastery_prob: number;
  epistemic_uncertainty: number;
  aleatoric_uncertainty: number | null;
  ci_lower: number;
  ci_upper: number;
  fragile_risk_score: number;
  corroborated_fragile_count: number;
  knowledge_state: string;
  upstream_prerequisites: ConceptNeighborOut[];
  downstream_impacts: ConceptNeighborOut[];
  evidence_history: ConceptEvidenceHistoryOut[];
}

export interface OnboardingRequest {
  target_role_slug: string;
  experience_level: "beginner" | "intermediate" | "advanced" | "career_switcher";
  weekly_minutes_budget: number;
  target_deadline: string | null;
  domain_assessments: Array<{ domain_slug: string; confidence_level: number }>;
}

export interface OnboardingResponse {
  goal_id: string;
  target_role_slug: string;
  target_role_name: string;
  experience_level: string;
  weekly_minutes_budget: number;
  target_deadline: string | null;
  initialized_concepts_count: number;
  priors_preview: Array<{
    concept_id: string;
    concept_name: string;
    domain_name: string;
    prior_mastery: number;
    epistemic_uncertainty: number;
    knowledge_state: string;
    role_importance: number;
  }>;
  diagnostic_plan: Array<{
    rank: number;
    concept_id: string;
    concept_name: string;
    domain_name: string;
    reason: string;
    estimated_minutes_low: number;
    estimated_minutes_high: number;
  }>;
  epistemic_note: string;
}

export interface SelectionExplainability {
  target_concept_id: string;
  target_concept_name: string;
  domain_name: string;
  reason_summary: string;
  current_mastery: number;
  current_epistemic_uncertainty: number;
  expected_uncertainty_reduction: number;
  role_relevance: number;
  prerequisite_readiness: number;
}

export interface DiagnosticItemOut {
  item_id: string;
  concept_id: string;
  concept_name: string;
  domain_name: string;
  item_format: string;
  prompt_md: string;
  options_json: unknown;
  difficulty_b: number;
  median_latency_ms: number;
}

export interface DiagnosticSessionStateResponse {
  session_id: string;
  session_kind: string;
  model_version: string;
  answered_count: number;
  current_item: DiagnosticItemOut | null;
  explainability: SelectionExplainability | null;
  epistemic_disclosure: string;
}

export interface ConceptEpistemicSnapshot {
  concept_id: string;
  concept_name: string;
  mastery_prob: number;
  epistemic_uncertainty: number;
  ci_lower: number;
  ci_upper: number;
  fragile_risk_score: number;
  corroborated_fragile_count: number;
  knowledge_state: string;
  n_effective: number;
}

export interface SubmitAnswerResponse {
  event_id: string;
  is_correct: boolean;
  score: number;
  feedback_summary: string;
  selected_distractor_tag: string | null;
  before_state: ConceptEpistemicSnapshot;
  after_state: ConceptEpistemicSnapshot;
  uncertainty_reduction: number;
  mastery_delta: number;
  fragility_breakdown: Record<string, number>;
  next_item: DiagnosticItemOut | null;
  next_explainability: SelectionExplainability | null;
  recorded_at: string;
}

export interface BlastRadiusGapOut {
  concept_id: string;
  concept_name: string;
  domain_name: string;
  priority_score: number;
  downstream_unlock_norm: number;
  gap_urgency_norm: number;
  role_relevance_norm: number;
  prereq_readiness_norm: number;
  inverse_effort_norm: number;
  unlocked_concept_names: string[];
  est_minutes_low: number;
  est_minutes_high: number;
  mastery_prob: number;
  epistemic_uncertainty: number;
  knowledge_state: string;
  rationale: string;
}

export interface OverviewResponse {
  target_role_name: string | null;
  total_concepts: number;
  assessed_concepts: number;
  evidence_events_count: number;
  mean_mastery_assessed: number | null;
  mean_epistemic_uncertainty: number;
  state_distribution: Array<{ state: string; count: number }>;
  domain_coverage: Array<{
    domain_id: string;
    domain_slug: string;
    domain_name: string;
    total_concepts: number;
    assessed_concepts: number;
    mean_mastery: number;
    mean_epistemic_uncertainty: number;
    verified_count: number;
    fragile_count: number;
  }>;
  top_blast_radius_gaps: BlastRadiusGapOut[];
  fragile_and_decaying_alerts: BlastRadiusGapOut[];
  recent_activity: Array<{
    event_id: string;
    concept_id: string;
    concept_name: string;
    item_format: string;
    is_correct: boolean;
    score: number;
    self_confidence: number;
    response_latency_ms: number;
    created_at: string;
  }>;
  next_best_action: string;
  heuristic_disclosure: string;
}

export interface CalibrationBinOut {
  bin_low: number;
  bin_high: number;
  mean_predicted: number;
  empirical_accuracy: number;
  count: number;
}

export interface ModelEvaluationRunOut {
  id: string;
  model_name: string;
  split_strategy: string;
  dataset_name: string;
  sample_size: number;
  roc_auc: number | null;
  pr_auc: number | null;
  log_loss: number | null;
  brier_score: number | null;
  ece: number | null;
  precision_at_k: number | null;
  ndcg_at_k: number | null;
  is_transfer_enabled: boolean;
  artifact_uri: string | null;
  questions_to_target_uncertainty: number | null;
  mean_epistemic_uncertainty: number | null;
  mean_aleatoric_uncertainty: number | null;
  bootstrap_cis: Record<string, number[]>;
  calibration_curve: CalibrationBinOut[];
  gate_metadata: {
    gate_passed?: boolean;
    fallback_used?: boolean;
    fallback_reason?: string | null;
  };
  created_at: string;
}

export interface TransferAblationOut {
  pair_label: string;
  transfer_model: string;
  baseline_model: string;
  dataset_name: string;
  roc_auc_delta: number;
  brier_delta: number;
  log_loss_delta: number;
  interpretation: string;
}

export interface DatasetLicenseOut {
  dataset_key: string;
  display_name: string;
  license_terms: string;
  commercial_allowed: boolean;
  bundled_in_repo: boolean;
  domain_gap_limitations: string;
  canonical_adapter: string;
}

export interface ResearchOverviewResponse {
  runs: ModelEvaluationRunOut[];
  transfer_ablations: TransferAblationOut[];
  dataset_licenses: DatasetLicenseOut[];
  leakage_policy_note: string;
  data_sufficiency_gates: Array<{
    model: string;
    threshold: string;
    fallback: string;
  }>;
}

export interface RootCauseHypothesisOut {
  hypothesis_id: string;
  target_concept_id: string;
  target_concept_name: string;
  candidate_ancestor_id: string;
  candidate_ancestor_name: string;
  domain_name: string;
  rank_order: number;
  posterior_score: number;
  deficiency_prior: number;
  topological_influence: number;
  ancestor_mastery: number;
  ancestor_epistemic_uncertainty: number;
  ancestor_fragile_risk: number;
  ancestor_knowledge_state: string;
  status: string;
  rationale: string;
}

export interface RootCauseAnalysisResponse {
  target_concept_id: string;
  target_concept_name: string;
  target_mastery: number;
  target_epistemic_uncertainty: number;
  target_fragile_risk: number;
  hypotheses: RootCauseHypothesisOut[];
  epistemic_disclosure: string;
}

export interface ProbeSessionResponse {
  session_id: string;
  hypothesis_id: string;
  candidate_ancestor_id: string;
  candidate_ancestor_name: string;
  target_concept_name: string;
  questions_total: number;
  questions_answered: number;
  current_item: DiagnosticItemOut | null;
  hypothesis_status: string;
  probe_disclosure: string;
}

export interface ProbeSubmitResponse {
  hypothesis_id: string;
  hypothesis_status: string;
  posterior_score_after: number;
  questions_answered: number;
  questions_total: number;
  is_correct: boolean;
  score: number;
  feedback_summary: string;
  selected_distractor_tag: string | null;
  before_state: ConceptEpistemicSnapshot;
  after_state: ConceptEpistemicSnapshot;
  fragility_breakdown: Record<string, number>;
  next_item: DiagnosticItemOut | null;
  probe_summary: string | null;
  probe_disclosure: string;
}

export interface RoleGapConceptOut {
  concept_id: string;
  concept_name: string;
  domain_name: string;
  required_mastery: number;
  importance_weight: number;
  current_mastery: number;
  epistemic_uncertainty: number;
  fragile_risk_score: number;
  knowledge_state: string;
  gap_amount: number;
  est_minutes_low: number;
  est_minutes_high: number;
  transfer_prior_boost: number;
}

export interface RoleReadinessSummaryOut {
  role_id: string;
  role_slug: string;
  role_name: string;
  description: string;
  required_concepts_count: number;
  concepts_meeting_target: number;
  readiness_score: number;
  readiness_ci_low: number;
  readiness_ci_high: number;
  no_transfer_baseline_readiness: number;
  transfer_prior_delta: number;
  remaining_effort_hours_low: number;
  remaining_effort_hours_high: number;
  top_gaps: RoleGapConceptOut[];
}

export interface CareerGapsResponse {
  roles: RoleReadinessSummaryOut[];
  transfer_validation_note: string;
}

export interface RoleComparisonResponse {
  role_a: RoleReadinessSummaryOut;
  role_b: RoleReadinessSummaryOut;
  shared_concepts_count: number;
  only_role_a_gaps: RoleGapConceptOut[];
  only_role_b_gaps: RoleGapConceptOut[];
  shared_gaps: RoleGapConceptOut[];
  transfer_validation_note: string;
}

export interface WhatIfSimulateRequest {
  target_role_slug?: string | null;
  minutes_per_day?: number;
  target_deadline?: string | null;
  prioritize_domain_slug?: string | null;
  weight_unlock?: number;
  weight_gap?: number;
  weight_role?: number;
  weight_readiness?: number;
  weight_effort?: number;
}

export interface LearningPathStepOut {
  rank: number;
  concept_id: string;
  concept_name: string;
  domain_slug: string;
  domain_name: string;
  priority_score: number;
  downstream_unlock_norm: number;
  gap_urgency_norm: number;
  role_relevance_norm: number;
  prereq_readiness_norm: number;
  inverse_effort_norm: number;
  unlocked_concept_names: string[];
  est_minutes_low: number;
  est_minutes_high: number;
  projected_week: number;
  mastery_prob: number;
  epistemic_uncertainty: number;
  knowledge_state: string;
  rationale: string;
}

export interface LearningPathResponse {
  target_role_name: string | null;
  minutes_per_day: number;
  weekly_minutes: number;
  normalized_weights: Record<string, number>;
  total_effort_hours_low: number;
  total_effort_hours_high: number;
  estimated_weeks_low: number;
  estimated_weeks_high: number;
  meets_deadline: boolean | null;
  steps: LearningPathStepOut[];
  heuristic_disclosure: string;
  scenario_disclosure: string;
}

export interface RetentionScheduleOut {
  schedule_id: string;
  concept_id: string;
  concept_name: string;
  domain_name: string;
  intervention_arm: string;
  is_randomized_assignment: boolean;
  baseline_mastery: number;
  immediate_post_score: number | null;
  due_7d_at: string;
  retention_7d_score: number | null;
  due_21d_at: string;
  retention_21d_score: number | null;
  status: string;
  is_overdue: boolean;
}

export interface DecayRiskConceptOut {
  concept_id: string;
  concept_name: string;
  domain_name: string;
  mastery_prob: number;
  epistemic_uncertainty: number;
  estimated_recall: number;
  recall_ci_low: number;
  recall_ci_high: number;
  stability_days: number;
  days_since_evidence: number;
  knowledge_state: string;
  is_due_for_review: boolean;
}

export interface ArmComparisonOut {
  intervention_arm: string;
  count: number;
  mean_baseline: number;
  mean_immediate_post: number | null;
  mean_7d_retention: number | null;
  mean_21d_retention: number | null;
}

export interface RevisionOverviewResponse {
  overdue_count: number;
  due_soon_count: number;
  schedules: RetentionScheduleOut[];
  decay_risks: DecayRiskConceptOut[];
  arm_comparisons: ArmComparisonOut[];
  decay_disclosure: string;
  retention_study_disclosure: string;
}

export interface RetentionReassessStartResponse {
  schedule_id: string;
  session_id: string;
  checkpoint_kind: string;
  concept_id: string;
  concept_name: string;
  item: DiagnosticItemOut;
}

export interface RetentionReassessSubmitResponse {
  schedule_id: string;
  checkpoint_kind: string;
  is_correct: boolean;
  score: number;
  feedback_summary: string;
  updated_status: string;
  after_state: ConceptEpistemicSnapshot;
}

export interface PracticeTaskOut {
  task_slug: string;
  concept_id: string;
  concept_slug: string;
  concept_name: string;
  domain_name: string;
  title: string;
  task_format: string;
  prompt_md: string;
  starter_code: string;
  rubric_criteria: string[];
  test_cases_preview: Array<{ name: string; input: unknown }>;
  recommended_execution_mode: string;
}

export interface PracticeSubmitResponse {
  submission_id: string;
  task_slug: string;
  concept_name: string;
  execution_mode_used: string;
  execution_boundary_note: string;
  passed_tests: number;
  total_tests: number;
  score: number;
  runtime_ms: number;
  rubric_passed: boolean;
  test_results: Array<{ name: string; passed: boolean; detail: string }>;
  updated_state: ConceptEpistemicSnapshot;
}

export interface PassportSkillClaimOut {
  concept_name: string;
  domain_name: string;
  mastery_prob: number;
  epistemic_uncertainty: number;
  ci_lower: number;
  ci_upper: number;
  knowledge_state: string;
  evidence_provenance: string[];
  last_evidence_at: string | null;
}

export interface PassportOut {
  passport_id: string;
  payload_sha256: string;
  signature_alg: string;
  signature_b64: string;
  signing_key_id: string;
  model_version: string;
  issued_at: string;
  revoked_at: string | null;
  share_token: string | null;
  claims_count: number;
  provenance_summary: Record<string, number>;
  claims: PassportSkillClaimOut[];
  accreditation_disclosure: string;
}

export interface PublicPassportVerifyResponse {
  passport_id: string;
  verification_status: string;
  is_revoked: boolean;
  sha256_verified: boolean;
  signature_valid: boolean;
  payload_sha256: string;
  signature_alg: string;
  signing_key_id: string;
  public_key_pem: string;
  model_version: string;
  issued_at: string;
  subject_pseudonym: string;
  provenance_summary: Record<string, number>;
  claims: PassportSkillClaimOut[];
  accreditation_disclosure: string;
}

export interface UploadedDocumentOut {
  document_id: string;
  original_filename: string;
  sha256_hex: string;
  byte_size: number;
  page_count: number | null;
  extraction_status: string;
  created_at: string;
}

export interface ExtractedConceptCandidateOut {
  concept_id: string;
  name: string;
  summary: string;
  domain_name: string;
  source_document_id: string | null;
  document_filename: string | null;
  source_page_start: number | null;
  source_page_end: number | null;
  extraction_confidence: number | null;
  review_status: string;
}

export interface ExtractedEdgeCandidateOut {
  edge_id: string;
  source_concept_id: string;
  source_concept_name: string;
  target_concept_id: string;
  target_concept_name: string;
  edge_kind: string;
  weight: number;
  extraction_confidence: number | null;
  source_document_id: string | null;
  document_filename: string | null;
  source_page: number | null;
  source_quote: string | null;
  review_status: string;
}

export interface PdfReviewQueueResponse {
  documents: UploadedDocumentOut[];
  extracted_concepts: ExtractedConceptCandidateOut[];
  extracted_edges: ExtractedEdgeCandidateOut[];
  governance_disclosure: string;
}

export interface AssistantCitationOut {
  document_id: string;
  document_filename: string;
  page_number: number;
  excerpt: string;
}

export interface AssistantGroundedStateOut {
  concept_id: string;
  concept_name: string;
  domain_name: string;
  mastery_prob: number;
  epistemic_uncertainty: number;
  ci_lower: number;
  ci_upper: number;
  fragile_risk_score: number;
  knowledge_state: string;
  model_version: string;
}

export interface AssistantChatResponse {
  reply_md: string;
  socratic_prompts: string[];
  mode: string;
  grounded_state: AssistantGroundedStateOut | null;
  citations: AssistantCitationOut[];
  grounding_disclosure: string;
  llm_provider_mode: string;
}

export interface ForensicsInterventionRowOut {
  intervention_id: string;
  concept_name: string;
  intervention_arm: string;
  is_randomized_assignment: boolean;
  baseline_mastery: number;
  immediate_post_score: number | null;
  retention_7d_score: number | null;
  retention_21d_score: number | null;
  created_at: string;
}

export interface InterruptedTimeSeriesOut {
  its_gate_passed: boolean;
  pre_observations: number;
  post_observations: number;
  unmet_assumptions: string[];
  level_change_estimate: number | null;
  slope_change_estimate: number | null;
  p_value_exploratory: number | null;
  causal_claim_permitted: boolean;
  interpretation: string;
}

export interface LongitudinalForensicsResponse {
  total_interventions: number;
  completed_7d_count: number;
  completed_21d_count: number;
  mean_baseline: number | null;
  mean_immediate_post: number | null;
  mean_7d_retention: number | null;
  mean_21d_retention: number | null;
  trajectories: ForensicsInterventionRowOut[];
  its_analysis: InterruptedTimeSeriesOut;
  exploratory_disclosure: string;
}

export interface SettingsOverviewResponse {
  user_id: string;
  email: string;
  display_name: string;
  created_at: string;
  goal: {
    target_role_id: string | null;
    target_role_slug: string | null;
    target_role_name: string | null;
    experience_level: string;
    weekly_minutes_budget: number;
    target_deadline: string | null;
  };
  available_roles: Array<{ id: string; slug: string; name: string }>;
  active_passports_count: number;
  active_share_tokens_count: number;
  uploaded_documents_count: number;
  evidence_events_count: number;
  privacy_disclosure: string;
}

export interface RevokeAllPassportsResponse {
  revoked_passports_count: number;
  revoked_tokens_count: number;
  message: string;
}

export interface DeleteAccountResponse {
  deleted: boolean;
  removed_upload_files: number;
  message: string;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = localStorage.getItem("lifeskill_token");
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const payload = (await res.json()) as { detail?: string };
      if (payload.detail) detail = payload.detail;
    } catch {
      // ignore non-json error body
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () =>
    request<{
      status: string;
      app_name: string;
      version: string;
      database_connected: boolean;
      rls_enforcement_mode: string;
    }>("/health"),
  register: (body: { email: string; password: string; display_name: string }) =>
    request<TokenResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  login: (body: { email: string; password: string }) =>
    request<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  me: () => request<UserProfile>("/auth/me"),
  getGraph: (domainSlug?: string) =>
    request<KnowledgeGraphResponse>(
      domainSlug ? `/graph?domain_slug=${encodeURIComponent(domainSlug)}` : "/graph"
    ),
  getConceptDetail: (conceptId: string) =>
    request<ConceptDetailResponse>(`/graph/concepts/${encodeURIComponent(conceptId)}`),
  getRoles: () => request<TargetRoleOut[]>("/graph/roles"),
  getOnboarding: () => request<OnboardingResponse | null>("/onboarding"),
  submitOnboarding: (body: OnboardingRequest) =>
    request<OnboardingResponse>("/onboarding", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  startDiagnosticSession: (body: {
    session_kind?: "onboarding" | "adaptive_diagnose" | "root_cause_probe";
    target_concept_id?: string | null;
  }) =>
    request<DiagnosticSessionStateResponse>("/diagnose/sessions", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getDiagnosticSession: (sessionId: string) =>
    request<DiagnosticSessionStateResponse>(
      `/diagnose/sessions/${encodeURIComponent(sessionId)}`
    ),
  submitDiagnosticAnswer: (
    sessionId: string,
    body: {
      item_id: string;
      answer_payload: Record<string, unknown>;
      self_confidence: number;
      response_latency_ms: number;
    }
  ) =>
    request<SubmitAnswerResponse>(
      `/diagnose/sessions/${encodeURIComponent(sessionId)}/submit`,
      {
        method: "POST",
        body: JSON.stringify(body),
      }
    ),
  getOverview: () => request<OverviewResponse>("/overview"),
  getResearchRuns: () => request<ResearchOverviewResponse>("/research/runs"),
  runResearchBenchmark: (body: {
    n_learners: number;
    interactions_per_learner?: number;
    seed?: number;
    log_mlflow?: boolean;
  }) =>
    request<ResearchOverviewResponse>("/research/benchmark", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getRootCause: (conceptId: string) =>
    request<RootCauseAnalysisResponse>(
      `/root-cause/concepts/${encodeURIComponent(conceptId)}`
    ),
  startProbe: (hypothesisId: string) =>
    request<ProbeSessionResponse>(
      `/root-cause/hypotheses/${encodeURIComponent(hypothesisId)}/probe`,
      { method: "POST" }
    ),
  submitProbe: (
    hypothesisId: string,
    sessionId: string,
    body: {
      item_id: string;
      answer_payload: Record<string, unknown>;
      self_confidence: number;
      response_latency_ms: number;
    }
  ) =>
    request<ProbeSubmitResponse>(
      `/root-cause/hypotheses/${encodeURIComponent(hypothesisId)}/probe/${encodeURIComponent(sessionId)}/submit`,
      { method: "POST", body: JSON.stringify(body) }
    ),
  getCareerGaps: () => request<CareerGapsResponse>("/gaps/roles"),
  compareRoles: (roleA: string, roleB: string) =>
    request<RoleComparisonResponse>(
      `/gaps/compare?role_a=${encodeURIComponent(roleA)}&role_b=${encodeURIComponent(roleB)}`
    ),
  getDefaultPath: () => request<LearningPathResponse>("/path"),
  simulatePath: (body: WhatIfSimulateRequest) =>
    request<LearningPathResponse>("/path/simulate", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getRevisionOverview: () => request<RevisionOverviewResponse>("/revision"),
  logIntervention: (body: {
    concept_id: string;
    immediate_post_score: number;
    randomize_arm?: boolean;
    intervention_arm?: "primary_guided" | "spaced_retrieval_alt" | "worked_examples";
  }) =>
    request<RetentionScheduleOut>("/revision/interventions", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  rescheduleRetention: (scheduleId: string, body: { due_7d_at?: string; due_21d_at?: string }) =>
    request<RetentionScheduleOut>(`/revision/schedules/${encodeURIComponent(scheduleId)}/reschedule`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  startRetentionReassess: (scheduleId: string) =>
    request<RetentionReassessStartResponse>(
      `/revision/schedules/${encodeURIComponent(scheduleId)}/reassess`,
      { method: "POST" }
    ),
  submitRetentionReassess: (
    scheduleId: string,
    body: {
      session_id: string;
      item_id: string;
      answer_payload: Record<string, unknown>;
      self_confidence: number;
      response_latency_ms: number;
    }
  ) =>
    request<RetentionReassessSubmitResponse>(
      `/revision/schedules/${encodeURIComponent(scheduleId)}/submit`,
      { method: "POST", body: JSON.stringify(body) }
    ),
  getLabTasks: () => request<PracticeTaskOut[]>("/lab/tasks"),
  submitLabSolution: (body: {
    task_slug: string;
    submitted_code: string;
    self_confidence?: number;
    response_latency_ms?: number;
    execution_mode_requested?: "server_container" | "client_pyodide_wasm" | "client_sqlite_wasm";
  }) =>
    request<PracticeSubmitResponse>("/lab/submit", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  listPassports: () => request<PassportOut[]>("/passports"),
  issuePassport: (body: { include_only_assessed?: boolean; expires_days?: number | null }) =>
    request<PassportOut>("/passports", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  revokePassport: (passportId: string) =>
    request<PassportOut>(`/passports/${encodeURIComponent(passportId)}/revoke`, {
      method: "POST",
    }),
  verifyPublicPassport: (token: string) =>
    request<PublicPassportVerifyResponse>(`/passports/verify/${encodeURIComponent(token)}`),
  listPdfQueue: () => request<PdfReviewQueueResponse>("/pdfs"),
  uploadPdf: (file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return request<PdfReviewQueueResponse>("/pdfs/upload", {
      method: "POST",
      body: formData,
    });
  },
  reviewPdfEdge: (
    edgeId: string,
    body: {
      action: "accept" | "edit" | "reject";
      edge_kind?: "expert_prerequisite" | "transfer_link" | "statistical_dependency";
      weight?: number;
    }
  ) =>
    request<ExtractedEdgeCandidateOut>(`/pdfs/edges/${encodeURIComponent(edgeId)}/review`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  reviewPdfConcept: (
    conceptId: string,
    body: { action: "accept" | "edit" | "reject"; name?: string; summary?: string }
  ) =>
    request<ExtractedConceptCandidateOut>(
      `/pdfs/concepts/${encodeURIComponent(conceptId)}/review`,
      {
        method: "PATCH",
        body: JSON.stringify(body),
      }
    ),
  chatAssistant: (body: {
    concept_id?: string | null;
    question: string;
    mode: "socratic_hint" | "explain_concept" | "check_understanding";
  }) =>
    request<AssistantChatResponse>("/assistant/chat", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getForensics: () => request<LongitudinalForensicsResponse>("/research/forensics"),
  getSettings: () => request<SettingsOverviewResponse>("/settings"),
  updateSettingsGoal: (body: {
    display_name?: string;
    target_role_id?: string | null;
    experience_level?: string;
    weekly_minutes_budget?: number;
    target_deadline?: string | null;
  }) =>
    request<SettingsOverviewResponse>("/settings/goal", {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  revokeAllPassports: () =>
    request<RevokeAllPassportsResponse>("/settings/passports/revoke-all", {
      method: "POST",
    }),
  exportUserData: () => request<Record<string, unknown>>("/settings/export"),
  deleteAccount: (body: { password: string; confirmation_phrase: string }) =>
    request<DeleteAccountResponse>("/settings/delete-account", {
      method: "POST",
      body: JSON.stringify(body),
    }),
};
