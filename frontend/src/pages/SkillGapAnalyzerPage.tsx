import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  GitBranch,
  GitCompare,
  Info,
  Stethoscope,
} from "lucide-react";
import { api, RoleReadinessSummaryOut } from "../lib/api";
import { useAuth } from "../contexts/AuthContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";

export function SkillGapAnalyzerPage() {
  const { user } = useAuth();
  const [selectedSlug, setSelectedSlug] = useState<string>("ml-engineer");
  const [compareMode, setCompareMode] = useState(false);
  const [roleA, setRoleA] = useState("ml-engineer");
  const [roleB, setRoleB] = useState("backend-engineer");

  const gapsQuery = useQuery({
    queryKey: ["career-gaps", user?.id],
    queryFn: api.getCareerGaps,
    enabled: Boolean(user),
  });

  const compareQuery = useQuery({
    queryKey: ["compare-roles", roleA, roleB, user?.id],
    queryFn: () => api.compareRoles(roleA, roleB),
    enabled: Boolean(user) && compareMode && roleA !== roleB,
  });

  if (!user) {
    return (
      <Card className="mx-auto max-w-xl space-y-4">
        <h1 className="text-xl font-bold">Sign In to Analyze Cross-Domain Career Gaps</h1>
        <p className="text-sm text-ink-muted">
          Benchmarks your verified mastery, epistemic uncertainty bands, and transfer priors across
          8 engineering and AI career roles.
        </p>
        <Link to="/auth">
          <Button>Sign In / Register</Button>
        </Link>
      </Card>
    );
  }

  const roles = gapsQuery.data?.roles ?? [];
  const activeRole: RoleReadinessSummaryOut | undefined =
    roles.find((r) => r.role_slug === selectedSlug) ?? roles[0];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
            <GitBranch className="h-6 w-6 text-accent" />
            Cross-Domain Career Skill Gap Analyzer
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Compare your current profile against all 8 target roles with 95% epistemic uncertainty
            bands, effort intervals, and cross-domain transfer validation.
          </p>
        </div>

        <Button
          variant={compareMode ? "primary" : "outline"}
          size="sm"
          onClick={() => setCompareMode((v) => !v)}
        >
          <GitCompare className="h-4 w-4" />
          {compareMode ? "Single Role View" : "Compare 2 Roles Side-by-Side"}
        </Button>
      </div>

      {gapsQuery.data && (
        <div className="flex items-start gap-2.5 rounded-xl border border-teal-500/30 bg-teal-500/10 p-3.5 text-xs">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
          <p className="text-ink-muted">{gapsQuery.data.transfer_validation_note}</p>
        </div>
      )}

      {gapsQuery.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-36 w-full" />
          ))}
        </div>
      ) : gapsQuery.isError ? (
        <Card className="flex items-center gap-2 border-rose-500/30 text-sm text-rose-400">
          <AlertTriangle className="h-5 w-5" />
          <span>Failed to load career role readiness analysis.</span>
        </Card>
      ) : compareMode ? (
        <div className="space-y-5">
          <Card className="flex flex-wrap items-center gap-4">
            <label className="space-y-1 text-xs font-medium">
              <span className="text-ink-muted">Role A</span>
              <select
                value={roleA}
                onChange={(e) => setRoleA(e.target.value)}
                aria-label="Role A"
                className="block rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink"
              >
                {roles.map((r) => (
                  <option key={r.role_id} value={r.role_slug}>
                    {r.role_name}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-xs font-medium">
              <span className="text-ink-muted">Role B</span>
              <select
                value={roleB}
                onChange={(e) => setRoleB(e.target.value)}
                aria-label="Role B"
                className="block rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink"
              >
                {roles.map((r) => (
                  <option key={r.role_id} value={r.role_slug}>
                    {r.role_name}
                  </option>
                ))}
              </select>
            </label>
          </Card>

          {roleA === roleB ? (
            <Card className="text-sm text-ink-muted">Select two distinct roles to compare.</Card>
          ) : compareQuery.isLoading ? (
            <Skeleton className="h-60 w-full" />
          ) : compareQuery.data ? (
            <div className="space-y-4">
              <div className="grid gap-4 md:grid-cols-2">
                {[compareQuery.data.role_a, compareQuery.data.role_b].map((r) => (
                  <Card key={r.role_id} className="space-y-2">
                    <div className="flex items-center justify-between">
                      <h2 className="text-base font-bold">{r.role_name}</h2>
                      <Badge tone="teal">{Math.round(r.readiness_score * 100)}% Ready</Badge>
                    </div>
                    <div className="font-mono text-xs text-ink-muted">
                      CI Band: [{Math.round(r.readiness_ci_low * 100)}%,{" "}
                      {Math.round(r.readiness_ci_high * 100)}%] · Effort:{" "}
                      {r.remaining_effort_hours_low}–{r.remaining_effort_hours_high} hrs
                    </div>
                    <div className="font-mono text-xs text-ink-muted">
                      No-Transfer Baseline: {Math.round(r.no_transfer_baseline_readiness * 100)}% (
                      {r.transfer_prior_delta >= 0 ? "+" : ""}
                      {Math.round(r.transfer_prior_delta * 100)}% transfer prior)
                    </div>
                  </Card>
                ))}
              </div>

              <div className="grid gap-4 lg:grid-cols-3">
                <Card className="space-y-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-accent">
                    Shared Gaps ({compareQuery.data.shared_gaps.length})
                  </h3>
                  <div className="space-y-1.5 text-xs">
                    {compareQuery.data.shared_gaps.slice(0, 8).map((g) => (
                      <div key={g.concept_id} className="flex justify-between rounded bg-surface p-2">
                        <span>{g.concept_name}</span>
                        <span className="font-mono text-ink-muted">
                          {Math.round(g.current_mastery * 100)}%
                        </span>
                      </div>
                    ))}
                  </div>
                </Card>

                <Card className="space-y-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-indigo-400">
                    Unique to {compareQuery.data.role_a.role_name} (
                    {compareQuery.data.only_role_a_gaps.length})
                  </h3>
                  <div className="space-y-1.5 text-xs">
                    {compareQuery.data.only_role_a_gaps.slice(0, 8).map((g) => (
                      <div key={g.concept_id} className="flex justify-between rounded bg-surface p-2">
                        <span>{g.concept_name}</span>
                        <span className="font-mono text-ink-muted">
                          gap {Math.round(g.gap_amount * 100)}%
                        </span>
                      </div>
                    ))}
                  </div>
                </Card>

                <Card className="space-y-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-amber-400">
                    Unique to {compareQuery.data.role_b.role_name} (
                    {compareQuery.data.only_role_b_gaps.length})
                  </h3>
                  <div className="space-y-1.5 text-xs">
                    {compareQuery.data.only_role_b_gaps.slice(0, 8).map((g) => (
                      <div key={g.concept_id} className="flex justify-between rounded bg-surface p-2">
                        <span>{g.concept_name}</span>
                        <span className="font-mono text-ink-muted">
                          gap {Math.round(g.gap_amount * 100)}%
                        </span>
                      </div>
                    ))}
                  </div>
                </Card>
              </div>
            </div>
          ) : null}
        </div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {roles.map((r) => {
              const selected = activeRole?.role_id === r.role_id;
              return (
                <button
                  key={r.role_id}
                  type="button"
                  onClick={() => setSelectedSlug(r.role_slug)}
                  className={`rounded-xl border p-4 text-left transition ${
                    selected
                      ? "border-accent bg-accent/10"
                      : "border-border bg-surface-card hover:border-accent/50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-bold text-ink">{r.role_name}</span>
                    <Badge tone={r.readiness_score >= 0.7 ? "teal" : "indigo"}>
                      {Math.round(r.readiness_score * 100)}%
                    </Badge>
                  </div>
                  <div className="mt-2 font-mono text-[11px] text-ink-muted">
                    Band: [{Math.round(r.readiness_ci_low * 100)}%–
                    {Math.round(r.readiness_ci_high * 100)}%]
                  </div>
                  <div className="mt-1 font-mono text-[11px] text-ink-muted">
                    {r.concepts_meeting_target}/{r.required_concepts_count} skills ·{" "}
                    {r.remaining_effort_hours_low}–{r.remaining_effort_hours_high}h
                  </div>
                  {r.transfer_prior_delta > 0 && (
                    <div className="mt-1 font-mono text-[10px] text-accent">
                      +{Math.round(r.transfer_prior_delta * 100)}% vs no-transfer baseline
                    </div>
                  )}
                </button>
              );
            })}
          </div>

          {activeRole && (
            <Card className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold">{activeRole.role_name} — Concept Gap Breakdown</h2>
                  <p className="text-xs text-ink-muted">{activeRole.description}</p>
                </div>
                <Link to="/path">
                  <Button size="sm">
                    Simulate Learning Path
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Button>
                </Link>
              </div>

              <div className="space-y-2">
                {activeRole.top_gaps.map((g) => (
                  <div
                    key={g.concept_id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface p-3 text-xs"
                  >
                    <div className="space-y-0.5">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-ink">{g.concept_name}</span>
                        <Badge tone="neutral">{g.domain_name}</Badge>
                        <Badge tone={g.gap_amount <= 0.05 ? "teal" : "amber"}>
                          {g.knowledge_state}
                        </Badge>
                      </div>
                      <div className="font-mono text-[11px] text-ink-muted">
                        Current {Math.round(g.current_mastery * 100)}% vs Target{" "}
                        {Math.round(g.required_mastery * 100)}% · U_epi{" "}
                        {Math.round(g.epistemic_uncertainty * 100)}% · Effort{" "}
                        {g.est_minutes_low}–{g.est_minutes_high}m
                        {g.transfer_prior_boost > 0 &&
                          ` · +${Math.round(g.transfer_prior_boost * 100)}% transfer prior`}
                      </div>
                    </div>

                    <Link to={`/diagnose?concept=${g.concept_id}`}>
                      <Button variant="outline" size="sm">
                        <Stethoscope className="h-3.5 w-3.5" />
                        Diagnose
                      </Button>
                    </Link>
                  </div>
                ))}
              </div>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
