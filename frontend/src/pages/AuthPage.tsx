import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertCircle, Shield } from "lucide-react";
import { useAuth } from "../contexts/AuthContext";
import { ApiError } from "../lib/api";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";

export function AuthPage() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const { login, register } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register(email, password, displayName);
      }
      navigate("/map");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication request failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-surface p-4">
      <Card className="w-full max-w-md space-y-6">
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-accent">
            <Shield className="h-5 w-5" />
            <span className="text-xs font-semibold uppercase tracking-wider">
              Tenant-Isolated Auth
            </span>
          </div>
          <h1 className="text-xl font-bold">
            {mode === "login" ? "Sign in to LIFESKILL AI" : "Create your learner profile"}
          </h1>
          <p className="text-xs text-ink-muted">
            Your assessments, uploaded PDFs, and mastery states are protected by service-layer
            checks and PostgreSQL RLS.
          </p>
        </div>

        {error && (
          <div className="flex items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-400">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "register" && (
            <label className="block space-y-1.5 text-xs font-medium">
              <span>Display Name</span>
              <input
                type="text"
                required
                minLength={2}
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                placeholder="Ada Lovelace"
              />
            </label>
          )}
          <label className="block space-y-1.5 text-xs font-medium">
            <span>Email</span>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
              placeholder="learner@example.com"
            />
          </label>
          <label className="block space-y-1.5 text-xs font-medium">
            <span>Password</span>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
              placeholder="Minimum 8 characters"
            />
          </label>
          <Button type="submit" className="w-full" disabled={submitting}>
            {submitting ? "Processing..." : mode === "login" ? "Sign In" : "Create Account"}
          </Button>
        </form>

        <div className="text-center text-xs text-ink-muted">
          {mode === "login" ? (
            <button
              type="button"
              onClick={() => setMode("register")}
              className="font-medium text-accent hover:underline"
            >
              Need an account? Register
            </button>
          ) : (
            <button
              type="button"
              onClick={() => setMode("login")}
              className="font-medium text-accent hover:underline"
            >
              Already registered? Sign in
            </button>
          )}
        </div>
      </Card>
    </div>
  );
}
