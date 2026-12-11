import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ThemeProvider } from "../contexts/ThemeContext";
import { AuthProvider } from "../contexts/AuthContext";
import { LandingPage } from "../pages/LandingPage";
import { KnowledgeMapPage } from "../pages/KnowledgeMapPage";

function renderWithProviders(ui: React.ReactElement) {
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

describe("Phase 3 Frontend Vertical Slice Components", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders LandingPage with interactive mini-graph preview from /api/v1/graph", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          domains: [
            { id: "d1", slug: "prob-stats", name: "Probability & Statistics", description: "", display_order: 1 },
          ],
          concepts: [
            {
              id: "c1",
              slug: "bayes-theorem",
              name: "Bayes' Theorem & Sequential Updating",
              summary: "Prior/likelihood/posterior updating.",
              domain_id: "d1",
              domain_slug: "prob-stats",
              domain_name: "Probability & Statistics",
              difficulty_prior: 0.1,
              est_minutes_low: 45,
              est_minutes_high: 80,
              is_seed: true,
              review_status: "curated_verified",
            },
          ],
          edges: [],
          learner_states: [],
          epistemic_disclosure: "Prerequisite graphs are not treated as causal Bayesian networks.",
          dag_verified: true,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    renderWithProviders(<LandingPage />);
    expect(screen.getByText(/Interactive Mini-Graph Preview/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getAllByText(/Bayes' Theorem & Sequential Updating/i).length).toBeGreaterThan(0);
    });
    expect(screen.getByText(/1 Concepts · DAG Verified/i)).toBeInTheDocument();
  });

  it("renders KnowledgeMapPage with edge-origin badges and epistemic disclosure", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          domains: [
            { id: "d1", slug: "prob-stats", name: "Probability & Statistics", description: "", display_order: 1 },
          ],
          concepts: [
            {
              id: "c1",
              slug: "bayes-theorem",
              name: "Bayes' Theorem & Sequential Updating",
              summary: "Prior/likelihood/posterior updating.",
              domain_id: "d1",
              domain_slug: "prob-stats",
              domain_name: "Probability & Statistics",
              difficulty_prior: 0.1,
              est_minutes_low: 45,
              est_minutes_high: 80,
              is_seed: true,
              review_status: "curated_verified",
            },
          ],
          edges: [],
          learner_states: [],
          epistemic_disclosure: "Edges distinguish expert-defined prerequisites, transfer links, and reviewed PDF edges.",
          dag_verified: true,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    renderWithProviders(<KnowledgeMapPage />);
    await waitFor(() => {
      expect(screen.getByText(/^Expert Edge$/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/^Transfer Link$/i)).toBeInTheDocument();
    expect(screen.getByText(/^PDF Reviewed$/i)).toBeInTheDocument();
  });
});
