import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  FlaskConical,
  GitCompare,
  Info,
  Play,
  ShieldAlert,
} from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, ApiError, ModelEvaluationRunOut } from "../lib/api";
import { useAuth } from "../contexts/AuthContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";

export function MLResearchPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [selectedModelId, setSelectedModelId] = useState<string>("");

  const researchQuery = useQuery({
    queryKey: ["research-runs"],
    queryFn: api.getResearchRuns,
  });

  const forensicsQuery = useQuery({
    queryKey: ["research-forensics", user?.id ?? "anon"],
    queryFn: api.getForensics,
    enabled: Boolean(user),
  });

  const benchmarkMutation = useMutation({
    mutationFn: (nLearners: number) =>
      api.runResearchBenchmark({
        n_learners: nLearners,
        interactions_per_learner: nLearners < 100 ? 18 : 28,
        seed: 42,
        log_mlflow: true,
      }),
    onSuccess: (data) => {
      queryClient.setQueryData(["research-runs"], data);
    },
  });

  const runs = researchQuery.data?.runs ?? [];
  const activeRun: ModelEvaluationRunOut | undefined = useMemo(() => {
    if (runs.length === 0) return undefined;
    return runs.find((r) => r.id === selectedModelId) ?? runs[0];
  }, [runs, selectedModelId]);

  const calibrationChartData = useMemo(() => {
    if (!activeRun) return [];
    return activeRun.calibration_curve.map((b) => ({
      predicted: Number(b.mean_predicted.toFixed(3)),
      empirical: Number(b.empirical_accuracy.toFixed(3)),
      ideal: Number(b.mean_predicted.toFixed(3)),
      count: b.count,
    }));
  }, [activeRun]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
            <FlaskConical className="h-6 w-6 text-accent" />
            ML Research &amp; Evaluation Center
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Live MLflow-backed evaluation runs under strict learner-grouped and causal-prefix splits.
            Zero fabricated or hardcoded metrics.
          </p>
        </div>

        {user && (
          <div className="flex flex-wrap gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={benchmarkMutation.isPending}
              onClick={() => benchmarkMutation.mutate(60)}
            >
              <Play className="h-3.5 w-3.5" />
              Run Sparse Cohort (n=60)
            </Button>
            <Button
              size="sm"
              disabled={benchmarkMutation.isPending}
              onClick={() => benchmarkMutation.mutate(220)}
            >
              <Play className="h-3.5 w-3.5" />
              {benchmarkMutation.isPending ? "Running MLflow Suite..." : "Run Full Cohort (n=220)"}
            </Button>
          </div>
        )}
      </div>

      {researchQuery.data && (
        <div className="flex items-start gap-2.5 rounded-xl border border-teal-500/30 bg-teal-500/10 p-3.5 text-xs">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
          <div className="space-y-1">
            <div className="font-semibold text-ink">Leakage-Prevention Guarantee</div>
            <p className="text-ink-muted">{researchQuery.data.leakage_policy_note}</p>
          </div>
        </div>
      )}

      {benchmarkMutation.isError && (
        <Card className="flex items-center gap-2 border-rose-500/30 text-xs text-rose-400">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>
            {benchmarkMutation.error instanceof ApiError
              ? benchmarkMutation.error.message
              : "Benchmark run failed."}
          </span>
        </Card>
      )}

      {researchQuery.isLoading ? (
        <div className="space-y-4">
          <Skeleton className="h-52 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      ) : researchQuery.isError ? (
        <Card className="flex items-center gap-2 border-rose-500/30 text-sm text-rose-400">
          <AlertTriangle className="h-5 w-5" />
          <span>Failed to load ML evaluation runs from /api/v1/research/runs.</span>
        </Card>
      ) : (
        <>
          {runs.length === 0 ? (
            <Card className="space-y-3 text-sm text-ink-muted">
              <div className="font-semibold text-ink">No Evaluation Runs Logged Yet</div>
              <p className="text-xs leading-relaxed">
                Sign in and click &ldquo;Run Full Cohort (n=220)&rdquo; or execute{" "}
                <code className="font-mono">python -m ml_pipeline.run_benchmark</code> to populate real
                MLflow-tracked metrics and calibration curves.
              </p>
            </Card>
          ) : (
            <>
              <Card className="space-y-4 overflow-x-auto">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold">
                    Model Comparison Matrix ({runs.length} logged runs)
                  </h2>
                  <Badge tone="teal">Bootstrap 95% CIs</Badge>
                </div>

                <table className="w-full min-w-[820px] text-left text-xs">
                  <thead>
                    <tr className="border-b border-border text-[11px] uppercase text-ink-muted">
                      <th className="py-2 pr-3">Model</th>
                      <th className="py-2 pr-3">Dataset (n)</th>
                      <th className="py-2 pr-3">Gate / Fallback</th>
                      <th className="py-2 pr-3">ROC-AUC (95% CI)</th>
                      <th className="py-2 pr-3">PR-AUC</th>
                      <th className="py-2 pr-3">Log Loss</th>
                      <th className="py-2 pr-3">Brier</th>
                      <th className="py-2 pr-3">ECE</th>
                      <th className="py-2 pr-3">Q-to-U</th>
                      <th className="py-2">P@5 / NDCG@5</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/60">
                    {runs.map((r) => {
                      const aucCi = r.bootstrap_cis?.roc_auc_ci95;
                      const gateOk = r.gate_metadata?.gate_passed !== false;
                      const isSelected = activeRun?.id === r.id;
                      return (
                        <tr
                          key={r.id}
                          onClick={() => setSelectedModelId(r.id)}
                          className={`cursor-pointer transition hover:bg-surface-muted/60 ${
                            isSelected ? "bg-accent/10" : ""
                          }`}
                        >
                          <td className="py-2.5 pr-3 font-semibold text-ink">
                            <div>{r.model_name}</div>
                            {r.mean_epistemic_uncertainty !== null && (
                              <div className="font-mono text-[10px] font-normal text-ink-muted">
                                U_epi={r.mean_epistemic_uncertainty.toFixed(2)} · U_ale=
                                {(r.mean_aleatoric_uncertainty ?? 0).toFixed(2)}
                              </div>
                            )}
                          </td>
                          <td className="py-2.5 pr-3 font-mono text-[11px] text-ink-muted">
                            {r.dataset_name} ({r.sample_size})
                          </td>
                          <td className="py-2.5 pr-3">
                            {gateOk ? (
                              <Badge tone="teal">
                                <CheckCircle2 className="h-3 w-3" />
                                Active
                              </Badge>
                            ) : (
                              <Badge tone="amber" title={r.gate_metadata?.fallback_reason ?? ""}>
                                <ShieldAlert className="h-3 w-3" />
                                Fallback
                              </Badge>
                            )}
                          </td>
                          <td className="py-2.5 pr-3 font-mono">
                            {r.roc_auc?.toFixed(4) ?? "-"}
                            {aucCi && aucCi.length === 2 && (
                              <div className="text-[10px] text-ink-muted">
                                [{aucCi[0].toFixed(3)}, {aucCi[1].toFixed(3)}]
                              </div>
                            )}
                          </td>
                          <td className="py-2.5 pr-3 font-mono">{r.pr_auc?.toFixed(4) ?? "-"}</td>
                          <td className="py-2.5 pr-3 font-mono">{r.log_loss?.toFixed(4) ?? "-"}</td>
                          <td className="py-2.5 pr-3 font-mono">{r.brier_score?.toFixed(4) ?? "-"}</td>
                          <td className="py-2.5 pr-3 font-mono">{r.ece?.toFixed(4) ?? "-"}</td>
                          <td className="py-2.5 pr-3 font-mono">
                            {r.questions_to_target_uncertainty?.toFixed(1) ?? "-"}
                          </td>
                          <td className="py-2.5 font-mono">
                            {r.precision_at_k?.toFixed(2) ?? "-"} / {r.ndcg_at_k?.toFixed(2) ?? "-"}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </Card>

              <div className="grid gap-6 lg:grid-cols-12">
                <Card className="space-y-3 lg:col-span-7">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-sm font-semibold">
                      Reliability / Calibration Curve ({activeRun?.model_name})
                    </h2>
                    <Badge tone="indigo">ECE = {activeRun?.ece?.toFixed(4) ?? "-"}</Badge>
                  </div>
                  {activeRun?.gate_metadata?.fallback_reason && (
                    <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-xs text-amber-300">
                      {activeRun.gate_metadata.fallback_reason}
                    </div>
                  )}
                  <div className="h-72 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart
                        data={calibrationChartData}
                        margin={{ top: 10, right: 20, bottom: 10, left: 0 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                        <XAxis
                          dataKey="predicted"
                          type="number"
                          domain={[0, 1]}
                          stroke="#94a3b8"
                          tick={{ fontSize: 11 }}
                          label={{ value: "Mean Predicted P(y=1)", position: "insideBottom", offset: -4, fontSize: 11, fill: "#94a3b8" }}
                        />
                        <YAxis
                          domain={[0, 1]}
                          stroke="#94a3b8"
                          tick={{ fontSize: 11 }}
                          label={{ value: "Empirical Accuracy", angle: -90, position: "insideLeft", fontSize: 11, fill: "#94a3b8" }}
                        />
                        <Tooltip />
                        <Legend />
                        <ReferenceLine
                          segment={[
                            { x: 0, y: 0 },
                            { x: 1, y: 1 },
                          ]}
                          stroke="#64748b"
                          strokeDasharray="4 4"
                        />
                        <Line
                          type="monotone"
                          dataKey="empirical"
                          name="Empirical Accuracy"
                          stroke="#14b8a6"
                          strokeWidth={2.5}
                          dot={{ r: 4 }}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </Card>

                <Card className="space-y-3 lg:col-span-5">
                  <div className="flex items-center gap-2 text-sm font-semibold">
                    <GitCompare className="h-4 w-4 text-accent" />
                    Cross-Domain Transfer vs. No-Transfer Ablation
                  </div>
                  {researchQuery.data?.transfer_ablations.length === 0 ? (
                    <p className="text-xs text-ink-muted">No matched transfer/baseline pairs yet.</p>
                  ) : (
                    <div className="space-y-2.5">
                      {researchQuery.data?.transfer_ablations.map((ab, idx) => (
                        <div
                          key={idx}
                          className="rounded-lg border border-border bg-surface p-3 text-xs space-y-1.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-ink">{ab.pair_label}</span>
                            <Badge tone={ab.roc_auc_delta > 0 ? "teal" : "neutral"}>
                              dAUC {ab.roc_auc_delta >= 0 ? "+" : ""}
                              {ab.roc_auc_delta.toFixed(4)}
                            </Badge>
                          </div>
                          <div className="font-mono text-[11px] text-ink-muted">
                            {ab.transfer_model} vs {ab.baseline_model}
                          </div>
                          <div className="font-mono text-[11px] text-ink-muted">
                            dBrier={ab.brier_delta >= 0 ? "+" : ""}
                            {ab.brier_delta.toFixed(4)} · dLogLoss={ab.log_loss_delta >= 0 ? "+" : ""}
                            {ab.log_loss_delta.toFixed(4)}
                          </div>
                          <p className="text-ink-muted">{ab.interpretation}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </Card>
              </div>
            </>
          )}

          <div className="grid gap-6 lg:grid-cols-12">
            <Card className="space-y-3 lg:col-span-5">
              <h2 className="text-sm font-semibold">Data-Sufficiency Gates &amp; Fallbacks</h2>
              <div className="space-y-2">
                {researchQuery.data?.data_sufficiency_gates.map((g) => (
                  <div
                    key={g.model}
                    className="rounded-lg border border-border bg-surface p-2.5 text-xs space-y-1"
                  >
                    <div className="font-semibold text-ink">{g.model}</div>
                    <div className="text-ink-muted">Gate: {g.threshold}</div>
                    <div className="text-ink-muted">Fallback: {g.fallback}</div>
                  </div>
                ))}
              </div>
            </Card>

            <Card className="space-y-3 lg:col-span-7">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <Database className="h-4 w-4 text-accent" />
                Public Dataset Licenses &amp; Domain-Gap Limitations
              </div>
              <div className="space-y-2.5">
                {researchQuery.data?.dataset_licenses.map((ds) => (
                  <div
                    key={ds.dataset_key}
                    className="rounded-lg border border-border bg-surface p-3 text-xs space-y-1"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-ink">{ds.display_name}</span>
                      <div className="flex gap-1.5">
                        <Badge tone={ds.commercial_allowed ? "teal" : "amber"}>
                          {ds.commercial_allowed ? "Commercial OK" : "Non-Commercial Research"}
                        </Badge>
                        <Badge tone="neutral">
                          {ds.bundled_in_repo ? "Bundled Sim" : "External Adapter"}
                        </Badge>
                      </div>
                    </div>
                    <div className="text-ink-muted">License: {ds.license_terms}</div>
                    <div className="text-ink-muted">Limitation: {ds.domain_gap_limitations}</div>
                  </div>
                ))}
              </div>
            </Card>
          </div>

          <Card className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <GitCompare className="h-4 w-4 text-accent" />
                Longitudinal Intervention Forensics &amp; Assumption-Gated ITS
              </div>
              {forensicsQuery.data && (
                <Badge tone={forensicsQuery.data.its_analysis.its_gate_passed ? "teal" : "amber"}>
                  {forensicsQuery.data.its_analysis.its_gate_passed
                    ? "ITS Assumptions Met (Exploratory)"
                    : "ITS Gate Not Met — Descriptive Only"}
                </Badge>
              )}
            </div>

            {!user ? (
              <p className="text-xs text-ink-muted">
                Sign in to inspect your personal baseline &rarr; immediate &rarr; 7-day &rarr;
                21-day retention forensics and interrupted time-series diagnostics.
              </p>
            ) : forensicsQuery.isLoading ? (
              <Skeleton className="h-28 w-full" />
            ) : forensicsQuery.data ? (
              <div className="space-y-3 text-xs">
                <div className="grid gap-3 sm:grid-cols-4">
                  <div className="rounded-lg bg-surface p-3">
                    <div className="text-ink-muted">Interventions Logged</div>
                    <div className="mt-1 font-mono text-lg font-bold">
                      {forensicsQuery.data.total_interventions}
                    </div>
                  </div>
                  <div className="rounded-lg bg-surface p-3">
                    <div className="text-ink-muted">Mean Baseline</div>
                    <div className="mt-1 font-mono text-lg font-bold">
                      {forensicsQuery.data.mean_baseline !== null
                        ? `${Math.round(forensicsQuery.data.mean_baseline * 100)}%`
                        : "—"}
                    </div>
                  </div>
                  <div className="rounded-lg bg-surface p-3">
                    <div className="text-ink-muted">Mean 7d Retention</div>
                    <div className="mt-1 font-mono text-lg font-bold">
                      {forensicsQuery.data.mean_7d_retention !== null
                        ? `${Math.round(forensicsQuery.data.mean_7d_retention * 100)}%`
                        : "Pending"}
                    </div>
                  </div>
                  <div className="rounded-lg bg-surface p-3">
                    <div className="text-ink-muted">Mean 21d Retention</div>
                    <div className="mt-1 font-mono text-lg font-bold">
                      {forensicsQuery.data.mean_21d_retention !== null
                        ? `${Math.round(forensicsQuery.data.mean_21d_retention * 100)}%`
                        : "Pending"}
                    </div>
                  </div>
                </div>

                <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 space-y-1.5">
                  <div className="font-semibold text-ink">
                    ITS Status (Pre n={forensicsQuery.data.its_analysis.pre_observations} / Post n=
                    {forensicsQuery.data.its_analysis.post_observations})
                  </div>
                  <p className="text-ink-muted">{forensicsQuery.data.its_analysis.interpretation}</p>
                  {forensicsQuery.data.its_analysis.unmet_assumptions.length > 0 && (
                    <ul className="list-disc pl-4 text-amber-300">
                      {forensicsQuery.data.its_analysis.unmet_assumptions.map((u, idx) => (
                        <li key={idx}>{u}</li>
                      ))}
                    </ul>
                  )}
                  <p className="text-[11px] text-ink-muted">
                    {forensicsQuery.data.exploratory_disclosure}
                  </p>
                </div>
              </div>
            ) : null}
          </Card>
        </>
      )}
    </div>
  );
}
