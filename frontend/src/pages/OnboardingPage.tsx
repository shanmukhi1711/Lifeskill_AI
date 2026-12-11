import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Compass,
  Info,
  Stethoscope,
} from "lucide-react";
import { api, ApiError, OnboardingResponse } from "../lib/api";
import { useAuth } from "../contexts/AuthContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";

export function OnboardingPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();

  const rolesQuery = useQuery({ queryKey: ["roles"], queryFn: api.getRoles });
  const graphQuery = useQuery({ queryKey: ["graph"], queryFn: () => api.getGraph() });
  const existingQuery = useQuery({
    queryKey: ["onboarding"],
    queryFn: api.getOnboarding,
    enabled: Boolean(user),
  });

  const [roleSlug, setRoleSlug] = useState("ml-engineer");
  const [expLevel, setExpLevel] = useState<
    "beginner" | "intermediate" | "advanced" | "career_switcher"
  >("intermediate");
  const [weeklyMinutes, setWeeklyMinutes] = useState(300);
  const [deadline, setDeadline] = useState("");
  const [domainConfs, setDomainConfs] = useState<Record<string, number>>({});
  const [result, setResult] = useState<OnboardingResponse | null>(null);

  useEffect(() => {
    if (existingQuery.data) {
      setRoleSlug(existingQuery.data.target_role_slug);
      setExpLevel(
        existingQuery.data.experience_level as
          | "beginner"
          | "intermediate"
          | "advanced"
          | "career_switcher"
      );
      setWeeklyMinutes(existingQuery.data.weekly_minutes_budget);
      setDeadline(existingQuery.data.target_deadline ?? "");
      setResult(existingQuery.data);
    }
  }, [existingQuery.data]);

  useEffect(() => {
    if (graphQuery.data?.domains && Object.keys(domainConfs).length === 0) {
      const init: Record<string, number> = {};
      for (const d of graphQuery.data.domains) {
        init[d.slug] = 0.4;
      }
      setDomainConfs(init);
    }
  }, [graphQuery.data, domainConfs]);

  const mutation = useMutation({
    mutationFn: api.submitOnboarding,
    onSuccess: (data) => {
      setResult(data);
      queryClient.invalidateQueries({ queryKey: ["onboarding"] });
      queryClient.invalidateQueries({ queryKey: ["overview"] });
      queryClient.invalidateQueries({ queryKey: ["graph"] });
    },
  });

  if (!user) {
    return (
      <Card className="mx-auto max-w-xl space-y-4">
        <h1 className="text-xl font-bold">Sign In Required for Guided Onboarding</h1>
        <p className="text-sm text-ink-muted">
          Onboarding persists your goal, weakly informative Bayesian priors, and diagnostic plan
          to your tenant-isolated learner profile.
        </p>
        <Link to="/auth">
          <Button>Sign In / Register</Button>
        </Link>
      </Card>
    );
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    mutation.mutate({
      target_role_slug: roleSlug,
      experience_level: expLevel,
      weekly_minutes_budget: weeklyMinutes,
      target_deadline: deadline || null,
      domain_assessments: Object.entries(domainConfs).map(([domain_slug, confidence_level]) => ({
        domain_slug,
        confidence_level,
      })),
    });
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
          <Compass className="h-6 w-6 text-accent" />
          Guided Onboarding & Bayesian Prior Calibration
        </h1>
        <p className="mt-1 text-sm text-ink-muted">
          Set your target role, study budget, and domain familiarity to initialize epistemic priors
          and your prioritized adaptive diagnostic plan.
        </p>
      </div>

      <div className="flex items-start gap-2.5 rounded-xl border border-teal-500/30 bg-teal-500/10 p-3.5 text-xs">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
        <p className="text-ink-muted">
          Self-assessments generate weakly informative priors bounded in{" "}
          <span className="font-mono text-ink">[0.20, 0.65]</span> with high epistemic uncertainty
          (&gt;= 72%). Mastery cannot be claimed from self-reports alone.
        </p>
      </div>

      {rolesQuery.isLoading || graphQuery.isLoading ? (
        <div className="space-y-4">
          <Skeleton className="h-44 w-full" />
          <Skeleton className="h-44 w-full" />
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-6">
            <form onSubmit={handleSubmit} className="space-y-5">
              <div className="space-y-1.5">
                <label className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                  Target Career Role
                </label>
                <select
                  value={roleSlug}
                  onChange={(e) => setRoleSlug(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                >
                  {rolesQuery.data?.map((r) => (
                    <option key={r.id} value={r.slug}>
                      {r.name} ({r.required_concept_count} core concepts)
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <label className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                    Experience Level
                  </label>
                  <select
                    value={expLevel}
                    onChange={(e) =>
                      setExpLevel(
                        e.target.value as
                          | "beginner"
                          | "intermediate"
                          | "advanced"
                          | "career_switcher"
                      )
                    }
                    className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                  >
                    <option value="beginner">Beginner</option>
                    <option value="career_switcher">Career Switcher</option>
                    <option value="intermediate">Intermediate</option>
                    <option value="advanced">Advanced</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  <label className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                    Target Deadline (Optional)
                  </label>
                  <input
                    type="date"
                    value={deadline}
                    onChange={(e) => setDeadline(e.target.value)}
                    className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <div className="flex justify-between text-xs font-medium">
                  <span>Weekly Study Budget</span>
                  <span className="font-mono text-accent">{weeklyMinutes} min / week</span>
                </div>
                <input
                  type="range"
                  min={60}
                  max={1800}
                  step={30}
                  value={weeklyMinutes}
                  onChange={(e) => setWeeklyMinutes(Number(e.target.value))}
                  className="w-full accent-teal-500"
                />
              </div>

              <div className="space-y-3 border-t border-border pt-4">
                <div className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                  Prior Domain Familiarity (Self-Report)
                </div>
                <div className="space-y-2.5">
                  {graphQuery.data?.domains.map((domain) => {
                    const val = domainConfs[domain.slug] ?? 0.4;
                    return (
                      <div key={domain.id} className="space-y-1">
                        <div className="flex justify-between text-xs">
                          <span>{domain.name}</span>
                          <span className="font-mono text-ink-muted">{Math.round(val * 100)}%</span>
                        </div>
                        <input
                          type="range"
                          min={0}
                          max={1}
                          step={0.05}
                          value={val}
                          onChange={(e) =>
                            setDomainConfs((prev) => ({
                              ...prev,
                              [domain.slug]: Number(e.target.value),
                            }))
                          }
                          className="w-full accent-teal-500"
                        />
                      </div>
                    );
                  })}
                </div>
              </div>

              {mutation.isError && (
                <div className="flex items-center gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-400">
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  <span>
                    {mutation.error instanceof ApiError
                      ? mutation.error.message
                      : "Failed to save onboarding."}
                  </span>
                </div>
              )}

              <Button type="submit" className="w-full" disabled={mutation.isPending}>
                {mutation.isPending
                  ? "Generating Bayesian Priors..."
                  : "Save Goal & Generate Diagnostic Plan"}
              </Button>
            </form>
          </Card>

          <div className="space-y-4 lg:col-span-6">
            {result ? (
              <>
                <Card className="space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2 text-sm font-semibold text-accent">
                      <CheckCircle2 className="h-4 w-4" />
                      Priors Initialized ({result.initialized_concepts_count} concepts)
                    </div>
                    <Badge tone="teal">{result.target_role_name}</Badge>
                  </div>
                  <p className="text-xs leading-relaxed text-ink-muted">{result.epistemic_note}</p>
                  <div className="flex flex-wrap gap-2 pt-1">
                    <Link to="/diagnose">
                      <Button size="sm">
                        <Stethoscope className="h-3.5 w-3.5" />
                        Start Adaptive Diagnostic
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Button>
                    </Link>
                    <Link to="/map">
                      <Button variant="outline" size="sm">
                        Inspect Knowledge Map
                      </Button>
                    </Link>
                  </div>
                </Card>

                <Card className="space-y-3">
                  <h2 className="text-sm font-semibold">Prioritized Diagnostic Plan (Top 10)</h2>
                  <div className="space-y-2">
                    {result.diagnostic_plan.map((step) => (
                      <div
                        key={step.concept_id}
                        className="flex items-start justify-between gap-3 rounded-lg border border-border bg-surface p-2.5 text-xs"
                      >
                        <div>
                          <div className="font-semibold text-ink">
                            #{step.rank} {step.concept_name}
                          </div>
                          <div className="text-ink-muted">{step.reason}</div>
                        </div>
                        <Badge tone="neutral">{step.domain_name}</Badge>
                      </div>
                    ))}
                  </div>
                </Card>
              </>
            ) : (
              <Card className="space-y-2 text-sm text-ink-muted">
                <div className="font-semibold text-ink">No Active Goal Configured Yet</div>
                <p className="text-xs leading-relaxed">
                  Complete the onboarding form on the left to compute initial Bayesian priors and
                  generate your targeted diagnostic plan.
                </p>
              </Card>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
