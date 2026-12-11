import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  BrainCircuit,
  Compass,
  Database,
  GraduationCap,
  Lock,
  Network,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api, ConceptOut } from "../lib/api";
import { useTheme } from "../contexts/ThemeContext";
import { useAuth } from "../contexts/AuthContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";

export function LandingPage() {
  const { theme, toggleTheme } = useTheme();
  const { user } = useAuth();
  const [selectedSlug, setSelectedSlug] = useState<string>("bayes-theorem");

  const graphQuery = useQuery({
    queryKey: ["seed-graph-preview"],
    queryFn: () => api.getGraph(),
    retry: false,
  });

  const miniSubgraph = useMemo(() => {
    if (!graphQuery.data) return { nodes: [] as ConceptOut[], edges: [] as Array<{ from: string; to: string; kind: string }> };
    const focusSlugs = new Set([
      "probability-axioms",
      "bayes-theorem",
      "mle-map",
      "linear-logistic-regression",
      "classification-metrics",
      "calibration-uncertainty",
    ]);
    const nodes = graphQuery.data.concepts.filter((c) => focusSlugs.has(c.slug));
    const nodeById = new Map(nodes.map((n) => [n.id, n]));
    const edges = graphQuery.data.edges
      .filter((e) => nodeById.has(e.source_concept_id) && nodeById.has(e.target_concept_id))
      .map((e) => ({
        from: nodeById.get(e.source_concept_id)!.name,
        to: nodeById.get(e.target_concept_id)!.name,
        kind: e.edge_kind,
      }));
    return { nodes, edges };
  }, [graphQuery.data]);

  const activeNode =
    miniSubgraph.nodes.find((n) => n.slug === selectedSlug) ?? miniSubgraph.nodes[0] ?? null;

  return (
    <div className="min-h-screen bg-surface text-ink">
      <header className="border-b border-border bg-surface-card/80 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent/15 text-accent">
              <BrainCircuit className="h-5 w-5" />
            </span>
            <span className="font-bold tracking-tight">LIFESKILL AI</span>
            <Badge tone="teal">Epistemic ML</Badge>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="ghost" size="sm" onClick={toggleTheme}>
              {theme === "dark" ? "Light Theme" : "Dark Theme"}
            </Button>
            <Link to="/map">
              <Button variant="outline" size="sm">
                Knowledge Map
              </Button>
            </Link>
            <Link to={user ? "/overview" : "/auth"}>
              <Button variant="primary" size="sm">
                {user ? "Open Dashboard" : "Sign In"}
              </Button>
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-12 px-4 py-12 sm:px-6">
        <section className="grid gap-8 lg:grid-cols-12 lg:items-start">
          <div className="space-y-5 lg:col-span-6">
            <Badge tone="indigo">Uncertainty-Aware Knowledge Intelligence</Badge>
            <h1 className="text-3xl font-bold tracking-tight sm:text-5xl">
              Understand What You Know. Discover What You&apos;re Missing. Master What Comes Next.
            </h1>
            <p className="text-base leading-relaxed text-ink-muted">
              LIFESKILL AI continuously models your mastery probability P(L), Wilson-interval
              epistemic uncertainty, and latency-calibrated fragile mastery risk across connected
              engineering, math, and ML domains.
            </p>
            <div className="flex flex-wrap gap-3">
              <Link to={user ? "/onboarding" : "/auth"}>
                <Button size="lg">
                  <Compass className="h-4 w-4" />
                  {user ? "Start Guided Onboarding" : "Create Account & Begin"}
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
              <Link to="/map">
                <Button variant="outline" size="lg">
                  <Network className="h-4 w-4" />
                  Open Interactive DAG
                </Button>
              </Link>
            </div>
          </div>

          <Card className="space-y-4 lg:col-span-6">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold">Interactive Mini-Graph Preview</span>
              <Badge tone={graphQuery.data?.dag_verified ? "teal" : "neutral"}>
                {graphQuery.isLoading
                  ? "Loading..."
                  : graphQuery.data?.dag_verified
                    ? `${graphQuery.data.concepts.length} Concepts · DAG Verified`
                    : "API Offline"}
              </Badge>
            </div>

            {graphQuery.isLoading ? (
              <div className="space-y-3">
                <Skeleton className="h-24 w-full" />
                <Skeleton className="h-24 w-full" />
              </div>
            ) : graphQuery.isError ? (
              <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-ink-muted">
                Start the FastAPI backend to inspect live prerequisite edges and interactive node
                telemetry.
              </div>
            ) : (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                  {miniSubgraph.nodes.map((node) => {
                    const isSelected = activeNode?.id === node.id;
                    return (
                      <button
                        key={node.id}
                        type="button"
                        onClick={() => setSelectedSlug(node.slug)}
                        className={`rounded-lg border p-2.5 text-left transition ${
                          isSelected
                            ? "border-accent bg-accent/15 text-ink"
                            : "border-border bg-surface-muted/60 text-ink-muted hover:border-accent/50 hover:text-ink"
                        }`}
                      >
                        <div className="text-[10px] font-medium uppercase tracking-wider text-accent">
                          {node.domain_name}
                        </div>
                        <div className="mt-1 line-clamp-2 text-xs font-semibold text-ink">
                          {node.name}
                        </div>
                      </button>
                    );
                  })}
                </div>

                {activeNode && (
                  <div className="rounded-lg border border-border bg-surface p-3.5 text-xs space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-ink">{activeNode.name}</span>
                      <Badge tone="teal">{activeNode.review_status}</Badge>
                    </div>
                    <p className="text-ink-muted leading-relaxed">{activeNode.summary}</p>
                    <div className="flex flex-wrap gap-3 pt-1 font-mono text-[11px] text-ink-muted">
                      <span>prior b={activeNode.difficulty_prior.toFixed(1)}</span>
                      <span>
                        effort {activeNode.est_minutes_low}–{activeNode.est_minutes_high} min
                      </span>
                    </div>
                  </div>
                )}

                <div className="space-y-1 text-[11px] text-ink-muted">
                  <div className="font-medium text-ink">Sample Expert & Transfer Edges:</div>
                  <div className="flex flex-wrap gap-1.5">
                    {miniSubgraph.edges.slice(0, 4).map((edge, idx) => (
                      <Badge key={idx} tone={edge.kind === "transfer_link" ? "indigo" : "neutral"}>
                        {edge.from} -&gt; {edge.to} ({edge.kind})
                      </Badge>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </Card>
        </section>

        <section className="grid gap-4 md:grid-cols-2">
          <Card className="space-y-2">
            <div className="flex items-center gap-2 text-accent">
              <GraduationCap className="h-5 w-5" />
              <h2 className="text-sm font-semibold">Students & Self-Directed Learners</h2>
            </div>
            <p className="text-xs leading-relaxed text-ink-muted">
              Pinpoint fragile understanding hidden behind lucky guesses, separate true mastery from
              sparse evidence, and prioritize foundational prerequisites before advanced topics.
            </p>
          </Card>
          <Card className="space-y-2">
            <div className="flex items-center gap-2 text-accent">
              <Sparkles className="h-5 w-5" />
              <h2 className="text-sm font-semibold">Career Switchers & Working Engineers</h2>
            </div>
            <p className="text-xs leading-relaxed text-ink-muted">
              Benchmark current skills against 8 real engineering & AI roles, inspect uncertainty
              intervals around readiness, and focus limited weekly study hours via transparent
              heuristics.
            </p>
          </Card>
        </section>

        <section className="grid gap-4 sm:grid-cols-3">
          <Card className="space-y-2">
            <Activity className="h-5 w-5 text-accent" />
            <h2 className="text-sm font-semibold">No 1-Question Mastery</h2>
            <p className="text-xs leading-relaxed text-ink-muted">
              Epistemic uncertainty uses recency-weighted 95% Wilson intervals; a single correct
              response keeps uncertainty near 79% and blocks premature mastery labels.
            </p>
          </Card>
          <Card className="space-y-2">
            <Lock className="h-5 w-5 text-accent" />
            <h2 className="text-sm font-semibold">Explicit Edge Provenance</h2>
            <p className="text-xs leading-relaxed text-ink-muted">
              Curated prerequisite edges are never misrepresented as causal Bayesian networks;
              transfer links and reviewed PDF edges stay visually and schema-separated.
            </p>
          </Card>
          <Card className="space-y-2">
            <ShieldCheck className="h-5 w-5 text-accent" />
            <h2 className="text-sm font-semibold">Calibrated Fragility Detection</h2>
            <p className="text-xs leading-relaxed text-ink-muted">
              Combines confidence calibration, misconception distractors, and format/difficulty
              normalized latency—requiring corroborating evidence before downgrading mastery.
            </p>
          </Card>
        </section>

        <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-6 text-xs text-ink-muted">
          <span className="flex items-center gap-1.5">
            <Database className="h-3.5 w-3.5" />
            Curated Seed Universe: 9 domains, 70 concepts, 8 career roles
          </span>
          <span>Phase 3 Vertical Slice · Evidence-Driven Epistemic Engine</span>
        </footer>
      </main>
    </div>
  );
}
