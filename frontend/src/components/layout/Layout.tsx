import {
  BookOpenText,
  Bot,
  Boxes,
  BrainCircuit,
  Code2,
  FolderKanban,
  FolderTree,
  History,
  LayoutDashboard,
  Menu,
  Moon,
  Network,
  Settings,
  Sparkles,
  Sun,
  Upload,
  X,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { useApi } from "@/lib/hooks";
import { useProjects } from "@/lib/project-context";
import { useTheme } from "@/lib/theme-context";
import { cn } from "@/lib/utils";
import { Select } from "../ui/input";

export const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, group: "Espace de travail" },
  { to: "/projects", label: "Mes projets", icon: FolderKanban, group: "Espace de travail" },
  { to: "/import", label: "Importer un projet", icon: Upload, group: "Espace de travail" },
  { to: "/explorer", label: "Explorateur de code", icon: FolderTree, group: "Projet actif" },
  { to: "/analysis", label: "Analyse du code", icon: Code2, group: "Projet actif" },
  { to: "/architecture", label: "Architecture du projet", icon: Network, group: "Projet actif" },
  { to: "/documentation", label: "Documentation générée", icon: BookOpenText, group: "Projet actif" },
  { to: "/assistant", label: "Assistant IA", icon: Bot, group: "Intelligence Artificielle" },
  { to: "/training", label: "Dataset & Entraînement", icon: BrainCircuit, group: "Intelligence Artificielle" },
  { to: "/history", label: "Historique", icon: History, group: "Système" },
  { to: "/settings", label: "Paramètres", icon: Settings, group: "Système" },
];

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const groups = [...new Set(NAV.map((n) => n.group))];
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 px-5 py-4">
        <div className="relative">
          <div className="absolute inset-0 rounded-xl bg-violet-500 opacity-45 blur-md" />
          <div className="relative rounded-xl bg-gradient-to-br from-violet-500 to-sky-500 p-2 text-white">
            <Sparkles className="size-5" />
          </div>
        </div>
        <div className="min-w-0">
          <div className="truncate font-semibold tracking-tight text-[var(--text-primary)]">DocuAgent AI</div>
          <div className="truncate text-[11px] text-[var(--text-muted)]">Documentation intelligente</div>
        </div>
      </div>
      <nav className="flex-1 space-y-5 overflow-y-auto px-3 pb-4">
        {groups.map((g) => (
          <div key={g}>
            <div className="px-3 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-[var(--text-muted)]">{g}</div>
            <div className="space-y-0.5">
              {NAV.filter((n) => n.group === g).map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={to === "/"}
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    cn(
                      "group relative flex items-center gap-2.5 rounded-xl px-3 py-2 text-[13px] transition",
                      isActive
                        ? "bg-gradient-to-r from-violet-500/20 to-transparent font-medium text-[var(--text-primary)]"
                        : "text-[var(--text-muted)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]",
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      {isActive && <span className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-full bg-violet-500" />}
                      <Icon className={cn("size-4 shrink-0", isActive ? "text-violet-500 dark:text-violet-300" : "opacity-75 group-hover:opacity-100")} />
                      <span className="truncate">{label}</span>
                    </>
                  )}
                </NavLink>
              ))}
            </div>
          </div>
        ))}
      </nav>
      <OllamaBadge />
    </div>
  );
}

function OllamaBadge() {
  const { data } = useApi<{ reachable: boolean; selected_model: string; generation_mode: string; selected_model_installed: boolean }>(
    "/api/llm/status",
    30000,
  );
  return (
    <NavLink
      to="/assistant"
      className="m-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-3 text-xs transition hover:border-violet-400/40"
    >
      <div className="flex items-center gap-2">
        <span className={cn("size-2 rounded-full", data?.reachable ? "animate-pulse-soft bg-emerald-400" : "bg-rose-400")} />
        <span className="font-medium text-[var(--text-primary)]">
          Ollama {data ? (data.reachable ? "en ligne" : "hors ligne") : "…"}
        </span>
      </div>
      {data && (
        <div className="mt-1.5 space-y-0.5 text-[var(--text-muted)]">
          <div className="truncate">
            Modèle : <span className="text-[var(--text-secondary)]">{data.selected_model}</span>
            {data.reachable && !data.selected_model_installed && <span className="text-amber-500"> (absent)</span>}
          </div>
          <div>
            Mode : <span className="text-[var(--text-secondary)]">{data.generation_mode}</span>
          </div>
        </div>
      )}
    </NavLink>
  );
}

function ProjectSwitcher() {
  const { projects, current, select } = useProjects();
  if (!projects.length) return <span className="text-xs text-[var(--text-muted)]">Aucun projet importé</span>;
  return (
    <div className="flex items-center gap-2">
      <Boxes className="hidden size-4 text-violet-500 sm:block dark:text-violet-300" />
      <Select className="h-8 w-44 text-xs sm:w-56" value={current?.id ?? ""} onChange={(e) => select(e.target.value)} aria-label="Projet actif">
        {projects.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name}
          </option>
        ))}
      </Select>
    </div>
  );
}

function ThemeToggle() {
  const { theme, toggle } = useTheme();
  return (
    <button
      type="button"
      onClick={toggle}
      title={theme === "dark" ? "Passer en mode clair" : "Passer en mode sombre"}
      aria-label={theme === "dark" ? "Passer en mode clair" : "Passer en mode sombre"}
      className="flex h-8 w-8 items-center justify-center rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[var(--text-secondary)] transition hover:bg-[var(--bg-subtle-hover)] hover:text-[var(--text-primary)]"
    >
      {theme === "dark" ? <Sun className="size-4 text-amber-300" /> : <Moon className="size-4 text-violet-600" />}
    </button>
  );
}

export function Layout({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  const page = NAV.find((n) => (n.to === "/" ? loc.pathname === "/" : loc.pathname.startsWith(n.to)));

  return (
    <div className="flex h-full">
      <aside
        className="hidden w-64 shrink-0 border-r border-[var(--border-subtle)] backdrop-blur-xl lg:block"
        style={{ background: "var(--bg-sidebar)" }}
      >
        <Sidebar />
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 border-r border-[var(--border-subtle)]" style={{ background: "var(--bg-elevated)" }}>
            <button
              className="absolute right-3 top-5 text-[var(--text-muted)]"
              onClick={() => setOpen(false)}
              aria-label="Fermer le menu"
            >
              <X className="size-5" />
            </button>
            <Sidebar onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header
          className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-[var(--border-subtle)] px-4 backdrop-blur-xl md:px-8"
          style={{ background: "var(--bg-header)" }}
        >
          <div className="flex min-w-0 items-center gap-3">
            <button className="text-[var(--text-secondary)] lg:hidden" onClick={() => setOpen(true)} aria-label="Ouvrir le menu">
              <Menu className="size-5" />
            </button>
            <span className="truncate text-sm text-[var(--text-muted)]">
              DocuAgent <span className="opacity-50">/</span>{" "}
              <span className="font-medium text-[var(--text-primary)]">{page?.label ?? "Dashboard"}</span>
            </span>
          </div>
          <div className="flex items-center gap-2">
            <ProjectSwitcher />
            <ThemeToggle />
          </div>
        </header>
        <main className="flex-1 overflow-y-auto px-4 py-6 md:px-8">
          <div className="mx-auto max-w-7xl">{children}</div>
        </main>
      </div>
    </div>
  );
}
