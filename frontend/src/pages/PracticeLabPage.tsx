import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Info,
  Play,
  ShieldCheck,
  Terminal,
  XCircle,
} from "lucide-react";
import { api, PracticeSubmitResponse, PracticeTaskOut } from "../lib/api";
import { useAuth } from "../contexts/AuthContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";

export function PracticeLabPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();

  const [selectedSlug, setSelectedSlug] = useState<string>("");
  const [code, setCode] = useState("");
  const [confidence, setConfidence] = useState(0.75);
  const [execMode, setExecMode] = useState<
    "server_container" | "client_pyodide_wasm" | "client_sqlite_wasm"
  >("server_container");
  const [lastSubmission, setLastSubmission] = useState<PracticeSubmitResponse | null>(null);

  const tasksQuery = useQuery({
    queryKey: ["lab-tasks"],
    queryFn: api.getLabTasks,
  });

  const activeTask: PracticeTaskOut | undefined =
    tasksQuery.data?.find((t) => t.task_slug === selectedSlug) ?? tasksQuery.data?.[0];

  useEffect(() => {
    if (activeTask && !selectedSlug) {
      setSelectedSlug(activeTask.task_slug);
      setCode(activeTask.starter_code);
      setLastSubmission(null);
    }
  }, [activeTask, selectedSlug]);

  const handleSelectTask = (task: PracticeTaskOut) => {
    setSelectedSlug(task.task_slug);
    setCode(task.starter_code);
    setLastSubmission(null);
  };

  const submitMutation = useMutation({
    mutationFn: api.submitLabSolution,
    onSuccess: (res) => {
      setLastSubmission(res);
      queryClient.invalidateQueries({ queryKey: ["overview"] });
      queryClient.invalidateQueries({ queryKey: ["graph"] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
          <Terminal className="h-6 w-6 text-accent" />
          Isolated Practice Lab
        </h1>
        <p className="mt-1 text-sm text-ink-muted">
          Hands-on coding, SQL, debugging, and ML evaluation challenges mapped to Knowledge Graph
          concepts with transparent rubrics and execution boundary provenance.
        </p>
      </div>

      <div className="flex items-start gap-2.5 rounded-xl border border-teal-500/30 bg-teal-500/10 p-3.5 text-xs">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
        <p className="text-ink-muted">
          All user-submitted code is treated as untrusted input. Server-side evaluation uses an
          isolated, env-stripped sandbox with strict AST &amp; timeout limits. Selecting browser WASM
          mode explicitly records client-side execution (not a trusted server sandbox).
        </p>
      </div>

      {tasksQuery.isLoading ? (
        <Skeleton className="h-64 w-full" />
      ) : tasksQuery.isError ? (
        <Card className="flex items-center gap-2 text-sm text-rose-400">
          <AlertTriangle className="h-5 w-5" />
          <span>Failed to load Practice Lab tasks.</span>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-2.5 lg:col-span-4">
            {tasksQuery.data?.map((task) => {
              const selected = activeTask?.task_slug === task.task_slug;
              return (
                <button
                  key={task.task_slug}
                  type="button"
                  onClick={() => handleSelectTask(task)}
                  className={`w-full rounded-xl border p-3.5 text-left transition ${
                    selected
                      ? "border-accent bg-accent/10"
                      : "border-border bg-surface-card hover:border-accent/50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <Badge tone="indigo">{task.task_format.toUpperCase()}</Badge>
                    <Badge tone="neutral">{task.domain_name}</Badge>
                  </div>
                  <div className="mt-2 text-sm font-semibold text-ink">{task.title}</div>
                  <div className="mt-1 text-[11px] text-ink-muted">{task.concept_name}</div>
                </button>
              );
            })}
          </div>

          {activeTask && (
            <Card className="space-y-4 lg:col-span-8">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-lg font-bold">{activeTask.title}</h2>
                  <div className="text-xs text-ink-muted">
                    Mapped Concept: <span className="text-accent">{activeTask.concept_name}</span>
                  </div>
                </div>
                <Badge tone="teal">{activeTask.task_format.toUpperCase()}</Badge>
              </div>

              <p className="rounded-lg border border-border bg-surface p-3 text-xs leading-relaxed">
                {activeTask.prompt_md}
              </p>

              <div className="space-y-1">
                <div className="text-xs font-semibold">Evaluation Rubric</div>
                <ul className="list-disc space-y-0.5 pl-4 text-xs text-ink-muted">
                  {activeTask.rubric_criteria.map((r, idx) => (
                    <li key={idx}>{r}</li>
                  ))}
                </ul>
              </div>

              <textarea
                rows={9}
                value={code}
                onChange={(e) => setCode(e.target.value)}
                aria-label="Practice solution editor"
                className="w-full rounded-lg border border-border bg-slate-950 p-3 font-mono text-xs text-slate-100 focus:border-accent focus:outline-none"
              />

              <div className="grid gap-4 sm:grid-cols-2">
                <label className="space-y-1 text-xs">
                  <span className="font-medium text-ink-muted">Execution Boundary Mode</span>
                  <select
                    value={execMode}
                    onChange={(e) =>
                      setExecMode(
                        e.target.value as
                          | "server_container"
                          | "client_pyodide_wasm"
                          | "client_sqlite_wasm"
                      )
                    }
                    className="block w-full rounded-lg border border-border bg-surface px-3 py-2 text-xs text-ink"
                  >
                    <option value="server_container">Server Isolated Sandbox (Trusted)</option>
                    <option value="client_pyodide_wasm">
                      Client Pyodide WASM (Client-Side Only)
                    </option>
                    <option value="client_sqlite_wasm">
                      Client SQLite WASM (Client-Side Only)
                    </option>
                  </select>
                </label>

                <div className="space-y-1 text-xs">
                  <div className="flex justify-between font-medium">
                    <span>Pre-Run Confidence</span>
                    <span className="font-mono text-accent">{Math.round(confidence * 100)}%</span>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={1}
                    step={0.05}
                    value={confidence}
                    onChange={(e) => setConfidence(Number(e.target.value))}
                    className="w-full accent-teal-500"
                  />
                </div>
              </div>

              {user ? (
                <Button
                  onClick={() =>
                    submitMutation.mutate({
                      task_slug: activeTask.task_slug,
                      submitted_code: code,
                      self_confidence: confidence,
                      execution_mode_requested: execMode,
                    })
                  }
                  disabled={submitMutation.isPending}
                >
                  <Play className="h-4 w-4" />
                  {submitMutation.isPending ? "Running Isolated Tests..." : "Run & Submit Solution"}
                </Button>
              ) : (
                <Link to="/auth">
                  <Button>Sign In to Submit &amp; Validate Mastery</Button>
                </Link>
              )}

              {lastSubmission && (
                <div className="space-y-3 border-t border-border pt-4 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 font-semibold">
                      {lastSubmission.rubric_passed ? (
                        <ShieldCheck className="h-4 w-4 text-accent" />
                      ) : (
                        <AlertTriangle className="h-4 w-4 text-amber-400" />
                      )}
                      <span>
                        Passed {lastSubmission.passed_tests}/{lastSubmission.total_tests} tests (
                        {lastSubmission.runtime_ms}ms)
                      </span>
                    </div>
                    <Badge tone={lastSubmission.rubric_passed ? "teal" : "amber"}>
                      {lastSubmission.updated_state.knowledge_state}
                    </Badge>
                  </div>

                  <div className="rounded bg-surface-muted p-2.5 text-[11px] text-ink-muted">
                    Provenance ({lastSubmission.execution_mode_used}):{" "}
                    {lastSubmission.execution_boundary_note}
                  </div>

                  <div className="space-y-1.5">
                    {lastSubmission.test_results.map((tr) => (
                      <div
                        key={tr.name}
                        className="flex items-center justify-between rounded border border-border bg-surface p-2"
                      >
                        <span className="flex items-center gap-1.5 font-mono">
                          {tr.passed ? (
                            <CheckCircle2 className="h-3.5 w-3.5 text-accent" />
                          ) : (
                            <XCircle className="h-3.5 w-3.5 text-rose-400" />
                          )}
                          {tr.name}
                        </span>
                        <span className="text-ink-muted">{tr.detail}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
