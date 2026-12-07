import { History as HistoryIcon, RefreshCw, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { Badge, type Tone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Empty, ErrorAlert, Spinner } from "@/components/ui/feedback";
import { Input, Select } from "@/components/ui/input";
import { CodeBlock, PageHeader } from "@/components/ui/misc";
import type { HistoryEvent } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useProjects } from "@/lib/project-context";
import { formatDate } from "@/lib/utils";

const KINDS = ["import", "analysis", "generation", "apply", "watcher", "settings", "delete"];
const TONES: Record<string, Tone> = {
  import: "blue",
  analysis: "violet",
  generation: "green",
  apply: "amber",
  watcher: "violet",
  delete: "red",
};

export default function HistoryPage() {
  const { projects } = useProjects();
  const [kind, setKind] = useState("");
  const [project, setProject] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<number | null>(null);

  const params = new URLSearchParams({ limit: "300" });
  if (kind) params.set("kind", kind);
  if (project) params.set("project_id", project);
  const { data, loading, error, reload } = useApi<HistoryEvent[]>(`/api/history?${params}`);

  const rows = useMemo(() => {
    return (data ?? []).filter((e) => {
      if (q.trim() && !`${e.message} ${e.project_name ?? ""} ${e.kind}`.toLowerCase().includes(q.toLowerCase())) return false;
      const iso = e.created_at.slice(0, 10);
      if (dateFrom && iso < dateFrom) return false;
      if (dateTo && iso > dateTo) return false;
      return true;
    });
  }, [data, q, dateFrom, dateTo]);

  return (
    <>
      <PageHeader
        icon={<HistoryIcon />}
        title="Historique"
        description="Journal complet des importations, analyses, générations, applications, surveillance Watchdog et changements de paramètres."
        actions={
          <Button variant="secondary" size="sm" onClick={() => reload()}>
            <RefreshCw /> Actualiser
          </Button>
        }
      />

      <Card className="mb-5 p-3">
        <div className="grid gap-2 md:grid-cols-5">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-[var(--text-muted)]" />
            <Input className="pl-9" placeholder="Rechercher…" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <Select value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="">Tous les types</option>
            {KINDS.map((k) => (
              <option key={k}>{k}</option>
            ))}
          </Select>
          <Select value={project} onChange={(e) => setProject(e.target.value)}>
            <option value="">Tous les projets</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </Select>
          <Input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} title="Date de début" />
          <Input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} title="Date de fin" />
        </div>
      </Card>

      <Card>
        {loading && !data ? (
          <Spinner />
        ) : error ? (
          <ErrorAlert error={error} />
        ) : rows.length ? (
          <ol className="relative ml-8 border-l border-[var(--border-subtle)] py-4">
            {rows.map((e) => (
              <li key={e.id} className="relative mb-1 pl-6 pr-4">
                <span className="absolute -left-[5px] top-3 size-2.5 rounded-full bg-violet-500 ring-4 ring-[var(--bg-app)]" />
                <button
                  type="button"
                  className="w-full rounded-xl px-3 py-2 text-left transition hover:bg-[var(--bg-subtle)]"
                  onClick={() => setOpen(open === e.id ? null : e.id)}
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={TONES[e.kind] ?? "default"}>{e.kind}</Badge>
                    {e.project_name && <span className="text-xs font-medium text-[var(--text-muted)]">{e.project_name}</span>}
                    <span className="ml-auto text-xs text-[var(--text-muted)]">{formatDate(e.created_at)}</span>
                  </div>
                  <div className="mt-1 text-sm text-[var(--text-primary)]">{e.message}</div>
                </button>
                {open === e.id && Object.keys(e.details ?? {}).length > 0 && (
                  <div className="px-3 pb-3">
                    <CodeBlock code={JSON.stringify(e.details, null, 2)} maxHeight="20rem" />
                  </div>
                )}
              </li>
            ))}
          </ol>
        ) : (
          <Empty icon={<HistoryIcon />} title="Aucun événement trouvé" />
        )}
      </Card>
    </>
  );
}
