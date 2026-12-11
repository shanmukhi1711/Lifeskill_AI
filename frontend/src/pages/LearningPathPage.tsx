import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  Info,
  Route,
  Sliders,
  Stethoscope,
} from "lucide-react";
import { api, LearningPathResponse } from "../lib/api";
import { useAuth } from "../contexts/AuthContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";

export function LearningPathPage() {
  const { user } = useAuth();
  const [roleSlug, setRoleSlug] = useState("");
  const [minutesPerDay, setMinutesPerDay] = useState(45);
  const [deadline, setDeadline] = useState("");
  const [prioritizeDomain, setPrioritizeDomain] = useState("");
  const [wUnlock, setWUnlock] = useState(0.3);
  const [wGap, setWGap] = useState(0.25);
  const [wRole, setWRole] = useState(0.2);
  const [wReadiness, setWReadiness] = useState(0.15);
  const [wEffort, setWEffort] = useState(0.1);
  const [simResult, setSimResult] = useState<LearningPathResponse | null>(null);

  const rolesQuery = useQuery({ queryKey: ["roles"], queryFn: api.getRoles });
  const graphQuery = useQuery({ queryKey: ["graph"], queryFn: () => api.getGraph() });
  const defaultQuery = useQuery({
    queryKey: ["learning-path-default", user?.id],
    queryFn: api.getDefaultPath,
    enabled: Boolean(user),
  });

  useEffect(() => {
    if (defaultQuery.data && !simResult) {
      setSimResult(defaultQuery.data);
    }
  }, [defaultQuery.data, simResult]);

  const simulateMutation = useMutation({
    mutationFn: api.simulatePath,
    onSuccess: (data) => setSimResult(data),
  });

  if (!user) {
    return (
      <Card className="mx-auto max-w-xl space-y-4">
        <h1 className="text-xl font-bold">Sign In to Access Learning Path &amp; What-If Simulator</h1>
        <p className="text-sm text-ink-muted">
          Generates a normalized [0, 1] Blast-Radius priority roadmap with interactive scenario
          sliders.
        </p>
        <Link to="/auth">
          <Button>Sign In / Register</Button>
        </Link>
      </Card>
    );
  }

  const runSimulation = () => {
    simulateMutation.mutate({
      target_role_slug: roleSlug || null,
      minutes_per_day: minutesPerDay,
      target_deadline: deadline || null,
      prioritize_domain_slug: prioritizeDomain || null,
      weight_unlock: wUnlock,
      weight_gap: wGap,
      weight_role: wRole,
      weight_readiness: wReadiness,
      weight_effort: wEffort,
    });
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
          <Route className="h-6 w-6 text-accent" />
          Blast-Radius Learning Path &amp; What-If Simulator
        </h1>
        <p className="mt-1 text-sm text-ink-muted">
          Normalized [0, 1] decision-support priority heuristic with interactive scenario
          estimates—never promising guaranteed learning return per hour.
        </p>
      </div>

      {simResult && (
        <div className="flex items-start gap-2.5 rounded-xl border border-teal-500/30 bg-teal-500/10 p-3.5 text-xs">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
          <div className="space-y-1 text-ink-muted">
            <div>{simResult.heuristic_disclosure}</div>
            <div>{simResult.scenario_disclosure}</div>
          </div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="space-y-4 self-start lg:col-span-4">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Sliders className="h-4 w-4 text-accent" />
            What-If Scenario Controls
          </div>

          <label className="block space-y-1 text-xs font-medium">
            <span>Target Career Role</span>
            <select
              value={roleSlug}
              onChange={(e) => setRoleSlug(e.target.value)}
              className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink"
            >
              <option value="">Active Onboarding Goal</option>
              {Array.isArray(rolesQuery.data) &&
                rolesQuery.data.map((r) => (
                  <option key={r.id} value={r.slug}>
                    {r.name}
                  </option>
                ))}
            </select>
          </label>

          <div className="space-y-1">
            <div className="flex justify-between text-xs font-medium">
              <span>What if I study</span>
              <span className="font-mono text-accent">{minutesPerDay} min / day</span>
            </div>
            <input
              type="range"
              min={15}
              max={240}
              step={15}
              value={minutesPerDay}
              onChange={(e) => setMinutesPerDay(Number(e.target.value))}
              className="w-full accent-teal-500"
            />
          </div>

          <label className="block space-y-1 text-xs font-medium">
            <span>Prioritize Domain (Scenario Boost)</span>
            <select
              value={prioritizeDomain}
              onChange={(e) => setPrioritizeDomain(e.target.value)}
              className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink"
            >
              <option value="">Balanced Across Domains</option>
              {graphQuery.data?.domains.map((d) => (
                <option key={d.id} value={d.slug}>
                  Prioritize {d.name}
                </option>
              ))}
            </select>
          </label>

          <label className="block space-y-1 text-xs font-medium">
            <span>Target Deadline (Optional)</span>
            <input
              type="date"
              value={deadline}
              onChange={(e) => setDeadline(e.target.value)}
              className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink"
            />
          </label>

          <div className="space-y-2 border-t border-border pt-3">
            <div className="text-xs font-semibold text-ink-muted">
              Heuristic Weights (Auto-Normalized to 1.0)
            </div>
            {[
              { label: "Downstream Unlock", val: wUnlock, set: setWUnlock },
              { label: "Gap & Fragility", val: wGap, set: setWGap },
              { label: "Role Relevance", val: wRole, set: setWRole },
              { label: "Prereq Readiness", val: wReadiness, set: setWReadiness },
              { label: "Quick Win (Inv Effort)", val: wEffort, set: setWEffort },
            ].map((item) => (
              <div key={item.label} className="space-y-0.5">
                <div className="flex justify-between text-[11px]">
                  <span>{item.label}</span>
                  <span className="font-mono">{item.val.toFixed(2)}</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={item.val}
                  onChange={(e) => item.set(Number(e.target.value))}
                  className="w-full accent-teal-500"
                />
              </div>
            ))}
          </div>

          <Button
            className="w-full"
            onClick={runSimulation}
            disabled={simulateMutation.isPending}
          >
            {simulateMutation.isPending ? "Simulating Scenario..." : "Recalculate Scenario Roadmap"}
          </Button>
        </Card>

        <div className="space-y-4 lg:col-span-8">
          {defaultQuery.isLoading && !simResult ? (
            <Skeleton className="h-64 w-full" />
          ) : simulateMutation.isError ? (
            <Card className="flex items-center gap-2 text-sm text-rose-400">
              <AlertTriangle className="h-5 w-5" />
              <span>Failed to simulate learning path.</span>
            </Card>
          ) : simResult ? (
            <>
              <div className="grid gap-3 sm:grid-cols-3">
                <Card>
                  <div className="text-xs text-ink-muted">Scenario Study Pace</div>
                  <div className="mt-1 font-mono text-lg font-bold">
                    {simResult.weekly_minutes} min/wk
                  </div>
                </Card>
                <Card>
                  <div className="text-xs text-ink-muted">Estimated Effort Range</div>
                  <div className="mt-1 font-mono text-lg font-bold">
                    {simResult.total_effort_hours_low}–{simResult.total_effort_hours_high} hrs
                  </div>
                </Card>
                <Card>
                  <div className="text-xs text-ink-muted">Scenario Horizon</div>
                  <div className="mt-1 font-mono text-lg font-bold">
                    {simResult.estimated_weeks_low}–{simResult.estimated_weeks_high} wks
                  </div>
                  {simResult.meets_deadline !== null && (
                    <Badge tone={simResult.meets_deadline ? "teal" : "amber"} className="mt-1">
                      {simResult.meets_deadline ? "Within Deadline Estimate" : "Tight vs Deadline"}
                    </Badge>
                  )}
                </Card>
              </div>

              <div className="space-y-2.5">
                {simResult.steps.map((step) => (
                  <Card key={step.concept_id} className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <Badge tone="teal">Week {step.projected_week}</Badge>
                        <span className="text-sm font-bold">
                          #{step.rank} {step.concept_name}
                        </span>
                        <Badge tone="neutral">{step.domain_name}</Badge>
                      </div>
                      <Badge tone="indigo">Priority {step.priority_score.toFixed(2)}</Badge>
                    </div>
                    <p className="text-xs text-ink-muted">{step.rationale}</p>
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-ink-muted">
                      <span>
                        unlock={step.downstream_unlock_norm} · gap={step.gap_urgency_norm} · role=
                        {step.role_relevance_norm} · ready={step.prereq_readiness_norm} · effort=
                        {step.inverse_effort_norm}
                      </span>
                      <Link to={`/diagnose?concept=${step.concept_id}`}>
                        <Button variant="outline" size="sm">
                          <Stethoscope className="h-3.5 w-3.5" />
                          Practice / Diagnose
                        </Button>
                      </Link>
                    </div>
                    {step.unlocked_concept_names.length > 0 && (
                      <div className="text-[11px] text-ink-muted">
                        Unlocks: {step.unlocked_concept_names.join(", ")}
                      </div>
                    )}
                  </Card>
                ))}
              </div>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
