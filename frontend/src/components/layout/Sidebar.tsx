import { NavLink } from "react-router-dom";
import {
  BrainCircuit,
  CalendarClock,
  Compass,
  FlaskConical,
  GitBranch,
  LayoutDashboard,
  MessageSquareCode,
  Network,
  Route,
  Settings,
  ShieldCheck,
  Stethoscope,
  Terminal,
  X,
} from "lucide-react";
import { cn } from "../../lib/utils";
import { Badge } from "../ui/Badge";

export const NAV_ITEMS = [
  { to: "/overview", label: "Overview", icon: LayoutDashboard, phase: "P3" },
  { to: "/map", label: "Knowledge Map", icon: Network, phase: "P3" },
  { to: "/diagnose", label: "Diagnose", icon: Stethoscope, phase: "P3" },
  { to: "/onboarding", label: "Onboarding", icon: Compass, phase: "P3" },
  { to: "/gaps", label: "Skill Gap Analyzer", icon: GitBranch, phase: "P5" },
  { to: "/path", label: "Learning Path", icon: Route, phase: "P5" },
  { to: "/lab", label: "Practice Lab", icon: Terminal, phase: "P6" },
  { to: "/revision", label: "Revision Center", icon: CalendarClock, phase: "P6" },
  { to: "/passport", label: "Knowledge Passport", icon: ShieldCheck, phase: "P6" },
  { to: "/assistant", label: "AI Assistant", icon: MessageSquareCode, phase: "P7" },
  { to: "/research", label: "ML Research Center", icon: FlaskConical, phase: "P4" },
  { to: "/settings", label: "Settings", icon: Settings, phase: "P8" },
];

interface SidebarProps {
  open: boolean;
  onClose: () => void;
}

export function Sidebar({ open, onClose }: SidebarProps) {
  return (
    <>
      {open && (
        <div
          className="fixed inset-0 z-30 bg-slate-950/60 lg:hidden"
          onClick={onClose}
        />
      )}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-border bg-surface-card transition-transform lg:static lg:translate-x-0",
          open ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <div className="flex h-16 items-center justify-between border-b border-border px-4">
          <NavLink to="/" className="flex items-center gap-2.5 font-semibold tracking-tight">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent/15 text-accent">
              <BrainCircuit className="h-5 w-5" />
            </span>
            <span className="text-sm font-bold text-ink">LIFESKILL AI</span>
          </NavLink>
          <button
            onClick={onClose}
            className="rounded-md p-1 text-ink-muted hover:bg-surface-muted lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto p-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={onClose}
                className={({ isActive }) =>
                  cn(
                    "flex items-center justify-between rounded-lg px-3 py-2 text-sm font-medium transition",
                    isActive
                      ? "bg-accent/15 text-accent"
                      : "text-ink-muted hover:bg-surface-muted hover:text-ink"
                  )
                }
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </span>
                <Badge
                  tone={["P3", "P4", "P5", "P6", "P7", "P8"].includes(item.phase) ? "teal" : "neutral"}
                  className="text-[10px]"
                >
                  {item.phase}
                </Badge>
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-border p-3 text-xs text-ink-muted">
          <div className="font-medium text-ink">Epistemic Standard</div>
          <p className="mt-1 leading-relaxed">
            Mastery probability, epistemic uncertainty, and fragile risk are tracked separately.
          </p>
        </div>
      </aside>
    </>
  );
}
