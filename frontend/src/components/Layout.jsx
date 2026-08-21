import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Grape, Boxes, Sprout, Sparkles, LogOut, Plus } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useMillesime } from "@/context/MillesimeContext";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";

const NAV = [
  { to: "/cuves", label: "Cuves", icon: Boxes, testid: "nav-cuves" },
  { to: "/vignoble", label: "Vignoble", icon: Sprout, testid: "nav-vignoble" },
  { to: "/assistant", label: "Assistant", icon: Sparkles, testid: "nav-assistant" },
];

const MillesimeSelect = () => {
  const { millesime, setMillesime, options, addOption } = useMillesime();
  const [adding, setAdding] = useState(false);
  const next = Math.max(...options) + 1;

  if (adding) {
    return (
      <button
        data-testid="millesime-add-confirm"
        onClick={() => { addOption(next); setMillesime(next); setAdding(false); }}
        className="h-11 px-3 rounded-md border border-primary text-xs num hover:bg-muted transition-colors"
      >
        Créer {next}
      </button>
    );
  }
  return (
    <div className="flex items-center gap-1">
      <Select value={String(millesime)} onValueChange={(v) => setMillesime(parseInt(v))}>
        <SelectTrigger data-testid="millesime-select" className="h-11 w-[104px] num">
          <SelectValue />
        </SelectTrigger>
        <SelectContent className="bg-popover">
          {options.map((m) => (
            <SelectItem key={m} value={String(m)} className="num">{m}</SelectItem>
          ))}
        </SelectContent>
      </Select>
      <button
        data-testid="millesime-add-button"
        onClick={() => setAdding(true)}
        aria-label="Nouveau millésime"
        className="h-11 w-9 grid place-items-center rounded-md text-muted-foreground hover:text-foreground hover:bg-muted transition-colors"
      >
        <Plus className="h-4 w-4" />
      </button>
    </div>
  );
};

export const Layout = ({ children }) => {
  const { pathname } = useLocation();
  const { user, logout } = useAuth();

  return (
    <div className="min-h-screen pb-24 sm:pb-0">
      <header className="sticky top-0 z-40 glass border-b border-white/10">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
          <Link to="/cuves" className="flex items-center gap-2.5 shrink-0" data-testid="brand-link">
            <Grape className="h-5 w-5 text-[hsl(344,64%,58%)]" />
            <span className="font-display font-semibold tracking-tight text-sm sm:text-base" data-testid="tenant-nom">
              {user?.tenant_nom || "Vendanges"}
            </span>
          </Link>
          <nav className="hidden sm:flex items-center gap-1">
            {NAV.map((n) => (
              <Link
                key={n.to}
                to={n.to}
                data-testid={n.testid}
                className={`px-4 py-2 rounded-md text-sm transition-colors ${
                  pathname.startsWith(n.to)
                    ? "bg-muted text-foreground"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {n.label}
              </Link>
            ))}
          </nav>
          <div className="flex items-center gap-2">
            <MillesimeSelect />
            <span className="hidden lg:block text-xs text-muted-foreground max-w-[180px] truncate" data-testid="user-email">
              {user?.email}
            </span>
            <button
              onClick={logout}
              data-testid="logout-button"
              className="h-11 w-11 grid place-items-center rounded-md text-muted-foreground hover:text-foreground hover:bg-muted transition-colors"
              aria-label="Déconnexion"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 sm:px-6 py-6 sm:py-10">{children}</main>

      <nav className="sm:hidden fixed bottom-0 inset-x-0 z-40 glass border-t border-white/10">
        <div className="grid grid-cols-3">
          {NAV.map((n) => {
            const active = pathname.startsWith(n.to);
            return (
              <Link
                key={n.to}
                to={n.to}
                data-testid={`${n.testid}-mobile`}
                className={`h-16 flex flex-col items-center justify-center gap-1 transition-colors ${
                  active ? "text-[hsl(344,64%,62%)]" : "text-muted-foreground"
                }`}
              >
                <n.icon className="h-5 w-5" />
                <span className="text-[11px]">{n.label}</span>
              </Link>
            );
          })}
        </div>
      </nav>
    </div>
  );
};
