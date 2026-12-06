import {
  Activity,
  BookOpenText,
  Boxes,
  BrainCircuit,
  Code2,
  Cpu,
  Database,
  FolderKanban,
  GitCompareArrows,
  History,
  LayoutDashboard,
  Menu,
  Network,
  Settings,
  Sparkles,
  Webhook,
  X,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { useApi } from "@/lib/hooks";
import { useProjects } from "@/lib/project-context";
import { cn } from "@/lib/utils";
import { Select } from "../ui/input";

export const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, group: "Workspace" },
  { to: "/projects", label: "Projects", icon: FolderKanban, group: "Workspace" },
  { to: "/analysis", label: "Code Analysis", icon: Code2, group: "Project" },
  { to: "/documentation", label: "Documentation", icon: BookOpenText, group: "Project" },
  { to: "/api-explorer", label: "API Explorer", icon: Webhook, group: "Project" },
  { to: "/architecture", label: "Architecture", icon: Network, group: "Project" },
  { to: "/drift", label: "Drift Detection", icon: GitCompareArrows, group: "Project" },
  { to: "/dataset", label: "Dataset Manager", icon: Database, group: "AI" },
  { to: "/llm", label: "LLM & Ollama", icon: BrainCircuit, group: "AI" },
  { to: "/fine-tuning", label: "Fine-Tuning", icon: Cpu, group: "AI" },
  { to: "/evaluation", label: "AI Evaluation", icon: Activity, group: "AI" },
  { to: "/history", label: "History", icon: History, group: "System" },
  { to: "/settings", label: "Settings", icon: Settings, group: "System" },
];

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const groups = [...new Set(NAV.map((n) => n.group))];
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 px-5 py-5">
        <div className="relative">
          <div className="absolute inset-0 rounded-xl bg-violet-500 blur-md opacity-50" />
          <div className="relative rounded-xl bg-gradient-to-br from-violet-500 to-sky-500 p-2 text-white">
            <Sparkles className="size-5" />
          </div>
        </div>
        <div>
          <div className="font-semibold tracking-tight text-white">DocuAgent AI</div>
          <div className="text-[11px] text-slate-400">Living documentation</div>
        </div>
      </div>
      <nav className="flex-1 space-y-5 overflow-y-auto px-3 pb-4">
        {groups.map((g) => (
          <div key={g}>
            <div className="px-3 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">{g}</div>
            <div className="space-y-0.5">
              {NAV.filter((n) => n.group === g).map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={to === "/"}
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    cn(
                      "group relative flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition",
                      isActive
                        ? "bg-gradient-to-r from-violet-500/20 to-transparent text-white"
                        : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-100",
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      {isActive && <span className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-full bg-violet-400" />}
                      <Icon className={cn("size-4", isActive ? "text-violet-300" : "text-slate-500 group-hover:text-slate-300")} />
                      {label}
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
    <NavLink to="/llm" className="m-3 rounded-xl border border-white/[0.07] bg-night-950/50 p-3 text-xs transition hover:border-violet-400/30">
      <div className="flex items-center gap-2">
        <span className={cn("size-2 rounded-full", data?.reachable ? "bg-emerald-400 animate-pulse-soft" : "bg-rose-400")} />
        <span className="font-medium text-slate-200">Ollama {data ? (data.reachable ? "online" : "offline") : "…"}</span>
      </div>
      {data && (
        <div className="mt-1.5 space-y-0.5 text-slate-400">
          <div className="truncate">
            Model: <span className="text-slate-300">{data.selected_model}</span>
            {data.reachable && !data.selected_model_installed && <span className="text-amber-300"> (not installed)</span>}
          </div>
          <div>
            Mode: <span className="text-slate-300">{data.generation_mode}</span>
          </div>
        </div>
      )}
    </NavLink>
  );
}

function ProjectSwitcher() {
  const { projects, current, select } = useProjects();
  if (!projects.length) return <span className="text-xs text-slate-500">No project imported</span>;
  return (
    <div className="flex items-center gap-2">
      <Boxes className="size-4 text-violet-300" />
      <Select className="h-8 w-56 text-xs" value={current?.id ?? ""} onChange={(e) => select(e.target.value)} aria-label="Active project">
        {projects.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name}
          </option>
        ))}
      </Select>
    </div>
  );
}

export function Layout({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  const page = NAV.find((n) => (n.to === "/" ? loc.pathname === "/" : loc.pathname.startsWith(n.to)));
  return (
    <div className="flex h-full">
      <aside className="hidden w-64 shrink-0 border-r border-white/[0.06] bg-night-900/40 backdrop-blur-xl lg:block">
        <Sidebar />
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 border-r border-white/10 bg-night-900">
            <button className="absolute right-3 top-5 text-slate-400" onClick={() => setOpen(false)} aria-label="Close menu">
              <X className="size-5" />
            </button>
            <Sidebar onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-white/[0.06] bg-night-950/70 px-4 backdrop-blur-xl md:px-8">
          <div className="flex items-center gap-3">
            <button className="text-slate-300 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
              <Menu className="size-5" />
            </button>
            <span className="text-sm text-slate-400">
              DocuAgent <span className="text-slate-600">/</span> <span className="text-slate-200">{page?.label}</span>
            </span>
          </div>
          <ProjectSwitcher />
        </header>
        <main className="flex-1 overflow-y-auto px-4 py-6 md:px-8">
          <div className="mx-auto max-w-7xl">{children}</div>
        </main>
      </div>
    </div>
  );
}
