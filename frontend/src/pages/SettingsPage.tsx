import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Lock,
  Save,
  Settings as SettingsIcon,
  ShieldOff,
  Trash2,
} from "lucide-react";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../contexts/AuthContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";

export function SettingsPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [displayName, setDisplayName] = useState("");
  const [targetRoleId, setTargetRoleId] = useState("");
  const [experienceLevel, setExperienceLevel] = useState("intermediate");
  const [weeklyMinutes, setWeeklyMinutes] = useState(300);
  const [targetDeadline, setTargetDeadline] = useState("");

  const [password, setPassword] = useState("");
  const [confirmPhrase, setConfirmPhrase] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const settingsQuery = useQuery({
    queryKey: ["settings-overview", user?.id],
    queryFn: api.getSettings,
    enabled: Boolean(user),
  });

  useEffect(() => {
    const data = settingsQuery.data;
    if (!data) return;
    setDisplayName(data.display_name);
    setTargetRoleId(data.goal.target_role_id ?? "");
    setExperienceLevel(data.goal.experience_level);
    setWeeklyMinutes(data.goal.weekly_minutes_budget);
    setTargetDeadline(data.goal.target_deadline ?? "");
  }, [settingsQuery.data]);

  const updateMutation = useMutation({
    mutationFn: () =>
      api.updateSettingsGoal({
        display_name: displayName.trim() || undefined,
        target_role_id: targetRoleId || null,
        experience_level: experienceLevel,
        weekly_minutes_budget: weeklyMinutes,
        target_deadline: targetDeadline || null,
      }),
    onSuccess: () => {
      setErrorMessage(null);
      setStatusMessage("Learning goal and profile preferences updated.");
      void queryClient.invalidateQueries({ queryKey: ["settings-overview"] });
      void queryClient.invalidateQueries({ queryKey: ["career-gaps"] });
      void queryClient.invalidateQueries({ queryKey: ["learning-path"] });
    },
    onError: (err) => {
      setStatusMessage(null);
      setErrorMessage(err instanceof ApiError ? err.message : "Could not update settings.");
    },
  });

  const revokeAllMutation = useMutation({
    mutationFn: api.revokeAllPassports,
    onSuccess: (res) => {
      setErrorMessage(null);
      setStatusMessage(res.message);
      void queryClient.invalidateQueries({ queryKey: ["settings-overview"] });
      void queryClient.invalidateQueries({ queryKey: ["passports"] });
    },
    onError: (err) => {
      setStatusMessage(null);
      setErrorMessage(err instanceof ApiError ? err.message : "Could not revoke links.");
    },
  });

  const exportMutation = useMutation({
    mutationFn: api.exportUserData,
    onSuccess: (archive) => {
      setErrorMessage(null);
      const blob = new Blob([JSON.stringify(archive, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `lifeskill-data-export-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      setStatusMessage("Exported full structured JSON data archive.");
    },
    onError: (err) => {
      setStatusMessage(null);
      setErrorMessage(err instanceof ApiError ? err.message : "Data export failed.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () =>
      api.deleteAccount({
        password,
        confirmation_phrase: confirmPhrase,
      }),
    onSuccess: () => {
      queryClient.clear();
      logout();
      navigate("/");
    },
    onError: (err) => {
      setStatusMessage(null);
      setErrorMessage(err instanceof ApiError ? err.message : "Account deletion failed.");
    },
  });

  if (!user) {
    return (
      <Card className="mx-auto max-w-lg space-y-4 text-center">
        <SettingsIcon className="mx-auto h-10 w-10 text-accent" />
        <h1 className="text-xl font-bold">Account &amp; Privacy Settings</h1>
        <p className="text-sm text-ink-muted">
          Sign in to manage learning goals, export your JSON evidence archive, revoke shared
          Knowledge Passports, or permanently delete your account.
        </p>
        <Link to="/auth" className="inline-block">
          <Button>Sign In / Create Account</Button>
        </Link>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
            <SettingsIcon className="h-6 w-6 text-accent" />
            Settings &amp; Privacy Controls
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Update learning goals, export your complete JSON archive, revoke public Knowledge
            Passports, or erase your account and uploaded files.
          </p>
        </div>
        {settingsQuery.data && <Badge tone="teal">{settingsQuery.data.email}</Badge>}
      </div>

      {statusMessage && (
        <div className="flex items-center gap-2 rounded-xl border border-teal-500/40 bg-teal-500/10 px-4 py-3 text-xs text-teal-300">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{statusMessage}</span>
        </div>
      )}
      {errorMessage && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-400">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{errorMessage}</span>
        </div>
      )}

      {settingsQuery.isLoading ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <Skeleton className="h-72 w-full" />
          <Skeleton className="h-72 w-full" />
        </div>
      ) : settingsQuery.isError || !settingsQuery.data ? (
        <Card className="text-sm text-rose-400">Failed to load Settings overview.</Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="space-y-4 lg:col-span-6">
            <h2 className="text-sm font-semibold">Profile &amp; Learning Goal Preferences</h2>

            <div className="space-y-3 text-xs">
              <div>
                <label className="mb-1 block font-medium text-ink-muted">Display Name</label>
                <input
                  aria-label="Display Name"
                  type="text"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink"
                />
              </div>

              <div>
                <label className="mb-1 block font-medium text-ink-muted">Target Career Role</label>
                <select
                  aria-label="Target Career Role"
                  value={targetRoleId}
                  onChange={(e) => setTargetRoleId(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink"
                >
                  <option value="">Select target role</option>
                  {settingsQuery.data.available_roles.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block font-medium text-ink-muted">Experience Level</label>
                  <select
                    aria-label="Experience Level"
                    value={experienceLevel}
                    onChange={(e) => setExperienceLevel(e.target.value)}
                    className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink"
                  >
                    <option value="beginner">Beginner</option>
                    <option value="intermediate">Intermediate</option>
                    <option value="advanced">Advanced</option>
                    <option value="career_switcher">Career Switcher</option>
                  </select>
                </div>

                <div>
                  <label className="mb-1 block font-medium text-ink-muted">
                    Weekly Budget ({weeklyMinutes} min/wk)
                  </label>
                  <input
                    aria-label="Weekly Study Budget Minutes"
                    type="number"
                    min={30}
                    max={4200}
                    value={weeklyMinutes}
                    onChange={(e) => setWeeklyMinutes(Number(e.target.value) || 300)}
                    className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block font-medium text-ink-muted">
                  Target Deadline (optional)
                </label>
                <input
                  aria-label="Target Deadline"
                  type="date"
                  value={targetDeadline}
                  onChange={(e) => setTargetDeadline(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink"
                />
              </div>

              <Button
                onClick={() => updateMutation.mutate()}
                disabled={updateMutation.isPending}
              >
                <Save className="h-4 w-4" />
                {updateMutation.isPending ? "Saving..." : "Save Preferences"}
              </Button>
            </div>
          </Card>

          <div className="space-y-6 lg:col-span-6">
            <Card className="space-y-4">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <Lock className="h-4 w-4 text-accent" />
                Data Ownership, JSON Export &amp; Link Revocation
              </div>
              <p className="text-xs text-ink-muted">{settingsQuery.data.privacy_disclosure}</p>

              <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                <div className="rounded-lg bg-surface p-2.5">
                  <div className="text-ink-muted">Evidence Logs</div>
                  <div className="font-mono text-base font-bold">
                    {settingsQuery.data.evidence_events_count}
                  </div>
                </div>
                <div className="rounded-lg bg-surface p-2.5">
                  <div className="text-ink-muted">Private PDFs</div>
                  <div className="font-mono text-base font-bold">
                    {settingsQuery.data.uploaded_documents_count}
                  </div>
                </div>
                <div className="rounded-lg bg-surface p-2.5">
                  <div className="text-ink-muted">Active Passports</div>
                  <div className="font-mono text-base font-bold">
                    {settingsQuery.data.active_passports_count}
                  </div>
                </div>
                <div className="rounded-lg bg-surface p-2.5">
                  <div className="text-ink-muted">Share Links</div>
                  <div className="font-mono text-base font-bold">
                    {settingsQuery.data.active_share_tokens_count}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap gap-2">
                <Button
                  variant="secondary"
                  onClick={() => exportMutation.mutate()}
                  disabled={exportMutation.isPending}
                >
                  <Download className="h-4 w-4" />
                  {exportMutation.isPending ? "Preparing JSON..." : "Export Full Data (JSON)"}
                </Button>
                <Button
                  variant="secondary"
                  onClick={() => revokeAllMutation.mutate()}
                  disabled={revokeAllMutation.isPending}
                >
                  <ShieldOff className="h-4 w-4" />
                  {revokeAllMutation.isPending ? "Revoking..." : "Revoke All Shared Links"}
                </Button>
              </div>
            </Card>

            <Card className="space-y-3 border-rose-500/30 bg-rose-500/5">
              <div className="flex items-center gap-2 text-sm font-semibold text-rose-400">
                <Trash2 className="h-4 w-4" />
                Permanent Account &amp; Data Deletion
              </div>
              <p className="text-xs text-ink-muted">
                This action is irreversible and removes all diagnostic history, goals, Knowledge
                Passports, and uploaded PDF binaries. Type{" "}
                <span className="font-mono font-semibold text-ink">DELETE MY ACCOUNT</span> and
                enter your password to confirm.
              </p>

              <div className="grid gap-2 sm:grid-cols-2">
                <input
                  aria-label="Current Password"
                  type="password"
                  placeholder="Current password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="rounded-lg border border-border bg-surface px-3 py-2 text-xs text-ink"
                />
                <input
                  aria-label="Confirmation Phrase"
                  type="text"
                  placeholder="DELETE MY ACCOUNT"
                  value={confirmPhrase}
                  onChange={(e) => setConfirmPhrase(e.target.value)}
                  className="rounded-lg border border-border bg-surface px-3 py-2 text-xs text-ink"
                />
              </div>

              <Button
                variant="secondary"
                disabled={
                  deleteMutation.isPending ||
                  confirmPhrase.trim() !== "DELETE MY ACCOUNT" ||
                  password.length === 0
                }
                onClick={() => deleteMutation.mutate()}
              >
                <Trash2 className="h-4 w-4 text-rose-400" />
                {deleteMutation.isPending ? "Deleting Account..." : "Permanently Delete Account"}
              </Button>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
