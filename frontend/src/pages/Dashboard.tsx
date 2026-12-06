import { Activity, BookOpenText, Boxes, Code2, Database, FolderKanban, GitCompareArrows, LayoutDashboard, Webhook } from "lucide-react";
import { Link } from "react-router-dom";
import { Bar, BarChart, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Empty, ErrorAlert, Progress, Spinner, Stat } from "@/components/ui/feedback";
import { PageHeader } from "@/components/ui/misc";
import { useApi } from "@/lib/hooks";
import { CHART_COLORS, timeAgo } from "@/lib/utils";

interface DashboardData {
  projects: number;
  totals: Record<string, number>;
  documents: number;
  llm_runs: number;
  languages: Record<string, number>;
  drift_types: Record<string, number>;
  recent_projects: { id: string; name: string; status: string; doc_score: number | null; drift_score: number | null; updated_at: string }[];
  watching: string[];
  ollama: { reachable: boolean; version: string | null; model: string; mode: string };
  dataset: { available: boolean; verified: number | null; target: number | null; by_category: Record<string, { count: number; target: number }> };
  training: { state: string; trained: boolean };
  evaluation: { available: boolean; created_at: string | null; modes: Record<string, string> };
  events: { kind: string; message: string; created_at: string; project_id: string | null }[];
}

const tooltipStyle = { background: "#0a1024", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 12, fontSize: 12 };

export default function Dashboard() {
  const { data, error, loading } = useApi<DashboardData>("/api/dashboard", 15000);
  if (loading && !data) return <Spinner />;
  if (error && !data) return <ErrorAlert error={error} />;
  if (!data) return null;
  const langs = Object.entries(data.languages).map(([name, value]) => ({ name, value }));
  const drift = Object.entries(data.drift_types).map(([name, value]) => ({ name: name.replace(/_/g, " "), value }));
  const cats = Object.entries(data.dataset.by_category ?? {}).map(([name, v]) => ({ name, ...v }));

  return (
    <>
      <PageHeader
        icon={<LayoutDashboard />}
        title="Dashboard"
        description="Every figure below comes from the analyses, dataset files and runs stored by the backend."
        actions={
          <Link to="/projects">
            <Button>
              <FolderKanban /> Import a project
            </Button>
          </Link>
        }
      />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat label="Projects" value={data.projects} icon={<Boxes />} hint={`${data.watching.length} watched live`} />
        <Stat label="Functions" value={data.totals.functions ?? 0} icon={<Code2 />} accent="blue" hint={`${data.totals.classes ?? 0} classes`} />
        <Stat label="Endpoints" value={data.totals.endpoints ?? 0} icon={<Webhook />} accent="pink" hint={`${data.documents} generated docs`} />
        <Stat label="Drift issues" value={data.totals.drift_issues ?? 0} icon={<GitCompareArrows />} accent="amber" hint="latest report per project" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Recent projects" icon={<FolderKanban />} />
          {data.recent_projects.length ? (
            <div className="divide-y divide-white/[0.05]">
              {data.recent_projects.map((p) => (
                <div key={p.id} className="flex flex-wrap items-center gap-4 px-5 py-3">
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-medium text-white">{p.name}</div>
                    <div className="text-xs text-slate-500">updated {timeAgo(p.updated_at)}</div>
                  </div>
                  <Badge tone={p.status === "documented" ? "green" : p.status === "analyzed" ? "blue" : "default"}>{p.status}</Badge>
                  <div className="w-40">
                    <div className="mb-1 flex justify-between text-[11px] text-slate-400">
                      <span>Doc coverage</span>
                      <span>{p.doc_score ?? "—"} %</span>
                    </div>
                    <Progress value={p.doc_score ?? 0} />
                  </div>
                  <div className="w-24 text-right text-xs text-slate-400">
                    drift score <span className="font-semibold text-slate-200">{p.drift_score ?? "—"}</span>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <Empty icon={<FolderKanban />} title="No project analysed yet">
              Import a ZIP archive to start.
            </Empty>
          )}
        </Card>

        <Card>
          <CardHeader title="AI stack" icon={<Activity />} />
          <CardBody className="space-y-4 text-sm">
            <Row label="Ollama" value={data.ollama.reachable ? <Badge tone="green">online {data.ollama.version}</Badge> : <Badge tone="red">offline</Badge>} />
            <Row label="Model" value={<span className="font-mono text-xs">{data.ollama.model}</span>} />
            <Row label="Generation mode" value={<Badge tone="violet">{data.ollama.mode}</Badge>} />
            <Row label="Fine-tuning" value={<Badge tone={data.training.trained ? "green" : "default"}>{data.training.trained ? "trained" : data.training.state ?? "never run"}</Badge>} />
            <Row
              label="Evaluation"
              value={data.evaluation.available ? <span className="text-xs">{timeAgo(data.evaluation.created_at)}</span> : <span className="text-xs text-slate-500">not run</span>}
            />
            <Row label="LLM calls logged" value={data.llm_runs} />
          </CardBody>
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader title="Languages" description="Source files across projects" />
          <CardBody className="h-60">
            {langs.length ? (
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={langs} dataKey="value" nameKey="name" innerRadius={50} outerRadius={80} paddingAngle={3}>
                    {langs.map((_, i) => (
                      <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} stroke="none" />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={tooltipStyle} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <Empty title="No data" />
            )}
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Drift by type" description="Latest report of each project" />
          <CardBody className="h-60">
            {drift.length ? (
              <ResponsiveContainer>
                <BarChart data={drift} layout="vertical" margin={{ left: 20 }}>
                  <XAxis type="number" hide />
                  <YAxis type="category" dataKey="name" width={130} tick={{ fill: "#94a3b8", fontSize: 11 }} />
                  <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(255,255,255,0.04)" }} />
                  <Bar dataKey="value" fill="#f472b6" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <Empty title="No drift detected" />
            )}
          </CardBody>
        </Card>
        <Card>
          <CardHeader
            title="DocuAgent-CodeDoc dataset"
            icon={<Database />}
            description={data.dataset.available ? `${data.dataset.verified} verified / target ${data.dataset.target}` : "Pipeline not run"}
          />
          <CardBody className="space-y-3">
            {cats.map((c) => (
              <div key={c.name}>
                <div className="mb-1 flex justify-between text-xs">
                  <span className="text-slate-300">{c.name}</span>
                  <span className="tabular-nums text-slate-400">
                    {c.count} / {c.target}
                  </span>
                </div>
                <Progress value={(100 * c.count) / c.target} />
              </div>
            ))}
          </CardBody>
        </Card>
      </div>

      <Card className="mt-6">
        <CardHeader title="Latest activity" icon={<BookOpenText />} actions={<Link to="/history" className="text-xs text-violet-300 hover:underline">Full history →</Link>} />
        {data.events.length ? (
          <div className="divide-y divide-white/[0.05]">
            {data.events.map((e, i) => (
              <div key={i} className="flex items-center gap-3 px-5 py-2.5 text-sm">
                <Badge tone="violet">{e.kind}</Badge>
                <span className="flex-1 truncate text-slate-300">{e.message}</span>
                <span className="text-xs text-slate-500">{timeAgo(e.created_at)}</span>
              </div>
            ))}
          </div>
        ) : (
          <Empty title="No activity yet" />
        )}
      </Card>
    </>
  );
}

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-slate-400">{label}</span>
      <span className="text-slate-200">{value}</span>
    </div>
  );
}
