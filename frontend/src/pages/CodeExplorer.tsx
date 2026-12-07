import {
  ChevronDown,
  ChevronRight,
  Copy,
  File,
  FileCode2,
  Folder,
  FolderTree,
  Info,
  Search,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Alert, Empty, ErrorAlert, Progress, Spinner } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { CodeBlock, PageHeader, RequireProject } from "@/components/ui/misc";
import type { Analysis, ModuleInfo, TreeNode } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useToast } from "@/lib/toast-context";
import { bytes, cn } from "@/lib/utils";

export default function CodeExplorer() {
  return (
    <>
      <PageHeader
        icon={<FolderTree />}
        title="Explorateur de code"
        description="Parcourez l'arborescence du projet importé en trois volets : fichiers à gauche, code source au centre et métadonnées statiques à droite."
      />
      <RequireProject>{(id) => <ExplorerView key={id} projectId={id} />}</RequireProject>
    </>
  );
}

function filterTree(node: TreeNode, q: string): TreeNode | null {
  if (!q.trim()) return node;
  const term = q.toLowerCase();
  if (node.type === "file") {
    return node.name.toLowerCase().includes(term) || node.path.toLowerCase().includes(term) ? node : null;
  }
  const kids = (node.children ?? []).map((c) => filterTree(c, q)).filter((x): x is TreeNode => x !== null);
  if (kids.length > 0 || node.name.toLowerCase().includes(term)) {
    return { ...node, children: kids };
  }
  return null;
}

