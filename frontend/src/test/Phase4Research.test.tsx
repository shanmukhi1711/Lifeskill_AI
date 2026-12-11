import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ThemeProvider } from "../contexts/ThemeContext";
import { AuthProvider } from "../contexts/AuthContext";
import { MLResearchPage } from "../pages/MLResearchPage";

function renderPage(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <ThemeProvider>
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter>{ui}</MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}

describe("Phase 4 MLResearchPage", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders real evaluation runs, fallback badges, transfer ablations, and licenses", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          runs: [
            {
              id: "r1",
              model_name: "IRT_2PL_DataGated",
              split_strategy: "learner_grouped_75_25_causal_prefix",
              dataset_name: "lifeskill_semi_synthetic_n60_s19",
              sample_size: 960,
              roc_auc: 0.7211,
              pr_auc: 0.745,
              log_loss: 0.612,
              brier_score: 0.211,
              ece: 0.042,
              precision_at_k: 0.65,
              ndcg_at_k: 0.71,
              is_transfer_enabled: false,
              artifact_uri: "file:///mlruns",
              questions_to_target_uncertainty: 9.0,
              mean_epistemic_uncertainty: 0.64,
              mean_aleatoric_uncertainty: 0.21,
              bootstrap_cis: { roc_auc_ci95: [0.68, 0.76] },
              calibration_curve: [
                { bin_low: 0.4, bin_high: 0.5, mean_predicted: 0.45, empirical_accuracy: 0.44, count: 40 },
                { bin_low: 0.7, bin_high: 0.8, mean_predicted: 0.75, empirical_accuracy: 0.73, count: 60 },
              ],
              gate_metadata: {
                gate_passed: false,
                fallback_used: true,
                fallback_reason: "2PL IRT sample-size gate not met; falling back to 1PL + BKT.",
              },
              created_at: "2026-12-11T09:00:00Z",
            },
          ],
          transfer_ablations: [
            {
              pair_label: "NetworkX Graph Propagation",
              transfer_model: "GraphAware_Propagation_Transfer",
              baseline_model: "GraphAware_NoTransfer_Baseline",
              dataset_name: "lifeskill_semi_synthetic_n60_s19",
              roc_auc_delta: 0.032,
              brier_delta: -0.011,
              log_loss_delta: -0.025,
              interpretation: "Cross-domain transfer improved discrimination and calibration.",
            },
          ],
          dataset_licenses: [
            {
              dataset_key: "assistments",
              display_name: "ASSISTments (2009-2010 / 2012-2013 / 2017)",
              license_terms: "Public academic research use.",
              commercial_allowed: false,
              bundled_in_repo: false,
              domain_gap_limitations: "K-12 math logs differ from adult engineering cohorts.",
              canonical_adapter: "load_assistments_csv",
            },
          ],
          leakage_policy_note: "Strict GroupShuffleSplit by learner_id.",
          data_sufficiency_gates: [
            { model: "IRT_2PL_DataGated", threshold: "N_learners >= 100", fallback: "1PL + BKT" },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    renderPage(<MLResearchPage />);
    await waitFor(() => {
      expect(screen.getAllByText(/IRT_2PL_DataGated/i).length).toBeGreaterThan(0);
    });
    expect(screen.getByText(/^Fallback$/i)).toBeInTheDocument();
    expect(screen.getByText(/NetworkX Graph Propagation/i)).toBeInTheDocument();
    expect(screen.getAllByText(/ASSISTments/i).length).toBeGreaterThan(0);
  });
});
