import { BookOpenText, CheckCircle2, Download, FileDown, FileText, GitPullRequestArrow, Printer, Sparkles, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Empty, ErrorAlert, Spinner } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/input";
import { CodeBlock, DiffView, Markdown, PageHeader, RequireProject, Tabs } from "@/components/ui/misc";
import { api, downloadFile, type DocMeta, type Preview, type RuntimeSettings } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useProjects } from "@/lib/project-context";
import { cn, downloadBlob, formatDate } from "@/lib/utils";

const APPLICABLE = ["readme", "api", "architecture", "openapi_json", "openapi_yaml"];

interface GenResult {
  mode: string;
  model: string | null;
  llm_calls: number;
  llm_time_ms: number;
  duration_ms: number;
  warnings: string[];
  documents: { kind: string; filename: string; valid: boolean }[];
}

export default function Documentation() {
  return (
    <>
      <PageHeader
        icon={<BookOpenText />}
        title="Documentation"
        description="Generate Markdown, README, OpenAPI and architecture documents. Facts come from static analysis; an LLM (Ollama) may only write descriptions. Documents are proposals until you apply them."
      />
      <RequireProject>{(id) => <DocsView key={id} projectId={id} />}</RequireProject>
    </>
  );
}

function DocsView({ projectId }: { projectId: string }) {
  const { refresh } = useProjects();
  const settings = useApi<{ runtime: RuntimeSettings }>("/api/settings");
  const docs = useApi<DocMeta[]>(`/api/projects/${projectId}/docs`);
  const [mode, setMode] = useState<"static" | "ollama" | "finetuned">("static");
  const [model, setModel] = useState("");
  const [maxItems, setMaxItems] = useState(25);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<GenResult | null>(null);
  const [active, setActive] = useState<string>("readme");
  const [view, setView] = useState<"rendered" | "raw" | "diff">("rendered");

  useEffect(() => {
    if (settings.data) {
      setMode(settings.data.runtime.generation_mode);
      setMaxItems(settings.data.runtime.max_llm_items);
    }
  }, [settings.data]);

  const generate = async () => {
    setBusy("generate");
    setError(null);
    try {
      const r = await api.post<GenResult>(`/api/projects/${projectId}/docs/generate`, {
        mode,
        model: model.trim() || null,
        max_llm_items: mode === "static" ? null : maxItems,
      });
      setResult(r);
      await docs.reload();
      refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const exportZip = async () => {
    setBusy("zip");
    try {
      const { blob, filename } = await downloadFile(`/api/projects/${projectId}/docs-export`);
      downloadBlob(blob, filename);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const list = docs.data ?? [];
  const current = list.find((d) => d.kind === active) ?? list[0];

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader title="Generate documentation" icon={<Sparkles />} />
        <CardBody>
          <div className="grid gap-4 md:grid-cols-4">
            <Field label="Generation mode">
              <Select value={mode} onChange={(e) => setMode(e.target.value as typeof mode)}>
                <option value="static">Static analysis only (no LLM)</option>
                <option value="ollama">Ollama base model</option>
                <option value="finetuned">Fine-tuned model (Ollama)</option>
              </Select>
            </Field>
            <Field label="Model override" hint={mode === "static" ? "Not used in static mode" : "Empty = model from Settings"}>
              <Input
                disabled={mode === "static"}
                value={model}
                onChange={(e) => setModel(e.target.value)}
                placeholder={mode === "finetuned" ? settings.data?.runtime.ollama_finetuned_model : settings.data?.runtime.ollama_model}
              />
            </Field>
            <Field label="Max LLM calls" hint="Undocumented symbols are served first">
              <Input type="number" min={0} max={500} disabled={mode === "static"} value={maxItems} onChange={(e) => setMaxItems(Number(e.target.value))} />
            </Field>
            <div className="flex items-end gap-2">
              <Button className="flex-1" onClick={generate} loading={busy === "generate"}>
                <Sparkles /> Generate
              </Button>
              <Button variant="secondary" onClick={exportZip} loading={busy === "zip"} disabled={!list.length} title="Download all as ZIP">
                <FileDown />
              </Button>
            </div>
          </div>
          {busy === "generate" && mode !== "static" && (
            <Alert className="mt-4" tone="info">The LLM is generating descriptions; on CPU this can take several minutes.</Alert>
          )}
          <div className="mt-4 space-y-2">
            <ErrorAlert error={error} />
            {result && (
              <Alert tone={result.warnings.length ? "warning" : "success"} title={`${result.documents.length} documents generated in ${(result.duration_ms / 1000).toFixed(1)} s`}>
                Mode {result.mode}
                {result.model ? ` · ${result.model}` : ""} · {result.llm_calls} LLM call(s) ({(result.llm_time_ms / 1000).toFixed(1)} s)
                {result.warnings.length > 0 && (
                  <details className="mt-1">
                    <summary className="cursor-pointer">{result.warnings.length} warning(s)</summary>
                    <ul className="mt-1 list-disc pl-5 text-xs">
                      {result.warnings.slice(0, 30).map((w, i) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                  </details>
                )}
              </Alert>
            )}
          </div>
        </CardBody>
      </Card>

      {docs.loading ? (
        <Spinner />
      ) : !list.length ? (
        <Card>
          <Empty icon={<FileText />} title="No documentation generated yet">
            Choose a mode and click Generate.
          </Empty>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
          <Card className="h-fit">
            <CardHeader title="Documents" />
            <div className="p-2">
              {list.map((d) => (
                <button
                  key={d.kind}
                  onClick={() => setActive(d.kind)}
                  className={cn(
                    "flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm transition",
                    current?.kind === d.kind ? "bg-violet-500/20 text-white" : "text-slate-400 hover:bg-white/[0.04]",
                  )}
                >
                  {d.valid ? <CheckCircle2 className="size-4 text-emerald-400" /> : <XCircle className="size-4 text-rose-400" />}
                  <span className="flex-1 truncate font-mono text-xs">{d.filename}</span>
                  <span className="text-[10px] text-slate-500">{(d.size / 1024).toFixed(1)}k</span>
                </button>
              ))}
            </div>
          </Card>
          {current && <DocViewer key={current.kind} projectId={projectId} meta={current} view={view} setView={setView} onApplied={docs.reload} />}
        </div>
      )}
    </div>
  );
}

function DocViewer({
  projectId,
  meta,
  view,
  setView,
  onApplied,
}: {
  projectId: string;
  meta: DocMeta;
  view: "rendered" | "raw" | "diff";
  setView: (v: "rendered" | "raw" | "diff") => void;
  onApplied: () => void;
}) {
  const doc = useApi<{ content: string }>(`/api/projects/${projectId}/docs/${meta.kind}`);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "success" | "error" | "warning"; text: string } | null>(null);
  const applicable = APPLICABLE.includes(meta.kind);
  const isMd = meta.filename.endsWith(".md");

  useEffect(() => {
    if (view !== "diff" || !applicable) return;
    api.post<Preview[]>(`/api/projects/${projectId}/docs/preview`, { kinds: [meta.kind] }).then((p) => setPreview(p[0] ?? null)).catch((e) => setMsg({ tone: "error", text: e.message }));
  }, [view, applicable, projectId, meta.kind]);

  const download = async () => {
    try {
      const { blob, filename } = await downloadFile(`/api/projects/${projectId}/docs/${meta.kind}/download`);
      downloadBlob(blob, filename);
    } catch (e) {
      setMsg({ tone: "error", text: (e as Error).message });
    }
  };

  const exportHtml = (print: boolean) => {
    const el = document.getElementById("doc-render");
    if (!el) return;
    const html = `<!doctype html><html><head><meta charset="utf-8"><title>${meta.filename}</title><style>
      body{font-family:Segoe UI,system-ui,sans-serif;max-width:900px;margin:40px auto;padding:0 24px;color:#1e293b;line-height:1.6}
      table{border-collapse:collapse;width:100%;margin:12px 0}th,td{border:1px solid #cbd5e1;padding:6px 10px;text-align:left;font-size:13px}
      code{background:#f1f5f9;padding:1px 4px;border-radius:4px;font-size:.9em}pre{background:#0f172a;color:#e2e8f0;padding:14px;border-radius:8px;overflow:auto}
      pre code{background:none;color:inherit}h2{border-bottom:1px solid #e2e8f0;padding-bottom:4px}</style></head><body>${el.innerHTML}</body></html>`;
    if (print) {
      const w = window.open("", "_blank");
      if (!w) return setMsg({ tone: "warning", text: "Pop-up blocked: allow pop-ups to export as PDF." });
      w.document.write(html);
      w.document.close();
      w.focus();
      setTimeout(() => w.print(), 300);
    } else downloadBlob(new Blob([html], { type: "text/html" }), meta.filename.replace(/\.md$/, ".html"));
  };

  const apply = async () => {
    if (!confirm(`Write ${meta.filename} into the project? The current file (if any) is backed up first.`)) return;
    setBusy("apply");
    try {
      const r = await api.post<{ written: string[]; refused: { kind: string; reason: string }[]; backup: string | null }>(`/api/projects/${projectId}/docs/apply`, {
        kinds: [meta.kind],
      });
      if (r.written.length) setMsg({ tone: "success", text: `Written: ${r.written.join(", ")}${r.backup ? ` — backup in ${r.backup}` : ""}` });
      else setMsg({ tone: "warning", text: r.refused.map((x) => x.reason).join("; ") });
      onApplied();
    } catch (e) {
      setMsg({ tone: "error", text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  };

  return (
    <Card className="min-w-0">
      <CardHeader
        title={<span className="font-mono">{meta.filename}</span>}
        description={`${meta.mode}${meta.model ? " · " + meta.model : ""} · ${formatDate(meta.created_at)}`}
        actions={
          <>
            <Tabs
              value={view}
              onChange={setView}
              items={[
                { value: "rendered", label: "Rendered", disabled: !isMd },
                { value: "raw", label: "Raw" },
                { value: "diff", label: "Diff vs project", disabled: !applicable },
              ]}
            />
            <Button size="sm" variant="secondary" onClick={download}>
              <Download /> File
            </Button>
            {isMd && (
              <>
                <Button size="sm" variant="secondary" onClick={() => exportHtml(false)} disabled={view !== "rendered"} title="Switch to Rendered to export">
                  HTML
                </Button>
                <Button size="sm" variant="secondary" onClick={() => exportHtml(true)} disabled={view !== "rendered"} title="Print / save as PDF">
                  <Printer /> PDF
                </Button>
              </>
            )}
            {applicable && (
              <Button size="sm" onClick={apply} loading={busy === "apply"} disabled={!meta.valid} title={meta.valid ? "Write into the project" : "Invalid documents cannot be applied"}>
                <GitPullRequestArrow /> Apply
              </Button>
            )}
          </>
        }
      />
      <CardBody className="space-y-4">
        <div className="flex flex-wrap gap-2">
          {meta.valid ? <Badge tone="green">validated</Badge> : <Badge tone="red">validation failed</Badge>}
          {!applicable && <Badge>reference document (not written into the project)</Badge>}
        </div>
        {!meta.valid && (
          <Alert tone="error" title="Validation errors">
            <ul className="list-disc pl-5">
              {meta.validation_errors.map((e, i) => (
                <li key={i}>{e}</li>
              ))}
            </ul>
          </Alert>
        )}
        {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
        {!doc.data ? (
          <Spinner />
        ) : view === "rendered" && isMd ? (
          <div id="doc-render">
            <Markdown>{doc.data.content}</Markdown>
          </div>
        ) : view === "diff" ? (
          preview ? (
            <>
              <div className="text-xs text-slate-400">
                Target: <span className="font-mono text-slate-200">{preview.target}</span> {preview.exists ? "(exists — will be backed up)" : "(new file)"}
              </div>
              <DiffView diff={preview.diff} />
            </>
          ) : (
            <Spinner />
          )
        ) : (
          <CodeBlock code={doc.data.content} maxHeight="60rem" />
        )}
      </CardBody>
    </Card>
  );
}
