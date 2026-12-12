import { NavLink } from "react-router-dom";
import {
  BrainCircuit,
  CalendarClock,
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

export const NAV_SECTIONS = [
  {
    heading: "Learn",
    items: [
      { to: "/overview", label: "Overview", icon: LayoutDashboard },
      { to: "/map", label: "Knowledge Map", icon: Network },
      { to: "/path", label: "Learning Path", icon: Route },
    ],
  },
  {
    heading: "Test & Practice",
    items: [
      { to: "/diagnose", label: "Diagnose", icon: Stethoscope },
      { to: "/lab", label: "Practice Lab", icon: Terminal },
      { to: "/revision", label: "Revision Center", icon: CalendarClock },
    ],
  },
  {
    heading: "Career & Proof",
    items: [
      { to: "/gaps", label: "Skill Gap Analyzer", icon: GitBranch },
      { to: "/passport", label: "Knowledge Passport", icon: ShieldCheck },
    ],
  },
  {
    heading: "AI & Research",
    items: [
      { to: "/assistant", label: "AI Assistant", icon: MessageSquareCode },
      { to: "/research", label: "ML Insights", icon: FlaskConical },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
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

        <nav className="flex-1 space-y-5 overflow-y-auto p-3">
          {NAV_SECTIONS.map((section) => (
            <div key={section.heading} className="space-y-1">
              <div className="px-3 text-[11px] font-semibold uppercase tracking-wider text-ink-muted/80">
                {section.heading}
              </div>
              {section.items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    onClick={onClose}
                    className={({ isActive }) =>
                      cn(
                        "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition",
                        isActive
                          ? "bg-accent/15 text-accent"
                          : "text-ink-muted hover:bg-surface-muted hover:text-ink"
                      )
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{item.label}</span>
                  </NavLink>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="border-t border-border p-3 text-xs text-ink-muted">
          <div className="font-medium text-ink">Evidence-First Tracking</div>
          <p className="mt-1 leading-relaxed">
            Skills remain unverified until confirmed through diagnostics or practical coding labs.
          </p>
        </div>
      </aside>
    </>
  );
}
