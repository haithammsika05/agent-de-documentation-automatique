import { Activity, Play, Star } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Bar, BarChart, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Empty, ErrorAlert, Progress, Spinner } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/input";
import { Markdown, PageHeader, Table, Tabs, Td, Th, Tr } from "@/components/ui/misc";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { TASK_LABELS, formatDate } from "@/lib/utils";

type ModeKey = "static" | "ollama_base" | "finetuned";
interface ModeResult {
  status: "completed" | "not_run";
  reason?: string;
  model?: string | null;
  errors?: number;
  mean_latency_ms?: number | null;
  metrics?: Record<string, Record<string, number>>;
}
interface Report {
  created_at: string;
  test_examples: number;
  limit: number | null;
  modes: Partial<Record<ModeKey, ModeResult>>;
  file: string;
  available?: boolean;
}

const MODE_COLORS: Record<string, string> = { static: "#38bdf8", ollama_base: "#a78bfa", finetuned: "#f472b6" };
const HEADLINE = ["param_f1", "param_type_accuracy", "return_type_em", "endpoint_f1", "status_f1", "issue_f1", "format_valid", "rouge_l"];

export default function Evaluation() {
  const latest = useApi<Report>("/api/evaluation/latest");
  const reports = useApi<{ file: string; created_at: string; test_examples: number; modes: Record<string, string> }[]>("/api/evaluation/reports");
  const run = useApi<{ running: boolean; progress?: number; total?: number; current?: string; error?: string | null }>("/api/evaluation/status");
  const finalReport = useApi<{ markdown: string }>("/api/evaluation/final-report");
  const [picked, setPicked] = useState<string>("");
  const pickedReport = useApi<Report>(picked ? `/api/evaluation/reports/${picked}` : null);
  const [modes, setModes] = useState<ModeKey[]>(["static", "ollama_base", "finetuned"]);
  const [limit, setLimit] = useState(35);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<"results" | "report" | "human">("results");

  useEffect(() => {
    if (!run.data?.running) return;
    const t = setInterval(async () => {
      const s = await api.get<{ running: boolean }>("/api/evaluation/status");
      run.setData(s as never);
      if (!s.running) {
        latest.reload();
        reports.reload();
        finalReport.reload();
      }
    }, 1500);
    return () => clearInterval(t);
  }, [run.data?.running]); // eslint-disable-line react-hooks/exhaustive-deps

  const start = async () => {
    setError(null);
    try {
      await api.post("/api/evaluation/run", { modes, limit: limit || null });
      run.reload();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const rep = picked ? pickedReport.data : latest.data;
  const hasReport = rep && rep.available !== false && rep.modes;

  return (
    <>
      <PageHeader
        icon={<Activity />}
        title="AI Evaluation"
        description="Static analysis vs Ollama base model vs fine-tuned model on the held-out test split. Fact metrics are parsed from the answers; ROUGE-L is shown for information and does not prove correctness."
      />
      <div className="space-y-6">
        <Card>
          <CardHeader title="Run an evaluation" icon={<Play />} />
          <CardBody className="grid gap-4 md:grid-cols-[1fr_200px_auto]">
            <Field label="Modes">
              <div className="flex flex-wrap gap-3 pt-1">
                {(["static", "ollama_base", "finetuned"] as ModeKey[]).map((m) => (
                  <label key={m} className="flex items-center gap-2 text-sm text-slate-300">
                    <input type="checkbox" className="accent-violet-500" checked={modes.includes(m)} onChange={(e) => setModes(e.target.checked ? [...modes, m] : modes.filter((x) => x !== m))} />
                    {m}
                  </label>
                ))}
              </div>
            </Field>
            <Field label="Examples (stratified sample)" hint="0 = full test split; LLM modes are slow on CPU">
              <Input type="number" min={0} value={limit} onChange={(e) => setLimit(Number(e.target.value))} />
            </Field>
            <div className="flex items-end">
              <Button onClick={start} loading={run.data?.running} disabled={!modes.length}>
                <Play /> Evaluate
              </Button>
            </div>
          </CardBody>
          {run.data?.running && (
            <CardBody className="pt-0">
              <div className="mb-1 flex justify-between text-xs text-slate-400">
                <span>{run.data.current}</span>
                <span>
                  {run.data.progress}/{run.data.total}
                </span>
              </div>
              <Progress value={run.data.total ? (100 * (run.data.progress ?? 0)) / run.data.total : 5} />
            </CardBody>
          )}
          {run.data?.error && (
            <CardBody className="pt-0">
              <ErrorAlert error={run.data.error} />
            </CardBody>
          )}
          <ErrorAlert error={error} />
        </Card>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <Tabs
            value={tab}
            onChange={setTab}
            items={[
              { value: "results", label: "Results" },
              { value: "report", label: "final_report.md" },
              { value: "human", label: "Human evaluation" },
            ]}
          />
          {reports.data && reports.data.length > 0 && (
            <Select className="w-72" value={picked} onChange={(e) => setPicked(e.target.value)}>
              <option value="">Latest run</option>
              {reports.data.map((r) => (
                <option key={r.file} value={r.file}>
                  {formatDate(r.created_at)} · {r.test_examples} ex.
                </option>
              ))}
            </Select>
          )}
        </div>

        {tab === "results" &&
          (latest.loading ? (
            <Spinner />
          ) : !hasReport ? (
            <Card>
              <Empty icon={<Activity />} title="No evaluation yet">
                Run one above. Modes whose model is unavailable are reported as “not run”, never with invented scores.
              </Empty>
            </Card>
          ) : (
            <Results rep={rep!} />
          ))}
        {tab === "report" && (
          <Card>
            <CardBody>{finalReport.data?.markdown ? <Markdown>{finalReport.data.markdown}</Markdown> : <Empty title="No report yet" />}</CardBody>
          </Card>
        )}
        {tab === "human" && <HumanEval rep={hasReport ? rep! : null} />}
      </div>
    </>
  );
}

function Results({ rep }: { rep: Report }) {
  const done = Object.entries(rep.modes).filter(([, v]) => v?.status === "completed") as [ModeKey, ModeResult][];
  const tasks = useMemo(() => [...new Set(done.flatMap(([, v]) => Object.keys(v.metrics ?? {})))].filter((t) => t !== "_all").sort(), [rep]); // eslint-disable-line react-hooks/exhaustive-deps
  const [task, setTask] = useState("_all");
  const metricKeys = [...new Set(done.flatMap(([, v]) => Object.keys(v.metrics?.[task] ?? {})))].filter((k) => k !== "n").sort();
  const chart = HEADLINE.filter((k) => done.some(([, v]) => v.metrics?._all?.[k] !== undefined)).map((k) => ({
    metric: k,
    ...Object.fromEntries(done.map(([m, v]) => [m, v.metrics?._all?.[k] ?? null])),
  }));

  return (
    <div className="space-y-6">
      <div className="grid gap-4 md:grid-cols-3">
        {(["static", "ollama_base", "finetuned"] as ModeKey[]).map((m) => {
          const v = rep.modes[m];
          return (
            <Card key={m} className="p-4">
              <div className="flex items-center justify-between">
                <span className="font-medium text-white">{m}</span>
                {!v ? <Badge>not requested</Badge> : v.status === "completed" ? <Badge tone="green">completed</Badge> : <Badge tone="amber">not run</Badge>}
              </div>
              {v?.status === "completed" ? (
                <div className="mt-2 space-y-0.5 text-xs text-slate-400">
                  <div>model: {v.model ?? "— (no LLM)"}</div>
                  <div>mean latency: {v.mean_latency_ms} ms</div>
                  <div>errors: {v.errors}</div>
                  <div>examples: {v.metrics?._all?.n}</div>
                </div>
              ) : v ? (
                <div className="mt-2 text-xs text-amber-200/90">{v.reason}</div>
              ) : null}
            </Card>
          );
        })}
      </div>
      <Card>
        <CardHeader title="Headline metrics (all tasks)" description={`${rep.test_examples} test examples · ${formatDate(rep.created_at)}`} />
        <CardBody className="h-80">
          <ResponsiveContainer>
            <BarChart data={chart}>
              <XAxis dataKey="metric" tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <YAxis domain={[0, 1]} tick={{ fill: "#94a3b8", fontSize: 11 }} width={35} />
              <Tooltip contentStyle={{ background: "#0a1024", border: "1px solid rgba(255,255,255,.1)", borderRadius: 12, fontSize: 12 }} cursor={{ fill: "rgba(255,255,255,.04)" }} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              {done.map(([m]) => (
                <Bar key={m} dataKey={m} fill={MODE_COLORS[m]} radius={[4, 4, 0, 0]} />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </CardBody>
      </Card>
      <Card>
        <CardHeader
          title="Detailed metrics"
          actions={
            <Select className="h-8 w-52 text-xs" value={task} onChange={(e) => setTask(e.target.value)}>
              <option value="_all">All tasks</option>
              {tasks.map((t) => (
                <option key={t} value={t}>
                  {TASK_LABELS[t] ?? t}
                </option>
              ))}
            </Select>
          }
        />
        <Table>
          <thead>
            <tr>
              <Th>Metric</Th>
              {done.map(([m]) => (
                <Th key={m} className="text-right">
                  {m}
                </Th>
              ))}
            </tr>
          </thead>
          <tbody>
            {metricKeys.map((k) => (
              <Tr key={k}>
                <Td className="font-mono text-xs">{k}</Td>
                {done.map(([m, v]) => (
                  <Td key={m} className="text-right tabular-nums">
                    {v.metrics?.[task]?.[k] !== undefined ? v.metrics[task][k].toFixed(3) : "—"}
                  </Td>
                ))}
              </Tr>
            ))}
          </tbody>
        </Table>
        <CardBody className="text-xs text-slate-500">
          The static mode shares its analyzer with the reference builder: its fact scores measure consistency, not superiority. Lower ROUGE-L shows the missing natural-language descriptions.
        </CardBody>
      </Card>
    </div>
  );
}

function HumanEval({ rep }: { rep: Report | null }) {
  const summary = useApi<{ count: number; by_mode: Record<string, Record<string, number>> }>("/api/evaluation/human");
  const [form, setForm] = useState({ id: "", mode: "static", accuracy: 3, completeness: 3, clarity: 3, no_hallucination: 3, comment: "" });
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const modes = rep ? Object.entries(rep.modes).filter(([, v]) => v?.status === "completed").map(([m]) => m) : ["static"];
  const submit = async () => {
    setError(null);
    try {
      await api.post("/api/evaluation/human", [{ ...form, comment: form.comment || null }]);
      setMsg(`Rating saved for ${form.id} (${form.mode}).`);
      summary.reload();
    } catch (e) {
      setError((e as Error).message);
    }
  };
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card>
        <CardHeader
          title="Rate an answer"
          icon={<Star />}
          description="Open dataset/evaluation/predictions_*.jsonl (or human_evaluation.csv) to read the answers, then score them 1–5."
        />
        <CardBody className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <Field label="Example ID">
              <Input value={form.id} onChange={(e) => setForm({ ...form, id: e.target.value })} placeholder="DOC00123" />
            </Field>
            <Field label="Mode">
              <Select value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value })}>
                {modes.map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </Select>
            </Field>
            {(["accuracy", "completeness", "clarity", "no_hallucination"] as const).map((k) => (
              <Field key={k} label={k.replace("_", " ")}>
                <Select value={form[k]} onChange={(e) => setForm({ ...form, [k]: Number(e.target.value) })}>
                  {[1, 2, 3, 4, 5].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </Select>
              </Field>
            ))}
          </div>
          <Field label="Comment">
            <Input value={form.comment} onChange={(e) => setForm({ ...form, comment: e.target.value })} />
          </Field>
          <Button onClick={submit} disabled={!form.id.trim()}>
            Save rating
          </Button>
          {msg && <Alert tone="success">{msg}</Alert>}
          <ErrorAlert error={error} />
        </CardBody>
      </Card>
      <Card>
        <CardHeader title="Human ratings summary" description={`${summary.data?.count ?? 0} rating(s)`} />
        {summary.data && summary.data.count ? (
          <Table>
            <thead>
              <tr>
                <Th>Mode</Th>
                <Th className="text-right">Accuracy</Th>
                <Th className="text-right">Completeness</Th>
                <Th className="text-right">Clarity</Th>
                <Th className="text-right">No halluc.</Th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(summary.data.by_mode).map(([m, v]) => (
                <Tr key={m}>
                  <Td>{m}</Td>
                  {["accuracy", "completeness", "clarity", "no_hallucination"].map((k) => (
                    <Td key={k} className="text-right tabular-nums">
                      {v[k] ?? "—"}
                    </Td>
                  ))}
                </Tr>
              ))}
            </tbody>
          </Table>
        ) : (
          <Empty title="No human rating yet" />
        )}
      </Card>
    </div>
  );
}
