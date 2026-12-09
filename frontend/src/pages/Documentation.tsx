import {
  BookOpenText,
  CheckCircle2,
  Copy,
  Download,
  Edit3,
  FileDown,
  FileText,
  GitPullRequestArrow,
  Printer,
  RefreshCw,
  Sparkles,
  XCircle,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Empty, ErrorAlert, Spinner } from "@/components/ui/feedback";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { CodeBlock, DiffView, Markdown, PageHeader, RequireProject, Tabs } from "@/components/ui/misc";
import { api, downloadFile, type DocMeta, type Preview, type RuntimeSettings } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useProjects } from "@/lib/project-context";
import { useToast } from "@/lib/toast-context";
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
        title="Documentation générée"
        description="Consultez, éditez localement, prévisualisez et exportez les documents générés à partir de l'analyse statique (avec descriptions Ollama optionnelles)."
      />
      <RequireProject>{(id) => <DocsView key={id} projectId={id} />}</RequireProject>
    </>
  );
}

function DocsView({ projectId }: { projectId: string }) {
  const { refresh } = useProjects();
  const toast = useToast();
  const settings = useApi<{ runtime: RuntimeSettings }>("/api/settings");
  const docs = useApi<DocMeta[]>(`/api/projects/${projectId}/docs`);
  const [mode, setMode] = useState<RuntimeSettings["generation_mode"]>("static");
  const [model, setModel] = useState("");
  const [maxItems, setMaxItems] = useState(25);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<GenResult | null>(null);
  const [active, setActive] = useState<string>("readme");
  const [view, setView] = useState<"rendered" | "editor" | "raw" | "diff">("rendered");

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
      toast.success("Documentation générée", `${r.documents.length} document(s) en mode ${r.mode}.`);
    } catch (e) {
      const msg = (e as Error).message;
      setError(msg);
      toast.error("Erreur de génération", msg);
    } finally {
      setBusy(null);
    }
  };

  const exportZip = async () => {
    setBusy("zip");
    try {
      const { blob, filename } = await downloadFile(`/api/projects/${projectId}/docs-export`);
      downloadBlob(blob, filename);
      toast.success("Export ZIP téléchargé", filename);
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
        <CardHeader title="Générer / Régénérer la documentation" icon={<Sparkles />} />
        <CardBody>
          <div className="grid gap-4 md:grid-cols-4">
            <Field label="Mode de génération">
              <Select value={mode} onChange={(e) => setMode(e.target.value as typeof mode)}>
                <option value="static">Statique uniquement (sans LLM)</option>
                <option value="ollama">Ollama (modèle local)</option>
                <option value="local_base">Qwen2.5-Coder-0.5B d'origine (local)</option>
                <option value="finetuned">Qwen2.5-Coder-0.5B fine-tuné (CodeSearchNet)</option>
              </Select>
            </Field>
            <Field label="Modèle personnalisé" hint={mode === "static" ? "Inactif en mode statique" : "Vide = modèle des Paramètres"}>
              <Input
                disabled={mode === "static"}
                value={model}
                onChange={(e) => setModel(e.target.value)}
                placeholder={settings.data?.runtime.ollama_model}
              />
            </Field>
            <Field label="Max appels LLM" hint="Les symboles non documentés passent en premier">
              <Input
                type="number"
                min={0}
                max={500}
                disabled={mode === "static"}
                value={maxItems}
                onChange={(e) => setMaxItems(Number(e.target.value))}
              />
            </Field>
            <div className="flex items-end gap-2">
              <Button className="flex-1" onClick={generate} loading={busy === "generate"}>
                <Sparkles /> Générer
              </Button>
              <Button variant="secondary" onClick={exportZip} loading={busy === "zip"} disabled={!list.length} title="Télécharger tout en ZIP">
                <FileDown />
              </Button>
            </div>
          </div>

          {busy === "generate" && mode !== "static" && (
            <Alert className="mt-4" tone="info">
              Le modèle LLM génère les descriptions ; sur CPU, cette opération peut prendre plusieurs minutes.
            </Alert>
          )}
          <div className="mt-4 space-y-2">
            <ErrorAlert error={error} />
            {result && (
              <Alert
                tone={result.warnings.length ? "warning" : "success"}
                title={`${result.documents.length} documents générés en ${(result.duration_ms / 1000).toFixed(1)} s`}
              >
                Mode {result.mode}
                {result.model ? ` · ${result.model}` : ""} · {result.llm_calls} appel(s) LLM ({(result.llm_time_ms / 1000).toFixed(1)} s)
              </Alert>
            )}
          </div>
        </CardBody>
      </Card>

      {docs.loading && !docs.data ? (
        <Spinner />
      ) : !list.length ? (
        <Card>
          <Empty icon={<FileText />} title="Aucune documentation générée">
            Choisissez un mode ci-dessus et cliquez sur Générer.
          </Empty>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
          <Card className="h-fit">
            <CardHeader title="Documents générés" className="py-3" />
            <div className="p-2">
              {list.map((d) => (
                <button
                  key={d.kind}
                  type="button"
                  onClick={() => setActive(d.kind)}
                  className={cn(
                    "flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm transition",
                    current?.kind === d.kind
                      ? "bg-violet-500/20 font-medium text-[var(--text-primary)]"
                      : "text-[var(--text-muted)] hover:bg-[var(--bg-subtle)]",
                  )}
                >
                  {d.valid ? <CheckCircle2 className="size-4 shrink-0 text-emerald-500" /> : <XCircle className="size-4 shrink-0 text-rose-500" />}
                  <span className="flex-1 truncate font-mono text-xs">{d.filename}</span>
                  <span className="text-[10px] opacity-75">{(d.size / 1024).toFixed(1)}k</span>
                </button>
              ))}
            </div>
          </Card>

          {current && (
            <DocViewer
              key={current.kind}
              projectId={projectId}
              meta={current}
              view={view}
              setView={setView}
              onApplied={docs.reload}
              onRegenerate={generate}
              regenerating={busy === "generate"}
            />
          )}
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
  onRegenerate,
  regenerating,
}: {
  projectId: string;
  meta: DocMeta;
  view: "rendered" | "editor" | "raw" | "diff";
  setView: (v: "rendered" | "editor" | "raw" | "diff") => void;
  onApplied: () => void;
  onRegenerate: () => void;
  regenerating: boolean;
}) {
  const toast = useToast();
  const doc = useApi<{ content: string }>(`/api/projects/${projectId}/docs/${meta.kind}`);
  const [draft, setDraft] = useState<string>("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "success" | "error" | "warning"; text: string } | null>(null);
  const applicable = APPLICABLE.includes(meta.kind);
  const isMd = meta.filename.endsWith(".md");

  useEffect(() => {
    if (doc.data?.content !== undefined) setDraft(doc.data.content);
  }, [doc.data?.content]);

  useEffect(() => {
    if (view !== "diff" || !applicable) return;
    api
      .post<Preview[]>(`/api/projects/${projectId}/docs/preview`, { kinds: [meta.kind] })
      .then((p) => setPreview(p[0] ?? null))
      .catch((e) => setMsg({ tone: "error", text: e.message }));
  }, [view, applicable, projectId, meta.kind]);

  const currentContent = view === "editor" ? draft : doc.data?.content ?? "";
  const isModified = doc.data ? draft !== doc.data.content : false;

  const copyContent = async () => {
    await navigator.clipboard.writeText(currentContent);
    toast.success("Contenu copié", meta.filename);
  };

  const download = async () => {
    try {
      if (isModified) {
        downloadBlob(new Blob([draft], { type: "text/plain;charset=utf-8" }), meta.filename);
        toast.success("Fichier modifié téléchargé", meta.filename);
        return;
      }
      const { blob, filename } = await downloadFile(`/api/projects/${projectId}/docs/${meta.kind}/download`);
      downloadBlob(blob, filename);
      toast.success("Fichier téléchargé", filename);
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
      if (!w) return setMsg({ tone: "warning", text: "Pop-up bloqué : autorisez les fenêtres contextuelles pour exporter en PDF." });
      w.document.write(html);
      w.document.close();
      w.focus();
      setTimeout(() => w.print(), 300);
    } else {
      downloadBlob(new Blob([html], { type: "text/html" }), meta.filename.replace(/\.md$/, ".html"));
    }
  };

  const apply = async () => {
    if (!confirm(`Écrire ${meta.filename} dans le projet ? Le fichier existant sera d'abord sauvegardé.`)) return;
    setBusy("apply");
    try {
      const r = await api.post<{ written: string[]; refused: { kind: string; reason: string }[]; backup: string | null }>(
        `/api/projects/${projectId}/docs/apply`,
        { kinds: [meta.kind] },
      );
      if (r.written.length) {
        const text = `Écrit : ${r.written.join(", ")}${r.backup ? ` — sauvegarde dans ${r.backup}` : ""}`;
        setMsg({ tone: "success", text });
        toast.success("Document appliqué au projet", r.written.join(", "));
      } else {
        setMsg({ tone: "warning", text: r.refused.map((x) => x.reason).join("; ") });
      }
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
                { value: "rendered", label: "Aperçu", disabled: !isMd },
                { value: "editor", label: <span className="flex items-center gap-1"><Edit3 className="size-3" /> Éditeur</span> },
                { value: "raw", label: "Brut" },
                { value: "diff", label: "Diff vs projet", disabled: !applicable },
              ]}
            />
            <Button size="sm" variant="secondary" onClick={onRegenerate} loading={regenerating} title="Régénérer la documentation">
              <RefreshCw /> Régénérer
            </Button>
            <Button size="sm" variant="secondary" onClick={copyContent}>
              <Copy /> Copier
            </Button>
            <Button size="sm" variant="secondary" onClick={download}>
              <Download /> {isModified ? "Télécharger (modifié)" : "Télécharger"}
            </Button>
            {isMd && view === "rendered" && (
              <>
                <Button size="sm" variant="secondary" onClick={() => exportHtml(false)}>
                  HTML
                </Button>
                <Button size="sm" variant="secondary" onClick={() => exportHtml(true)}>
                  <Printer /> PDF
                </Button>
              </>
            )}
            {applicable && (
              <Button size="sm" onClick={apply} loading={busy === "apply"} disabled={!meta.valid}>
                <GitPullRequestArrow /> Appliquer
              </Button>
            )}
          </>
        }
      />
      <CardBody className="space-y-4">
        <div className="flex flex-wrap gap-2">
          {meta.valid ? <Badge tone="green">validé</Badge> : <Badge tone="red">échec validation</Badge>}
          {!applicable && <Badge>document de référence (non écrit dans le projet)</Badge>}
          {isModified && <Badge tone="amber">modifié localement</Badge>}
        </div>
        {!meta.valid && (
          <Alert tone="error" title="Erreurs de validation">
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
        ) : view === "editor" ? (
          <div className="space-y-3">
            <Alert tone="info">
              Édition locale en navigateur : utilisez <strong>Copier</strong> ou <strong>Télécharger</strong> pour exporter vos modifications.
            </Alert>
            <div className="grid gap-4 xl:grid-cols-2">
              <Textarea rows={24} value={draft} onChange={(e) => setDraft(e.target.value)} spellCheck={false} />
              <div className="max-h-[38rem] overflow-auto rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-4">
                {isMd ? <Markdown>{draft}</Markdown> : <CodeBlock code={draft} maxHeight="36rem" />}
              </div>
            </div>
          </div>
        ) : view === "diff" ? (
          preview ? (
            <>
              <div className="text-xs text-[var(--text-muted)]">
                Cible : <span className="font-mono text-[var(--text-primary)]">{preview.target}</span>{" "}
                {preview.exists ? "(existe — sera sauvegardé)" : "(nouveau fichier)"}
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
