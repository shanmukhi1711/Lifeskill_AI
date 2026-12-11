import React, { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  HelpCircle,
  Info,
  Stethoscope,
  XCircle,
} from "lucide-react";
import {
  api,
  ApiError,
  DiagnosticItemOut,
  ProbeSubmitResponse,
  SelectionExplainability,
  SubmitAnswerResponse,
} from "../lib/api";
import { useAuth } from "../contexts/AuthContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";

interface OptionItem {
  id: string;
  text: string;
}

export function DiagnosePage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const targetConceptParam = searchParams.get("concept");
  const probeHypParam = searchParams.get("probeHypothesis");

  const [sessionId, setSessionId] = useState<string | null>(null);
  const [item, setItem] = useState<DiagnosticItemOut | null>(null);
  const [explain, setExplain] = useState<SelectionExplainability | null>(null);
  const [showExplain, setShowExplain] = useState(true);
  const [answeredCount, setAnsweredCount] = useState(0);

  // 2-Question Probe mode metadata
  const [probeMeta, setProbeMeta] = useState<{
    hypothesisId: string;
    ancestorName: string;
    targetName: string;
    disclosure: string;
    status: string;
  } | null>(null);
  const [probeResult, setProbeResult] = useState<ProbeSubmitResponse | null>(null);

  // Answer state across formats
  const [selectedId, setSelectedId] = useState("");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [numericalVal, setNumericalVal] = useState("");
  const [textAnswer, setTextAnswer] = useState("");
  const [confidence, setConfidence] = useState(0.65);

  const [lastResult, setLastResult] = useState<SubmitAnswerResponse | null>(null);
  const itemStartRef = useRef<number>(Date.now());

  const resetInputsForItem = (next: DiagnosticItemOut | null) => {
    setSelectedId("");
    setSelectedIds([]);
    setNumericalVal("");
    setTextAnswer(
      next && next.item_format === "code"
        ? ((next.options_json as { starter?: string })?.starter ?? "")
        : ""
    );
    itemStartRef.current = Date.now();
  };

  const startMutation = useMutation({
    mutationFn: () =>
      api.startDiagnosticSession({
        session_kind: "adaptive_diagnose",
        target_concept_id: targetConceptParam,
      }),
    onSuccess: (data) => {
      setProbeMeta(null);
      setProbeResult(null);
      setSessionId(data.session_id);
      setItem(data.current_item);
      setExplain(data.explainability);
      setAnsweredCount(data.answered_count);
      setLastResult(null);
      resetInputsForItem(data.current_item);
    },
  });

  const startProbeMutation = useMutation({
    mutationFn: (hypId: string) => api.startProbe(hypId),
    onSuccess: (data) => {
      setProbeMeta({
        hypothesisId: data.hypothesis_id,
        ancestorName: data.candidate_ancestor_name,
        targetName: data.target_concept_name,
        disclosure: data.probe_disclosure,
        status: data.hypothesis_status,
      });
      setSessionId(data.session_id);
      setItem(data.current_item);
      setExplain(null);
      setAnsweredCount(data.questions_answered);
      setLastResult(null);
      setProbeResult(null);
      resetInputsForItem(data.current_item);
    },
  });

  useEffect(() => {
    if (!user) return;
    if (probeHypParam) {
      startProbeMutation.mutate(probeHypParam);
    } else {
      startMutation.mutate();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user, targetConceptParam, probeHypParam]);

  const submitMutation = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      api.submitDiagnosticAnswer(sessionId!, {
        item_id: item!.item_id,
        answer_payload: payload,
        self_confidence: confidence,
        response_latency_ms: Math.max(500, Date.now() - itemStartRef.current),
      }),
    onSuccess: (res) => {
      setLastResult(res);
      setAnsweredCount((c) => c + 1);
      queryClient.invalidateQueries({ queryKey: ["overview"] });
      queryClient.invalidateQueries({ queryKey: ["graph"] });
    },
  });

  const submitProbeMutation = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      api.submitProbe(probeMeta!.hypothesisId, sessionId!, {
        item_id: item!.item_id,
        answer_payload: payload,
        self_confidence: confidence,
        response_latency_ms: Math.max(500, Date.now() - itemStartRef.current),
      }),
    onSuccess: (res) => {
      setProbeResult(res);
      setAnsweredCount(res.questions_answered);
      setProbeMeta((prev) =>
        prev ? { ...prev, status: res.hypothesis_status } : null
      );
      queryClient.invalidateQueries({ queryKey: ["overview"] });
      queryClient.invalidateQueries({ queryKey: ["graph"] });
      queryClient.invalidateQueries({ queryKey: ["root-cause"] });
    },
  });

  // Fetch root-cause hypotheses automatically if learner misses an adaptive item
  const rootCauseAfterMiss = useQuery({
    queryKey: ["root-cause-after-miss", lastResult?.after_state.concept_id],
    queryFn: () => api.getRootCause(lastResult!.after_state.concept_id),
    enabled: Boolean(user && lastResult && !lastResult.is_correct),
  });

  if (!user) {
    return (
      <Card className="mx-auto max-w-xl space-y-4">
        <h1 className="text-xl font-bold">Sign In Required for Adaptive Diagnostics</h1>
        <p className="text-sm text-ink-muted">
          Adaptive evidence events, latency normalization, and epistemic uncertainty updates are
          persisted per learner account.
        </p>
        <Link to="/auth">
          <Button>Sign In / Register</Button>
        </Link>
      </Card>
    );
  }

  const handleAnswerSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!item || !sessionId) return;

    let payload: Record<string, unknown> = {};
    if (["mcq", "debugging", "scenario"].includes(item.item_format)) {
      payload = { selected_id: selectedId };
    } else if (item.item_format === "multi_select") {
      payload = { selected_ids: selectedIds };
    } else if (item.item_format === "numerical") {
      payload = { value: Number(numericalVal) };
    } else if (item.item_format === "sql") {
      payload = { sql: textAnswer };
    } else if (item.item_format === "code") {
      payload = { code: textAnswer };
    }

    if (probeMeta) {
      submitProbeMutation.mutate(payload);
    } else {
      submitMutation.mutate(payload);
    }
  };

  const handleAdvanceNext = () => {
    if (probeResult) {
      setItem(probeResult.next_item);
      resetInputsForItem(probeResult.next_item);
      setProbeResult(null);
      return;
    }
    if (!lastResult) return;
    setItem(lastResult.next_item);
    setExplain(lastResult.next_explainability);
    resetInputsForItem(lastResult.next_item);
    setLastResult(null);
  };

  const optionsList = Array.isArray(item?.options_json)
    ? (item.options_json as OptionItem[])
    : [];

  const activeFeedback = probeResult || lastResult;
  const isSubmitting = submitMutation.isPending || submitProbeMutation.isPending;

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
            <Stethoscope className="h-6 w-6 text-accent" />
            {probeMeta
              ? `2-Question Diagnostic Probe: ${probeMeta.ancestorName}`
              : "Adaptive Diagnostic Engine"}
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            {probeMeta
              ? `Challenging root-cause hypothesis for '${probeMeta.targetName}'.`
              : "Selects items maximizing expected epistemic uncertainty reduction, role relevance, and prerequisite readiness."}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge tone={probeMeta ? "amber" : "teal"}>
            {probeMeta
              ? `Probe ${answeredCount} / 2 · ${probeMeta.status}`
              : `Items Answered: ${answeredCount}`}
          </Badge>
          {!probeMeta && (
            <Button variant="outline" size="sm" onClick={() => setShowExplain((v) => !v)}>
              <HelpCircle className="h-4 w-4" />
              {showExplain ? "Hide Explainability" : "Why This Question?"}
            </Button>
          )}
        </div>
      </div>

      {probeMeta && (
        <div className="flex items-start gap-2.5 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5 text-xs">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
          <span className="text-ink-muted">{probeMeta.disclosure}</span>
        </div>
      )}

      {(startMutation.isError || startProbeMutation.isError) && (
        <Card className="flex items-center gap-2 border-rose-500/30 text-sm text-rose-400">
          <AlertTriangle className="h-5 w-5" />
          <span>Failed to start diagnostic session.</span>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <div
          className={
            showExplain && !probeMeta ? "space-y-4 lg:col-span-8" : "space-y-4 lg:col-span-12"
          }
        >
          {item ? (
            <Card className="space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="indigo">{item.domain_name}</Badge>
                  <Badge tone="teal">{item.concept_name}</Badge>
                  <Badge tone="neutral">{item.item_format.toUpperCase()}</Badge>
                </div>
                <span className="flex items-center gap-1 font-mono text-xs text-ink-muted">
                  <Clock className="h-3.5 w-3.5" />
                  norm {(item.median_latency_ms / 1000).toFixed(0)}s · b=
                  {item.difficulty_b.toFixed(1)}
                </span>
              </div>

              <div className="rounded-lg border border-border bg-surface p-4 text-sm leading-relaxed text-ink">
                {item.prompt_md}
              </div>

              {!activeFeedback ? (
                <form onSubmit={handleAnswerSubmit} className="space-y-5">
                  {["mcq", "debugging", "scenario"].includes(item.item_format) && (
                    <div className="space-y-2">
                      {optionsList.map((opt) => (
                        <label
                          key={opt.id}
                          className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 text-sm transition ${
                            selectedId === opt.id
                              ? "border-accent bg-accent/10"
                              : "border-border bg-surface hover:border-accent/50"
                          }`}
                        >
                          <input
                            type="radio"
                            name="mcq"
                            value={opt.id}
                            checked={selectedId === opt.id}
                            onChange={(e) => setSelectedId(e.target.value)}
                            className="mt-1 accent-teal-500"
                            required
                          />
                          <span>{opt.text}</span>
                        </label>
                      ))}
                    </div>
                  )}

                  {item.item_format === "multi_select" && (
                    <div className="space-y-2">
                      {optionsList.map((opt) => {
                        const checked = selectedIds.includes(opt.id);
                        return (
                          <label
                            key={opt.id}
                            className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 text-sm transition ${
                              checked
                                ? "border-accent bg-accent/10"
                                : "border-border bg-surface hover:border-accent/50"
                            }`}
                          >
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() =>
                                setSelectedIds((prev) =>
                                  checked
                                    ? prev.filter((x) => x !== opt.id)
                                    : [...prev, opt.id]
                                )
                              }
                              className="mt-1 accent-teal-500"
                            />
                            <span>{opt.text}</span>
                          </label>
                        );
                      })}
                    </div>
                  )}

                  {item.item_format === "numerical" && (
                    <label className="block space-y-1.5 text-xs font-medium">
                      <span>Numeric Answer</span>
                      <input
                        type="number"
                        step="any"
                        required
                        value={numericalVal}
                        onChange={(e) => setNumericalVal(e.target.value)}
                        className="w-full rounded-lg border border-border bg-surface px-3 py-2 font-mono text-sm text-ink focus:border-accent focus:outline-none"
                        placeholder="e.g. 0.09"
                      />
                    </label>
                  )}

                  {(item.item_format === "sql" || item.item_format === "code") && (
                    <label className="block space-y-1.5 text-xs font-medium">
                      <span>
                        {item.item_format === "sql" ? "PostgreSQL Query" : "Python Function"}
                      </span>
                      <textarea
                        rows={5}
                        required
                        value={textAnswer}
                        onChange={(e) => setTextAnswer(e.target.value)}
                        className="w-full rounded-lg border border-border bg-surface p-3 font-mono text-xs text-ink focus:border-accent focus:outline-none"
                      />
                    </label>
                  )}

                  <div className="space-y-2 rounded-lg border border-border bg-surface-muted/50 p-3.5">
                    <div className="flex items-center justify-between text-xs font-semibold">
                      <span>Pre-Answer Confidence Calibration</span>
                      <span className="font-mono text-accent">
                        {Math.round(confidence * 100)}%
                      </span>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={1}
                      step={0.05}
                      value={confidence}
                      onChange={(e) => setConfidence(Number(e.target.value))}
                      aria-label="Pre-answer confidence"
                      className="w-full accent-teal-500"
                    />
                    <p className="text-[11px] text-ink-muted">
                      Used alongside format/difficulty-normalized response latency to calibrate
                      Fragile Mastery risk—never assumed to equal competence.
                    </p>
                  </div>

                  {(submitMutation.isError || submitProbeMutation.isError) && (
                    <div className="text-xs text-rose-400">
                      {(submitMutation.error || submitProbeMutation.error) instanceof ApiError
                        ? ((submitMutation.error || submitProbeMutation.error) as ApiError).message
                        : "Failed to submit answer."}
                    </div>
                  )}

                  <Button type="submit" disabled={isSubmitting}>
                    {isSubmitting ? "Updating Epistemic State..." : "Submit Response"}
                  </Button>
                </form>
              ) : (
                <div className="space-y-4 border-t border-border pt-4">
                  <div
                    className={`flex items-start gap-2.5 rounded-lg border p-3.5 text-sm ${
                      activeFeedback.is_correct
                        ? "border-teal-500/40 bg-teal-500/10"
                        : "border-rose-500/40 bg-rose-500/10"
                    }`}
                  >
                    {activeFeedback.is_correct ? (
                      <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-accent" />
                    ) : (
                      <XCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-400" />
                    )}
                    <div className="space-y-1">
                      <div className="font-semibold">
                        {activeFeedback.is_correct ? "Verified Correct" : "Needs Calibration"}{" "}
                        (Score: {Math.round(activeFeedback.score * 100)}%)
                      </div>
                      <p className="text-xs text-ink-muted">{activeFeedback.feedback_summary}</p>
                      {activeFeedback.selected_distractor_tag && (
                        <div className="text-xs font-medium text-amber-400">
                          Detected misconception tag: {activeFeedback.selected_distractor_tag}
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-3">
                    <div className="rounded-lg bg-surface-muted p-3 text-xs">
                      <div className="text-ink-muted">Mastery P(L) Update</div>
                      <div className="mt-1 font-mono text-sm font-bold">
                        {Math.round(activeFeedback.before_state.mastery_prob * 100)}% -&gt;{" "}
                        {Math.round(activeFeedback.after_state.mastery_prob * 100)}%
                      </div>
                    </div>
                    <div className="rounded-lg bg-surface-muted p-3 text-xs">
                      <div className="text-ink-muted">Epistemic Unc. Update</div>
                      <div className="mt-1 font-mono text-sm font-bold text-accent">
                        {Math.round(activeFeedback.before_state.epistemic_uncertainty * 100)}% -&gt;{" "}
                        {Math.round(activeFeedback.after_state.epistemic_uncertainty * 100)}%
                      </div>
                    </div>
                    <div className="rounded-lg bg-surface-muted p-3 text-xs">
                      <div className="text-ink-muted">Fragile Risk / State</div>
                      <div className="mt-1 text-sm font-semibold">
                        {Math.round(activeFeedback.after_state.fragile_risk_score * 100)}% ·{" "}
                        {activeFeedback.after_state.knowledge_state}
                      </div>
                    </div>
                  </div>

                  {probeResult && probeResult.probe_summary && (
                    <div className="rounded-lg border border-indigo-500/30 bg-indigo-500/10 p-3.5 text-xs space-y-1">
                      <div className="font-semibold text-ink">
                        2-Question Probe Outcome: {probeResult.hypothesis_status} (posterior{" "}
                        {Math.round(probeResult.posterior_score_after * 100)}%)
                      </div>
                      <p className="text-ink-muted">{probeResult.probe_summary}</p>
                    </div>
                  )}

                  {!probeMeta &&
                    lastResult &&
                    !lastResult.is_correct &&
                    rootCauseAfterMiss.data &&
                    rootCauseAfterMiss.data.hypotheses.length > 0 && (
                      <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3.5 text-xs space-y-2">
                        <div className="font-semibold text-amber-400">
                          Probabilistic Root-Cause Hypotheses (Challengeable via 2-Q Probe)
                        </div>
                        <p className="text-[11px] text-ink-muted">
                          {rootCauseAfterMiss.data.epistemic_disclosure}
                        </p>
                        <div className="space-y-1.5">
                          {rootCauseAfterMiss.data.hypotheses.map((h) => (
                            <div
                              key={h.hypothesis_id}
                              className="flex flex-wrap items-center justify-between gap-2 rounded bg-surface p-2"
                            >
                              <span>
                                #{h.rank_order} {h.candidate_ancestor_name} (
                                {Math.round(h.posterior_score * 100)}%)
                              </span>
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() =>
                                  setSearchParams({ probeHypothesis: h.hypothesis_id })
                                }
                              >
                                Challenge with 2-Q Probe
                              </Button>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                  <div className="flex flex-wrap gap-2">
                    {activeFeedback.next_item ? (
                      <Button onClick={handleAdvanceNext}>
                        {probeResult ? "Probe Question 2 / 2" : "Next Adaptive Item"}
                        <ArrowRight className="h-4 w-4" />
                      </Button>
                    ) : (
                      <Button
                        onClick={() => {
                          setSearchParams({});
                          startMutation.mutate();
                        }}
                      >
                        Return to Adaptive Session
                      </Button>
                    )}
                    <Link to="/overview">
                      <Button variant="outline">View Updated Overview</Button>
                    </Link>
                  </div>
                </div>
              )}
            </Card>
          ) : (
            <Card className="text-sm text-ink-muted">Loading adaptive diagnostic item...</Card>
          )}
        </div>

        {showExplain && !probeMeta && explain && (
          <Card className="space-y-4 self-start lg:col-span-4">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-accent">
              <Info className="h-4 w-4" />
              Why This Question Was Selected
            </div>
            <p className="text-xs leading-relaxed text-ink-muted">{explain.reason_summary}</p>
            <div className="space-y-2 text-xs">
              <div className="flex justify-between">
                <span className="text-ink-muted">Target Concept</span>
                <span className="text-right font-semibold">{explain.target_concept_name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-ink-muted">Current P(L)</span>
                <span className="font-mono">{Math.round(explain.current_mastery * 100)}%</span>
              </div>
              <div className="flex justify-between">
                <span className="text-ink-muted">Current Epistemic Unc.</span>
                <span className="font-mono">
                  {Math.round(explain.current_epistemic_uncertainty * 100)}%
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-ink-muted">Expected U Reduction</span>
                <span className="font-mono text-accent">
                  -{Math.round(explain.expected_uncertainty_reduction * 100)}%
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-ink-muted">Role Relevance</span>
                <span className="font-mono">{Math.round(explain.role_relevance * 100)}%</span>
              </div>
              <div className="flex justify-between">
                <span className="text-ink-muted">Prerequisite Readiness</span>
                <span className="font-mono">
                  {Math.round(explain.prerequisite_readiness * 100)}%
                </span>
              </div>
            </div>
          </Card>
        )}
      </div>
    </div>
  );
}
