import { Save, Server, Settings as SettingsIcon, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, ErrorAlert, Spinner } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/misc";
import { api, type RuntimeSettings } from "@/lib/api";
import { useApi } from "@/lib/hooks";

interface SettingsData {
  runtime: RuntimeSettings;
  static: Record<string, string | number>;
}

export default function SettingsPage() {
  const { data, loading, error, reload } = useApi<SettingsData>("/api/settings");
  const [form, setForm] = useState<RuntimeSettings | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "success" | "error" | "warning"; text: string } | null>(null);

  useEffect(() => {
    if (data) setForm(data.runtime);
  }, [data]);

  const save = async () => {
    if (!form) return;
    setBusy("save");
    setMsg(null);
    try {
      await api.put("/api/settings", form);
      setMsg({ tone: "success", text: "Settings saved (stored in the SQLite database, applied immediately)." });
      reload();
    } catch (e) {
      setMsg({ tone: "error", text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  };

  const test = async () => {
    if (!form) return;
    setBusy("test");
    setMsg(null);
    try {
      await api.put("/api/settings", { ollama_base_url: form.ollama_base_url });
      const s = await api.get<{ reachable: boolean; server_version?: string; error?: string; latency_ms?: number }>("/api/llm/status");
      setMsg(
        s.reachable
          ? { tone: "success", text: `Ollama ${s.server_version} reachable at ${form.ollama_base_url} (${s.latency_ms} ms).` }
          : { tone: "warning", text: `Not reachable: ${s.error}` },
      );
    } catch (e) {
      setMsg({ tone: "error", text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  };

  if (loading || !form) return error ? <ErrorAlert error={error} /> : <Spinner />;
  const set = <K extends keyof RuntimeSettings>(k: K, v: RuntimeSettings[K]) => setForm({ ...form, [k]: v });

  return (
    <>
      <PageHeader icon={<SettingsIcon />} title="Settings" description="Runtime settings are stored server-side. No API key or secret is ever stored or sent by the browser." />
      <div className="grid gap-6 lg:grid-cols-[1fr_380px]">
        <Card>
          <CardHeader
            title="LLM runtime"
            icon={<Server />}
            actions={
              <Button size="sm" onClick={save} loading={busy === "save"}>
                <Save /> Save
              </Button>
            }
          />
          <CardBody className="grid gap-4 md:grid-cols-2">
            <Field label="Ollama URL" className="md:col-span-2" hint="Use 127.0.0.1 rather than localhost on Windows to avoid IPv6 delays.">
              <div className="flex gap-2">
                <Input value={form.ollama_base_url} onChange={(e) => set("ollama_base_url", e.target.value)} />
                <Button variant="secondary" onClick={test} loading={busy === "test"}>
                  Test
                </Button>
              </div>
            </Field>
            <Field label="Base model">
              <Input value={form.ollama_model} onChange={(e) => set("ollama_model", e.target.value)} />
            </Field>
            <Field label="Fine-tuned model name">
              <Input value={form.ollama_finetuned_model} onChange={(e) => set("ollama_finetuned_model", e.target.value)} />
            </Field>
            <Field label="Default generation mode">
              <Select value={form.generation_mode} onChange={(e) => set("generation_mode", e.target.value as RuntimeSettings["generation_mode"])}>
                <option value="static">static</option>
                <option value="ollama">ollama</option>
                <option value="finetuned">finetuned</option>
              </Select>
            </Field>
            <Field label="Request timeout (s)">
              <Input type="number" min={1} value={form.ollama_timeout_sec} onChange={(e) => set("ollama_timeout_sec", Number(e.target.value))} />
            </Field>
            <Field label="Max LLM calls per generation" hint="Bounds generation time on CPU">
              <Input type="number" min={0} max={500} value={form.max_llm_items} onChange={(e) => set("max_llm_items", Number(e.target.value))} />
            </Field>
            {msg && <Alert tone={msg.tone} className="md:col-span-2">{msg.text}</Alert>}
          </CardBody>
        </Card>
        <div className="space-y-6">
          <Card>
            <CardHeader title="Server limits" description="Set in backend/.env (restart required)" />
            <CardBody className="space-y-2 text-sm">
              {Object.entries(data!.static).map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3">
                  <span className="text-slate-400">{k}</span>
                  <span className="truncate font-mono text-xs text-slate-200" title={String(v)}>
                    {String(v)}
                  </span>
                </div>
              ))}
            </CardBody>
          </Card>
          <Card>
            <CardHeader title="Safety guarantees" icon={<ShieldCheck />} />
            <CardBody className="space-y-2 text-xs text-slate-300">
              <p>• Imported code is parsed (AST / Tree-sitter) and never executed.</p>
              <p>• ZIP extraction rejects absolute paths, “..” traversal, symlinks and zip bombs.</p>
              <p>• Documentation is written into a project only on explicit Apply, after validation, with a backup.</p>
              <p>• LLM outputs that invent parameters, exceptions or methods are rejected.</p>
              <p>• Training is refused when the hardware check fails; nothing is reported as trained without a completed run.</p>
            </CardBody>
          </Card>
        </div>
      </div>
    </>
  );
}
