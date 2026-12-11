import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ThemeProvider } from "../contexts/ThemeContext";
import { AuthProvider } from "../contexts/AuthContext";
import { SkillGapAnalyzerPage } from "../pages/SkillGapAnalyzerPage";
import { LearningPathPage } from "../pages/LearningPathPage";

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

describe("Phase 5 Differentiating Intelligence Pages", () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem("lifeskill_token", "fake-jwt");
    vi.restoreAllMocks();
  });

  it("renders SkillGapAnalyzerPage with 8-role readiness bands and transfer validation", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "u1",
              email: "a@b.com",
              display_name: "Tester",
              created_at: "2026-12-11T00:00:00Z",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/gaps/roles")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              roles: [
                {
                  role_id: "r1",
                  role_slug: "ml-engineer",
                  role_name: "Machine Learning Engineer",
                  description: "Builds ML systems.",
                  required_concepts_count: 21,
                  concepts_meeting_target: 4,
                  readiness_score: 0.54,
                  readiness_ci_low: 0.31,
                  readiness_ci_high: 0.77,
                  no_transfer_baseline_readiness: 0.49,
                  transfer_prior_delta: 0.05,
                  remaining_effort_hours_low: 12.5,
                  remaining_effort_hours_high: 21.0,
                  top_gaps: [],
                },
              ],
              transfer_validation_note: "Readiness uncertainty bands reflect 95% Wilson intervals.",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    renderPage(<SkillGapAnalyzerPage />);
    await waitFor(() => {
      expect(screen.getAllByText(/Machine Learning Engineer/i).length).toBeGreaterThan(0);
    });
    expect(screen.getByText(/\+5% vs no-transfer baseline/i)).toBeInTheDocument();
  });

  it("renders LearningPathPage with normalized heuristic disclosure and scenario controls", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "u1",
              email: "a@b.com",
              display_name: "Tester",
              created_at: "2026-12-11T00:00:00Z",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/path")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              target_role_name: "Machine Learning Engineer",
              minutes_per_day: 45,
              weekly_minutes: 315,
              normalized_weights: { unlock: 0.3, gap: 0.25, role: 0.2, readiness: 0.15, effort: 0.1 },
              total_effort_hours_low: 8.5,
              total_effort_hours_high: 14.0,
              estimated_weeks_low: 1.6,
              estimated_weeks_high: 2.7,
              meets_deadline: null,
              steps: [
                {
                  rank: 1,
                  concept_id: "c1",
                  concept_name: "Bayes' Theorem & Sequential Updating",
                  domain_slug: "prob-stats",
                  domain_name: "Probability & Statistics",
                  priority_score: 0.84,
                  downstream_unlock_norm: 0.9,
                  gap_urgency_norm: 0.8,
                  role_relevance_norm: 0.85,
                  prereq_readiness_norm: 1.0,
                  inverse_effort_norm: 0.65,
                  unlocked_concept_names: ["Maximum Likelihood & MAP Estimation"],
                  est_minutes_low: 45,
                  est_minutes_high: 80,
                  projected_week: 1,
                  mastery_prob: 0.35,
                  epistemic_uncertainty: 0.88,
                  knowledge_state: "Uncertain / Unassessed",
                  rationale: "readiness 100%; unlocks 1+ downstream skills",
                },
              ],
              heuristic_disclosure: "This ranking is an interpretable decision-support heuristic.",
              scenario_disclosure: "Scenario estimates only.",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/graph/roles")) {
        return Promise.resolve(
          new Response(JSON.stringify([]), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          })
        );
      }
      if (url.endsWith("/graph")) {
        return Promise.resolve(
          new Response(JSON.stringify({ domains: [], concepts: [], edges: [], learner_states: [] }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          })
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    renderPage(<LearningPathPage />);
    await waitFor(() => {
      expect(screen.getByText(/Bayes' Theorem & Sequential Updating/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/decision-support heuristic/i)).toBeInTheDocument();
    expect(screen.getByText(/Priority 0\.84/i)).toBeInTheDocument();
  });
});
