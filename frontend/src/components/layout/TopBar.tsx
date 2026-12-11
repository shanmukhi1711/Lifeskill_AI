import { Link } from "react-router-dom";
import { LogIn, LogOut, Menu, Moon, Sun, User } from "lucide-react";
import { useAuth } from "../../contexts/AuthContext";
import { useTheme } from "../../contexts/ThemeContext";
import { Button } from "../ui/Button";

export function TopBar({ onMenuClick }: { onMenuClick: () => void }) {
  const { theme, toggleTheme } = useTheme();
  const { user, logout } = useAuth();

  return (
    <header className="flex h-16 items-center justify-between border-b border-border bg-surface-card px-4 lg:px-6">
      <div className="flex items-center gap-3">
        <button
          onClick={onMenuClick}
          className="rounded-lg p-2 text-ink-muted hover:bg-surface-muted lg:hidden"
          aria-label="Open navigation"
        >
          <Menu className="h-5 w-5" />
        </button>
        <div className="hidden text-xs font-medium text-ink-muted sm:block">
          Cross-Domain Personal Knowledge Intelligence System
        </div>
      </div>

      <div className="flex items-center gap-2">
        <Button
          variant="ghost"
          size="sm"
          onClick={toggleTheme}
          aria-label="Toggle color theme"
        >
          {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          <span className="hidden sm:inline">{theme === "dark" ? "Light" : "Dark"}</span>
        </Button>

        {user ? (
          <div className="flex items-center gap-2">
            <span className="hidden items-center gap-1.5 rounded-lg border border-border px-2.5 py-1 text-xs text-ink sm:inline-flex">
              <User className="h-3.5 w-3.5 text-accent" />
              {user.display_name}
            </span>
            <Button variant="outline" size="sm" onClick={logout}>
              <LogOut className="h-3.5 w-3.5" />
              <span>Sign out</span>
            </Button>
          </div>
        ) : (
          <Link to="/auth">
            <Button variant="primary" size="sm">
              <LogIn className="h-3.5 w-3.5" />
              <span>Sign in</span>
            </Button>
          </Link>
        )}
      </div>
    </header>
  );
}
