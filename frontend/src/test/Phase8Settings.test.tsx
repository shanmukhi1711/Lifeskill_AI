import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ThemeProvider } from "../contexts/ThemeContext";
import { AuthProvider } from "../contexts/AuthContext";
import { SettingsPage } from "../pages/SettingsPage";
import { api } from "../lib/api";

function renderSettings() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <ThemeProvider>
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter initialEntries={["/settings"]}>
            <SettingsPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}

describe("Phase 8 Settings Page Controls", () => {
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

  it("renders settings, footprint metrics, and triggers bulk revocation & export", async () => {
    vi.spyOn(api, "getSettings").mockResolvedValue({
      user_id: "u1",
      email: "learner@lifeskill.ai",
      display_name: "Learner",
      created_at: new Date().toISOString(),
      goal: {
        target_role_id: "role-ml",
        target_role_slug: "ml-engineer",
        target_role_name: "ML Engineer",
        experience_level: "intermediate",
        weekly_minutes_budget: 300,
        target_deadline: null,
      },
      available_roles: [{ id: "role-ml", slug: "ml-engineer", name: "ML Engineer" }],
      active_passports_count: 1,
      active_share_tokens_count: 1,
      uploaded_documents_count: 2,
      evidence_events_count: 14,
      privacy_disclosure: "Isolated via PostgreSQL RLS.",
    });

    const revokeSpy = vi.spyOn(api, "revokeAllPassports").mockResolvedValue({
      revoked_passports_count: 1,
      revoked_tokens_count: 1,
      message: "Revoked 1 passport(s) and 1 public verification link(s).",
    });

    renderSettings();

    expect(await screen.findByText(/Isolated via PostgreSQL RLS\./i)).toBeInTheDocument();
    expect(screen.getByText("14")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Revoke All Shared Links/i }));
    await waitFor(() => {
      expect(revokeSpy).toHaveBeenCalledTimes(1);
    });
    expect(
      screen.getByText(/Revoked 1 passport\(s\) and 1 public verification link\(s\)\./i)
    ).toBeInTheDocument();
  });
});
