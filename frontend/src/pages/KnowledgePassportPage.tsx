import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Ban,
  CheckCircle2,
  Copy,
  ExternalLink,
  FileDown,
  Info,
  KeyRound,
  ShieldCheck,
} from "lucide-react";
import { api } from "../lib/api";
import { useAuth } from "../contexts/AuthContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";

export function KnowledgePassportPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [latestToken, setLatestToken] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const passportsQuery = useQuery({
    queryKey: ["passports", user?.id],
    queryFn: api.listPassports,
    enabled: Boolean(user),
  });

  const issueMutation = useMutation({
    mutationFn: () => api.issuePassport({ include_only_assessed: true, expires_days: 90 }),
    onSuccess: (data) => {
      if (data.share_token) setLatestToken(data.share_token);
      queryClient.invalidateQueries({ queryKey: ["passports"] });
    },
  });

  const revokeMutation = useMutation({
    mutationFn: api.revokePassport,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["passports"] });
    },
  });

  const handleDownloadPdf = async (passportId: string) => {
    const token = localStorage.getItem("lifeskill_token");
    const base = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";
    const res = await fetch(`${base}/passports/${encodeURIComponent(passportId)}/pdf`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `lifeskill-passport-${passportId}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!user) {
    return (
      <Card className="mx-auto max-w-xl space-y-4">
        <h1 className="text-xl font-bold">Sign In to Issue Your Cryptographic Knowledge Passport</h1>
        <p className="text-sm text-ink-muted">
          Signs your verified skill evidence dossier with SHA-256 + Ed25519 asymmetric keys and
          creates revocable PII-free verification links.
        </p>
        <Link to="/auth">
          <Button>Sign In / Register</Button>
        </Link>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
            <ShieldCheck className="h-6 w-6 text-accent" />
            Cryptographic Knowledge Passport
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            SHA-256 payload digest + Ed25519 digital signature with public read-only verification
            and instant link revocation.
          </p>
        </div>
        <Button onClick={() => issueMutation.mutate()} disabled={issueMutation.isPending}>
          <KeyRound className="h-4 w-4" />
          {issueMutation.isPending ? "Signing Passport..." : "Issue Signed Passport"}
        </Button>
      </div>

      <div className="flex items-start gap-2.5 rounded-xl border border-teal-500/30 bg-teal-500/10 p-3.5 text-xs">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
        <p className="text-ink-muted">
          Cryptographic integrity verifies payload integrity and LIFESKILL AI issuer authenticity—it
          does NOT constitute external accreditation or guaranteed employability. Public links
          expose zero PII or private assessment answers.
        </p>
      </div>

      {latestToken && (
        <Card className="space-y-2 border-accent/50 bg-accent/5 text-xs">
          <div className="flex items-center gap-2 font-semibold text-accent">
            <CheckCircle2 className="h-4 w-4" />
            Public Read-Only Verification Link Created
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <code className="rounded bg-surface px-2.5 py-1 font-mono text-ink">
              {window.location.origin}/verify/{latestToken}
            </code>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                navigator.clipboard?.writeText(`${window.location.origin}/verify/${latestToken}`);
                setCopied(true);
                setTimeout(() => setCopied(false), 1500);
              }}
            >
              <Copy className="h-3.5 w-3.5" />
              {copied ? "Copied" : "Copy Link"}
            </Button>
            <Link to={`/verify/${latestToken}`}>
              <Button size="sm" variant="secondary">
                <ExternalLink className="h-3.5 w-3.5" />
                Open Public Verify Page
              </Button>
            </Link>
          </div>
        </Card>
      )}

      {passportsQuery.isLoading ? (
        <Skeleton className="h-44 w-full" />
      ) : passportsQuery.data?.length === 0 ? (
        <Card className="text-sm text-ink-muted">
          No passports issued yet. Click &ldquo;Issue Signed Passport&rdquo; to snapshot and sign
          your current verified evidence profile.
        </Card>
      ) : (
        <div className="space-y-4">
          {passportsQuery.data?.map((kp) => (
            <Card key={kp.passport_id} className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold">
                      Passport {kp.passport_id.slice(0, 8)}...
                    </span>
                    <Badge tone={kp.revoked_at ? "rose" : "teal"}>
                      {kp.revoked_at ? "REVOKED" : "ACTIVE"}
                    </Badge>
                    <Badge tone="indigo">{kp.signature_alg}</Badge>
                  </div>
                  <div className="font-mono text-[11px] text-ink-muted">
                    Issued {kp.issued_at.slice(0, 19)} UTC · Key {kp.signing_key_id} · Model{" "}
                    {kp.model_version}
                  </div>
                </div>

                <div className="flex flex-wrap gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => handleDownloadPdf(kp.passport_id)}
                  >
                    <FileDown className="h-3.5 w-3.5" />
                    Export PDF
                  </Button>
                  {!kp.revoked_at && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => revokeMutation.mutate(kp.passport_id)}
                    >
                      <Ban className="h-3.5 w-3.5 text-rose-400" />
                      Revoke Instantly
                    </Button>
                  )}
                </div>
              </div>

              <div className="rounded bg-surface p-2.5 font-mono text-[11px] text-ink-muted break-all">
                SHA-256: {kp.payload_sha256}
              </div>

              <div className="flex flex-wrap gap-2 text-xs">
                <Badge tone="neutral">Claims: {kp.claims_count}</Badge>
                {Object.entries(kp.provenance_summary).map(([k, v]) => (
                  <Badge key={k} tone="neutral">
                    {k}: {v}
                  </Badge>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
