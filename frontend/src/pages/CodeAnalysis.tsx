import { Code2, Layers, Package, Play, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Empty, ErrorAlert, Progress, Spinner, Stat } from "@/components/ui/feedback";
import { Input, Select } from "@/components/ui/input";
import { CodeBlock, PageHeader, RequireProject, Table, Tabs, Td, Th, Tr } from "@/components/ui/misc";
import { api, type Analysis, type ClassInfo, type FunctionInfo, type ModuleInfo } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useProjects } from "@/lib/project-context";
import { useToast } from "@/lib/toast-context";

export default function CodeAnalysis() {
  return (
    <>
      <PageHeader
        icon={<Code2 />}
        title="Analyse du code"
        description="Résultats de l'analyse statique (AST Python et Tree-sitter JS/TS/Java) : langages, frameworks, fonctions, classes, méthodes, imports, dépendances et couverture."
      />
      <RequireProject>{(id) => <AnalysisView key={id} projectId={id} />}</RequireProject>
    </>
  );
}

function AnalysisView({ projectId }: { projectId: string }) {
  const { refresh } = useProjects();
  const toast = useToast();
  const { data, error, loading, reload } = useApi<Analysis>(`/api/projects/${projectId}/analysis`);
  const [tab, setTab] = useState<"summary" | "functions" | "classes" | "dependencies" | "undocumented">("summary");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [langFilter, setLangFilter] = useState("");
  const [docFilter, setDocFilter] = useState<"" | "yes" | "no">("");

  const analyze = async () => {
    setBusy(true);
    setErr(null);
    try {
      await api.post(`/api/projects/${projectId}/analyze`);
      await Promise.all([reload(), refresh()]);
      toast.success("Analyse statique terminée");
    } catch (e) {
      const msg = (e as Error).message;
      setErr(msg);
      toast.error("Erreur d'analyse", msg);
    } finally {
      setBusy(false);
    }
  };

  const allFunctions = useMemo(() => {
    const out: { module: string; language: string; fn: FunctionInfo }[] = [];
    for (const m of data?.modules ?? []) {
      for (const f of m.functions) out.push({ module: m.path, language: m.language, fn: f });
      for (const c of m.classes) for (const meth of c.methods) out.push({ module: m.path, language: m.language, fn: meth });
    }
    return out;
  }, [data]);

  const allClasses = useMemo(() => {
    const out: { module: string; language: string; cls: ClassInfo }[] = [];
    for (const m of data?.modules ?? []) {
      for (const c of m.classes) out.push({ module: m.path, language: m.language, cls: c });
    }
    return out;
  }, [data]);

  const allImports = useMemo(() => {
    const out: { module: string; importMod: string; names: string[]; line: number; isRelative: boolean }[] = [];
    for (const m of data?.modules ?? []) {
      for (const i of m.imports) out.push({ module: m.path, importMod: i.module, names: i.names, line: i.line, isRelative: i.is_relative });
    }
    return out;
  }, [data]);

  const frameworks = useMemo(() => {
    const set = new Set<string>();
    for (const e of data?.endpoints ?? []) if (e.framework) set.add(e.framework);
    for (const p of data?.dependencies.external_packages ?? []) {
      const n = p.name.toLowerCase();
      if (["fastapi", "flask", "django", "express", "react", "vite", "sqlalchemy", "pydantic", "spring"].includes(n)) set.add(p.name);
    }
    return [...set];
  }, [data]);

  const filteredFunctions = useMemo(
    () =>
      allFunctions.filter(
        (item) =>
          (!langFilter || item.language === langFilter) &&
          (!docFilter || (docFilter === "yes" ? !!item.fn.docstring : !item.fn.docstring)) &&
          (!q.trim() ||
            item.fn.qualname.toLowerCase().includes(q.toLowerCase()) ||
            item.fn.signature.toLowerCase().includes(q.toLowerCase()) ||
            item.module.toLowerCase().includes(q.toLowerCase())),
      ),
    [allFunctions, langFilter, docFilter, q],
  );

  const filteredClasses = useMemo(
    () =>
      allClasses.filter(
        (item) =>
          (!langFilter || item.language === langFilter) &&
          (!docFilter || (docFilter === "yes" ? !!item.cls.docstring : !item.cls.docstring)) &&
          (!q.trim() || item.cls.name.toLowerCase().includes(q.toLowerCase()) || item.module.toLowerCase().includes(q.toLowerCase())),
      ),
    [allClasses, langFilter, docFilter, q],
  );

  if (loading && !data) return <Spinner label="Chargement de l'analyse…" />;
  if (error)
    return (
      <Card>
        <Empty
          title="Aucune analyse disponible"
          action={
            <Button onClick={analyze} loading={busy}>
              <Play /> Lancer l'analyse
            </Button>
          }
        >
          {error.message}
        </Empty>
      </Card>
    );
  if (!data) return null;

  const s = data.summary;
  const methodsCount = allFunctions.filter((x) => x.fn.is_method).length;
  const undocumentedModules = data.modules.filter((m) => !m.docstring);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {Object.entries(data.languages).map(([lang, count]) => (
            <Badge key={lang} tone="blue">
              {lang} ({count})
            </Badge>
          ))}
          {frameworks.map((fw) => (
            <Badge key={fw} tone="violet">
              {fw}
            </Badge>
          ))}
        </div>
        <Button onClick={analyze} loading={busy}>
          <Play /> Lancer l'analyse
        </Button>
      </div>
      <ErrorAlert error={err} />

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Fichiers" value={s.files} hint={`${data.skipped.length} ignoré(s)`} />
        <Stat label="Modules" value={s.modules} accent="blue" hint={`analysés en ${data.duration_sec} s`} />
        <Stat label="Fonctions" value={s.functions} accent="pink" hint={`${methodsCount} méthode(s)`} />
        <Stat label="Classes" value={s.classes} accent="green" />
        <Stat label="Dépendances" value={s.external_packages} accent="amber" hint={`${data.dependencies.internal_edges.length} liens internes`} />
        <Stat label="Couverture doc" value={`${s.doc_score} %`} hint={`${data.coverage.documented}/${data.coverage.total} symboles`} />
      </div>

      <Card>
        <CardHeader
          title="Résultats détaillés"
          actions={
            <Tabs
              value={tab}
              onChange={setTab}
              items={[
                { value: "summary", label: "Résumé & Modules", count: data.modules.length },
                { value: "functions", label: "Fonctions & Méthodes", count: allFunctions.length },
                { value: "classes", label: "Classes", count: allClasses.length },
                { value: "dependencies", label: "Dépendances & Imports", count: allImports.length },
                { value: "undocumented", label: "Non documentés", count: data.coverage.undocumented.length },
              ]}
            />
          }
        />

        {(tab === "functions" || tab === "classes") && (
          <div className="flex flex-wrap gap-2 border-b border-[var(--border-subtle)] p-3">
            <div className="relative min-w-[200px] flex-1">
              <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-[var(--text-muted)]" />
              <Input className="pl-9" placeholder="Filtrer par nom, signature, fichier…" value={q} onChange={(e) => setQ(e.target.value)} />
            </div>
            <Select className="w-40" value={langFilter} onChange={(e) => setLangFilter(e.target.value)}>
              <option value="">Tous langages</option>
              {Object.keys(data.languages).map((l) => (
                <option key={l}>{l}</option>
              ))}
            </Select>
            <Select className="w-44" value={docFilter} onChange={(e) => setDocFilter(e.target.value as typeof docFilter)}>
              <option value="">Tout statut doc</option>
              <option value="yes">Documentés</option>
              <option value="no">Non documentés</option>
            </Select>
          </div>
        )}

        {tab === "summary" && (
          <CardBody className="space-y-6">
            <div className="grid gap-4 md:grid-cols-2">
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-4 space-y-2 text-sm">
                <div className="font-semibold text-[var(--text-primary)] flex items-center gap-2">
                  <Layers className="size-4 text-violet-500" /> Langages & Frameworks identifiés
                </div>
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {Object.entries(data.languages).map(([l, n]) => (
                    <Badge key={l} tone="blue">
                      {l} : {n} fichier(s)
                    </Badge>
                  ))}
                  {frameworks.length ? (
                    frameworks.map((f) => (
                      <Badge key={f} tone="violet">
                        Framework : {f}
                      </Badge>
                    ))
                  ) : (
                    <span className="text-xs text-[var(--text-muted)]">Aucun framework web détecté</span>
                  )}
                </div>
              </div>
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-4 space-y-2 text-sm">
                <div className="font-semibold text-[var(--text-primary)]">Synthèse de l'analyse</div>
                <div className="text-xs text-[var(--text-muted)]">
                  {data.coverage.documented} symboles documentés sur {data.coverage.total} ({s.doc_score} %) · {data.errors.length} erreur(s) de parsing · {data.skipped.length} fichier(s) ignoré(s).
                </div>
                <Progress value={s.doc_score} />
              </div>
            </div>

            <ModulesTable modules={data.modules} />
          </CardBody>
        )}

        {tab === "functions" && (
          <Table>
            <thead>
              <tr>
                <Th>Fonction / Méthode</Th>
                <Th>Signature</Th>
                <Th>Module</Th>
                <Th>Langage</Th>
                <Th>Lignes</Th>
                <Th>Doc</Th>
              </tr>
            </thead>
            <tbody>
              {filteredFunctions.map(({ module, language, fn }) => (
                <Tr key={`${module}:${fn.qualname}:${fn.start_line}`}>
                  <Td className="font-mono text-xs text-[var(--text-primary)]">
                    <div className="flex items-center gap-1.5">
                      {fn.name}
                      {fn.is_method && <Badge>méthode</Badge>}
                      {fn.is_async && <Badge tone="violet">async</Badge>}
                    </div>
                  </Td>
                  <Td className="max-w-md truncate font-mono text-xs">{fn.signature}</Td>
                  <Td className="font-mono text-xs text-[var(--text-muted)]">{module}</Td>
                  <Td>
                    <Badge>{language}</Badge>
                  </Td>
                  <Td className="text-xs tabular-nums">
                    L{fn.start_line}–{fn.end_line}
                  </Td>
                  <Td>{fn.docstring ? <Badge tone="green">oui</Badge> : <Badge tone="red">non</Badge>}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}

        {tab === "classes" && (
          <Table>
            <thead>
              <tr>
                <Th>Classe</Th>
                <Th>Héritage</Th>
                <Th>Module</Th>
                <Th className="text-right">Méthodes</Th>
                <Th className="text-right">Attributs</Th>
                <Th>Doc</Th>
              </tr>
            </thead>
            <tbody>
              {filteredClasses.map(({ module, cls }) => (
                <Tr key={`${module}:${cls.name}:${cls.start_line}`}>
                  <Td className="font-mono text-xs font-semibold text-[var(--text-primary)]">{cls.name}</Td>
                  <Td className="font-mono text-xs text-[var(--text-muted)]">{cls.bases.join(", ") || "—"}</Td>
                  <Td className="font-mono text-xs">{module}</Td>
                  <Td className="text-right tabular-nums">{cls.methods.length}</Td>
                  <Td className="text-right tabular-nums">{cls.attributes.length}</Td>
                  <Td>{cls.docstring ? <Badge tone="green">oui</Badge> : <Badge tone="red">non</Badge>}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}

        {tab === "dependencies" && (
          <CardBody className="grid gap-6 md:grid-cols-2">
            <div>
              <h4 className="mb-3 flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
                <Package className="size-4 text-violet-500" /> Packages externes ({data.dependencies.external_packages.length})
              </h4>
              <div className="space-y-2">
                {data.dependencies.external_packages.map((e) => (
                  <div key={e.name} className="rounded-lg bg-[var(--bg-subtle)] px-3 py-2 text-xs">
                    <div className="flex justify-between">
                      <span className="font-mono text-[var(--text-primary)]">{e.name}</span>
                      <span className="text-[var(--text-muted)]">{e.import_count} import(s)</span>
                    </div>
                  </div>
                ))}
                {!data.dependencies.external_packages.length && <div className="text-xs text-[var(--text-muted)]">Aucun package externe détecté.</div>}
              </div>

              <h4 className="mb-2 mt-5 text-sm font-semibold text-[var(--text-primary)]">Manifests détectés</h4>
              <CodeBlock code={JSON.stringify(data.dependencies.manifests, null, 2)} maxHeight="14rem" />
            </div>

            <div>
              <h4 className="mb-3 text-sm font-semibold text-[var(--text-primary)]">Imports détaillés ({allImports.length})</h4>
              <div className="max-h-96 overflow-auto rounded-xl border border-[var(--border-subtle)]">
                <Table>
                  <thead>
                    <tr>
                      <Th>Module source</Th>
                      <Th>Import</Th>
                      <Th>Ligne</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {allImports.slice(0, 150).map((imp, idx) => (
                      <Tr key={idx}>
                        <Td className="font-mono text-xs">{imp.module}</Td>
                        <Td className="font-mono text-xs">{imp.importMod || imp.names.join(", ")}</Td>
                        <Td className="text-xs">{imp.line}</Td>
                      </Tr>
                    ))}
                  </tbody>
                </Table>
              </div>
            </div>
          </CardBody>
        )}

        {tab === "undocumented" && (
          <CardBody className="space-y-4">
            <div>
              <h4 className="mb-2 text-sm font-semibold text-[var(--text-primary)]">
                Fichiers / modules sans docstring ({undocumentedModules.length})
              </h4>
              {undocumentedModules.length ? (
                <div className="flex flex-wrap gap-1.5">
                  {undocumentedModules.map((m) => (
                    <Badge key={m.path} tone="amber" className="font-mono">
                      {m.path}
                    </Badge>
                  ))}
                </div>
              ) : (
                <Alert tone="success">Tous les modules possèdent une docstring.</Alert>
              )}
            </div>

            <div>
              <h4 className="mb-2 text-sm font-semibold text-[var(--text-primary)]">
                Symboles non documentés ({data.coverage.undocumented.length})
              </h4>
              {data.coverage.undocumented.length ? (
                <div className="max-h-72 overflow-auto rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-3 font-mono text-xs space-y-1">
                  {data.coverage.undocumented.map((u) => (
                    <div key={u}>• {u}</div>
                  ))}
                </div>
              ) : (
                <Alert tone="success">Tous les symboles publics sont documentés.</Alert>
              )}
            </div>
          </CardBody>
        )}
      </Card>
    </div>
  );
}

function ModulesTable({ modules }: { modules: ModuleInfo[] }) {
  const [q, setQ] = useState("");
  const rows = useMemo(() => modules.filter((m) => m.path.toLowerCase().includes(q.toLowerCase())), [modules, q]);
  return (
    <div className="rounded-xl border border-[var(--border-subtle)]">
      <div className="relative border-b border-[var(--border-subtle)] p-3">
        <Search className="absolute left-6 top-1/2 size-4 -translate-y-1/2 text-[var(--text-muted)]" />
        <Input className="pl-9" placeholder="Filtrer les modules…" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <Table>
        <thead>
          <tr>
            <Th>Module</Th>
            <Th>Langage</Th>
            <Th className="text-right">Lignes</Th>
            <Th className="text-right">Fonctions</Th>
            <Th className="text-right">Classes</Th>
            <Th className="text-right">Endpoints</Th>
            <Th>Docstring</Th>
          </tr>
        </thead>
        <tbody>
          {rows.map((m) => (
            <Tr key={m.path}>
              <Td className="font-mono text-xs text-[var(--text-primary)]">{m.path}</Td>
              <Td>
                <Badge>{m.language}</Badge>
              </Td>
              <Td className="text-right tabular-nums">{m.lines}</Td>
              <Td className="text-right tabular-nums">{m.functions.length}</Td>
              <Td className="text-right tabular-nums">{m.classes.length}</Td>
              <Td className="text-right tabular-nums">{m.endpoints?.length ?? 0}</Td>
              <Td>{m.parse_error ? <Badge tone="red">erreur</Badge> : m.docstring ? <Badge tone="green">oui</Badge> : <Badge tone="amber">non</Badge>}</Td>
            </Tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}
