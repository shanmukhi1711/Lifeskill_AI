import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  BookOpen,
  BrainCircuit,
  MessageSquareCode,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api, ApiError, AssistantChatResponse } from "../lib/api";
import { useAuth } from "../contexts/AuthContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";

interface ChatMessageItem {
  id: string;
  role: "user" | "assistant";
  text: string;
  response?: AssistantChatResponse;
}

export function AssistantPage() {
  const { user } = useAuth();
  const [selectedConceptId, setSelectedConceptId] = useState<string>("");
  const [mode, setMode] = useState<"socratic_hint" | "explain_concept" | "check_understanding">(
    "socratic_hint"
  );
  const [question, setQuestion] = useState<string>("");
  const [history, setHistory] = useState<ChatMessageItem[]>([]);

  const graphQuery = useQuery({
    queryKey: ["graph", "", user?.id ?? "anon"],
    queryFn: () => api.getGraph(),
    enabled: Boolean(user),
  });

  const chatMutation = useMutation({
    mutationFn: (qText: string) =>
      api.chatAssistant({
        concept_id: selectedConceptId || null,
        question: qText,
        mode,
      }),
    onSuccess: (res, qText) => {
      setHistory((prev) => [
        ...prev,
        { id: `u-${Date.now()}`, role: "user", text: qText },
        { id: `a-${Date.now() + 1}`, role: "assistant", text: res.reply_md, response: res },
      ]);
      setQuestion("");
    },
  });

  if (!user) {
    return (
      <Card className="mx-auto max-w-lg space-y-4 text-center">
        <MessageSquareCode className="mx-auto h-10 w-10 text-accent" />
        <h1 className="text-xl font-bold">Grounded AI Learning Assistant</h1>
        <p className="text-sm text-ink-muted">
          Sign in to ask Socratic questions grounded strictly in your ML mastery state and
          human-reviewed PDF page citations.
        </p>
        <Link to="/auth" className="inline-block">
          <Button>Sign In / Create Account</Button>
        </Link>
      </Card>
    );
  }

  const latestResponse = [...history]
    .reverse()
    .find((item) => item.role === "assistant" && item.response)?.response;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = question.trim();
    if (trimmed.length < 2 || chatMutation.isPending) return;
    chatMutation.mutate(trimmed);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
            <MessageSquareCode className="h-6 w-6 text-accent" />
            Grounded AI Learning Assistant
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Socratic-first tutoring reading numerical mastery and epistemic uncertainty strictly
            from the ML backend API and citing only your reviewed PDF notes.
          </p>
        </div>
        {latestResponse && (
          <Badge tone="teal">{latestResponse.llm_provider_mode}</Badge>
        )}
      </div>

      <div className="rounded-xl border border-teal-500/30 bg-teal-500/10 px-4 py-3 text-xs text-ink-muted">
        <div className="flex items-center gap-2 font-semibold text-ink">
          <ShieldCheck className="h-4 w-4 text-accent" />
          Strict Epistemic Grounding &amp; Citation Boundary
        </div>
        <p className="mt-1">
          Every mastery percentage and confidence interval comes verbatim from the deterministic ML
          state API. Unreviewed PDF uploads are excluded from assistant citations until you accept
          or edit them in the Knowledge Map review queue.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="space-y-4 lg:col-span-8">
          <form onSubmit={handleSubmit} className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-muted">
                  Target Concept (optional)
                </label>
                <select
                  aria-label="Target concept"
                  value={selectedConceptId}
                  onChange={(e) => setSelectedConceptId(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-xs text-ink"
                >
                  <option value="">Auto-detect concept from question</option>
                  {graphQuery.data?.concepts.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name} ({c.domain_name})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-muted">
                  Tutoring Mode
                </label>
                <select
                  aria-label="Tutoring mode"
                  value={mode}
                  onChange={(e) =>
                    setMode(
                      e.target.value as "socratic_hint" | "explain_concept" | "check_understanding"
                    )
                  }
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-xs text-ink"
                >
                  <option value="socratic_hint">Socratic Hint (Prompts Before Answers)</option>
                  <option value="explain_concept">Calibrated Explanation</option>
                  <option value="check_understanding">Check Understanding</option>
                </select>
              </div>
            </div>

            <div className="flex gap-2">
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask a conceptual question (e.g., Why does Bayes theorem depend on conditional probability?)"
                className="flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink"
              />
              <Button type="submit" disabled={chatMutation.isPending || question.trim().length < 2}>
                <Send className="h-4 w-4" />
                {chatMutation.isPending ? "Thinking..." : "Ask"}
              </Button>
            </div>
          </form>

          {chatMutation.isError && (
            <div className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-400">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>
                {chatMutation.error instanceof ApiError
                  ? chatMutation.error.message
                  : "Assistant request failed."}
              </span>
            </div>
          )}

          <div className="space-y-4 border-t border-border pt-4">
            {history.length === 0 ? (
              <div className="rounded-lg border border-dashed border-border p-6 text-center text-xs text-ink-muted">
                No messages yet. Ask about any Knowledge Graph concept or reviewed PDF note to start
                a Socratic session.
              </div>
            ) : (
              history.map((item) => (
                <div
                  key={item.id}
                  className={`rounded-xl border p-4 text-sm ${
                    item.role === "user"
                      ? "border-accent/30 bg-accent/5"
                      : "border-border bg-surface"
                  }`}
                >
                  <div className="mb-1.5 flex items-center justify-between text-xs font-semibold text-ink-muted">
                    <span>{item.role === "user" ? "Learner" : "Grounded Socratic Tutor"}</span>
                    {item.response && <Badge tone="indigo">{item.response.mode}</Badge>}
                  </div>
                  <p className="whitespace-pre-line leading-relaxed text-ink">{item.text}</p>

                  {item.response && item.response.socratic_prompts.length > 0 && (
                    <div className="mt-3 rounded-lg border border-indigo-500/25 bg-indigo-500/5 p-3">
                      <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-indigo-300">
                        <Sparkles className="h-3.5 w-3.5" />
                        Socratic Prompts (Try Before Looking Up Answers)
                      </div>
                      <ul className="list-disc space-y-1 pl-4 text-xs text-ink-muted">
                        {item.response.socratic_prompts.map((prompt, idx) => (
                          <li key={idx}>{prompt}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {item.response && (
                    <div className="mt-3 space-y-1.5">
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-ink">
                        <BookOpen className="h-3.5 w-3.5 text-accent" />
                        Reviewed PDF Page Citations ({item.response.citations.length})
                      </div>
                      {item.response.citations.length === 0 ? (
                        <p className="text-xs text-ink-muted">
                          No matching excerpts in your reviewed PDFs yet.
                        </p>
                      ) : (
                        <div className="space-y-1.5">
                          {item.response.citations.map((cit, idx) => (
                            <div
                              key={`${cit.document_id}-${cit.page_number}-${idx}`}
                              className="rounded-lg border border-border bg-surface-card p-2.5 text-xs"
                            >
                              <div className="font-mono font-semibold text-accent">
                                [{cit.document_filename}, p. {cit.page_number}]
                              </div>
                              <p className="mt-1 text-ink-muted">{cit.excerpt}</p>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </Card>

        <Card className="space-y-4 lg:col-span-4">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <BrainCircuit className="h-4 w-4 text-accent" />
            Grounded ML State (Live API)
          </div>
          {!latestResponse?.grounded_state ? (
            <p className="text-xs text-ink-muted">
              Ask about a specific concept to inspect the live ML mastery vector passed to the
              tutor.
            </p>
          ) : (
            <div className="space-y-3 text-xs">
              <div>
                <div className="text-sm font-bold text-ink">
                  {latestResponse.grounded_state.concept_name}
                </div>
                <div className="text-ink-muted">{latestResponse.grounded_state.domain_name}</div>
              </div>

              <div className="flex flex-wrap gap-1.5">
                <Badge tone="teal">{latestResponse.grounded_state.knowledge_state}</Badge>
                <Badge tone="neutral">{latestResponse.grounded_state.model_version}</Badge>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div className="rounded-lg bg-surface-muted p-2.5">
                  <div className="text-ink-muted">Mastery P(L)</div>
                  <div className="font-mono text-base font-bold">
                    {Math.round(latestResponse.grounded_state.mastery_prob * 100)}%
                  </div>
                </div>
                <div className="rounded-lg bg-surface-muted p-2.5">
                  <div className="text-ink-muted">Epistemic Unc.</div>
                  <div className="font-mono text-base font-bold">
                    {Math.round(latestResponse.grounded_state.epistemic_uncertainty * 100)}%
                  </div>
                </div>
                <div className="rounded-lg bg-surface-muted p-2.5">
                  <div className="text-ink-muted">95% Wilson CI</div>
                  <div className="font-mono font-semibold">
                    [{latestResponse.grounded_state.ci_lower.toFixed(2)},{" "}
                    {latestResponse.grounded_state.ci_upper.toFixed(2)}]
                  </div>
                </div>
                <div className="rounded-lg bg-surface-muted p-2.5">
                  <div className="text-ink-muted">Fragile Risk</div>
                  <div className="font-mono font-semibold">
                    {Math.round(latestResponse.grounded_state.fragile_risk_score * 100)}%
                  </div>
                </div>
              </div>

              <p className="rounded-lg border border-border bg-surface p-2.5 text-[11px] text-ink-muted">
                {latestResponse.grounding_disclosure}
              </p>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
