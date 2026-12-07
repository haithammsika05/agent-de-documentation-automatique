import { BookOpenText, CheckCircle2, Code2, Eye, EyeOff, FolderKanban, RefreshCw, Search, Trash2, Upload } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Empty, ErrorAlert, Spinner } from "@/components/ui/feedback";
import { Input, Select } from "@/components/ui/input";
import { PageHeader, Table, Td, Th, Tr } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { useProjects } from "@/lib/project-context";
import { useToast } from "@/lib/toast-context";
import { cn, formatDate } from "@/lib/utils";

export default function Projects() {
  const { projects, refresh, select, current, loading, error: listError } = useProjects();
  const toast = useToast();
  const nav = useNavigate();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const filtered = useMemo(
    () =>
      projects.filter(
        (p) =>
          (!statusFilter || p.status === statusFilter) &&
          (!q.trim() ||
            p.name.toLowerCase().includes(q.toLowerCase()) ||
            Object.keys(p.languages ?? {}).some((l) => l.toLowerCase().includes(q.toLowerCase()))),
      ),
    [projects, q, statusFilter],
  );

  const act = async (id: string, what: "analyze" | "delete" | "watch") => {
    setBusy(`${what}:${id}`);
    setError(null);
    try {
      const target = projects.find((x) => x.id === id);
      if (what === "analyze") {
        await api.post(`/api/projects/${id}/analyze`);
        toast.success("Analyse terminée", `Le projet « ${target?.name ?? id} » a été réanalysé.`);
      }
      if (what === "delete") {
        if (!confirm("Supprimer ce projet, ses analyses et sa documentation générée ?")) return;
        await api.del(`/api/projects/${id}`);
        toast.info("Projet supprimé", target?.name);
      }
      if (what === "watch") {
        await api.post(`/api/projects/${id}/watch/${target?.watching ? "stop" : "start"}`);
        toast.success(target?.watching ? "Surveillance arrêtée" : "Surveillance activée", target?.name);
      }
      await refresh();
    } catch (e) {
      const msg = (e as Error).message;
      setError(msg);
      toast.error("Action impossible", msg);
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <PageHeader
        icon={<FolderKanban />}
        title="Mes projets"
        description="Gérez les dépôts importés, sélectionnez le projet actif pour l'analyse et activez la surveillance en direct."
        actions={
          <Link to="/import">
            <Button>
              <Upload /> Importer un projet
            </Button>
          </Link>
        }
      />
      <ErrorAlert error={error || listError} />

      <Card className="mt-4">
        <CardHeader
          title="Projets enregistrés"
          description={`${filtered.length} projet(s) affiché(s) sur ${projects.length}`}
          icon={<FolderKanban />}
          actions={
            <div className="flex flex-wrap gap-2">
              <div className="relative">
                <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-[var(--text-muted)]" />
                <Input className="w-52 pl-9" placeholder="Rechercher un projet…" value={q} onChange={(e) => setQ(e.target.value)} />
              </div>
              <Select className="w-40" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                <option value="">Tous les statuts</option>
                <option value="analyzed">analyzed</option>
                <option value="documented">documented</option>
                <option value="imported">imported</option>
              </Select>
            </div>
          }
        />

        {loading && !projects.length ? (
          <Spinner />
        ) : filtered.length ? (
          <Table>
            <thead>
              <tr>
                <Th>Nom</Th>
                <Th>Statut</Th>
                <Th>Langages</Th>
                <Th className="text-right">Fichiers</Th>
                <Th className="text-right">Fonctions</Th>
                <Th className="text-right">Endpoints</Th>
                <Th className="text-right">Couv. doc</Th>
                <Th>Importé le</Th>
                <Th className="text-right">Actions</Th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((p) => (
                <Tr key={p.id} className={cn(current?.id === p.id && "bg-violet-500/[0.08]")}>
                  <Td>
                    <button
                      type="button"
                      className="flex items-center gap-2 font-medium text-[var(--text-primary)] hover:text-violet-500"
                      onClick={() => {
                        select(p.id);
                        toast.info("Projet actif sélectionné", p.name);
                      }}
                    >
                      {current?.id === p.id && <CheckCircle2 className="size-4 text-violet-500 dark:text-violet-300" />}
                      {p.name}
                    </button>
                  </Td>
                  <Td>
                    <div className="flex flex-wrap gap-1">
                      <Badge tone={p.status === "documented" ? "green" : p.status === "analyzed" ? "blue" : "default"}>{p.status}</Badge>
                      {p.watching && <Badge tone="violet">surveillé</Badge>}
                    </div>
                  </Td>
                  <Td>
                    <div className="flex flex-wrap gap-1">
                      {Object.entries(p.languages ?? {}).map(([l, n]) => (
                        <Badge key={l}>
                          {l} ({n})
                        </Badge>
                      ))}
                    </div>
                  </Td>
                  <Td className="text-right tabular-nums">{p.file_count}</Td>
                  <Td className="text-right tabular-nums">{p.summary?.functions ?? "—"}</Td>
                  <Td className="text-right tabular-nums">{p.summary?.endpoints ?? "—"}</Td>
                  <Td className="text-right tabular-nums">{p.summary?.doc_score !== undefined ? `${p.summary.doc_score} %` : "—"}</Td>
                  <Td className="text-xs text-[var(--text-muted)]">{formatDate(p.created_at)}</Td>
                  <Td>
                    <div className="flex justify-end gap-1">
                      <Button
                        size="sm"
                        variant="ghost"
                        title="Ouvrir l'analyse"
                        onClick={() => {
                          select(p.id);
                          nav("/analysis");
                        }}
                      >
                        <Code2 />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        title="Ouvrir la documentation"
                        onClick={() => {
                          select(p.id);
                          nav("/documentation");
                        }}
                      >
                        <BookOpenText />
                      </Button>
                      <Button size="sm" variant="ghost" title="Réanalyser" loading={busy === `analyze:${p.id}`} onClick={() => act(p.id, "analyze")}>
                        <RefreshCw />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        title={p.watching ? "Arrêter la surveillance" : "Surveiller les changements"}
                        loading={busy === `watch:${p.id}`}
                        onClick={() => act(p.id, "watch")}
                      >
                        {p.watching ? <EyeOff /> : <Eye />}
                      </Button>
                      <Button size="sm" variant="ghost" title="Supprimer" loading={busy === `delete:${p.id}`} onClick={() => act(p.id, "delete")}>
                        <Trash2 className="text-rose-500 dark:text-rose-300" />
                      </Button>
                    </div>
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        ) : (
          <Empty
            icon={<FolderKanban />}
            title={projects.length ? "Aucun projet ne correspond à la recherche" : "Aucun projet importé"}
            action={
              !projects.length ? (
                <Link to="/import">
                  <Button>Importer un premier projet</Button>
                </Link>
              ) : undefined
            }
          >
            {projects.length ? "Modifiez votre filtre ou votre terme de recherche." : "Importez une archive ZIP pour commencer."}
          </Empty>
        )}
      </Card>
    </>
  );
}
