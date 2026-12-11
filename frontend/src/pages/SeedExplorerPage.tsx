import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Info, Network } from "lucide-react";
import { api } from "../lib/api";
import { Badge } from "../components/ui/Badge";
import { Card } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";

export function SeedExplorerPage() {
  const [selectedDomain, setSelectedDomain] = useState<string>("");

  const graphQuery = useQuery({
    queryKey: ["graph", selectedDomain],
    queryFn: () => api.getGraph(selectedDomain || undefined),
  });

  const rolesQuery = useQuery({
    queryKey: ["roles"],
    queryFn: () => api.getRoles(),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
            <Network className="h-6 w-6 text-accent" />
            Curated Seed Knowledge Universe
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Phase 2 live catalog inspection across 9 domains, 70 curated concepts, and 8 target
            career roles. Interactive React Flow DAG canvas ships in Phase 3.
          </p>
        </div>

        <select
          value={selectedDomain}
          onChange={(e) => setSelectedDomain(e.target.value)}
          aria-label="Filter by domain"
          className="rounded-lg border border-border bg-surface-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
        >
          <option value="">All Domains</option>
          {graphQuery.data?.domains.map((d) => (
            <option key={d.id} value={d.slug}>
              {d.name}
            </option>
          ))}
        </select>
      </div>

      {graphQuery.data && (
        <div className="flex items-start gap-2.5 rounded-xl border border-teal-500/30 bg-teal-500/10 p-3.5 text-xs text-ink">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
          <div className="space-y-1">
            <div className="font-semibold">Epistemic & Edge-Type Disclosure</div>
            <p className="text-ink-muted">{graphQuery.data.epistemic_disclosure}</p>
          </div>
        </div>
      )}

      {graphQuery.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <Skeleton key={idx} className="h-32 w-full" />
          ))}
        </div>
      ) : graphQuery.isError ? (
        <Card className="flex items-center gap-3 border-rose-500/30 text-sm text-rose-400">
          <AlertTriangle className="h-5 w-5 shrink-0" />
          <span>Failed to load knowledge graph from /api/v1/graph. Verify backend status.</span>
        </Card>
      ) : graphQuery.data?.concepts.length === 0 ? (
        <Card className="text-sm text-ink-muted">
          No concepts matched the selected filter.
        </Card>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <div className="text-xs text-ink-muted">Visible Concepts</div>
              <div className="mt-1 font-mono text-2xl font-bold">
                {graphQuery.data?.concepts.length}
              </div>
            </Card>
            <Card>
              <div className="text-xs text-ink-muted">Visible Edges</div>
              <div className="mt-1 font-mono text-2xl font-bold">
                {graphQuery.data?.edges.length}
              </div>
            </Card>
            <Card>
              <div className="text-xs text-ink-muted">Target Career Roles</div>
              <div className="mt-1 font-mono text-2xl font-bold">
                {rolesQuery.data?.length ?? "-"}
              </div>
            </Card>
            <Card>
              <div className="text-xs text-ink-muted">Prerequisite DAG Status</div>
              <div className="mt-1 flex items-center gap-1.5 text-sm font-semibold text-accent">
                <CheckCircle2 className="h-4 w-4" />
                {graphQuery.data?.dag_verified ? "Verified Acyclic" : "Unverified"}
              </div>
            </Card>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {graphQuery.data?.concepts.map((concept) => (
              <Card key={concept.id} className="flex flex-col justify-between space-y-3">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <Badge tone="indigo">{concept.domain_name}</Badge>
                    <Badge tone="teal">{concept.review_status}</Badge>
                  </div>
                  <h2 className="text-sm font-semibold text-ink">{concept.name}</h2>
                  <p className="text-xs leading-relaxed text-ink-muted">{concept.summary}</p>
                </div>
                <div className="flex items-center justify-between border-t border-border pt-2.5 text-[11px] text-ink-muted">
                  <span>
                    Est. {concept.est_minutes_low}–{concept.est_minutes_high} min
                  </span>
                  <span className="font-mono">prior b={concept.difficulty_prior.toFixed(1)}</span>
                </div>
              </Card>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
