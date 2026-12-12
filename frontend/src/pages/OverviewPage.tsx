import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  ChevronDown,
  ChevronUp,
  Compass,
  Info,
  LayoutDashboard,
  Network,
  Sparkles,
  Stethoscope,
} from "lucide-react";
import { api } from "../lib/api";
import { getPlainStatus } from "../lib/status";
import { useAuth } from "../contexts/AuthContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";

export function OverviewPage() {
  const { user } = useAuth();
  const [showDetails, setShowDetails] = useState(false);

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
          Track verified skills, identify missing prerequisites, and see recommended next steps
          across all 9 technical domains.
        </p>
        <Link to="/auth">
          <Button>Sign In / Register</Button>
        </Link>
      </Card>
    );
  }

  const data = overviewQuery.data;
  const needsOnboarding = !data?.target_role_name || (data?.evidence_events_count ?? 0) === 0;
  const primaryCtaTo = !data?.target_role_name ? "/onboarding" : "/diagnose";
  const primaryCtaLabel = !data?.target_role_name
    ? "Start Guided Onboarding"
    : data?.evidence_events_count === 0
      ? "Start First Diagnostic Check"
      : "Continue Adaptive Diagnose";

  const assessedReadiness =
    data?.mean_mastery_assessed !== null && data?.mean_mastery_assessed !== undefined
      ? Math.round(data.mean_mastery_assessed * 100)
      : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
            <LayoutDashboard className="h-6 w-6 text-accent" />
            Knowledge Overview
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            {data?.target_role_name
              ? `Target Career Goal: ${data.target_role_name}`
              : "Start with Guided Onboarding to set your career goal and baseline."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link to="/onboarding">
            <Button variant="outline" size="sm">
              <Compass className="h-4 w-4" />
              Onboarding
            </Button>
          </Link>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setShowDetails((v) => !v)}
            aria-expanded={showDetails}
          >
            {showDetails ? (
              <ChevronUp className="h-4 w-4" />
            ) : (
              <ChevronDown className="h-4 w-4" />
            )}
            Model Evidence &amp; Details
          </Button>
        </div>
      </div>

      {overviewQuery.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, idx) => (
            <Skeleton key={idx} className="h-28 w-full" />
          ))}
        </div>
      ) : overviewQuery.isError || !data ? (
        <Card className="flex items-center gap-2 text-sm text-rose-400">
          <AlertTriangle className="h-5 w-5" />
          <span>Failed to load learner overview metrics.</span>
        </Card>
      ) : (
        <>
          <Card className="border-accent/40 bg-accent/10">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-accent">
                  <Sparkles className="h-4 w-4" />
                  Recommended Next Step
                </div>
                <p className="text-sm font-medium text-ink">
                  {needsOnboarding && !data.target_role_name
                    ? "Set your target role and weekly study budget in Guided Onboarding so diagnostics focus on the highest-impact gaps."
                    : data.next_best_action}
                </p>
              </div>
              <Link to={primaryCtaTo}>
                <Button>
                  <Stethoscope className="h-4 w-4" />
                  {primaryCtaLabel}
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
            </div>
          </Card>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <div className="text-xs text-ink-muted">Skills Assessed</div>
              <div className="mt-1 font-mono text-2xl font-bold">
                {data.assessed_concepts} / {data.total_concepts}
              </div>
              <div className="mt-1 text-[11px] text-ink-muted">Verified via real questions</div>
            </Card>
            <Card>
              <div className="text-xs text-ink-muted">Verified Readiness</div>
              <div className="mt-1 font-mono text-2xl font-bold">
                {assessedReadiness !== null ? `${assessedReadiness}%` : "Unassessed"}
              </div>
              <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-muted">
                <div
                  className="h-full bg-accent transition-all"
                  style={{ width: `${assessedReadiness ?? 0}%` }}
                />
              </div>
            </Card>
            <Card>
              <div className="text-xs text-ink-muted">Confidence Level</div>
              <div className="mt-1 text-2xl font-bold text-ink">
                {data.mean_epistemic_uncertainty <= 0.35
                  ? "High"
                  : data.mean_epistemic_uncertainty <= 0.65
                    ? "Moderate"
                    : "Low (Early)"}
              </div>
              <div className="mt-1 text-[11px] text-ink-muted">
                {showDetails
                  ? `Mean Epistemic Uncertainty: ${Math.round(data.mean_epistemic_uncertainty * 100)}%`
                  : "Grows as you verify more skills"}
              </div>
            </Card>
            <Card>
              <div className="text-xs text-ink-muted">Practice Attempts</div>
              <div className="mt-1 font-mono text-2xl font-bold">
                {data.evidence_events_count}
              </div>
              <div className="mt-1 text-[11px] text-ink-muted">Diagnostics &amp; lab checks</div>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-12">
            <Card className="space-y-4 lg:col-span-7">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">Domain Coverage Across 9 Core Areas</h2>
                <Link to="/map" className="flex items-center gap-1 text-xs text-accent hover:underline">
                  <Network className="h-3.5 w-3.5" />
                  Open Map
                </Link>
              </div>
              <div className="space-y-3">
                {data.domain_coverage.map((dom) => {
                  const pct = Math.round(dom.mean_mastery * 100);
                  const statusLabel =
                    dom.assessed_concepts === 0
                      ? "Unassessed"
                      : dom.mean_epistemic_uncertainty > 0.55
                        ? "Needs Verification"
                        : dom.mean_mastery >= 0.75
                          ? "Strong"
                          : "Needs Verification";
                  const tone =
                    statusLabel === "Strong"
                      ? "teal"
                      : statusLabel === "Needs Verification"
                        ? "amber"
                        : "neutral";
                  return (
                    <div key={dom.domain_id} className="space-y-1.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-ink">{dom.domain_name}</span>
                        <div className="flex items-center gap-2">
                          <span className="text-ink-muted">
                            {dom.assessed_concepts}/{dom.total_concepts} assessed
                          </span>
                          <Badge tone={tone}>{statusLabel}</Badge>
                        </div>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-surface-muted">
                        <div
                          className="h-full bg-accent transition-all"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                      {showDetails && (
                        <div className="font-mono text-[11px] text-ink-muted">
                          P(L)={pct}% · U_epi={Math.round(dom.mean_epistemic_uncertainty * 100)}%
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </Card>

            <Card className="space-y-4 lg:col-span-5">
              <h2 className="text-sm font-semibold">Skill Status Summary</h2>
              <div className="space-y-2">
                {data.state_distribution.map((row) => {
                  const meta = getPlainStatus(row.state);
                  return (
                    <div
                      key={row.state}
                      className="flex items-center justify-between rounded-lg border border-border bg-surface px-3 py-2 text-xs"
                    >
                      <div>
                        <span className="font-medium text-ink">{meta.label}</span>
                        <span className="ml-2 text-[11px] text-ink-muted">({row.state})</span>
                      </div>
                      <Badge tone={row.count > 0 ? meta.tone : "neutral"}>{row.count}</Badge>
                    </div>
                  );
                })}
              </div>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-12">
            <Card className="space-y-3 lg:col-span-7">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">Highest-Impact Skills to Learn Next</h2>
                <Link to="/path" className="text-xs text-accent hover:underline">
                  Full Learning Path &rarr;
                </Link>
              </div>
              <div className="space-y-2.5">
                {data.top_blast_radius_gaps.map((gap) => (
                  <div
                    key={gap.concept_id}
                    className="rounded-lg border border-border bg-surface p-3 text-xs space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-ink">{gap.concept_name}</span>
                      <Badge tone="indigo">
                        Est. {gap.est_minutes_low}–{gap.est_minutes_high} min
                      </Badge>
                    </div>
                    <div className="text-ink-muted">{gap.rationale}</div>
                    {showDetails && (
                      <div className="flex flex-wrap gap-2 font-mono text-[10px] text-ink-muted">
                        <span>score={gap.priority_score.toFixed(2)}</span>
                        <span>unlock={gap.downstream_unlock_norm}</span>
                        <span>gap={gap.gap_urgency_norm}</span>
                        <span>role={gap.role_relevance_norm}</span>
                        <span>ready={gap.prereq_readiness_norm}</span>
                      </div>
                    )}
                  </div>
                ))}
              </div>
              {showDetails && (
                <div className="flex items-start gap-2 pt-1 text-[11px] text-ink-muted">
                  <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                  <span>{data.heuristic_disclosure}</span>
                </div>
              )}
            </Card>

            <Card className="space-y-3 lg:col-span-5">
              <h2 className="text-sm font-semibold">Recent Practice Activity</h2>
              {data.recent_activity.length === 0 ? (
                <div className="text-xs text-ink-muted">
                  No diagnostic attempts recorded yet. Start a diagnostic check to establish verified
                  readiness.
                </div>
              ) : (
                <div className="space-y-2">
                  {data.recent_activity.map((ev) => (
                    <div
                      key={ev.event_id}
                      className="flex items-center justify-between rounded-lg border border-border bg-surface p-2.5 text-xs"
                    >
                      <div>
                        <div className="font-medium">{ev.concept_name}</div>
                        <div className="text-[11px] text-ink-muted">
                          {ev.item_format.toUpperCase()} ·{" "}
                          {(ev.response_latency_ms / 1000).toFixed(1)}s
                          {showDetails ? ` · conf ${Math.round(ev.self_confidence * 100)}%` : ""}
                        </div>
                      </div>
                      <Badge tone={ev.is_correct ? "teal" : "rose"}>
                        {ev.is_correct ? "Strong Signal" : "Needs Review"}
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
