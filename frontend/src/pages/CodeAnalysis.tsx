import { ChevronDown, ChevronRight, Code2, File, FileCode2, Folder, Package, RefreshCw, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Empty, ErrorAlert, Progress, Spinner, Stat } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { CodeBlock, PageHeader, RequireProject, Table, Tabs, Td, Th, Tr } from "@/components/ui/misc";
import { api, type Analysis, type FunctionInfo, type ModuleInfo, type TreeNode } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useProjects } from "@/lib/project-context";
import { cn } from "@/lib/utils";

export default function CodeAnalysis() {
  return (
    <>
      <PageHeader icon={<Code2 />} title="Code Analysis" description="Static analysis (Python AST, Tree-sitter for JS/TS/Java): structure, symbols, signatures, docstrings, imports and dependencies." />
      <RequireProject>{(id) => <AnalysisView key={id} projectId={id} />}</RequireProject>
    </>
  );
}

function AnalysisView({ projectId }: { projectId: string }) {
  const { refresh } = useProjects();
  const { data, error, loading, reload } = useApi<Analysis>(`/api/projects/${projectId}/analysis`);
  const tree = useApi<TreeNode>(`/api/projects/${projectId}/tree`);
  const [selected, setSelected] = useState<string | null>(null);
  const [tab, setTab] = useState<"modules" | "dependencies" | "coverage" | "issues">("modules");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const reanalyze = async () => {
    setBusy(true);
    setErr(null);
    try {
      await api.post(`/api/projects/${projectId}/analyze`);
      await Promise.all([reload(), tree.reload(), refresh()]);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (loading) return <Spinner label="Loading analysis…" />;
  if (error)
    return (
      <Card>
        <Empty title="No analysis available" action={<Button onClick={reanalyze} loading={busy}>Analyse now</Button>}>
          {error.message}
        </Empty>
      </Card>
    );
  if (!data) return null;
  const s = data.summary;
  const module = data.modules.find((m) => m.path === selected) ?? null;

  return (
    <>
      <div className="mb-4 flex justify-end">
        <Button variant="secondary" onClick={reanalyze} loading={busy}>
          <RefreshCw /> Re-analyse
        </Button>
      </div>
      <ErrorAlert error={err} />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Files" value={s.files} hint={`${data.skipped.length} skipped`} />
        <Stat label="Modules" value={s.modules} accent="blue" />
        <Stat label="Functions" value={s.functions} accent="pink" />
        <Stat label="Classes" value={s.classes} accent="green" />
        <Stat label="Endpoints" value={s.endpoints} accent="amber" />
        <Stat label="Doc coverage" value={`${s.doc_score} %`} hint={`${data.coverage.documented}/${data.coverage.total} symbols`} />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[300px_1fr]">
        <Card className="h-fit lg:sticky lg:top-20">
          <CardHeader title="Project tree" icon={<Folder />} description={`analysed in ${data.duration_sec}s`} />
          <div className="max-h-[70vh] overflow-auto p-2">
            {tree.data ? <TreeView node={tree.data} depth={0} selected={selected} onSelect={setSelected} /> : <Spinner />}
          </div>
        </Card>
        <div className="min-w-0 space-y-6">
          {module ? (
            <ModuleDetail projectId={projectId} module={module} onClose={() => setSelected(null)} />
          ) : selected ? (
            <FileOnly projectId={projectId} path={selected} />
          ) : null}
          <Card>
            <CardHeader
              title="Project overview"
              actions={
                <Tabs
                  value={tab}
                  onChange={setTab}
                  items={[
                    { value: "modules", label: "Modules", count: data.modules.length },
                    { value: "dependencies", label: "Dependencies", count: data.dependencies.external_packages.length },
                    { value: "coverage", label: "Undocumented", count: data.coverage.undocumented.length },
                    { value: "issues", label: "Parse issues", count: data.errors.length + data.skipped.length },
                  ]}
                />
              }
            />
            {tab === "modules" && <ModuleTable modules={data.modules} onSelect={setSelected} />}
            {tab === "dependencies" && <Dependencies data={data} />}
            {tab === "coverage" && (
              <CardBody>
                <Progress value={s.doc_score} className="mb-4" />
                {data.coverage.undocumented.length ? (
                  <ul className="space-y-1 font-mono text-xs text-slate-300">
                    {data.coverage.undocumented.map((u) => (
                      <li key={u}>• {u}</li>
                    ))}
                  </ul>
                ) : (
                  <Alert tone="success">Every public symbol has a docstring.</Alert>
                )}
              </CardBody>
            )}
            {tab === "issues" && (
              <CardBody className="space-y-2 text-sm">
                {data.errors.map((e) => (
                  <Alert key={e} tone="warning">{e}</Alert>
                ))}
                {data.skipped.map((e) => (
                  <div key={e} className="font-mono text-xs text-slate-400">skipped: {e}</div>
                ))}
                {!data.errors.length && !data.skipped.length && <Alert tone="success">No parse error, no skipped file.</Alert>}
              </CardBody>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}

function TreeView({ node, depth, selected, onSelect }: { node: TreeNode; depth: number; selected: string | null; onSelect: (p: string) => void }) {
  const [open, setOpen] = useState(depth < 2);
  if (node.type === "file")
    return (
      <button
        onClick={() => onSelect(node.path)}
        className={cn(
          "flex w-full items-center gap-1.5 rounded-lg px-2 py-1 text-left text-xs transition",
          selected === node.path ? "bg-violet-500/20 text-white" : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-200",
        )}
        style={{ paddingLeft: depth * 12 + 8 }}
      >
        {node.language ? <FileCode2 className="size-3.5 text-violet-300" /> : <File className="size-3.5" />}
        <span className="truncate">{node.name}</span>
      </button>
    );
  return (
    <div>
      <button
        onClick={() => setOpen(!open)}
        className="flex w-full items-center gap-1 rounded-lg px-2 py-1 text-left text-xs font-medium text-slate-300 hover:bg-white/[0.04]"
        style={{ paddingLeft: depth * 12 + 4 }}
      >
        {open ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}
        <Folder className="size-3.5 text-sky-300" />
        <span className="truncate">{node.name || "/"}</span>
      </button>
      {open && node.children?.map((c) => <TreeView key={c.path + c.name} node={c} depth={depth + 1} selected={selected} onSelect={onSelect} />)}
    </div>
  );
}

function ModuleTable({ modules, onSelect }: { modules: ModuleInfo[]; onSelect: (p: string) => void }) {
  const [q, setQ] = useState("");
  const rows = useMemo(() => modules.filter((m) => m.path.toLowerCase().includes(q.toLowerCase())), [modules, q]);
  return (
    <>
      <div className="relative border-b border-white/[0.05] p-3">
        <Search className="absolute left-6 top-1/2 size-4 -translate-y-1/2 text-slate-500" />
        <Input className="pl-9" placeholder="Filter modules…" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <Table>
        <thead>
          <tr>
            <Th>Module</Th>
            <Th>Language</Th>
            <Th className="text-right">Lines</Th>
            <Th className="text-right">Functions</Th>
            <Th className="text-right">Classes</Th>
            <Th className="text-right">Endpoints</Th>
            <Th>Docstring</Th>
          </tr>
        </thead>
        <tbody>
          {rows.map((m) => (
            <Tr key={m.path} className="cursor-pointer" onClick={() => onSelect(m.path)}>
              <Td className="font-mono text-xs text-violet-200">{m.path}</Td>
              <Td>
                <Badge>{m.language}</Badge>
              </Td>
              <Td className="text-right tabular-nums">{m.lines}</Td>
              <Td className="text-right tabular-nums">{m.functions.length}</Td>
              <Td className="text-right tabular-nums">{m.classes.length}</Td>
              <Td className="text-right tabular-nums">{m.endpoints?.length ?? 0}</Td>
              <Td>{m.parse_error ? <Badge tone="red">parse error</Badge> : m.docstring ? <Badge tone="green">yes</Badge> : <Badge>no</Badge>}</Td>
            </Tr>
          ))}
        </tbody>
      </Table>
    </>
  );
}

function Dependencies({ data }: { data: Analysis }) {
  const ext = data.dependencies.external_packages;
  const max = Math.max(1, ...ext.map((e) => e.import_count));
  return (
    <CardBody className="grid gap-6 md:grid-cols-2">
      <div>
        <h4 className="mb-3 flex items-center gap-2 text-sm font-medium text-white">
          <Package className="size-4 text-violet-300" /> External packages (from imports)
        </h4>
        <div className="space-y-2">
          {ext.map((e) => (
            <div key={e.name} className="text-xs">
              <div className="mb-1 flex justify-between">
                <span className="font-mono text-slate-200">{e.name}</span>
                <span className="text-slate-500">{e.import_count} import(s)</span>
              </div>
              <Progress value={(100 * e.import_count) / max} />
            </div>
          ))}
          {!ext.length && <div className="text-sm text-slate-500">No external import.</div>}
        </div>
      </div>
      <div>
        <h4 className="mb-3 text-sm font-medium text-white">Internal imports ({data.dependencies.internal_edges.length})</h4>
        <div className="max-h-80 space-y-1 overflow-auto font-mono text-xs">
          {data.dependencies.internal_edges.map((e, i) => (
            <div key={i} className="text-slate-400">
              <span className="text-slate-200">{e.source}</span> → <span className="text-sky-300">{e.target}</span>
            </div>
          ))}
        </div>
        <h4 className="mb-2 mt-5 text-sm font-medium text-white">Manifests</h4>
        <CodeBlock code={JSON.stringify(data.dependencies.manifests, null, 2)} maxHeight="14rem" />
      </div>
    </CardBody>
  );
}

function FileOnly({ projectId, path }: { projectId: string; path: string }) {
  const { data, error } = useApi<{ content: string }>(`/api/projects/${projectId}/file?path=${encodeURIComponent(path)}`);
  return (
    <Card>
      <CardHeader title={<span className="font-mono text-sm">{path}</span>} icon={<File />} />
      <CardBody>{error ? <ErrorAlert error={error} /> : data ? <CodeBlock code={data.content} /> : <Spinner />}</CardBody>
    </Card>
  );
}

function ModuleDetail({ projectId, module, onClose }: { projectId: string; module: ModuleInfo; onClose: () => void }) {
  const [view, setView] = useState<"symbols" | "source" | "imports">("symbols");
  const src = useApi<{ content: string }>(view === "source" ? `/api/projects/${projectId}/file?path=${encodeURIComponent(module.path)}` : null);
  return (
    <Card>
      <CardHeader
        title={<span className="font-mono text-sm">{module.path}</span>}
        icon={<FileCode2 />}
        description={`${module.language} · ${module.lines} lines · module ${module.module_name}`}
        actions={
          <>
            <Tabs
              value={view}
              onChange={setView}
              items={[
                { value: "symbols", label: "Symbols" },
                { value: "imports", label: "Imports", count: module.imports.length },
                { value: "source", label: "Source" },
              ]}
            />
            <Button size="sm" variant="ghost" onClick={onClose}>
              Close
            </Button>
          </>
        }
      />
      <CardBody className="space-y-4">
        {module.parse_error && <Alert tone="error" title="Parse error">{module.parse_error}</Alert>}
        {view === "symbols" && (
          <>
            {module.docstring && <p className="text-sm text-slate-300">{module.docstring}</p>}
            {module.functions.map((f) => (
              <FunctionCard key={f.qualname} fn={f} />
            ))}
            {module.classes.map((c) => (
              <div key={c.name} className="rounded-xl border border-white/[0.07] p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="green">{c.kind}</Badge>
                  <span className="font-mono font-semibold text-white">{c.name}</span>
                  {c.bases.length > 0 && <span className="text-xs text-slate-400">extends {c.bases.join(", ")}</span>}
                  <span className="ml-auto text-xs text-slate-500">
                    L{c.start_line}–{c.end_line}
                  </span>
                </div>
                <p className="mt-2 text-sm text-slate-400">{c.docstring || <em>No docstring.</em>}</p>
                {c.attributes.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {c.attributes.map((a) => (
                      <Badge key={a.name}>
                        {a.name}
                        {a.type ? `: ${a.type}` : ""}
                      </Badge>
                    ))}
                  </div>
                )}
                <div className="mt-3 space-y-3 border-l border-white/10 pl-4">
                  {c.methods.map((m) => (
                    <FunctionCard key={m.qualname} fn={m} />
                  ))}
                </div>
              </div>
            ))}
            {!module.functions.length && !module.classes.length && <div className="text-sm text-slate-500">No function or class in this module.</div>}
          </>
        )}
        {view === "imports" && (
          <Table>
            <thead>
              <tr>
                <Th>Module</Th>
                <Th>Names</Th>
                <Th>Line</Th>
              </tr>
            </thead>
            <tbody>
              {module.imports.map((i, k) => (
                <Tr key={k}>
                  <Td className="font-mono text-xs">{i.is_relative ? `(relative) ${i.module}` : i.module}</Td>
                  <Td className="font-mono text-xs">{i.names.join(", ") || "—"}</Td>
                  <Td>{i.line}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
        {view === "source" && (src.data ? <CodeBlock code={src.data.content} maxHeight="40rem" /> : src.error ? <ErrorAlert error={src.error} /> : <Spinner />)}
      </CardBody>
    </Card>
  );
}

function FunctionCard({ fn }: { fn: FunctionInfo }) {
  return (
    <div className="rounded-xl bg-white/[0.02] p-3">
      <div className="flex flex-wrap items-center gap-2">
        {fn.is_async && <Badge tone="violet">async</Badge>}
        {fn.visibility !== "public" && <Badge>{fn.visibility}</Badge>}
        <code className="font-mono text-[13px] text-sky-200">{fn.signature}</code>
        <span className="ml-auto text-xs text-slate-500">
          L{fn.start_line}–{fn.end_line}
        </span>
      </div>
      {fn.decorators.length > 0 && <div className="mt-1 font-mono text-[11px] text-amber-200/80">{fn.decorators.map((d) => "@" + d).join("  ")}</div>}
      <p className="mt-1.5 whitespace-pre-line text-xs text-slate-400">{fn.docstring || <em className="text-rose-300/80">Undocumented</em>}</p>
      {fn.raises.length > 0 && <div className="mt-1 text-[11px] text-rose-200/80">raises: {fn.raises.join(", ")}</div>}
    </div>
  );
}
