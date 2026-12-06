import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, type Project } from "./api";

interface Ctx {
  projects: Project[];
  current: Project | null;
  select: (id: string | null) => void;
  refresh: () => Promise<void>;
  loading: boolean;
  error: string | null;
}

const ProjectContext = createContext<Ctx | null>(null);
const KEY = "docuagent.project";

export function ProjectProvider({ children }: { children: ReactNode }) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selected, setSelected] = useState<string | null>(() => localStorage.getItem(KEY));
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const list = await api.get<Project[]>("/api/projects");
      setProjects(list);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const select = useCallback((id: string | null) => {
    setSelected(id);
    if (id) localStorage.setItem(KEY, id);
    else localStorage.removeItem(KEY);
  }, []);

  const current = useMemo(() => {
    if (!projects.length) return null;
    return projects.find((p) => p.id === selected) ?? projects[0];
  }, [projects, selected]);

  return (
    <ProjectContext.Provider value={{ projects, current, select, refresh, loading, error }}>{children}</ProjectContext.Provider>
  );
}

export function useProjects() {
  const ctx = useContext(ProjectContext);
  if (!ctx) throw new Error("useProjects must be used inside ProjectProvider");
  return ctx;
}
