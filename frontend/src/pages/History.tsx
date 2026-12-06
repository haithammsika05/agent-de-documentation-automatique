import { History as HistoryIcon, RefreshCw } from "lucide-react";
import { useState } from "react";
import { Badge, type Tone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Empty, ErrorAlert, Spinner } from "@/components/ui/feedback";
import { Select } from "@/components/ui/input";
import { CodeBlock, PageHeader } from "@/components/ui/misc";
import type { HistoryEvent } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useProjects } from "@/lib/project-context";
import { formatDate } from "@/lib/utils";

const KINDS = ["import", "analysis", "generation", "apply", "watcher", "evaluation", "settings", "delete"];
const TONES: Record<string, Tone> = { import: "blue", analysis: "violet", generation: "green", apply: "amber", watcher: "violet", delete: "red", evaluation: "blue" };

export default function HistoryPage() {
  const { projects } = useProjects();
  const [kind, setKind] = useState("");
  const [project, setProject] = useState("");
  const [open, setOpen] = useState<number | null>(null);
  const params = new URLSearchParams({ limit: "300" });
  if (kind) params.set("kind", kind);
  if (project) params.set("project_id", project);
  const { data, loading, error, reload } = useApi<HistoryEvent[]>(`/api/history?${params}`);

  return (
    <>
      <PageHeader
        icon={<HistoryIcon />}
        title="History"
        description="Every import, analysis, generation, applied update, watcher event and settings change, with its details."
        actions={
          <>
            <Select className="w-40" value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="">All events</option>
              {KINDS.map((k) => (
                <option key={k}>{k}</option>
              ))}
            </Select>
            <Select className="w-48" value={project} onChange={(e) => setProject(e.target.value)}>
              <option value="">All projects</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
            <Button variant="secondary" size="icon" onClick={() => reload()} title="Refresh">
              <RefreshCw />
            </Button>
          </>
        }
      />
      <Card>
        {loading ? (
          <Spinner />
        ) : error ? (
          <ErrorAlert error={error} />
        ) : data?.length ? (
          <ol className="relative ml-8 border-l border-white/10 py-4">
            {data.map((e) => (
              <li key={e.id} className="relative mb-1 pl-6 pr-4">
                <span className="absolute -left-[5px] top-3 size-2.5 rounded-full bg-violet-400 ring-4 ring-night-900" />
                <button className="w-full rounded-xl px-3 py-2 text-left transition hover:bg-white/[0.03]" onClick={() => setOpen(open === e.id ? null : e.id)}>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={TONES[e.kind] ?? "default"}>{e.kind}</Badge>
                    {e.project_name && <span className="text-xs text-slate-400">{e.project_name}</span>}
                    <span className="ml-auto text-xs text-slate-500">{formatDate(e.created_at)}</span>
                  </div>
                  <div className="mt-1 text-sm text-slate-200">{e.message}</div>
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
          <Empty icon={<HistoryIcon />} title="No event recorded" />
        )}
      </Card>
    </>
  );
}
