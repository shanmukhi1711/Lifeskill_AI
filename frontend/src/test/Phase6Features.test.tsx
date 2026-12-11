import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ThemeProvider } from "../contexts/ThemeContext";
import { AuthProvider } from "../contexts/AuthContext";
import { PracticeLabPage } from "../pages/PracticeLabPage";
import { PublicVerifyPage } from "../pages/PublicVerifyPage";

function renderWithRouter(ui: React.ReactElement, initialEntry = "/") {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <ThemeProvider>
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter initialEntries={[initialEntry]}>{ui}</MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}

describe("Phase 6 Practice Lab & Public Passport Verification", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders PracticeLabPage with execution boundary disclosure and tasks", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify([
          {
            task_slug: "two-sum-hash-lab",
            concept_id: "c1",
            concept_slug: "arrays-hashing",
            concept_name: "Arrays, Strings & Hash Tables",
            domain_name: "Data Structures & Algorithms",
            title: "Two-Sum Index Lookup (O(n) Hash Map)",
            task_format: "code",
            prompt_md: "Implement two_sum(nums, target).",
            starter_code: "def two_sum(nums, target): return []",
            rubric_criteria: ["Handles duplicates"],
            test_cases_preview: [],
            recommended_execution_mode: "server_container",
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    renderWithRouter(<PracticeLabPage />);
    await waitFor(() => {
      expect(screen.getAllByText(/Two-Sum Index Lookup/i).length).toBeGreaterThan(0);
    });
    expect(screen.getByText(/NOT a trusted server sandbox/i)).toBeInTheDocument();
  });

  it("renders PublicVerifyPage with SHA-256 + Ed25519 verification badges and disclaimer", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          passport_id: "p1",
          verification_status: "VERIFIED",
          is_revoked: false,
          sha256_verified: true,
          signature_valid: true,
          payload_sha256: "a".repeat(64),
          signature_alg: "Ed25519",
          signing_key_id: "key1234",
          public_key_pem: "-----BEGIN PUBLIC KEY-----",
          model_version: "bkt_wilson_0.6.0",
          issued_at: "2026-12-11T10:00:00Z",
          subject_pseudonym: "learner-abc123",
          provenance_summary: { "Practice Lab": 2 },
          claims: [
            {
              concept_name: "Bayes' Theorem & Sequential Updating",
              domain_name: "Probability & Statistics",
              mastery_prob: 0.85,
              epistemic_uncertainty: 0.28,
              ci_lower: 0.71,
              ci_upper: 0.96,
              knowledge_state: "Practically Validated",
              evidence_provenance: ["Practice Lab"],
              last_evidence_at: "2026-12-11T09:50:00Z",
            },
          ],
          accreditation_disclosure:
            "Cryptographic verification does NOT represent external accreditation or guaranteed employability.",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    renderWithRouter(
      <Routes>
        <Route path="/verify/:token" element={<PublicVerifyPage />} />
      </Routes>,
      "/verify/test-token-123"
    );
    await waitFor(() => {
      expect(screen.getByText(/Status: VERIFIED/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/SHA-256 Valid/i)).toBeInTheDocument();
    expect(screen.getByText(/Ed25519 Valid/i)).toBeInTheDocument();
    expect(screen.getByText(/NOT represent external accreditation/i)).toBeInTheDocument();
  });
});
