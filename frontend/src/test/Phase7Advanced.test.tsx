import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ThemeProvider } from "../contexts/ThemeContext";
import { AuthProvider } from "../contexts/AuthContext";
import { AssistantPage } from "../pages/AssistantPage";
import { MLResearchPage } from "../pages/MLResearchPage";
import { api } from "../lib/api";

function renderWithProviders(ui: React.ReactElement, route = "/") {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <ThemeProvider>
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}

describe("Phase 7 Grounded Assistant & Forensics Research", () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem("lifeskill_token", "fake-jwt-token");
    vi.restoreAllMocks();
    vi.spyOn(api, "me").mockResolvedValue({
      id: "u1",
      email: "learner@lifeskill.ai",
      display_name: "Learner",
      created_at: new Date().toISOString(),
    });
  });

  it("renders grounded ML state, Socratic prompts, and reviewed PDF citation in AssistantPage", async () => {
    vi.spyOn(api, "getGraph").mockResolvedValue({
      domains: [],
      concepts: [],
      edges: [],
      learner_states: [],
      epistemic_disclosure: "DAG",
      dag_verified: true,
    });
    vi.spyOn(api, "chatAssistant").mockResolvedValue({
      reply_md: "ML API state for Bayes Theorem: P(L)=64%, uncertainty=22%.",
      socratic_prompts: ["Which prior quantity updates when new evidence arrives?"],
      mode: "socratic_hint",
      grounded_state: {
        concept_id: "c-bayes",
        concept_name: "Bayes Theorem",
        domain_name: "Probability & Statistics",
        mastery_prob: 0.64,
        epistemic_uncertainty: 0.22,
        ci_lower: 0.51,
        ci_upper: 0.77,
        fragile_risk_score: 0.12,
        knowledge_state: "Partial Understanding",
        model_version: "bkt_wilson_0.7.0",
      },
      citations: [
        {
          document_id: "doc-1",
          document_filename: "bayes_notes.pdf",
          page_number: 2,
          excerpt: "Posterior probability is proportional to prior times likelihood.",
        },
      ],
      grounding_disclosure: "Numerical mastery values read directly from deterministic ML API.",
      llm_provider_mode: "deterministic_socratic_local_fallback",
    });

    renderWithProviders(<AssistantPage />, "/assistant");

    const input = await screen.findByPlaceholderText(/Ask anything/i);
    fireEvent.change(input, { target: { value: "Explain Bayes Theorem" } });
    fireEvent.click(screen.getByRole("button", { name: /Ask/i }));

    await waitFor(() => {
      expect(screen.getByText(/bayes_notes\.pdf, p\. 2/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/64% readiness/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Needs Verification/i).length).toBeGreaterThan(0);
    expect(
      screen.getByText(/Which prior quantity updates when new evidence arrives\?/i)
    ).toBeInTheDocument();
    expect(
      screen.getAllByRole("link", { name: /Upload & Review PDFs on Knowledge Map/i }).length
    ).toBeGreaterThan(0);

    // Collapsible Model Evidence reveals raw P(L) & uncertainty stats
    fireEvent.click(screen.getByRole("button", { name: /Model Evidence/i }));
    expect(screen.getByText("64%")).toBeInTheDocument();
  });

  it("renders Longitudinal Intervention Forensics and DKT gate status in MLResearchPage", async () => {
    vi.spyOn(api, "getResearchRuns").mockResolvedValue({
      runs: [
        {
          id: "r1",
          model_name: "PyTorch_DKT_DataGated",
          split_strategy: "learner_grouped_75_25_causal_prefix",
          dataset_name: "lifeskill_semi_synthetic_v1",
          sample_size: 6160,
          roc_auc: 0.77,
          pr_auc: 0.81,
          log_loss: 0.54,
          brier_score: 0.18,
          ece: 0.04,
          precision_at_k: 0.78,
          ndcg_at_k: 0.84,
          is_transfer_enabled: true,
          artifact_uri: "file:///mlruns",
          created_at: new Date().toISOString(),
          questions_to_target_uncertainty: 5.5,
          mean_epistemic_uncertainty: 0.31,
          mean_aleatoric_uncertainty: 0.19,
          bootstrap_cis: {},
          calibration_curve: [],
          gate_metadata: {
            gate_passed: false,
            fallback_used: true,
            fallback_reason: "DKT volume/sequence gate not met; falling back to XGBoost/BKT.",
          },
        },
      ],
      transfer_ablations: [],
      dataset_licenses: [],
      data_sufficiency_gates: [
        {
          model: "PyTorch_DKT (Phase 7)",
          threshold: "N_learners >= 500, N_events >= 10000",
          fallback: "XGBoost / BKT",
        },
      ],
      leakage_policy_note: "Zero leakage split.",
    });

    vi.spyOn(api, "getForensics").mockResolvedValue({
      total_interventions: 2,
      completed_7d_count: 1,
      completed_21d_count: 0,
      mean_baseline: 0.42,
      mean_immediate_post: 0.81,
      mean_7d_retention: 0.75,
      mean_21d_retention: null,
      trajectories: [],
      its_analysis: {
        its_gate_passed: false,
        pre_observations: 2,
        post_observations: 2,
        unmet_assumptions: ["Need >= 5 pre-intervention observations (observed 2)."],
        level_change_estimate: null,
        slope_change_estimate: null,
        p_value_exploratory: null,
        causal_claim_permitted: false,
        interpretation:
          "ITS statistical assumptions are not met yet; displaying descriptive trajectories only.",
      },
      exploratory_disclosure: "Unrandomized learner trajectories are strictly labeled exploratory.",
    });

    renderWithProviders(<MLResearchPage />, "/research");

    await waitFor(() => {
      expect(screen.getByText(/Longitudinal Intervention Forensics/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/ITS Gate Not Met/i)).toBeInTheDocument();
    expect(screen.getAllByText(/PyTorch_DKT/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/Need >= 5 pre-intervention observations/i)).toBeInTheDocument();
  });
});
