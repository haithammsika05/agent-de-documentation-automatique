import { BrainCircuit, CheckCircle2, FlaskConical, RefreshCw, Server, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Empty, ErrorAlert, Spinner, Stat } from "@/components/ui/feedback";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { CodeBlock, Markdown, PageHeader, Table, Tabs, Td, Th, Tr } from "@/components/ui/misc";
import { api, type LlmStatus, type OllamaModel } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { bytes, formatDate, timeAgo } from "@/lib/utils";

const SAMPLE = `def apply_discount(price: float, percent: float = 10.0) -> float:
    if percent < 0 or percent > 100:
        raise ValueError("percent must be between 0 and 100")
    return round(price * (1 - percent / 100), 2)
`;

export default function Llm() {
  const status = useApi<LlmStatus>("/api/llm/status");
  const models = useApi<OllamaModel[]>(status.data?.reachable ? "/api/llm/models" : null);
  const runs = useApi<{ id: number; model: string; task: string; duration_ms: number; success: boolean; error: string | null; created_at: string }[]>("/api/llm/runs");
  const modelfile = useApi<{ exists: boolean; content: string | null; path: string }>("/api/llm/modelfile");
  const [sel, setSel] = useState({ ollama_model: "", ollama_finetuned_model: "", generation_mode: "static" });
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (status.data)
      setSel({ ollama_model: status.data.selected_model, ollama_finetuned_model: status.data.finetuned_model, generation_mode: status.data.generation_mode });
  }, [status.data]);

  const save = async () => {
    setSaving(true);
    setError(null);
    setMsg(null);
    try {
      await api.post("/api/llm/select", sel);
      setMsg("Selection saved.");
      await status.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const st = status.data;
  const names = (models.data ?? []).map((m) => m.name);
  return (
    <>
      <PageHeader
        icon={<BrainCircuit />}
        title="LLM & Ollama"
        description="Ollama runs the models locally. It does not train them: a fine-tuned model only exists after a real training run, GGUF export and `ollama create`."
        actions={
          <Button variant="secondary" onClick={() => { status.reload(); models.reload(); runs.reload(); }}>
            <RefreshCw /> Refresh
          </Button>
        }
      />
      {status.loading ? (
        <Spinner />
      ) : !st ? (
        <ErrorAlert error={status.error} />
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Stat label="Server" value={st.reachable ? "Online" : "Offline"} hint={st.reachable ? `v${st.server_version} · ${st.latency_ms} ms` : st.url} icon={<Server />} accent={st.reachable ? "green" : "pink"} />
            <Stat label="CLI" value={st.cli.installed ? "Installed" : "Missing"} hint={st.cli.version ? `ollama ${st.cli.version}` : st.cli.path ?? "not in PATH"} accent="blue" />
            <Stat label="Installed models" value={st.model_count} accent="violet" />
            <Stat label="Mode" value={st.generation_mode} hint="used by Documentation by default" accent="amber" />
          </div>

          {!st.reachable && (
            <Alert tone="warning" title="Ollama is not reachable">
              {st.cli.installed ? "Start it with `ollama serve` (or launch the Ollama app)." : "Install Ollama from https://ollama.com/download, then run `ollama serve`."} Static generation keeps working without it.
            </Alert>
          )}
          {st.reachable && !st.selected_model_installed && (
            <Alert tone="warning" title={`Model ${st.selected_model} is not installed`}>
              Download it with <code className="font-mono">ollama pull {st.selected_model}</code> (≈4.7 GB for the 7B Q4 model).
            </Alert>
          )}

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader title="Installed models" icon={<BrainCircuit />} />
              {models.loading ? (
                <Spinner />
              ) : names.length ? (
                <Table>
                  <thead>
                    <tr>
                      <Th>Name</Th>
                      <Th>Params</Th>
                      <Th>Quant.</Th>
                      <Th>Size</Th>
                      <Th>Modified</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {models.data!.map((m) => (
                      <Tr key={m.name}>
                        <Td className="font-mono text-xs text-white">{m.name}</Td>
                        <Td>{m.parameter_size ?? "—"}</Td>
                        <Td>{m.quantization ?? "—"}</Td>
                        <Td>{bytes(m.size_bytes)}</Td>
                        <Td className="text-xs">{timeAgo(m.modified_at)}</Td>
                      </Tr>
                    ))}
                  </tbody>
                </Table>
              ) : (
                <Empty title={st.reachable ? "No model installed" : "Server offline"}>{st.reachable && <code className="font-mono text-xs">ollama pull qwen2.5-coder:7b</code>}</Empty>
              )}
            </Card>
            <Card>
              <CardHeader title="Model selection" />
              <CardBody className="space-y-4">
                <Field label="Base model" hint={names.length ? undefined : "Type a model name; it must exist in Ollama to be used."}>
                  <Input list="ollama-models" value={sel.ollama_model} onChange={(e) => setSel({ ...sel, ollama_model: e.target.value })} />
                </Field>
                <Field label="Fine-tuned model name" hint={st.finetuned_model_installed ? "Registered in Ollama" : "Not registered in Ollama — no fine-tuned model is available yet"}>
                  <Input list="ollama-models" value={sel.ollama_finetuned_model} onChange={(e) => setSel({ ...sel, ollama_finetuned_model: e.target.value })} />
                </Field>
                <datalist id="ollama-models">
                  {names.map((n) => (
                    <option key={n} value={n} />
                  ))}
                </datalist>
                <Field label="Default generation mode">
                  <Select value={sel.generation_mode} onChange={(e) => setSel({ ...sel, generation_mode: e.target.value })}>
                    <option value="static">static — analysis only</option>
                    <option value="ollama">ollama — base model writes descriptions</option>
                    <option value="finetuned">finetuned — fine-tuned model</option>
                  </Select>
                </Field>
                <Button onClick={save} loading={saving}>
                  Save selection
                </Button>
                {msg && <Alert tone="success">{msg}</Alert>}
                <ErrorAlert error={error} />
              </CardBody>
            </Card>
          </div>

          <Playground models={names} defaultModel={st.selected_model} reachable={st.reachable} onDone={() => runs.reload()} />

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader title="Recent LLM calls" description="Every call made by generation and the playground is logged." />
              {runs.data?.length ? (
                <div className="max-h-96 overflow-auto">
                  <Table>
                    <thead>
                      <tr>
                        <Th>When</Th>
                        <Th>Model</Th>
                        <Th>Task</Th>
                        <Th className="text-right">ms</Th>
                        <Th>OK</Th>
                      </tr>
                    </thead>
                    <tbody>
                      {runs.data.map((r) => (
                        <Tr key={r.id} title={r.error ?? undefined}>
                          <Td className="text-xs">{formatDate(r.created_at)}</Td>
                          <Td className="font-mono text-xs">{r.model}</Td>
                          <Td className="max-w-[200px] truncate text-xs">{r.task}</Td>
                          <Td className="text-right tabular-nums">{Math.round(r.duration_ms)}</Td>
                          <Td>{r.success ? <CheckCircle2 className="size-4 text-emerald-400" /> : <XCircle className="size-4 text-rose-400" />}</Td>
                        </Tr>
                      ))}
                    </tbody>
                  </Table>
                </div>
              ) : (
                <Empty title="No LLM call yet" />
              )}
            </Card>
            <Card>
              <CardHeader title="Modelfile" description={modelfile.data?.path} />
              <CardBody>
                {modelfile.data?.exists ? (
                  <CodeBlock code={modelfile.data.content ?? ""} maxHeight="22rem" />
                ) : (
                  <Alert tone="info" title="No Modelfile yet">
                    It is written by <code className="font-mono">python -m training.scripts.export_model</code> once a trained adapter has been merged and converted to GGUF. A Modelfile alone is not a trained model.
                  </Alert>
                )}
              </CardBody>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}

interface FnResult {
  markdown: string;
  static_markdown: string;
  summary: string | null;
  rejected: string[];
  duration_ms: number;
  total_ms: number;
  function: string;
}

function Playground({ models, defaultModel, reachable, onDone }: { models: string[]; defaultModel: string; reachable: boolean; onDone: () => void }) {
  const [model, setModel] = useState(defaultModel);
  const [task, setTask] = useState<"function" | "free">("function");
  const [language, setLanguage] = useState("python");
  const [code, setCode] = useState(SAMPLE);
  const [prompt, setPrompt] = useState("Explain what this code does and document it in Markdown.");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fn, setFn] = useState<FnResult | null>(null);
  const [free, setFree] = useState<{ text: string; duration_ms: number; tokens_per_sec: number | null } | null>(null);
  const [view, setView] = useState<"llm" | "static">("llm");
  useEffect(() => setModel(defaultModel), [defaultModel]);

  const run = async () => {
    setBusy(true);
    setError(null);
    setFn(null);
    setFree(null);
    try {
      const body = { model, task, language, code, prompt: task === "free" ? prompt : null };
      if (task === "function") setFn(await api.post<FnResult>("/api/llm/test", body));
      else setFree(await api.post("/api/llm/test", body));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
      onDone();
    }
  };

  return (
    <Card>
      <CardHeader
        title="Test playground"
        icon={<FlaskConical />}
        description="Function mode: the model only writes descriptions as JSON; names, parameters and types come from static analysis and invented items are rejected."
      />
      <CardBody className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-3">
          <div className="grid grid-cols-3 gap-3">
            <Field label="Model">
              <Input list="ollama-models" value={model} onChange={(e) => setModel(e.target.value)} />
            </Field>
            <Field label="Task">
              <Select value={task} onChange={(e) => setTask(e.target.value as "function" | "free")}>
                <option value="function">Document a function</option>
                <option value="free">Free prompt</option>
              </Select>
            </Field>
            <Field label="Language">
              <Select value={language} onChange={(e) => setLanguage(e.target.value)}>
                {["python", "javascript", "typescript", "java"].map((l) => (
                  <option key={l}>{l}</option>
                ))}
              </Select>
            </Field>
          </div>
          {task === "free" && (
            <Field label="Prompt">
              <Input value={prompt} onChange={(e) => setPrompt(e.target.value)} />
            </Field>
          )}
          <Textarea rows={12} value={code} onChange={(e) => setCode(e.target.value)} spellCheck={false} />
          <Button onClick={run} loading={busy} disabled={!reachable || !code.trim() || !model}>
            <FlaskConical /> Send to {model || "model"}
          </Button>
          {!reachable && <div className="text-xs text-amber-300">Ollama is offline.</div>}
          {models.length > 0 && !models.includes(model) && !models.includes(`${model}:latest`) && <div className="text-xs text-amber-300">{model} is not installed.</div>}
        </div>
        <div className="min-w-0 space-y-3">
          <ErrorAlert error={error} />
          {busy && <Spinner label="Waiting for the model (CPU inference can take a while)…" />}
          {fn && (
            <>
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <Badge tone="green">JSON valid</Badge>
                <Badge>LLM {Math.round(fn.duration_ms)} ms</Badge>
                <Badge>total {Math.round(fn.total_ms)} ms</Badge>
                {fn.rejected.length > 0 && <Badge tone="amber">{fn.rejected.length} invented item(s) rejected</Badge>}
                <Tabs className="ml-auto" value={view} onChange={setView} items={[{ value: "llm", label: "With LLM" }, { value: "static", label: "Static only" }]} />
              </div>
              {fn.rejected.length > 0 && <Alert tone="warning">{fn.rejected.join("; ")}</Alert>}
              <div className="max-h-[30rem] overflow-auto rounded-xl border border-white/[0.07] p-4">
                <Markdown>{view === "llm" ? fn.markdown : fn.static_markdown}</Markdown>
              </div>
            </>
          )}
          {free && (
            <>
              <div className="flex gap-2 text-xs">
                <Badge>{Math.round(free.duration_ms)} ms</Badge>
                {free.tokens_per_sec && <Badge>{free.tokens_per_sec} tok/s</Badge>}
              </div>
              <div className="max-h-[30rem] overflow-auto rounded-xl border border-white/[0.07] p-4">
                <Markdown>{free.text}</Markdown>
              </div>
            </>
          )}
          {!fn && !free && !busy && !error && <Empty title="No result yet">The answer, its timing and its validation appear here.</Empty>}
        </div>
      </CardBody>
    </Card>
  );
}