function ExplorerView({ projectId }: { projectId: string }) {
  const tree = useApi<TreeNode>(`/api/projects/${projectId}/tree`);
  const analysis = useApi<Analysis>(`/api/projects/${projectId}/analysis`);
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<string | null>(null);

  const fileQuery = useApi<{ path: string; content: string }>(
    selected ? `/api/projects/${projectId}/file?path=${encodeURIComponent(selected)}` : null,
  );
  const toast = useToast();

  const filteredTree = useMemo(() => (tree.data ? filterTree(tree.data, q) : null), [tree.data, q]);
  const modMap = useMemo(() => {
    const m = new Map<string, ModuleInfo>();
    (analysis.data?.modules ?? []).forEach((x) => m.set(x.path, x));
    return m;
  }, [analysis.data]);

  const fileMeta = useMemo(
    () => (analysis.data?.files ?? []).find((f) => f.path === selected) ?? null,
    [analysis.data, selected],
  );
  const mod = selected ? modMap.get(selected) ?? null : null;
  const lineCount = fileQuery.data ? fileQuery.data.content.split("\n").length : mod?.lines ?? 0;

  if (tree.loading && !tree.data) return <Spinner label="Chargement de l'arborescence…" />;
  if (tree.error) return <ErrorAlert error={tree.error} />;

  const copyCode = async () => {
    if (!fileQuery.data?.content) return;
    await navigator.clipboard.writeText(fileQuery.data.content);
    toast.success("Code copié", selected ?? undefined);
  };

  return (
    <div className="grid gap-4 lg:grid-cols-[270px_minmax(0,1fr)_320px]">
      {/* Colonne gauche : Arborescence */}
      <Card className="flex h-[74vh] flex-col overflow-hidden">
        <CardHeader title="Fichiers" icon={<Folder />} className="py-3" />
        <div className="border-b border-[var(--border-subtle)] p-2.5">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
            <Input className="h-8 pl-8 text-xs" placeholder="Rechercher un fichier…" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
        </div>
        <div className="flex-1 overflow-auto p-2">
          {filteredTree ? (
            <TreeBranch node={filteredTree} depth={0} selected={selected} onSelect={setSelected} modMap={modMap} forceOpen={!!q.trim()} />
          ) : (
            <Empty title="Aucun fichier trouvé" />
          )}
        </div>
      </Card>

      {/* Colonne centrale : Aperçu du code */}
      <Card className="flex h-[74vh] min-w-0 flex-col overflow-hidden">
        <CardHeader
          title={<span className="truncate font-mono text-sm">{selected ?? "Aucun fichier sélectionné"}</span>}
          description={selected ? `${fileMeta?.language ?? mod?.language ?? "texte"} · lecture seule (jamais exécuté)` : "Cliquez sur un fichier dans l'arborescence"}
          icon={<FileCode2 />}
          className="py-3"
          actions={
            fileQuery.data ? (
              <Button size="sm" variant="secondary" onClick={copyCode}>
                <Copy /> Copier
              </Button>
            ) : undefined
          }
        />
        <div className="flex-1 overflow-auto p-4">
          {!selected ? (
            <Empty icon={<FileCode2 />} title="Sélectionnez un fichier">
              Son contenu avec numérotation des lignes et ses informations d'analyse apparaîtront ici.
            </Empty>
          ) : fileQuery.loading ? (
            <Spinner />
          ) : fileQuery.error ? (
            <ErrorAlert error={fileQuery.error} />
          ) : fileQuery.data ? (
            <CodeBlock code={fileQuery.data.content} lineNumbers maxHeight="100%" />
          ) : null}
        </div>
      </Card>

      {/* Colonne droite : Informations du fichier */}
      <Card className="flex h-[74vh] flex-col overflow-hidden">
        <CardHeader title="Détails du fichier" icon={<Info />} className="py-3" />
        <div className="flex-1 space-y-4 overflow-auto p-4 text-xs">
          {!selected ? (
            <Empty title="Aucun fichier sélectionné" />
          ) : (
            <>
              <div className="space-y-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-3">
                <MetaRow label="Langage" value={<Badge tone="violet">{mod?.language ?? fileMeta?.language ?? "Autre / texte"}</Badge>} />
                <MetaRow label="Lignes" value={<span className="font-mono">{lineCount}</span>} />
                <MetaRow label="Taille" value={bytes(fileMeta?.size)} />
                <MetaRow label="Fonctions" value={mod ? mod.functions.length : "—"} />
                <MetaRow label="Classes" value={mod ? mod.classes.length : "—"} />
                <MetaRow label="Imports" value={mod ? mod.imports.length : "—"} />
              </div>

              {mod ? (
                <>
                  <DocCoverageBox mod={mod} />

                  <div>
                    <div className="mb-1.5 font-semibold uppercase tracking-wider text-[11px] text-[var(--text-muted)]">
                      Docstrings / Commentaires structurés
                    </div>
                    {mod.docstring ? (
                      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-2.5 text-[var(--text-secondary)]">
                        {mod.docstring}
                      </div>
                    ) : (
                      <Alert tone="info">
                        Aucune docstring de module. Note : l'analyseur statique extrait les docstrings officielles, pas les commentaires libres (# / //).
                      </Alert>
                    )}
                  </div>

                  <div>
                    <div className="mb-1.5 font-semibold uppercase tracking-wider text-[11px] text-[var(--text-muted)]">
                      Fonctions détectées ({mod.functions.length})
                    </div>
                    {mod.functions.length ? (
                      <div className="space-y-1.5">
                        {mod.functions.map((f) => (
                          <div key={f.qualname} className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-2">
                            <div className="flex items-center justify-between gap-2">
                              <span className="truncate font-mono text-[var(--text-primary)]">{f.name}</span>
                              <Badge tone={f.docstring ? "green" : "red"}>{f.docstring ? "doc" : "sans doc"}</Badge>
                            </div>
                            <div className="mt-0.5 text-[10px] text-[var(--text-muted)]">
                              L{f.start_line}–{f.end_line}
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="text-[var(--text-muted)]">Aucune fonction top-level.</div>
                    )}
                  </div>

                  <div>
                    <div className="mb-1.5 font-semibold uppercase tracking-wider text-[11px] text-[var(--text-muted)]">
                      Classes détectées ({mod.classes.length})
                    </div>
                    {mod.classes.length ? (
                      <div className="space-y-1.5">
                        {mod.classes.map((c) => (
                          <div key={c.name} className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-2">
                            <div className="flex items-center justify-between gap-2">
                              <span className="truncate font-mono text-[var(--text-primary)]">{c.name}</span>
                              <Badge tone={c.docstring ? "green" : "amber"}>{c.methods.length} méth.</Badge>
                            </div>
                            <div className="mt-0.5 text-[10px] text-[var(--text-muted)]">
                              L{c.start_line}–{c.end_line}
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="text-[var(--text-muted)]">Aucune classe.</div>
                    )}
                  </div>

                  <div>
                    <div className="mb-1.5 font-semibold uppercase tracking-wider text-[11px] text-[var(--text-muted)]">
                      Imports ({mod.imports.length})
                    </div>
                    {mod.imports.length ? (
                      <div className="space-y-1">
                        {mod.imports.map((imp, idx) => (
                          <div key={idx} className="truncate rounded-md bg-[var(--bg-subtle)] px-2 py-1 font-mono text-[11px] text-[var(--text-secondary)]">
                            L{imp.line}: {imp.module || imp.names.join(", ")}
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="text-[var(--text-muted)]">Aucun import.</div>
                    )}
                  </div>
                </>
              ) : (
                <Alert tone="info">Fichier non analysé comme module source (config, Markdown ou langage non supporté).</Alert>
              )}
            </>
          )}
        </div>
      </Card>
    </div>
  );
}

function DocCoverageBox({ mod }: { mod: ModuleInfo }) {
  const symbols = [...mod.functions, ...mod.classes, ...mod.classes.flatMap((c) => c.methods)];
  const total = symbols.length + 1;
  const documented = (mod.docstring ? 1 : 0) + symbols.filter((s) => !!s.docstring).length;
  const pct = Math.round((documented / total) * 100);
  return (
    <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-3">
      <div className="mb-1.5 flex items-center justify-between">
        <span className="font-medium text-[var(--text-primary)]">État de documentation</span>
        <Badge tone={pct >= 75 ? "green" : pct >= 40 ? "amber" : "red"}>{pct} %</Badge>
      </div>
      <Progress value={pct} />
      <div className="mt-1.5 text-[11px] text-[var(--text-muted)]">
        {documented} / {total} éléments (module, classes, fonctions/méthodes) documentés
      </div>
    </div>
  );
}

function MetaRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-2">
      <span className="text-[var(--text-muted)]">{label}</span>
      <span className="text-[var(--text-primary)]">{value}</span>
    </div>
  );
}

function TreeBranch({
  node,
  depth,
  selected,
  onSelect,
  modMap,
  forceOpen,
}: {
  node: TreeNode;
  depth: number;
  selected: string | null;
  onSelect: (p: string) => void;
  modMap: Map<string, ModuleInfo>;
  forceOpen: boolean;
}) {
  const [open, setOpen] = useState(depth < 2);
  const isOpen = forceOpen || open;

  if (node.type === "file") {
    const mod = modMap.get(node.path);
    return (
      <button
        type="button"
        onClick={() => onSelect(node.path)}
        className={cn(
          "flex w-full items-center gap-1.5 rounded-lg px-2 py-1 text-left text-xs transition",
          selected === node.path
            ? "bg-violet-500/20 font-medium text-[var(--text-primary)]"
            : "text-[var(--text-muted)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]",
        )}
        style={{ paddingLeft: depth * 12 + 8 }}
      >
        {node.language ? <FileCode2 className="size-3.5 shrink-0 text-violet-500 dark:text-violet-300" /> : <File className="size-3.5 shrink-0" />}
        <span className="flex-1 truncate">{node.name}</span>
        {mod && <span className={cn("size-1.5 rounded-full", mod.docstring ? "bg-emerald-400" : "bg-amber-400")} title={mod.docstring ? "Documenté" : "Sans docstring module"} />}
      </button>
    );
  }
  return (
    <div>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="flex w-full items-center gap-1 rounded-lg px-2 py-1 text-left text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
        style={{ paddingLeft: depth * 12 + 4 }}
      >
        {isOpen ? <ChevronDown className="size-3.5 shrink-0" /> : <ChevronRight className="size-3.5 shrink-0" />}
        <Folder className="size-3.5 shrink-0 text-sky-500 dark:text-sky-300" />
        <span className="truncate">{node.name || "/"}</span>
      </button>
      {isOpen &&
        node.children?.map((c) => (
          <TreeBranch key={c.path + c.name} node={c} depth={depth + 1} selected={selected} onSelect={onSelect} modMap={modMap} forceOpen={forceOpen} />
        ))}
    </div>
  );
}
