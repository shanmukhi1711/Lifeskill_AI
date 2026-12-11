import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  Compass,
  Info,
  LayoutDashboard,
  Network,
  Stethoscope,
} from "lucide-react";
import { api } from "../lib/api";
import { useAuth } from "../contexts/AuthContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";

export function OverviewPage() {
  const { user } = useAuth();

  const overviewQuery = useQuery({
    queryKey: ["overview", user?.id],
    queryFn: api.getOverview,
    enabled: Boolean(user),
  });

  if (!user) {
    return (
      <Card className="mx-auto max-w-xl space-y-4">
        <h1 className="text-xl font-bold">Sign In to View Your Knowledge Overview</h1>
        <p className="text-sm text-ink-muted">
          Your overview separates mastery probability, epistemic uncertainty, and fragile mastery
          risk across all 9 domains.
        </p>
        <Link to="/auth">
          <Button>Sign In / Register</Button>
        </Link>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
            <LayoutDashboard className="h-6 w-6 text-accent" />
            Knowledge Insights Overview
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            {overviewQuery.data?.target_role_name
              ? `Active Goal: ${overviewQuery.data.target_role_name}`
              : "No target role selected yet—complete Guided Onboarding to calibrate priors."}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Link to="/onboarding">
            <Button variant="outline" size="sm">
              <Compass className="h-4 w-4" />
              Onboarding
            </Button>
          </Link>
          <Link to="/diagnose">
            <Button size="sm">
              <Stethoscope className="h-4 w-4" />
              Adaptive Diagnose
            </Button>
          </Link>
        </div>
      </div>

      {overviewQuery.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, idx) => (
            <Skeleton key={idx} className="h-28 w-full" />
          ))}
        </div>
      ) : overviewQuery.isError || !overviewQuery.data ? (
        <Card className="flex items-center gap-2 text-sm text-rose-400">
          <AlertTriangle className="h-5 w-5" />
          <span>Failed to load learner overview metrics.</span>
        </Card>
      ) : (
        <>
          <div className="rounded-xl border border-teal-500/30 bg-teal-500/10 p-4 text-xs space-y-1">
            <div className="flex items-center gap-2 font-semibold text-ink">
              <ArrowRight className="h-4 w-4 text-accent" />
              Next Best Action
            </div>
            <p className="text-ink-muted">{overviewQuery.data.next_best_action}</p>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <div className="text-xs text-ink-muted">Concepts Assessed (Empirical)</div>
              <div className="mt-1 font-mono text-2xl font-bold">
                {overviewQuery.data.assessed_concepts} / {overviewQuery.data.total_concepts}
              </div>
            </Card>
            <Card>
              <div className="text-xs text-ink-muted">Mean Mastery (Assessed Only)</div>
              <div className="mt-1 font-mono text-2xl font-bold">
                {overviewQuery.data.mean_mastery_assessed !== null
                  ? `${Math.round(overviewQuery.data.mean_mastery_assessed * 100)}%`
                  : "Unassessed"}
              </div>
            </Card>
            <Card>
              <div className="text-xs text-ink-muted">Mean Epistemic Uncertainty</div>
              <div className="mt-1 font-mono text-2xl font-bold text-amber-400">
                {Math.round(overviewQuery.data.mean_epistemic_uncertainty * 100)}%
              </div>
            </Card>
            <Card>
              <div className="text-xs text-ink-muted">Recorded Evidence Events</div>
              <div className="mt-1 font-mono text-2xl font-bold">
                {overviewQuery.data.evidence_events_count}
              </div>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-12">
            <Card className="space-y-4 lg:col-span-7">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">Domain Coverage (Mastery vs. Uncertainty)</h2>
                <Link to="/map" className="flex items-center gap-1 text-xs text-accent hover:underline">
                  <Network className="h-3.5 w-3.5" />
                  Open Map
                </Link>
              </div>
              <div className="space-y-3">
                {overviewQuery.data.domain_coverage.map((dom) => (
                  <div key={dom.domain_id} className="space-y-1.5 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-medium">{dom.domain_name}</span>
                      <span className="font-mono text-ink-muted">
                        P(L) {Math.round(dom.mean_mastery * 100)}% · U_epi{" "}
                        {Math.round(dom.mean_epistemic_uncertainty * 100)}% · {dom.assessed_concepts}/
                        {dom.total_concepts} assessed
                      </span>
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <div className="h-2 overflow-hidden rounded-full bg-surface-muted">
                        <div
                          className="h-full bg-accent"
                          style={{ width: `${Math.round(dom.mean_mastery * 100)}%` }}
                        />
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-surface-muted">
                        <div
                          className="h-full bg-amber-500"
                          style={{ width: `${Math.round(dom.mean_epistemic_uncertainty * 100)}%` }}
                        />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </Card>

            <Card className="space-y-4 lg:col-span-5">
              <h2 className="text-sm font-semibold">Epistemic State Breakdown</h2>
              <div className="space-y-2">
                {overviewQuery.data.state_distribution.map((row) => (
                  <div
                    key={row.state}
                    className="flex items-center justify-between rounded-lg border border-border bg-surface px-3 py-2 text-xs"
                  >
                    <span>{row.state}</span>
                    <Badge tone={row.count > 0 ? "teal" : "neutral"}>{row.count}</Badge>
                  </div>
                ))}
              </div>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-12">
            <Card className="space-y-3 lg:col-span-7">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">
                  Top Blast-Radius Priority Gaps (Decision-Support Heuristic)
                </h2>
                <Badge tone="neutral">[0, 1] Normalized</Badge>
              </div>
              <div className="space-y-2.5">
                {overviewQuery.data.top_blast_radius_gaps.map((gap) => (
                  <div
                    key={gap.concept_id}
                    className="rounded-lg border border-border bg-surface p-3 text-xs space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-ink">{gap.concept_name}</span>
                      <Badge tone="indigo">Priority {gap.priority_score.toFixed(2)}</Badge>
                    </div>
                    <div className="text-ink-muted">{gap.rationale}</div>
                    <div className="flex flex-wrap gap-2 font-mono text-[10px] text-ink-muted">
                      <span>unlock={gap.downstream_unlock_norm}</span>
                      <span>gap={gap.gap_urgency_norm}</span>
                      <span>role={gap.role_relevance_norm}</span>
                      <span>ready={gap.prereq_readiness_norm}</span>
                      <span>
                        effort={gap.est_minutes_low}–{gap.est_minutes_high}m
                      </span>
                    </div>
                  </div>
                ))}
              </div>
              <div className="flex items-start gap-2 pt-1 text-[11px] text-ink-muted">
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                <span>{overviewQuery.data.heuristic_disclosure}</span>
              </div>
            </Card>

            <Card className="space-y-3 lg:col-span-5">
              <h2 className="text-sm font-semibold">Recent Diagnostic Evidence</h2>
              {overviewQuery.data.recent_activity.length === 0 ? (
                <div className="text-xs text-ink-muted">
                  No diagnostic evidence recorded yet. Start an adaptive diagnostic session to see
                  real mastery and uncertainty updates.
                </div>
              ) : (
                <div className="space-y-2">
                  {overviewQuery.data.recent_activity.map((ev) => (
                    <div
                      key={ev.event_id}
                      className="flex items-center justify-between rounded-lg border border-border bg-surface p-2.5 text-xs"
                    >
                      <div>
                        <div className="font-medium">{ev.concept_name}</div>
                        <div className="text-[11px] text-ink-muted">
                          {ev.item_format.toUpperCase()} · conf{" "}
                          {Math.round(ev.self_confidence * 100)}% ·{" "}
                          {(ev.response_latency_ms / 1000).toFixed(1)}s
                        </div>
                      </div>
                      <Badge tone={ev.is_correct ? "teal" : "rose"}>
                        {ev.is_correct ? "Correct" : "Missed"}
                      </Badge>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
