import React, { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  Clock,
  Info,
  Play,
  RefreshCw,
} from "lucide-react";
import {
  api,
  RetentionReassessStartResponse,
  RetentionReassessSubmitResponse,
} from "../lib/api";
import { useAuth } from "../contexts/AuthContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";

export function RevisionCenterPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();

  const [selectedConceptId, setSelectedConceptId] = useState("");
  const [postScore, setPostScore] = useState(0.85);
  const [randomizeArm, setRandomizeArm] = useState(true);
  const [activeQuiz, setActiveQuiz] = useState<RetentionReassessStartResponse | null>(null);
  const [quizAnswer, setQuizAnswer] = useState("");
  const [quizConfidence, setQuizConfidence] = useState(0.75);
  const [quizResult, setQuizResult] = useState<RetentionReassessSubmitResponse | null>(null);

  const revQuery = useQuery({
    queryKey: ["revision-overview", user?.id],
    queryFn: api.getRevisionOverview,
    enabled: Boolean(user),
  });

  const graphQuery = useQuery({
    queryKey: ["graph"],
    queryFn: () => api.getGraph(),
    enabled: Boolean(user),
  });

  const logMutation = useMutation({
    mutationFn: api.logIntervention,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["revision-overview"] });
    },
  });

  const rescheduleMutation = useMutation({
    mutationFn: ({ id, dt }: { id: string; dt: string }) =>
      api.rescheduleRetention(id, { due_7d_at: dt }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["revision-overview"] });
    },
  });

  const startQuizMutation = useMutation({
    mutationFn: api.startRetentionReassess,
    onSuccess: (data) => {
      setActiveQuiz(data);
      setQuizResult(null);
      setQuizAnswer("");
    },
  });

  const submitQuizMutation = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      api.submitRetentionReassess(activeQuiz!.schedule_id, {
        session_id: activeQuiz!.session_id,
        item_id: activeQuiz!.item.item_id,
        answer_payload: payload,
        self_confidence: quizConfidence,
        response_latency_ms: 25000,
      }),
    onSuccess: (res) => {
      setQuizResult(res);
      queryClient.invalidateQueries({ queryKey: ["revision-overview"] });
      queryClient.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  if (!user) {
    return (
      <Card className="mx-auto max-w-xl space-y-4">
        <h1 className="text-xl font-bold">Sign In to Access Revision &amp; Retention Center</h1>
        <p className="text-sm text-ink-muted">
          Track spaced-repetition decay estimates and 7-day / 21-day delayed retention checks.
        </p>
        <Link to="/auth">
          <Button>Sign In / Register</Button>
        </Link>
      </Card>
    );
  }

  const handleLog = (e: React.FormEvent) => {
    e.preventDefault();
    const cid = selectedConceptId || graphQuery.data?.concepts[0]?.id;
    if (!cid) return;
    logMutation.mutate({
      concept_id: cid,
      immediate_post_score: postScore,
      randomize_arm: randomizeArm,
    });
  };

  const handleSubmitQuiz = (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeQuiz) return;
    const fmt = activeQuiz.item.item_format;
    const payload =
      fmt === "numerical"
        ? { value: Number(quizAnswer) }
        : fmt === "sql"
          ? { sql: quizAnswer }
          : fmt === "code"
            ? { code: quizAnswer }
            : { selected_id: quizAnswer };
    submitQuizMutation.mutate(payload);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
          <CalendarClock className="h-6 w-6 text-accent" />
          Forgetting Risk &amp; 7/21-Day Retention Center
        </h1>
        <p className="mt-1 text-sm text-ink-muted">
          Interpretable spaced-repetition scheduling, overdue alerts, and delayed retention
          reassessments across comparison conditions.
        </p>
      </div>

      {revQuery.data && (
        <div className="flex items-start gap-2.5 rounded-xl border border-teal-500/30 bg-teal-500/10 p-3.5 text-xs">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
          <div className="space-y-1 text-ink-muted">
            <div>{revQuery.data.decay_disclosure}</div>
            <div>{revQuery.data.retention_study_disclosure}</div>
          </div>
        </div>
      )}

      {revQuery.data && revQuery.data.overdue_count > 0 && (
        <div className="flex items-center gap-2.5 rounded-xl border border-rose-500/40 bg-rose-500/10 p-3.5 text-xs text-rose-300">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>
            <strong>{revQuery.data.overdue_count} overdue delayed-retention check(s)</strong>{" "}
            require reassessment to verify long-term memory stability.
          </span>
        </div>
      )}

      {activeQuiz && (
        <Card className="space-y-4 border-accent/40">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold">
              {activeQuiz.checkpoint_kind === "retention_7d"
                ? "7-Day Delayed Retention Check"
                : "21-Day Delayed Retention Check"}
              : {activeQuiz.concept_name}
            </h2>
            <Badge tone="amber">{activeQuiz.item.item_format.toUpperCase()}</Badge>
          </div>
          <p className="text-sm text-ink">{activeQuiz.item.prompt_md}</p>

          {!quizResult ? (
            <form onSubmit={handleSubmitQuiz} className="space-y-4">
              {Array.isArray(activeQuiz.item.options_json) ? (
                <div className="space-y-2">
                  {(activeQuiz.item.options_json as Array<{ id: string; text: string }>).map((opt) => (
                    <label
                      key={opt.id}
                      className="flex cursor-pointer items-start gap-2 rounded-lg border border-border bg-surface p-2.5 text-xs"
                    >
                      <input
                        type="radio"
                        name="ret_opt"
                        value={opt.id}
                        checked={quizAnswer === opt.id}
                        onChange={(e) => setQuizAnswer(e.target.value)}
                        required
                      />
                      <span>{opt.text}</span>
                    </label>
                  ))}
                </div>
              ) : (
                <input
                  type="text"
                  required
                  value={quizAnswer}
                  onChange={(e) => setQuizAnswer(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 font-mono text-xs text-ink"
                  placeholder="Enter response..."
                />
              )}

              <div className="space-y-1 text-xs">
                <div className="flex justify-between">
                  <span>Pre-Answer Confidence</span>
                  <span className="font-mono">{Math.round(quizConfidence * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={quizConfidence}
                  onChange={(e) => setQuizConfidence(Number(e.target.value))}
                  className="w-full accent-teal-500"
                />
              </div>

              <div className="flex gap-2">
                <Button type="submit" size="sm" disabled={submitQuizMutation.isPending}>
                  Submit Delayed Check
                </Button>
                <Button type="button" variant="ghost" size="sm" onClick={() => setActiveQuiz(null)}>
                  Cancel
                </Button>
              </div>
            </form>
          ) : (
            <div className="space-y-2 rounded-lg bg-surface p-3 text-xs">
              <div className="flex items-center gap-2 font-semibold text-accent">
                <CheckCircle2 className="h-4 w-4" />
                Recorded {quizResult.updated_status} (Score: {Math.round(quizResult.score * 100)}%)
              </div>
              <p className="text-ink-muted">{quizResult.feedback_summary}</p>
              <Button size="sm" variant="outline" onClick={() => setActiveQuiz(null)}>
                Close Check
              </Button>
            </div>
          )}
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="space-y-4 self-start lg:col-span-4">
          <h2 className="text-sm font-semibold">Log Study Intervention (+7d / +21d Schedule)</h2>
          <form onSubmit={handleLog} className="space-y-3 text-xs">
            <label className="block space-y-1">
              <span className="text-ink-muted">Concept Studied</span>
              <select
                value={selectedConceptId}
                onChange={(e) => setSelectedConceptId(e.target.value)}
                className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink"
              >
                {graphQuery.data?.concepts.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>

            <div className="space-y-1">
              <div className="flex justify-between">
                <span className="text-ink-muted">Immediate Post-Study Score</span>
                <span className="font-mono text-accent">{Math.round(postScore * 100)}%</span>
              </div>
              <input
                type="range"
                min={0.1}
                max={1}
                step={0.05}
                value={postScore}
                onChange={(e) => setPostScore(Number(e.target.value))}
                className="w-full accent-teal-500"
              />
            </div>

            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={randomizeArm}
                onChange={(e) => setRandomizeArm(e.target.checked)}
              />
              <span>Randomize comparison arm (A/B study condition)</span>
            </label>

            <Button type="submit" size="sm" className="w-full" disabled={logMutation.isPending}>
              Schedule 7d &amp; 21d Retention Checks
            </Button>
          </form>
        </Card>

        <div className="space-y-4 lg:col-span-8">
          {revQuery.isLoading ? (
            <Skeleton className="h-56 w-full" />
          ) : revQuery.isError ? (
            <Card className="text-sm text-rose-400">Failed to load revision schedule.</Card>
          ) : (
            <>
              <Card className="space-y-3">
                <h2 className="text-sm font-semibold">
                  Scheduled Retention Checkpoints ({revQuery.data?.schedules.length ?? 0})
                </h2>
                {revQuery.data?.schedules.length === 0 ? (
                  <p className="text-xs text-ink-muted">
                    No retention checkpoints scheduled yet. Log a study intervention on the left to
                    generate 7-day and 21-day follow-ups.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {revQuery.data?.schedules.map((s) => (
                      <div
                        key={s.schedule_id}
                        className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface p-3 text-xs"
                      >
                        <div className="space-y-1">
                          <div className="flex items-center gap-2">
                            <span className="font-semibold text-ink">{s.concept_name}</span>
                            <Badge tone={s.is_overdue ? "rose" : "teal"}>
                              {s.is_overdue ? "OVERDUE" : s.status}
                            </Badge>
                            <Badge tone="neutral">{s.intervention_arm}</Badge>
                          </div>
                          <div className="font-mono text-[11px] text-ink-muted">
                            Baseline {Math.round(s.baseline_mastery * 100)}% · Post{" "}
                            {s.immediate_post_score !== null
                              ? `${Math.round(s.immediate_post_score * 100)}%`
                              : "-"}
                            {" · "}7d Due {s.due_7d_at.slice(0, 10)} (
                            {s.retention_7d_score !== null
                              ? `${Math.round(s.retention_7d_score * 100)}%`
                              : "pending"}
                            ){" · "}21d Due {s.due_21d_at.slice(0, 10)} (
                            {s.retention_21d_score !== null
                              ? `${Math.round(s.retention_21d_score * 100)}%`
                              : "pending"}
                            )
                          </div>
                        </div>

                        <div className="flex gap-1.5">
                          <Button
                            size="sm"
                            onClick={() => startQuizMutation.mutate(s.schedule_id)}
                          >
                            <Play className="h-3 w-3" />
                            Run Check
                          </Button>
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() =>
                              rescheduleMutation.mutate({
                                id: s.schedule_id,
                                dt: new Date(Date.now() + 3 * 86400000).toISOString(),
                              })
                            }
                          >
                            <RefreshCw className="h-3 w-3" />
                            +3d
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </Card>

              <Card className="space-y-3">
                <h2 className="text-sm font-semibold">
                  Assessed Concept Decay Estimates (Interpretable Spaced-Repetition Heuristic)
                </h2>
                {revQuery.data?.decay_risks.length === 0 ? (
                  <p className="text-xs text-ink-muted">
                    Complete diagnostic items to compute recall stability intervals.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {revQuery.data?.decay_risks.map((d) => (
                      <div
                        key={d.concept_id}
                        className="flex items-center justify-between rounded-lg border border-border bg-surface p-2.5 text-xs"
                      >
                        <div>
                          <div className="font-semibold">{d.concept_name}</div>
                          <div className="flex items-center gap-2 font-mono text-[11px] text-ink-muted">
                            <Clock className="h-3 w-3" />
                            {d.days_since_evidence}d elapsed · stability {d.stability_days}d · recall
                            band [{Math.round(d.recall_ci_low * 100)}%–
                            {Math.round(d.recall_ci_high * 100)}%]
                          </div>
                        </div>
                        <Badge tone={d.is_due_for_review ? "amber" : "teal"}>
                          Recall {Math.round(d.estimated_recall * 100)}%
                        </Badge>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
