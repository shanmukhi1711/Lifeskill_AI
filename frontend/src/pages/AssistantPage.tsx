import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  BookOpen,
  BrainCircuit,
  ChevronDown,
  ChevronUp,
  MessageSquareCode,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api, ApiError, AssistantChatResponse, ConceptOut } from "../lib/api";
import { getPlainStatus } from "../lib/status";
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
  const [conceptSearch, setConceptSearch] = useState<string>("");
  const [showModelDetails, setShowModelDetails] = useState<boolean>(false);
  const [mode, setMode] = useState<"socratic_hint" | "explain_concept" | "check_understanding">(
    "explain_concept"
  );
  const [question, setQuestion] = useState<string>("");
  const [history, setHistory] = useState<ChatMessageItem[]>([]);

  const graphQuery = useQuery({
    queryKey: ["graph", "", user?.id ?? "anon"],
    queryFn: () => api.getGraph(),
    enabled: Boolean(user),
  });

  const groupedConcepts = useMemo(() => {
    const concepts = graphQuery.data?.concepts ?? [];
    const domains = graphQuery.data?.domains ?? [];
    const q = conceptSearch.trim().toLowerCase();
    const filtered = q
      ? concepts.filter(
          (c) =>
            c.name.toLowerCase().includes(q) ||
            c.domain_name.toLowerCase().includes(q) ||
            c.summary.toLowerCase().includes(q)
        )
      : concepts;

    const groups = new Map<string, ConceptOut[]>();
    for (const d of domains) {
      groups.set(d.name, []);
    }
    for (const c of filtered) {
      const bucket = groups.get(c.domain_name) ?? [];
      bucket.push(c);
      groups.set(c.domain_name, bucket);
    }
    return Array.from(groups.entries()).filter(([, items]) => items.length > 0);
  }, [graphQuery.data, conceptSearch]);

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
          Sign in to ask questions tailored to your current skill level and reviewed study PDFs.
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

  const latestStatus = latestResponse?.grounded_state
    ? getPlainStatus(
        latestResponse.grounded_state.knowledge_state,
        latestResponse.grounded_state.epistemic_uncertainty
      )
    : null;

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
            AI Learning Assistant
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Ask any conceptual or coding question across all 9 domains. Guidance adapts to your
            real skill readiness and cites your human-reviewed PDF study notes.
          </p>
        </div>
        {latestResponse && (
          <Badge
            tone={latestResponse.llm_provider_mode === "gemini-2.5-flash" ? "teal" : "amber"}
          >
            {latestResponse.llm_provider_mode === "gemini-2.5-flash"
              ? "Gemini 2.5 Flash (Grounded)"
              : "Local Summary Fallback"}
          </Badge>
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="space-y-4 lg:col-span-8">
          <form onSubmit={handleSubmit} className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-muted">
                  Search Topic
                </label>
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-ink-muted" />
                  <input
                    type="text"
                    aria-label="Search concepts"
                    value={conceptSearch}
                    onChange={(e) => setConceptSearch(e.target.value)}
                    placeholder="Filter e.g. CNN, SQL, Python..."
                    className="w-full rounded-lg border border-border bg-surface py-2 pl-8 pr-2.5 text-xs text-ink"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-ink-muted">
                  Concept Focus (Grouped by 9 Domains)
                </label>
                <select
                  aria-label="Target concept"
                  value={selectedConceptId}
                  onChange={(e) => setSelectedConceptId(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-xs text-ink"
                >
                  <option value="">Auto-match from my question</option>
                  {groupedConcepts.map(([domainName, items]) => (
                    <optgroup key={domainName} label={domainName}>
                      {items.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.name}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-ink-muted">
                  Tutoring Style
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
                  <option value="explain_concept">Calibrated Explanation</option>
                  <option value="socratic_hint">Socratic Hint</option>
                  <option value="check_understanding">Check Understanding</option>
                </select>
              </div>
            </div>

            <div className="flex gap-2">
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask anything (e.g., What is AI?, How do SQL joins work?, Explain backpropagation)"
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
                Ask any broad or specific technical question to get grounded explanations,
                Socratic hints, or quick comprehension checks tailored to your skill profile.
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
                    <span>{item.role === "user" ? "You" : "AI Learning Assistant"}</span>
                    {item.response && (
                      <Badge tone="indigo">
                        {item.response.mode === "explain_concept"
                          ? "Calibrated Explanation"
                          : item.response.mode === "socratic_hint"
                            ? "Socratic Hint"
                            : "Check Understanding"}
                      </Badge>
                    )}
                  </div>
                  <p className="whitespace-pre-line leading-relaxed text-ink">{item.text}</p>

                  {item.response && item.response.socratic_prompts.length > 0 && (
                    <div className="mt-3 rounded-lg border border-indigo-500/25 bg-indigo-500/5 p-3">
                      <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-indigo-300">
                        <Sparkles className="h-3.5 w-3.5" />
                        Guiding Questions
                      </div>
                      <ul className="list-disc space-y-1 pl-4 text-xs text-ink-muted">
                        {item.response.socratic_prompts.map((prompt, idx) => (
                          <li key={idx}>{prompt}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {item.response && (
                    <div className="mt-3 rounded-lg border border-border bg-surface-card p-3 space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5 text-xs font-semibold text-ink">
                          <BookOpen className="h-3.5 w-3.5 text-accent" />
                          Reviewed PDF Citations ({item.response.citations.length})
                        </div>
                        <Link
                          to="/map"
                          className="text-xs font-medium text-accent hover:underline"
                        >
                          Upload &amp; Review PDFs on Knowledge Map &rarr;
                        </Link>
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
                              className="rounded-lg border border-border bg-surface p-2.5 text-xs"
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

        <div className="space-y-4 lg:col-span-4">
          <Card className="space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <BrainCircuit className="h-4 w-4 text-accent" />
                Matched Skill Context
              </div>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setShowModelDetails((v) => !v)}
                aria-expanded={showModelDetails}
              >
                {showModelDetails ? (
                  <ChevronUp className="h-3.5 w-3.5" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5" />
                )}
                Model Evidence
              </Button>
            </div>

            {!latestResponse?.grounded_state || !latestStatus ? (
              <p className="text-xs text-ink-muted">
                Ask any question and the assistant will automatically match your closest skill and
                anchor its explanation in your real progress.
              </p>
            ) : (
              <div className="space-y-3 text-xs">
                <div>
                  <div className="text-sm font-bold text-ink">
                    {latestResponse.grounded_state.concept_name}
                  </div>
                  <div className="text-ink-muted">{latestResponse.grounded_state.domain_name}</div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Badge tone={latestStatus.tone}>{latestStatus.label}</Badge>
                  <span className="font-mono text-ink-muted">
                    {Math.round(latestResponse.grounded_state.mastery_prob * 100)}% readiness
                  </span>
                </div>

                <div className="h-2 overflow-hidden rounded-full bg-surface-muted">
                  <div
                    className="h-full bg-accent transition-all"
                    style={{
                      width: `${Math.round(latestResponse.grounded_state.mastery_prob * 100)}%`,
                    }}
                  />
                </div>

                <p className="text-ink-muted">{latestStatus.description}</p>

                {showModelDetails && (
                  <div className="space-y-2 rounded-lg border border-border bg-surface p-2.5">
                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <div className="text-ink-muted">Mastery P(L)</div>
                        <div className="font-mono font-bold">
                          {Math.round(latestResponse.grounded_state.mastery_prob * 100)}%
                        </div>
                      </div>
                      <div>
                        <div className="text-ink-muted">Epistemic Unc.</div>
                        <div className="font-mono font-bold">
                          {Math.round(latestResponse.grounded_state.epistemic_uncertainty * 100)}%
                        </div>
                      </div>
                      <div>
                        <div className="text-ink-muted">95% Wilson CI</div>
                        <div className="font-mono font-semibold">
                          [{latestResponse.grounded_state.ci_lower.toFixed(2)},{" "}
                          {latestResponse.grounded_state.ci_upper.toFixed(2)}]
                        </div>
                      </div>
                      <div>
                        <div className="text-ink-muted">Fragile Risk</div>
                        <div className="font-mono font-semibold">
                          {Math.round(latestResponse.grounded_state.fragile_risk_score * 100)}%
                        </div>
                      </div>
                    </div>
                    <div className="font-mono text-[10px] text-ink-muted">
                      State: {latestResponse.grounded_state.knowledge_state} · Model{" "}
                      {latestResponse.grounded_state.model_version}
                    </div>
                  </div>
                )}

                <div className="flex items-start gap-2 rounded-lg border border-border bg-surface p-2.5 text-[11px] text-ink-muted">
                  <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                  <span>{latestResponse.grounding_disclosure}</span>
                </div>
              </div>
            )}
          </Card>

          <Card className="space-y-2 text-xs">
            <div className="flex items-center gap-1.5 font-semibold text-ink">
              <BookOpen className="h-4 w-4 text-accent" />
              Study PDFs &amp; Page Citations
            </div>
            <p className="text-ink-muted">
              Only notes you upload and review can be cited by the AI Assistant.
            </p>
            <Link
              to="/map"
              className="inline-block font-medium text-accent hover:underline"
            >
              Upload &amp; Review PDFs on Knowledge Map &rarr;
            </Link>
          </Card>
        </div>
      </div>
    </div>
  );
}
