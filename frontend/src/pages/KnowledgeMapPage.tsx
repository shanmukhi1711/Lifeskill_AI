import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import ReactFlow, {
  Background,
  Controls,
  Edge,
  MarkerType,
  MiniMap,
  Node,
  Position,
} from "reactflow";
import "reactflow/dist/style.css";
import {
  AlertTriangle,
  ArrowRight,
  Check,
  ChevronDown,
  ChevronUp,
  FileUp,
  Info,
  Network,
  Stethoscope,
  Trash2,
  X,
} from "lucide-react";
import { api, ApiError, ConceptOut } from "../lib/api";
import { getPlainStatus } from "../lib/status";
import { useAuth } from "../contexts/AuthContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";

const STATE_COLOR: Record<string, { border: string; badge: "teal" | "amber" | "rose" | "indigo" | "neutral" }> = {
  "Verified Mastery": { border: "#14b8a6", badge: "teal" },
  "Practically Validated": { border: "#10b981", badge: "teal" },
  "Partial Understanding": { border: "#6366f1", badge: "indigo" },
  "Fragile Mastery (High Risk)": { border: "#f43f5e", badge: "rose" },
  "At-Risk / Decaying": { border: "#f59e0b", badge: "amber" },
  "Uncertain / Unassessed": { border: "#64748b", badge: "neutral" },
};

