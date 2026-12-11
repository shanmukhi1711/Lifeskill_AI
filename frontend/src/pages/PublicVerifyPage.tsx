import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Ban, CheckCircle2, Info, ShieldCheck } from "lucide-react";
import { api } from "../lib/api";
import { Badge } from "../components/ui/Badge";
import { Card } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";

export function PublicVerifyPage() {
  const { token } = useParams<{ token: string }>();

  const verifyQuery = useQuery({
    queryKey: ["public-verify", token],
    queryFn: () => api.verifyPublicPassport(token!),
    enabled: Boolean(token),
    retry: false,
  });

  return (
    <div className="min-h-screen bg-surface px-4 py-10 text-ink">
      <div className="mx-auto max-w-4xl space-y-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 font-bold">
            <ShieldCheck className="h-6 w-6 text-accent" />
            <span>LIFESKILL AI — Public Passport Verification</span>
          </div>
          <Badge tone="neutral">PII-Free Read-Only View</Badge>
        </div>

        {verifyQuery.isLoading ? (
          <Skeleton className="h-64 w-full" />
        ) : verifyQuery.isError || !verifyQuery.data ? (
          <Card className="flex items-center gap-3 border-rose-500/40 text-sm text-rose-400">
            <AlertTriangle className="h-5 w-5 shrink-0" />
            <span>Verification token not found or invalid.</span>
          </Card>
        ) : (
          <>
            <Card className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  {verifyQuery.data.verification_status === "VERIFIED" ? (
                    <CheckCircle2 className="h-6 w-6 text-accent" />
                  ) : (
                    <Ban className="h-6 w-6 text-rose-400" />
                  )}
                  <div>
                    <h1 className="text-lg font-bold">
                      Status: {verifyQuery.data.verification_status}
                    </h1>
                    <div className="font-mono text-xs text-ink-muted">
                      Subject: {verifyQuery.data.subject_pseudonym} · Model{" "}
                      {verifyQuery.data.model_version}
                    </div>
                  </div>
                </div>
                <div className="flex gap-2">
                  <Badge tone={verifyQuery.data.sha256_verified ? "teal" : "rose"}>
                    SHA-256 {verifyQuery.data.sha256_verified ? "Valid" : "Mismatch"}
                  </Badge>
                  <Badge tone={verifyQuery.data.signature_valid ? "teal" : "rose"}>
                    {verifyQuery.data.signature_alg}{" "}
                    {verifyQuery.data.signature_valid ? "Valid" : "Invalid"}
                  </Badge>
                </div>
              </div>

              <div className="rounded-lg bg-surface p-3 font-mono text-[11px] text-ink-muted break-all">
                <div>Payload SHA-256: {verifyQuery.data.payload_sha256}</div>
                <div>Signing Key ID: {verifyQuery.data.signing_key_id}</div>
                <div>Issued At: {verifyQuery.data.issued_at}</div>
              </div>

              <div className="flex items-start gap-2 rounded-lg border border-teal-500/30 bg-teal-500/10 p-3 text-xs text-ink-muted">
                <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
                <span>{verifyQuery.data.accreditation_disclosure}</span>
              </div>
            </Card>

            <Card className="space-y-3">
              <h2 className="text-sm font-semibold">
                Verified Evidence Claims ({verifyQuery.data.claims.length})
              </h2>
              <div className="space-y-2">
                {verifyQuery.data.claims.map((c, idx) => (
                  <div
                    key={idx}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface p-3 text-xs"
                  >
                    <div>
                      <div className="font-semibold text-ink">{c.concept_name}</div>
                      <div className="text-ink-muted">
                        {c.domain_name} · Provenance: {c.evidence_provenance.join(", ")}
                      </div>
                    </div>
                    <div className="flex items-center gap-2 font-mono">
                      <span>
                        P(L) {Math.round(c.mastery_prob * 100)}% [CI {c.ci_lower.toFixed(2)}–
                        {c.ci_upper.toFixed(2)}]
                      </span>
                      <Badge tone="teal">{c.knowledge_state}</Badge>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          </>
        )}
      </div>
    </div>
  );
}
