import { Cpu, HardDrive, MemoryStick, Play, Save, Square, TestTube2, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Empty, ErrorAlert, Progress, Spinner, Stat } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/input";
import { CodeBlock, PageHeader, Table, Td, Th, Tr } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { formatDate } from "@/lib/utils";

interface Config {
  base_model: string;
  backend: string;
  method: string;
  data: { train_file: string; validation_file: string; max_seq_length: number };
  lora: { r: number; alpha: number; dropout: number; target_modules: string[] };
  hyperparameters: {
    epochs: number;
    learning_rate: number;
    per_device_batch_size: number;
    gradient_accumulation_steps: number;
    warmup_ratio: number;
    weight_decay: number;
    lr_scheduler: string;
    seed: number;
    eval_steps: number;
    save_steps: number;
    logging_steps: number;
  };
  requirements: { min_vram_gb: number; min_ram_gb: number; min_disk_gb: number };
  output: Record<string, string>;
}

interface Resources {
  platform: string;
  python: string;
  cpu_count: number;
  ram_gb: number | null;
  disk_free_gb: number;
  gpu: { cuda_available: boolean; devices: { name: string; vram_gb: number }[]; torch_version?: string; note?: string };
  packages: Record<string, boolean>;
  can_train: boolean;
  blockers: string[];
  alternatives: string[];
}

interface Status {
  state: string;
  mode?: string;
  trained: boolean;
  process_running: boolean;
  step?: number;
  max_steps?: number;
  blockers?: string[];
  problems?: string[];
  planned?: Record<string, unknown>;
  error?: string;
  finished_at?: string;
  output: string[];
  prepare_report: { splits: Record<string, { kept: number; tokens: { median: number; max: number } }>; token_count_method: string } | null;
}