export function KnowledgeMapPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [domainFilter, setDomainFilter] = useState<string>("");
  const [stateFilter, setStateFilter] = useState<string>("");
  const [edgeFilter, setEdgeFilter] = useState<string>("");
  const [selectedConceptId, setSelectedConceptId] = useState<string | null>(null);
  const [showPdfPanel, setShowPdfPanel] = useState<boolean>(false);
  const [showModelDetails, setShowModelDetails] = useState<boolean>(false);
  const [pdfError, setPdfError] = useState<string | null>(null);

  const graphQuery = useQuery({
    queryKey: ["graph", domainFilter, user?.id ?? "anon"],
    queryFn: () => api.getGraph(domainFilter || undefined),
  });

  const pdfQueueQuery = useQuery({
    queryKey: ["pdf-queue", user?.id],
    queryFn: api.listPdfQueue,
    enabled: Boolean(user),
  });

  const uploadPdfMutation = useMutation({
    mutationFn: (file: File) => api.uploadPdf(file),
    onSuccess: () => {
      setPdfError(null);
      setShowPdfPanel(true);
      void queryClient.invalidateQueries({ queryKey: ["pdf-queue"] });
    },
    onError: (err) => {
      setPdfError(err instanceof ApiError ? err.message : "Failed to upload PDF.");
    },
  });

  const reviewEdgeMutation = useMutation({
    mutationFn: (vars: {
      edgeId: string;
      action: "accept" | "edit" | "reject";
      edgeKind?: "expert_prerequisite" | "transfer_link" | "statistical_dependency";
    }) =>
      api.reviewPdfEdge(vars.edgeId, {
        action: vars.action,
        edge_kind: vars.edgeKind,
      }),
    onSuccess: () => {
      setPdfError(null);
      void queryClient.invalidateQueries({ queryKey: ["pdf-queue"] });
      void queryClient.invalidateQueries({ queryKey: ["graph"] });
    },
    onError: (err) => {
      setPdfError(err instanceof ApiError ? err.message : "Could not review edge.");
    },
  });

  const reviewConceptMutation = useMutation({
    mutationFn: (vars: { conceptId: string; action: "accept" | "reject" }) =>
      api.reviewPdfConcept(vars.conceptId, { action: vars.action }),
    onSuccess: () => {
      setPdfError(null);
      void queryClient.invalidateQueries({ queryKey: ["pdf-queue"] });
      void queryClient.invalidateQueries({ queryKey: ["graph"] });
    },
  });

  const detailQuery = useQuery({
    queryKey: ["concept-detail", selectedConceptId, user?.id ?? "anon"],
    queryFn: () => api.getConceptDetail(selectedConceptId!),
    enabled: Boolean(selectedConceptId),
  });

  const rootCauseQuery = useQuery({
    queryKey: ["root-cause", selectedConceptId, user?.id],
    queryFn: () => api.getRootCause(selectedConceptId!),
    enabled: Boolean(user && selectedConceptId),
  });

  const { nodes, edges } = useMemo(() => {
    if (!graphQuery.data) return { nodes: [] as Node[], edges: [] as Edge[] };

    const stateByConcept = new Map(
      graphQuery.data.learner_states.map((s) => [s.concept_id, s])
    );

    const filteredConcepts = graphQuery.data.concepts.filter((c) => {
      if (!stateFilter) return true;
      const st = stateByConcept.get(c.id)?.knowledge_state ?? "Uncertain / Unassessed";
      return st === stateFilter;
    });

    const visibleIds = new Set(filteredConcepts.map((c) => c.id));
    const domainOrder = new Map(
      graphQuery.data.domains.map((d, idx) => [d.id, idx])
    );

    // Deterministic domain-column DAG layout
    const perDomainRowCount = new Map<string, number>();
    const rfNodes: Node[] = filteredConcepts.map((concept: ConceptOut) => {
      const col = domainOrder.get(concept.domain_id) ?? 0;
      const row = perDomainRowCount.get(concept.domain_id) ?? 0;
      perDomainRowCount.set(concept.domain_id, row + 1);

      const st = stateByConcept.get(concept.id);
      const stateName = st?.knowledge_state ?? "Uncertain / Unassessed";
      const colors = STATE_COLOR[stateName] ?? STATE_COLOR["Uncertain / Unassessed"];
      const plainMeta = getPlainStatus(stateName, st?.epistemic_uncertainty);
      const readinessPct = st ? Math.round(st.mastery_prob * 100) : 0;

      return {
        id: concept.id,
        position: { x: col * 260, y: row * 125 },
        sourcePosition: Position.Right,
        targetPosition: Position.Left,
        data: {
          label: (
            <div className="text-left">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                {concept.domain_name}
              </div>
              <div className="mt-0.5 text-xs font-semibold leading-snug text-slate-100">
                {concept.name}
              </div>
              <div className="mt-1.5 flex items-center justify-between text-[10px] text-slate-300">
                <span>{plainMeta.label}</span>
                {st && <span className="font-mono">{readinessPct}%</span>}
              </div>
            </div>
          ),
        },
        style: {
          width: 220,
          borderRadius: 10,
          padding: 10,
          background: "#0f172a",
          border: `2px solid ${
            selectedConceptId === concept.id ? "#38bdf8" : colors.border
          }`,
          color: "#f1f5f9",
          cursor: "pointer",
        },
      };
    });

    const rfEdges: Edge[] = graphQuery.data.edges
      .filter((e) => visibleIds.has(e.source_concept_id) && visibleIds.has(e.target_concept_id))
      .filter((e) => !edgeFilter || e.edge_kind === edgeFilter)
      .map((e) => {
        const isTransfer = e.edge_kind === "transfer_link";
        const isPdf = e.edge_kind === "pdf_candidate" || e.source_document_id != null;
        return {
          id: e.id,
          source: e.source_concept_id,
          target: e.target_concept_id,
          animated: isTransfer,
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: isPdf ? "#f59e0b" : isTransfer ? "#818cf8" : "#14b8a6",
          },
          style: {
            stroke: isPdf ? "#f59e0b" : isTransfer ? "#818cf8" : "#14b8a6",
            strokeWidth: isPdf ? 2 : 1.5,
            strokeDasharray: isTransfer ? "5 5" : isPdf ? "2 3" : undefined,
          },
          label: isPdf ? "pdf_reviewed" : isTransfer ? "transfer" : undefined,
        };
      });

    return { nodes: rfNodes, edges: rfEdges };
  }, [graphQuery.data, stateFilter, edgeFilter, selectedConceptId]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
            <Network className="h-6 w-6 text-accent" />
            Interactive Knowledge Map (DAG)
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Click any concept node to inspect mastery P(L), epistemic uncertainty, prerequisites,
            downstream unlocks, and evidence history.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <select
            value={domainFilter}
            onChange={(e) => setDomainFilter(e.target.value)}
            aria-label="Filter by domain"
            className="rounded-lg border border-border bg-surface-card px-3 py-2 text-xs text-ink"
          >
            <option value="">All 9 Domains</option>
            {graphQuery.data?.domains.map((d) => (
              <option key={d.id} value={d.slug}>
                {d.name}
              </option>
            ))}
          </select>

          <select
            value={stateFilter}
            onChange={(e) => setStateFilter(e.target.value)}
            aria-label="Filter by knowledge state"
            className="rounded-lg border border-border bg-surface-card px-3 py-2 text-xs text-ink"
          >
            <option value="">All Knowledge States</option>
            {Object.keys(STATE_COLOR).map((st) => (
              <option key={st} value={st}>
                {st}
              </option>
            ))}
          </select>

          <select
            value={edgeFilter}
            onChange={(e) => setEdgeFilter(e.target.value)}
            aria-label="Filter by edge origin"
            className="rounded-lg border border-border bg-surface-card px-3 py-2 text-xs text-ink"
          >
            <option value="">All Edge Types</option>
            <option value="expert_prerequisite">Expert Prerequisite (Solid Teal)</option>
            <option value="transfer_link">Cross-Domain Transfer (Dashed Indigo)</option>
            <option value="pdf_candidate">PDF Extracted (Amber)</option>
          </select>

          {user && (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setShowPdfPanel((v) => !v)}
            >
              <FileUp className="h-3.5 w-3.5" />
              Private PDF Review ({pdfQueueQuery.data?.extracted_edges.filter((e) => e.review_status === "pending_review").length ?? 0})
            </Button>
          )}
        </div>
      </div>

      {user && showPdfPanel && (
        <Card className="space-y-4 border-amber-500/30">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-bold text-ink">
                Private PDF-to-KG Extraction &amp; Human Review Queue
              </h2>
              <p className="text-xs text-ink-muted">
                {pdfQueueQuery.data?.governance_disclosure ??
                  "Uploaded PDFs are strictly private. Extracted candidates require explicit Accept, Edit, or Reject before joining your active Knowledge Map."}
              </p>
            </div>
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-border bg-surface px-3 py-1.5 text-xs font-medium text-ink hover:bg-surface-muted">
              <FileUp className="h-3.5 w-3.5 text-accent" />
              <span>{uploadPdfMutation.isPending ? "Extracting..." : "Upload PDF Notes"}</span>
              <input
                type="file"
                accept=".pdf,application/pdf"
                className="hidden"
                disabled={uploadPdfMutation.isPending}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) uploadPdfMutation.mutate(file);
                  e.target.value = "";
                }}
              />
            </label>
          </div>

          {pdfError && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-2.5 text-xs text-rose-400">
              {pdfError}
            </div>
          )}

          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-2">
              <div className="text-xs font-semibold text-ink">
                Extracted Edge Candidates ({pdfQueueQuery.data?.extracted_edges.length ?? 0})
              </div>
              {!pdfQueueQuery.data || pdfQueueQuery.data.extracted_edges.length === 0 ? (
                <p className="text-xs text-ink-muted">
                  No PDF prerequisite edge candidates yet. Upload study notes (with &quot;X requires Y&quot; phrasing) to populate review candidates.
                </p>
              ) : (
                <div className="max-h-60 space-y-2 overflow-y-auto pr-1">
                  {pdfQueueQuery.data.extracted_edges.map((edge) => (
                    <div
                      key={edge.edge_id}
                      className="rounded-lg border border-border bg-surface p-2.5 text-xs space-y-1.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-ink">
                          {edge.source_concept_name} &rarr; {edge.target_concept_name}
                        </span>
                        <Badge
                          tone={
                            edge.review_status === "pending_review"
                              ? "amber"
                              : edge.review_status === "rejected"
                              ? "rose"
                              : "teal"
                          }
                        >
                          {edge.review_status}
                        </Badge>
                      </div>
                      <div className="text-[11px] text-ink-muted">
                        Source: {edge.document_filename ?? "PDF"}, p. {edge.source_page ?? "?"} ·
                        Conf {Math.round((edge.extraction_confidence ?? 0) * 100)}%
                      </div>
                      {edge.source_quote && (
                        <p className="italic text-[11px] text-ink-muted">&ldquo;{edge.source_quote}&rdquo;</p>
                      )}
                      {edge.review_status === "pending_review" && (
                        <div className="flex flex-wrap gap-1.5 pt-1">
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() =>
                              reviewEdgeMutation.mutate({
                                edgeId: edge.edge_id,
                                action: "accept",
                                edgeKind: "expert_prerequisite",
                              })
                            }
                          >
                            <Check className="h-3 w-3" />
                            Accept Prerequisite
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() =>
                              reviewEdgeMutation.mutate({
                                edgeId: edge.edge_id,
                                action: "edit",
                                edgeKind: "transfer_link",
                              })
                            }
                          >
                            Edit as Transfer Link
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() =>
                              reviewEdgeMutation.mutate({
                                edgeId: edge.edge_id,
                                action: "reject",
                              })
                            }
                          >
                            <Trash2 className="h-3 w-3" />
                            Reject
                          </Button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="space-y-2">
              <div className="text-xs font-semibold text-ink">
                Extracted Concepts &amp; Private PDFs ({pdfQueueQuery.data?.documents.length ?? 0} files)
              </div>
              {!pdfQueueQuery.data || pdfQueueQuery.data.extracted_concepts.length === 0 ? (
                <p className="text-xs text-ink-muted">
                  No new concept candidates extracted yet.
                </p>
              ) : (
                <div className="max-h-60 space-y-2 overflow-y-auto pr-1">
                  {pdfQueueQuery.data.extracted_concepts.map((c) => (
                    <div
                      key={c.concept_id}
                      className="rounded-lg border border-border bg-surface p-2.5 text-xs space-y-1.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-ink">{c.name}</span>
                        <Badge tone={c.review_status === "pending_review" ? "amber" : "teal"}>
                          {c.review_status}
                        </Badge>
                      </div>
                      <p className="text-[11px] text-ink-muted">
                        {c.summary} (p. {c.source_page_start ?? 1})
                      </p>
                      {c.review_status === "pending_review" && (
                        <div className="flex gap-1.5">
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() =>
                              reviewConceptMutation.mutate({
                                conceptId: c.concept_id,
                                action: "accept",
                              })
                            }
                          >
                            Accept Concept
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() =>
                              reviewConceptMutation.mutate({
                                conceptId: c.concept_id,
                                action: "reject",
                              })
                            }
                          >
                            Reject
                          </Button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </Card>
      )}

      {graphQuery.data && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-teal-500/30 bg-teal-500/10 px-3.5 py-2.5 text-xs">
          <div className="flex items-center gap-2">
            <Info className="h-4 w-4 shrink-0 text-accent" />
            <span className="text-ink-muted">{graphQuery.data.epistemic_disclosure}</span>
          </div>
          <div className="flex items-center gap-2">
            <Badge tone="teal">Expert Edge</Badge>
            <Badge tone="indigo">Transfer Link</Badge>
            <Badge tone="amber">PDF Reviewed</Badge>
          </div>
        </div>
      )}

      {graphQuery.isLoading ? (
        <Skeleton className="h-[540px] w-full" />
      ) : graphQuery.isError ? (
        <Card className="flex items-center gap-2 text-sm text-rose-400">
          <AlertTriangle className="h-5 w-5" />
          <span>Failed to load Knowledge Map from /api/v1/graph.</span>
        </Card>
      ) : nodes.length === 0 ? (
        <Card className="text-sm text-ink-muted">
          No concepts match the active domain/state filters.
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-12">
          <div
            className={`h-[580px] overflow-hidden rounded-xl border border-border bg-slate-950 ${
              selectedConceptId ? "lg:col-span-8" : "lg:col-span-12"
            }`}
          >
            <ReactFlow
              nodes={nodes}
              edges={edges}
              fitView
              onNodeClick={(_, node) => setSelectedConceptId(node.id)}
            >
              <Background color="#1e293b" gap={20} />
              <Controls />
              <MiniMap
                nodeColor="#14b8a6"
                maskColor="rgba(15, 23, 42, 0.7)"
                style={{ background: "#0f172a" }}
              />
            </ReactFlow>
          </div>

          {selectedConceptId && (
            <Card className="h-[580px] overflow-y-auto space-y-4 lg:col-span-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-accent">
                    Node Inspection Drawer
                  </div>
                  <h2 className="mt-0.5 text-lg font-bold">
                    {detailQuery.data?.name ?? "Loading concept..."}
                  </h2>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedConceptId(null)}
                  className="rounded-md p-1 text-ink-muted hover:bg-surface-muted"
                  aria-label="Close inspector"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              {detailQuery.isLoading ? (
                <div className="space-y-3">
                  <Skeleton className="h-20 w-full" />
                  <Skeleton className="h-24 w-full" />
                </div>
              ) : detailQuery.isError || !detailQuery.data ? (
                <p className="text-xs text-rose-400">Could not load concept details.</p>
              ) : (
                <>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge tone="indigo">{detailQuery.data.domain_name}</Badge>
                    <Badge
                      tone={
                        getPlainStatus(
                          detailQuery.data.knowledge_state,
                          detailQuery.data.epistemic_uncertainty
                        ).tone
                      }
                    >
                      {
                        getPlainStatus(
                          detailQuery.data.knowledge_state,
                          detailQuery.data.epistemic_uncertainty
                        ).label
                      }
                    </Badge>
                    <Badge tone="teal">{detailQuery.data.review_status}</Badge>
                  </div>

                  <p className="text-xs leading-relaxed text-ink-muted">
                    {detailQuery.data.summary}
                  </p>

                  <div className="space-y-2 rounded-lg bg-surface-muted p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-ink">Readiness Estimate</span>
                      <span className="font-mono font-bold text-ink">
                        {Math.round(detailQuery.data.mastery_prob * 100)}%
                      </span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-surface">
                      <div
                        className="h-full bg-accent transition-all"
                        style={{ width: `${Math.round(detailQuery.data.mastery_prob * 100)}%` }}
                      />
                    </div>
                    <button
                      type="button"
                      onClick={() => setShowModelDetails((v) => !v)}
                      className="flex items-center gap-1 pt-1 text-[11px] font-medium text-accent hover:underline"
                    >
                      {showModelDetails ? (
                        <ChevronUp className="h-3.5 w-3.5" />
                      ) : (
                        <ChevronDown className="h-3.5 w-3.5" />
                      )}
                      Model Evidence &amp; Details
                    </button>
                    {showModelDetails && (
                      <div className="grid grid-cols-2 gap-2 border-t border-border pt-2">
                        <div>
                          <div className="text-ink-muted">Mastery P(L)</div>
                          <div className="font-mono font-bold">
                            {Math.round(detailQuery.data.mastery_prob * 100)}%
                          </div>
                        </div>
                        <div>
                          <div className="text-ink-muted">Epistemic Unc.</div>
                          <div className="font-mono font-bold">
                            {Math.round(detailQuery.data.epistemic_uncertainty * 100)}%
                          </div>
                        </div>
                        <div>
                          <div className="text-ink-muted">95% Wilson CI</div>
                          <div className="font-mono font-semibold">
                            [{detailQuery.data.ci_lower.toFixed(2)},{" "}
                            {detailQuery.data.ci_upper.toFixed(2)}]
                          </div>
                        </div>
                        <div>
                          <div className="text-ink-muted">Fragile Risk</div>
                          <div className="font-mono font-semibold">
                            {Math.round(detailQuery.data.fragile_risk_score * 100)}% (n=
                            {detailQuery.data.corroborated_fragile_count})
                          </div>
                        </div>
                      </div>
                    )}
                  </div>

                  {user && (
                    <Link to={`/diagnose?concept=${detailQuery.data.concept_id}`}>
                      <Button size="sm" className="w-full">
                        <Stethoscope className="h-3.5 w-3.5" />
                        Diagnose This Concept
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Button>
                    </Link>
                  )}

                  {user && rootCauseQuery.data && rootCauseQuery.data.hypotheses.length > 0 && (
                    <div className="space-y-2 rounded-lg border border-amber-500/30 bg-amber-500/5 p-3">
                      <div className="text-[11px] font-semibold uppercase tracking-wider text-amber-400">
                        Root-Cause Hypotheses (Not Confirmed Facts)
                      </div>
                      <p className="text-[11px] text-ink-muted">
                        {rootCauseQuery.data.epistemic_disclosure}
                      </p>
                      <div className="space-y-2">
                        {rootCauseQuery.data.hypotheses.map((h) => (
                          <div
                            key={h.hypothesis_id}
                            className="rounded-md border border-border bg-surface p-2 text-xs space-y-1.5"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold text-ink">
                                #{h.rank_order} {h.candidate_ancestor_name}
                              </span>
                              <Badge tone={h.status === "supported_by_probe" ? "rose" : h.status === "refuted_by_probe" ? "teal" : "amber"}>
                                {Math.round(h.posterior_score * 100)}% · {h.status}
                              </Badge>
                            </div>
                            <div className="text-[11px] text-ink-muted">{h.rationale}</div>
                            <Link to={`/diagnose?probeHypothesis=${h.hypothesis_id}`}>
                              <Button variant="outline" size="sm" className="w-full">
                                Challenge via 2-Question Probe
                              </Button>
                            </Link>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="space-y-1.5">
                    <div className="text-xs font-semibold">
                      Upstream Prerequisites ({detailQuery.data.upstream_prerequisites.length})
                    </div>
                    {detailQuery.data.upstream_prerequisites.length === 0 ? (
                      <div className="text-xs text-ink-muted">Root foundation concept.</div>
                    ) : (
                      <div className="space-y-1">
                        {detailQuery.data.upstream_prerequisites.map((up) => (
                          <button
                            key={up.concept_id}
                            type="button"
                            onClick={() => setSelectedConceptId(up.concept_id)}
                            className="flex w-full items-center justify-between rounded-md border border-border bg-surface px-2.5 py-1.5 text-left text-xs hover:border-accent"
                          >
                            <span className="truncate font-medium">{up.name}</span>
                            <span className="ml-2 shrink-0 font-mono text-[10px] text-ink-muted">
                              {Math.round(up.mastery_prob * 100)}% · {up.edge_kind}
                            </span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="space-y-1.5">
                    <div className="text-xs font-semibold">
                      Downstream Impact ({detailQuery.data.downstream_impacts.length})
                    </div>
                    {detailQuery.data.downstream_impacts.length === 0 ? (
                      <div className="text-xs text-ink-muted">Leaf specialization concept.</div>
                    ) : (
                      <div className="space-y-1">
                        {detailQuery.data.downstream_impacts.map((down) => (
                          <button
                            key={down.concept_id}
                            type="button"
                            onClick={() => setSelectedConceptId(down.concept_id)}
                            className="flex w-full items-center justify-between rounded-md border border-border bg-surface px-2.5 py-1.5 text-left text-xs hover:border-accent"
                          >
                            <span className="truncate font-medium">{down.name}</span>
                            <span className="ml-2 shrink-0 font-mono text-[10px] text-ink-muted">
                              {down.edge_kind}
                            </span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="space-y-1.5">
                    <div className="text-xs font-semibold">
                      Evidence History ({detailQuery.data.evidence_history.length})
                    </div>
                    {detailQuery.data.evidence_history.length === 0 ? (
                      <div className="text-xs text-ink-muted">
                        No recorded diagnostic attempts for this concept yet.
                      </div>
                    ) : (
                      <div className="space-y-1.5">
                        {detailQuery.data.evidence_history.map((ev) => (
                          <div
                            key={ev.event_id}
                            className="rounded-md border border-border bg-surface p-2 text-[11px]"
                          >
                            <div className="flex justify-between font-medium">
                              <span>
                                {ev.item_format.toUpperCase()} ·{" "}
                                {ev.is_correct ? "Correct" : "Incorrect"}
                              </span>
                              <span className="font-mono">
                                conf {Math.round(ev.self_confidence * 100)}% ·{" "}
                                {(ev.response_latency_ms / 1000).toFixed(1)}s
                              </span>
                            </div>
                            {ev.selected_distractor_tag && (
                              <div className="mt-0.5 text-amber-400">
                                Misconception signal: {ev.selected_distractor_tag}
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </>
              )}
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
