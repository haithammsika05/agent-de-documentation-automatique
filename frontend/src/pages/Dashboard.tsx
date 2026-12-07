import {
  Activity,
  BookOpenText,
  Bot,
  Boxes,
  CheckCircle2,
  Code2,
  FileCode2,
  FolderKanban,
  Layers,
  LayoutDashboard,
  Sparkles,
  Upload,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Bar, BarChart, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { DashboardSkeleton, Empty, ErrorAlert, Progress, Stat } from "@/components/ui/feedback";
import { PageHeader } from "@/components/ui/misc";
import { useApi } from "@/lib/hooks";
import { useProjects } from "@/lib/project-context";
import { CHART_COLORS, timeAgo } from "@/lib/utils";

interface DashboardData {
  projects: number;
  totals: Record<string, number>;
  documents: number;
  llm_runs: number;
  languages: Record<string, number>;
  recent_projects: { id: string; name: string; status: string; doc_score: number | null; updated_at: string }[];
  watching: string[];
  ollama: { reachable: boolean; version: string | null; model: string; mode: string };
  events: { kind: string; message: string; created_at: string; project_id: string | null }[];
}

const tooltipStyle = {
  background: "var(--tooltip-bg)",
  border: "1px solid var(--tooltip-border)",
  borderRadius: 12,
  fontSize: 12,
  color: "var(--tooltip-text)",
};

export default function Dashboard() {
  const { data, error, loading } = useApi<DashboardData>("/api/dashboard", 15000);
  const { projects } = useProjects();

  if (loading && !data) return <DashboardSkeleton />;
  if (error && !data) return <ErrorAlert error={error} />;
  if (!data) return null;

  const analyzedFiles = projects.reduce((acc, p) => acc + (p.summary?.source_files ?? p.file_count ?? 0), 0);
  const docScores = projects.map((p) => p.summary?.doc_score).filter((v): v is number => typeof v === "number");
  const avgDoc = docScores.length ? Math.round((docScores.reduce((a, b) => a + b, 0) / docScores.length) * 10) / 10 : null;

  const langs = Object.entries(data.languages).map(([name, value]) => ({ name, value }));
  const coverageChart = data.recent_projects.map((p) => ({
    name: p.name.length > 16 ? p.name.slice(0, 16) + "…" : p.name,
    couverture: p.doc_score ?? 0,
  }));
  const generationEvents = data.events.filter((e) => e.kind === "generation" || e.kind === "apply");

  return (
    <>
      <PageHeader
        icon={<LayoutDashboard />}
        title="Dashboard"
        description="Vue d'ensemble en temps réel issue des analyses statiques, générations de documentation et appels Ollama enregistrés."
        actions={
          <div className="flex flex-wrap gap-2">
            <Link to="/import">
              <Button>
                <Upload /> Importer un projet
              </Button>
            </Link>
            <Link to="/projects">
              <Button variant="secondary">
                <FolderKanban /> Mes projets
              </Button>
            </Link>
          </div>
        }
      />

      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat label="Total des projets" value={data.projects} icon={<Boxes />} hint={`${data.watching.length} surveillé(s) en direct`} />
        <Stat label="Fichiers analysés" value={analyzedFiles} icon={<FileCode2 />} accent="blue" hint="fichiers sources importés" />
        <Stat label="Modules analysés" value={data.totals.modules ?? 0} icon={<Layers />} accent="violet" />
        <Stat label="Fonctions détectées" value={data.totals.functions ?? 0} icon={<Code2 />} accent="pink" hint="fonctions et méthodes" />
        <Stat label="Classes détectées" value={data.totals.classes ?? 0} icon={<Sparkles />} accent="green" />
        <Stat label="Documents générés" value={data.documents} icon={<BookOpenText />} accent="amber" hint="Markdown & OpenAPI en base" />
        <Stat
          label="Couverture doc."
          value={avgDoc !== null ? `${avgDoc} %` : "—"}
          icon={<CheckCircle2 />}
          accent="blue"
          hint={docScores.length ? `moyenne sur ${docScores.length} projet(s)` : "aucun projet analysé"}
        />
        <Stat
          label="Appels LLM"
          value={data.llm_runs}
          icon={<Bot />}
          accent="violet"
          hint={data.ollama.reachable ? `Ollama en ligne (${data.ollama.model})` : "Ollama hors ligne"}
        />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader
            title="Couverture documentaire des projets"
            description="Pourcentage de symboles documentés par projet analysé"
            icon={<Activity />}
          />
          <CardBody className="h-64">
            {coverageChart.length ? (
              <ResponsiveContainer>
                <BarChart data={coverageChart}>
                  <XAxis dataKey="name" tick={{ fill: "var(--chart-tick)", fontSize: 11 }} />
                  <YAxis domain={[0, 100]} tick={{ fill: "var(--chart-tick)", fontSize: 11 }} width={35} />
                  <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "var(--bg-subtle)" }} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="couverture" name="Couverture doc (%)" fill="#8b5cf6" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <Empty icon={<FolderKanban />} title="Aucun projet analysé">
                Importez une archive ZIP pour visualiser les métriques d'analyse.
              </Empty>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="État de la stack IA" icon={<Bot />} />
          <CardBody className="space-y-3.5 text-sm">
            <Row
              label="Ollama"
              value={
                data.ollama.reachable ? (
                  <Badge tone="green">en ligne {data.ollama.version}</Badge>
                ) : (
                  <Badge tone="red">hors ligne</Badge>
                )
              }
            />
            <Row label="Modèle actif" value={<span className="font-mono text-xs">{data.ollama.model}</span>} />
            <Row label="Mode par défaut" value={<Badge tone="violet">{data.ollama.mode}</Badge>} />
            <Row label="Appels LLM journalisés" value={data.llm_runs} />
          </CardBody>
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader
            title="Derniers projets analysés"
            icon={<FolderKanban />}
            actions={
              <Link to="/projects" className="text-xs text-violet-600 hover:underline dark:text-violet-300">
                Voir tous →
              </Link>
            }
          />
          {data.recent_projects.length ? (
            <div className="divide-y divide-[var(--border-subtle)]">
              {data.recent_projects.map((p) => (
                <div key={p.id} className="flex flex-wrap items-center gap-4 px-5 py-3">
                  <div className="min-w-0 flex-1">
                    <Link to="/analysis" className="truncate font-medium text-[var(--text-primary)] hover:text-violet-500">
                      {p.name}
                    </Link>
                    <div className="text-xs text-[var(--text-muted)]">mis à jour {timeAgo(p.updated_at)}</div>
                  </div>
                  <Badge tone={p.status === "documented" ? "green" : p.status === "analyzed" ? "blue" : "default"}>{p.status}</Badge>
                  <div className="w-44">
                    <div className="mb-1 flex justify-between text-[11px] text-[var(--text-muted)]">
                      <span>Couverture doc</span>
                      <span>{p.doc_score ?? "—"} %</span>
                    </div>
                    <Progress value={p.doc_score ?? 0} />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <Empty icon={<FolderKanban />} title="Aucun projet analysé">
              Importez une archive ZIP pour démarrer.
            </Empty>
          )}
        </Card>

        <Card>
          <CardHeader title="Langages détectés" description="Fichiers sources sur l'ensemble des projets" />
          <CardBody className="h-60">
            {langs.length ? (
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={langs} dataKey="value" nameKey="name" innerRadius={46} outerRadius={76} paddingAngle={3}>
                    {langs.map((_, i) => (
                      <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} stroke="none" />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={tooltipStyle} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <Empty title="Aucune donnée" />
            )}
          </CardBody>
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="Dernières générations"
            icon={<BookOpenText />}
            actions={
              <Link to="/documentation" className="text-xs text-violet-600 hover:underline dark:text-violet-300">
                Documentation →
              </Link>
            }
          />
          {generationEvents.length ? (
            <div className="divide-y divide-[var(--border-subtle)]">
              {generationEvents.slice(0, 6).map((e, i) => (
                <div key={i} className="flex items-center gap-2.5 px-5 py-2.5 text-xs">
                  <Badge tone={e.kind === "apply" ? "amber" : "green"}>{e.kind}</Badge>
                  <span className="flex-1 truncate text-[var(--text-secondary)]">{e.message}</span>
                  <span className="text-[var(--text-muted)]">{timeAgo(e.created_at)}</span>
                </div>
              ))}
            </div>
          ) : (
            <Empty title="Aucune génération récente">Générez la documentation d'un projet pour la voir apparaître ici.</Empty>
          )}
        </Card>

        <Card>
          <CardHeader
            title="Activité récente"
            icon={<Activity />}
            actions={
              <Link to="/history" className="text-xs text-violet-600 hover:underline dark:text-violet-300">
                Historique complet →
              </Link>
            }
          />
          {data.events.length ? (
            <div className="divide-y divide-[var(--border-subtle)]">
              {data.events.slice(0, 6).map((e, i) => (
                <div key={i} className="flex items-center gap-3 px-5 py-2.5 text-sm">
                  <Badge tone="violet">{e.kind}</Badge>
                  <span className="flex-1 truncate text-[var(--text-secondary)]">{e.message}</span>
                  <span className="text-xs text-[var(--text-muted)]">{timeAgo(e.created_at)}</span>
                </div>
              ))}
            </div>
          ) : (
            <Empty title="Aucune activité enregistrée" />
          )}
        </Card>
      </div>
    </>
  );
}

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-[var(--text-muted)]">{label}</span>
      <span className="text-[var(--text-primary)]">{value}</span>
    </div>
  );
}