export default function FineTuning() {
  const cfg = useApi<{ config: Config; base_models: string[] }>("/api/training/config");
  const res = useApi<Resources>("/api/training/resources");
  const status = useApi<Status>("/api/training/status");
  const logs = useApi<{ event: string; step?: number; loss?: number; eval_loss?: number; time: string }[]>("/api/training/logs?tail=500");
  const ckpts = useApi<{ path: string; size_mb: number; modified?: string; gguf?: boolean }[]>("/api/training/checkpoints");
  const [form, setForm] = useState<Config | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "success" | "error" | "warning"; text: string } | null>(null);
  const [refusal, setRefusal] = useState<{ blockers: string[]; alternatives: string[] } | null>(null);

  useEffect(() => {
    if (cfg.data) setForm(cfg.data.config);
  }, [cfg.data]);

  useEffect(() => {
    if (!status.data?.process_running) return;
    const t = setInterval(() => {
      status.reload(true);
      logs.reload(true);
    }, 2000);
    return () => clearInterval(t);
  }, [status.data?.process_running]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = async () => {
    if (!form) return;
    setBusy("save");
    setMsg(null);
    try {
      const { base_model, backend, method, lora, hyperparameters, data } = form;
      await api.put("/api/training/config", { base_model, backend, method, lora, hyperparameters, data });
      setMsg({ tone: "success", text: "Configuration saved to training/config/training_config.yaml" });
      cfg.reload();
    } catch (e) {
      setMsg({ tone: "error", text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  };

  const start = async (dry: boolean) => {
    setBusy(dry ? "dry" : "train");
    setMsg(null);
    setRefusal(null);
    try {
      const r = await api.post<{ started: boolean; refused?: boolean; blockers?: string[]; alternatives?: string[] }>("/api/training/start", { dry_run: dry });
      if (r.refused) setRefusal({ blockers: r.blockers ?? [], alternatives: r.alternatives ?? [] });
      else setMsg({ tone: "success", text: dry ? "Dry run started." : "Training started." });
      setTimeout(() => {
        status.reload();
        logs.reload();
      }, 800);
    } catch (e) {
      setMsg({ tone: "error", text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  };

  const stop = async () => {
    await api.post("/api/training/stop");
    status.reload();
  };

  const set = <K extends keyof Config>(k: K, v: Config[K]) => form && setForm({ ...form, [k]: v });
  const setHp = (k: keyof Config["hyperparameters"], v: number | string) => form && setForm({ ...form, hyperparameters: { ...form.hyperparameters, [k]: v } });
  const setLora = (k: keyof Config["lora"], v: number) => form && setForm({ ...form, lora: { ...form.lora, [k]: v } });

  const curve = (logs.data ?? []).filter((l) => l.event === "train_step" && (l.loss !== undefined || l.eval_loss !== undefined)).map((l) => ({ step: l.step, loss: l.loss, eval_loss: l.eval_loss }));
  const st = status.data;
  const r = res.data;

  return (
    <>
      <PageHeader
        icon={<Cpu />}
        title="Fine-Tuning"
        description="LoRA / QLoRA fine-tuning of Qwen2.5-Coder on the verified DocuAgent-CodeDoc splits (Unsloth or transformers + PEFT). Hardware is checked first; training is refused when it is not feasible."
      />
      <div className="space-y-6">
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
          <Stat
            label="Status"
            value={<span className="text-lg">{st?.trained ? "Trained" : st?.state?.replace(/_/g, " ") ?? "—"}</span>}
            hint={st?.finished_at ? formatDate(st.finished_at) : undefined}
            accent={st?.trained ? "green" : "violet"}
          />
          <Stat label="GPU" value={<span className="text-lg">{r?.gpu.cuda_available ? r.gpu.devices[0]?.name : "None (CPU)"}</span>} hint={r?.gpu.devices[0] ? `${r.gpu.devices[0].vram_gb} GB VRAM` : r?.gpu.note} icon={<Cpu />} accent="blue" />
          <Stat label="RAM" value={r?.ram_gb ? `${r.ram_gb} GB` : "—"} hint={`${r?.cpu_count ?? "?"} CPU threads`} icon={<MemoryStick />} accent="pink" />
          <Stat label="Free disk" value={r ? `${r.disk_free_gb} GB` : "—"} icon={<HardDrive />} accent="amber" />
        </div>

        {r && !r.can_train && (
          <Alert tone="warning" title="Training is not possible on this machine">
            <ul className="list-disc pl-5">
              {r.blockers.map((b) => (
                <li key={b}>{b}</li>
              ))}
            </ul>
            <div className="mt-2 font-medium">Options</div>
            <ul className="list-disc pl-5">
              {r.alternatives.map((b) => (
                <li key={b}>{b}</li>
              ))}
            </ul>
          </Alert>
        )}
        {st && !st.trained && <Alert tone="info">No fine-tuned model exists yet. The “finetuned” generation and evaluation modes stay unavailable until a real training run completes and the model is registered in Ollama.</Alert>}

        <div className="grid gap-6 lg:grid-cols-[1fr_380px]">
          <Card>
            <CardHeader
              title="Configuration"
              actions={
                <Button size="sm" variant="secondary" onClick={save} loading={busy === "save"} disabled={!form}>
                  <Save /> Save
                </Button>
              }
            />
            {!form ? (
              <Spinner />
            ) : (
              <CardBody className="grid gap-4 md:grid-cols-3">
                <Field label="Base model" className="md:col-span-2">
                  <Select value={form.base_model} onChange={(e) => set("base_model", e.target.value)}>
                    {cfg.data?.base_models.map((m) => (
                      <option key={m}>{m}</option>
                    ))}
                  </Select>
                </Field>
                <Field label="Method">
                  <Select value={form.method} onChange={(e) => set("method", e.target.value)}>
                    <option value="qlora">QLoRA (4-bit)</option>
                    <option value="lora">LoRA (16-bit)</option>
                  </Select>
                </Field>
                <Field label="Backend">
                  <Select value={form.backend} onChange={(e) => set("backend", e.target.value)}>
                    <option value="auto">auto</option>
                    <option value="unsloth">unsloth</option>
                    <option value="peft">transformers + peft</option>
                  </Select>
                </Field>
                <Field label="Max sequence length">
                  <Input type="number" value={form.data.max_seq_length} onChange={(e) => set("data", { ...form.data, max_seq_length: Number(e.target.value) })} />
                </Field>
                <Field label="Epochs">
                  <Input type="number" min={1} value={form.hyperparameters.epochs} onChange={(e) => setHp("epochs", Number(e.target.value))} />
                </Field>
                <Field label="Learning rate">
                  <Input type="number" step="0.00001" value={form.hyperparameters.learning_rate} onChange={(e) => setHp("learning_rate", Number(e.target.value))} />
                </Field>
                <Field label="Batch size / device">
                  <Input type="number" min={1} value={form.hyperparameters.per_device_batch_size} onChange={(e) => setHp("per_device_batch_size", Number(e.target.value))} />
                </Field>
                <Field label="Gradient accumulation">
                  <Input type="number" min={1} value={form.hyperparameters.gradient_accumulation_steps} onChange={(e) => setHp("gradient_accumulation_steps", Number(e.target.value))} />
                </Field>
                <Field label="LoRA rank (r)">
                  <Select value={form.lora.r} onChange={(e) => setLora("r", Number(e.target.value))}>
                    {[4, 8, 16, 32, 64, 128].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </Select>
                </Field>
                <Field label="LoRA alpha">
                  <Input type="number" value={form.lora.alpha} onChange={(e) => setLora("alpha", Number(e.target.value))} />
                </Field>
                <Field label="LoRA dropout">
                  <Input type="number" step="0.01" value={form.lora.dropout} onChange={(e) => setLora("dropout", Number(e.target.value))} />
                </Field>
                <Field label="Warmup ratio">
                  <Input type="number" step="0.01" value={form.hyperparameters.warmup_ratio} onChange={(e) => setHp("warmup_ratio", Number(e.target.value))} />
                </Field>
                <Field label="Seed">
                  <Input type="number" value={form.hyperparameters.seed} onChange={(e) => setHp("seed", Number(e.target.value))} />
                </Field>
                <Field label="Target modules" className="md:col-span-3">
                  <div className="flex flex-wrap gap-1">
                    {form.lora.target_modules.map((m) => (
                      <Badge key={m}>{m}</Badge>
                    ))}
                  </div>
                </Field>
              </CardBody>
            )}
          </Card>

          <div className="space-y-6">
            <Card>
              <CardHeader title="Run" />
              <CardBody className="space-y-3">
                <Button className="w-full" variant="secondary" onClick={() => start(true)} loading={busy === "dry"} disabled={st?.process_running}>
                  <TestTube2 /> Dry run (validate data + config)
                </Button>
                <Button className="w-full" onClick={() => start(false)} loading={busy === "train"} disabled={st?.process_running || (r ? !r.can_train : true)} title={r?.can_train ? "" : "Blocked by the hardware check"}>
                  <Play /> Start training
                </Button>
                {st?.process_running && (
                  <Button className="w-full" variant="destructive" onClick={stop}>
                    <Square /> Stop
                  </Button>
                )}
                {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
                {refusal && (
                  <Alert tone="error" title="Training refused">
                    {refusal.blockers.join(" ")}
                  </Alert>
                )}
                {st?.max_steps ? (
                  <div>
                    <div className="mb-1 flex justify-between text-xs text-slate-400">
                      <span>Step {st.step}</span>
                      <span>{st.max_steps}</span>
                    </div>
                    <Progress value={(100 * (st.step ?? 0)) / st.max_steps} />
                  </div>
                ) : null}
                {st?.error && <ErrorAlert error={st.error} />}
              </CardBody>
            </Card>
            <Card>
              <CardHeader title="Python packages" />
              <CardBody className="grid grid-cols-2 gap-1.5 text-xs">
                {r ? (
                  Object.entries(r.packages).map(([p, ok]) => (
                    <div key={p} className="flex items-center gap-1.5">
                      {ok ? <span className="size-2 rounded-full bg-emerald-400" /> : <XCircle className="size-3 text-rose-400" />}
                      <span className={ok ? "text-slate-200" : "text-slate-500"}>{p}</span>
                    </div>
                  ))
                ) : (
                  <Spinner />
                )}
              </CardBody>
            </Card>
          </div>
        </div>

        {st?.prepare_report && (
          <Card>
            <CardHeader title="Prepared data" description={`token counts: ${st.prepare_report.token_count_method}`} />
            <CardBody>
              <Table>
                <thead>
                  <tr>
                    <Th>Split</Th>
                    <Th className="text-right">Examples</Th>
                    <Th className="text-right">Median tokens</Th>
                    <Th className="text-right">Max tokens</Th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(st.prepare_report.splits).map(([k, v]) => (
                    <Tr key={k}>
                      <Td>{k}</Td>
                      <Td className="text-right tabular-nums">{v.kept}</Td>
                      <Td className="text-right tabular-nums">{v.tokens.median}</Td>
                      <Td className="text-right tabular-nums">{v.tokens.max}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
              {st.planned && <CodeBlock className="mt-4" code={JSON.stringify(st.planned, null, 2)} maxHeight="12rem" />}
            </CardBody>
          </Card>
        )}

        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader title="Loss curve" />
            <CardBody className="h-72">
              {curve.length ? (
                <ResponsiveContainer>
                  <LineChart data={curve}>
                    <CartesianGrid stroke="#1e293b" />
                    <XAxis dataKey="step" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} width={40} />
                    <Tooltip contentStyle={{ background: "#0a1024", border: "1px solid rgba(255,255,255,.1)", borderRadius: 12, fontSize: 12 }} />
                    <Line dataKey="loss" stroke="#a78bfa" dot={false} connectNulls />
                    <Line dataKey="eval_loss" stroke="#38bdf8" dot={false} connectNulls />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <Empty title="No training step logged">The curve is drawn from training/logs/train_log.jsonl during a real run.</Empty>
              )}
            </CardBody>
          </Card>
          <Card>
            <CardHeader title="Logs & checkpoints" />
            <CardBody className="space-y-4">
              <CodeBlock
                code={
                  (st?.output.length ? st.output : (logs.data ?? []).slice(-40).map((l) => `${l.time} [${l.event}] ${JSON.stringify({ ...l, time: undefined, event: undefined })}`)).join("\n") ||
                  "No log yet."
                }
                maxHeight="14rem"
              />
              {ckpts.data?.length ? (
                ckpts.data.map((c) => (
                  <div key={c.path} className="flex justify-between font-mono text-xs">
                    <span>{c.path}</span>
                    <span className="text-slate-500">{c.size_mb} MB</span>
                  </div>
                ))
              ) : (
                <div className="text-xs text-slate-500">No checkpoint or GGUF file found.</div>
              )}
            </CardBody>
          </Card>
        </div>
      </div>
    </>
  );
}
