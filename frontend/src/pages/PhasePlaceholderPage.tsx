import { Layers } from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { Card } from "../components/ui/Card";

interface PlaceholderProps {
  title: string;
  phase: string;
  description: string;
}

export function PhasePlaceholderPage({ title, phase, description }: PlaceholderProps) {
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <Card className="space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-accent">
            <Layers className="h-5 w-5" />
            <span className="text-xs font-semibold uppercase tracking-wider">
              Phase-Gated Module
            </span>
          </div>
          <Badge tone="amber">Scheduled for {phase}</Badge>
        </div>
        <h1 className="text-xl font-bold">{title}</h1>
        <p className="text-sm leading-relaxed text-ink-muted">{description}</p>
        <div className="rounded-lg border border-border bg-surface-muted/60 p-3 text-xs text-ink-muted">
          Per strict Definition of Done, this module remains in <code className="font-mono">Planned</code>{" "}
          status in <code className="font-mono">FEATURE_STATUS.md</code> until its backend API,
          persistence, ML logic, and automated tests are implemented.
        </div>
      </Card>
    </div>
  );
}
