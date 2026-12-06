import { Database, Download, FileUp, Play, Search, ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Bar, BarChart, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Empty, ErrorAlert, Progress, Spinner, Stat } from "@/components/ui/feedback";
import { Input, Select } from "@/components/ui/input";
import { CodeBlock, Markdown, PageHeader, Table, Tabs, Td, Th, Tr } from "@/components/ui/misc";
import { api, downloadFile } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { CHART_COLORS, TASK_LABELS, cn, downloadBlob, formatDate } from "@/lib/utils";

interface Stats {
  available: boolean;
  message?: string;
  generated_at: string;
  final_verified: number;
  target_total: number;
  target_reached: boolean;
  pipeline: { raw: number; cleaning: { rejected?: number }; deduplication: { near_duplicates?: number; exact_duplicates?: number }; validation: { rejected?: number } };
  by_category: Record<string, { count: number; target: number }>;
  by_task: Record<string, number>;
  by_language: Record<string, number>;
  by_difficulty: Record<string, number>;
  by_source: Record<string, number>;
  splits: Record<string, { count: number }>;
  split_report: { leakage?: { ok: boolean }; components?: number };
}

interface ExampleRow {
  id: string;
  task_type: string;
  language: string;
  framework: string | null;
  difficulty: string;
  source: string;
  verified: boolean;
  split: string | null;
  instruction: string;
  input_preview: string;
  rejection_reasons?: string[] | null;
  duplicate_of?: string | null;
}

interface FullExample extends ExampleRow {
  input: string;
  output: string;
  license: string;
  provenance: Record<string, unknown>;
  output_origin: string;
  facts: Record<string, unknown>;
  stage: string;
}

const tip = { background: "#0a1024", border: "1px solid rgba(255,255,255,.1)", borderRadius: 12, fontSize: 12 };

export default function DatasetManager() {
  const stats = useApi<Stats>("/api/dataset/stats");
  const pipeline = useApi<{ running: boolean; log: string[]; returncode: number | null; finished_at?: string }>("/api/dataset/pipeline/status");
  const [tab, setTab] = useState<"overview" | "browse" | "report" | "import">("overview");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const wasRunning = useRef(false);

  useEffect(() => {
    if (!pipeline.data?.running) {
      if (wasRunning.current) stats.reload();
      wasRunning.current = false;
      return;
    }
    wasRunning.current = true;
    const t = setInterval(() => pipeline.reload(true), 1500);
    return () => clearInterval(t);
  }, [pipeline.data?.running]); // eslint-disable-line react-hooks/exhaustive-deps

  const runPipeline = async (skip: boolean) => {
    setError(null);
    try {
      await api.post("/api/dataset/pipeline/run", { skip_generate: skip });
      await pipeline.reload();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const exportDs = async (format: string, split: string) => {
    setBusy(`${format}:${split}`);
    try {
      const { blob, filename } = await downloadFile(`/api/dataset/export?format=${format}&split=${split}`);
      downloadBlob(blob, filename);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const s = stats.data;
  return (
    <>
      <PageHeader
        icon={<Database />}
        title="Dataset Manager"
        description="DocuAgent-CodeDoc: instruction / input / output examples for fine-tuning. Every count is read from the pipeline output files."
        actions={
          <>
            <Button variant="secondary" onClick={() => runPipeline(true)} disabled={pipeline.data?.running}>
              Re-run (keep raw)
            </Button>
            <Button onClick={() => runPipeline(false)} loading={pipeline.data?.running}>
              <Play /> Run full pipeline
            </Button>
          </>
        }
      />
      <ErrorAlert error={error} />
      {pipeline.data && (pipeline.data.running || pipeline.data.log.length > 0) && (
        <Card className="mb-6">
          <CardHeader
            title="Pipeline run"
            description={pipeline.data.running ? "generate → clean → deduplicate → validate → split → export → statistics" : `finished ${formatDate(pipeline.data.finished_at)} — exit code ${pipeline.data.returncode}`}
            actions={pipeline.data.running ? <Badge tone="violet">running</Badge> : pipeline.data.returncode === 0 ? <Badge tone="green">success</Badge> : <Badge tone="red">failed</Badge>}
          />
          <CardBody>
            <CodeBlock code={pipeline.data.log.slice(-40).join("\n")} maxHeight="14rem" />
          </CardBody>
        </Card>
      )}

      {stats.loading ? (
        <Spinner />
      ) : !s?.available ? (
        <Card>
          <Empty icon={<Database />} title="Dataset not built yet" action={<Button onClick={() => runPipeline(false)}>Run pipeline</Button>}>
            {s?.message}
          </Empty>
        </Card>
      ) : (
        <>
          {!s.target_reached && (
            <Alert tone="warning" className="mb-6" title={`${s.final_verified} verified examples — target ${s.target_total} not reached`}>
              Only examples that pass the static re-analysis are counted. Add licence-compatible rows (Import tab) or new specifications, then re-run the pipeline.
            </Alert>
          )}
          <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
            <Stat label="Verified" value={s.final_verified} hint={`target ${s.target_total}`} icon={<ShieldCheck />} accent="green" />
            <Stat label="Raw candidates" value={s.pipeline.raw} accent="blue" />
            <Stat label="Near duplicates" value={(s.pipeline.deduplication.near_duplicates ?? 0) + (s.pipeline.deduplication.exact_duplicates ?? 0)} accent="amber" />
            <Stat label="Failed validation" value={s.pipeline.validation.rejected ?? 0} accent="pink" />
            <Stat
              label="Splits"
              value={<span className="text-lg">{["train", "validation", "test"].map((k) => s.splits[k]?.count ?? 0).join(" / ")}</span>}
              hint={s.split_report.leakage?.ok ? "no leakage between splits" : "leakage check not passed"}
            />
          </div>
          <div className="my-6 flex flex-wrap items-center justify-between gap-3">
            <Tabs
              value={tab}
              onChange={setTab}
              items={[
                { value: "overview", label: "Overview" },
                { value: "browse", label: "Browse examples" },
                { value: "report", label: "Quality report" },
                { value: "import", label: "Import / Export" },
              ]}
            />
          </div>
          {tab === "overview" && <Overview s={s} />}
          {tab === "browse" && <Browser />}
          {tab === "report" && <Report />}
          {tab === "import" && <ImportExport onExport={exportDs} busy={busy} onImported={() => stats.reload()} />}
        </>
      )}
    </>
  );
}

function Overview({ s }: { s: Stats }) {
  const toData = (o: Record<string, number>, labels?: Record<string, string>) => Object.entries(o).map(([k, v]) => ({ name: labels?.[k] ?? k, value: v }));
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card>
        <CardHeader title="Coverage of the target distribution" />
        <CardBody className="space-y-3">
          {Object.entries(s.by_category).map(([k, v]) => (
            <div key={k}>
              <div className="mb-1 flex justify-between text-xs">
                <span className="text-slate-300">{k}</span>
                <span className={cn("tabular-nums", v.count >= v.target ? "text-emerald-300" : "text-slate-400")}>
                  {v.count} / {v.target}
                </span>
              </div>
              <Progress value={(100 * v.count) / v.target} />
            </div>
          ))}
        </CardBody>
      </Card>
      <Card>
        <CardHeader title="By task type" />
        <CardBody className="h-64">
          <ResponsiveContainer>
            <BarChart data={toData(s.by_task, TASK_LABELS)}>
              <XAxis dataKey="name" tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} width={35} />
              <Tooltip contentStyle={tip} cursor={{ fill: "rgba(255,255,255,.04)" }} />
              <Bar dataKey="value" radius={[6, 6, 0, 0]}>
                {toData(s.by_task).map((_, i) => (
                  <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </CardBody>
      </Card>
      {(
        [
          ["Languages", s.by_language],
          ["Difficulty", s.by_difficulty],
          ["Source", s.by_source],
        ] as const
      ).map(([title, d]) => (
        <Card key={title}>
          <CardHeader title={title} description={title === "Source" ? "synthetic = generated from authored specs, not collected data" : undefined} />
          <CardBody className="flex h-56 items-center">
            <ResponsiveContainer width="55%">
              <PieChart>
                <Pie data={toData(d)} dataKey="value" nameKey="name" innerRadius={40} outerRadius={70} paddingAngle={3}>
                  {toData(d).map((_, i) => (
                    <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} stroke="none" />
                  ))}
                </Pie>
                <Tooltip contentStyle={tip} />
              </PieChart>
            </ResponsiveContainer>
            <div className="space-y-1.5 text-xs">
              {toData(d).map((x, i) => (
                <div key={x.name} className="flex items-center gap-2">
                  <span className="size-2.5 rounded-sm" style={{ background: CHART_COLORS[i % CHART_COLORS.length] }} />
                  <span className="text-slate-300">{x.name}</span>
                  <span className="tabular-nums text-slate-500">{x.value}</span>
                </div>
              ))}
            </div>
          </CardBody>
        </Card>
      ))}
    </div>
  );
}

function Browser() {
  const [stage, setStage] = useState("verified");
  const [task, setTask] = useState("");
  const [lang, setLang] = useState("");
  const [source, setSource] = useState("");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<string | null>(null);
  const params = new URLSearchParams({ stage, page: String(page), page_size: "20" });
  if (task) params.set("task_type", task);
  if (lang) params.set("language", lang);
  if (source) params.set("source", source);
  if (query) params.set("q", query);
  const { data, loading, error } = useApi<{ total: number; items: ExampleRow[] }>(`/api/dataset/examples?${params}`);
  const pages = data ? Math.max(1, Math.ceil(data.total / 20)) : 1;
  const reset = (fn: () => void) => {
    fn();
    setPage(1);
  };

  return (
    <div className="grid gap-6 xl:grid-cols-[1fr_520px]">
      <Card className="min-w-0">
        <div className="grid gap-2 border-b border-white/[0.05] p-3 md:grid-cols-5">
          <Select value={stage} onChange={(e) => reset(() => setStage(e.target.value))}>
            <option value="verified">Verified</option>
            <option value="train">Train split</option>
            <option value="validation">Validation split</option>
            <option value="test">Test split</option>
            <option value="rejected">Rejected (validation)</option>
            <option value="duplicates">Duplicates</option>
            <option value="raw">Raw</option>
          </Select>
          <Select value={task} onChange={(e) => reset(() => setTask(e.target.value))}>
            <option value="">All tasks</option>
            {Object.entries(TASK_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </Select>
          <Select value={lang} onChange={(e) => reset(() => setLang(e.target.value))}>
            <option value="">All languages</option>
            {["python", "javascript", "typescript", "java"].map((l) => (
              <option key={l}>{l}</option>
            ))}
          </Select>
          <Select value={source} onChange={(e) => reset(() => setSource(e.target.value))}>
            <option value="">All sources</option>
            {["github", "synthetic", "imported"].map((l) => (
              <option key={l}>{l}</option>
            ))}
          </Select>
          <form
            className="relative"
            onSubmit={(e) => {
              e.preventDefault();
              reset(() => setQuery(q));
            }}
          >
            <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-500" />
            <Input className="pl-9" placeholder="Search + Enter" value={q} onChange={(e) => setQ(e.target.value)} />
          </form>
        </div>
        {loading ? (
          <Spinner />
        ) : error ? (
          <ErrorAlert error={error} />
        ) : data && data.items.length ? (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>ID</Th>
                  <Th>Task</Th>
                  <Th>Lang</Th>
                  <Th>Source</Th>
                  <Th>Split</Th>
                  <Th>Input</Th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((r) => (
                  <Tr key={r.id + (r.duplicate_of ?? "")} className={cn("cursor-pointer", open === r.id && "bg-violet-500/10")} onClick={() => setOpen(r.id)}>
                    <Td className="font-mono text-xs">{r.id}</Td>
                    <Td>
                      <Badge tone="violet">{TASK_LABELS[r.task_type] ?? r.task_type}</Badge>
                    </Td>
                    <Td className="text-xs">{r.language}</Td>
                    <Td>
                      <Badge tone={r.source === "github" ? "green" : r.source === "imported" ? "blue" : "default"}>{r.source}</Badge>
                    </Td>
                    <Td className="text-xs">{r.split ?? (r.rejection_reasons ? <span className="text-rose-300">rejected</span> : r.duplicate_of ? `dup of ${r.duplicate_of}` : "—")}</Td>
                    <Td className="max-w-xs truncate font-mono text-[11px] text-slate-500">{r.input_preview}</Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            <div className="flex items-center justify-between p-3 text-xs text-slate-400">
              <span>{data.total} example(s)</span>
              <div className="flex items-center gap-2">
                <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                  Prev
                </Button>
                <span>
                  {page} / {pages}
                </span>
                <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>
                  Next
                </Button>
              </div>
            </div>
          </>
        ) : (
          <Empty title="No example matches" />
        )}
      </Card>
      <Card className="h-fit min-w-0 xl:sticky xl:top-20">{open ? <ExampleDetail id={open} /> : <Empty title="Select an example">Instruction, input, output and validation details appear here.</Empty>}</Card>
    </div>
  );
}

function ExampleDetail({ id }: { id: string }) {
  const { data, loading, error } = useApi<FullExample>(`/api/dataset/examples/${id}`);
  const [view, setView] = useState<"output" | "input" | "meta">("output");
  if (loading) return <Spinner />;
  if (error) return <ErrorAlert error={error} />;
  if (!data) return null;
  const isMd = data.task_type !== "drift_detection";
  return (
    <>
      <CardHeader
        title={<span className="font-mono">{data.id}</span>}
        description={data.instruction}
        actions={<Tabs value={view} onChange={setView} items={[{ value: "output", label: "Output" }, { value: "input", label: "Input" }, { value: "meta", label: "Meta" }]} />}
      />
      <CardBody className="space-y-3">
        <div className="flex flex-wrap gap-1.5">
          <Badge tone={data.verified ? "green" : "red"}>{data.verified ? "verified" : "not verified"}</Badge>
          <Badge>{data.stage}</Badge>
          {data.split && <Badge tone="blue">{data.split}</Badge>}
          <Badge>{data.difficulty}</Badge>
          <Badge>{data.license}</Badge>
        </div>
        {data.rejection_reasons && (
          <Alert tone="error" title="Rejection reasons">
            {data.rejection_reasons.join("; ")}
          </Alert>
        )}
        {view === "input" && <CodeBlock code={data.input} maxHeight="34rem" />}
        {view === "output" && (isMd ? <div className="max-h-[34rem] overflow-auto"><Markdown>{data.output}</Markdown></div> : <CodeBlock code={data.output} maxHeight="34rem" />)}
        {view === "meta" && <CodeBlock code={JSON.stringify({ output_origin: data.output_origin, provenance: data.provenance, facts: data.facts }, null, 2)} maxHeight="34rem" />}
      </CardBody>
    </>
  );
}

function Report() {
  const { data, loading } = useApi<{ markdown: string }>("/api/dataset/report");
  if (loading) return <Spinner />;
  return (
    <Card>
      <CardBody>{data?.markdown ? <Markdown>{data.markdown}</Markdown> : <Empty title="No report yet" />}</CardBody>
    </Card>
  );
}

function ImportExport({ onExport, busy, onImported }: { onExport: (f: string, s: string) => void; busy: string | null; onImported: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<{ imported: number; message: string; problems: { row: number; errors: string[] }[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const upload = async () => {
    if (!file) return;
    setUploading(true);
    setError(null);
    const form = new FormData();
    form.append("file", file);
    try {
      setResult(await api.upload("/api/dataset/import", form));
      onImported();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setUploading(false);
    }
  };
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card>
        <CardHeader title="Import JSONL" icon={<FileUp />} description="Rows are stored in dataset/raw/imported and only count once the pipeline has verified them." />
        <CardBody className="space-y-3">
          <CodeBlock
            code={`{"task_type": "function_documentation", "language": "python", "instruction": "...", "input": "...", "output": "...", "license": "MIT", "provenance": {"repo": "...", "commit": "..."}}`}
            maxHeight="6rem"
          />
          <Input type="file" accept=".jsonl" className="pt-1.5" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          <Button onClick={upload} disabled={!file} loading={uploading}>
            <FileUp /> Import
          </Button>
          <ErrorAlert error={error} />
          {result && (
            <Alert tone={result.imported ? "success" : "error"} title={result.message}>
              {result.problems.slice(0, 10).map((p) => (
                <div key={p.row}>
                  row {p.row}: {p.errors.join(", ")}
                </div>
              ))}
            </Alert>
          )}
        </CardBody>
      </Card>
      <Card>
        <CardHeader title="Export" icon={<Download />} description="Splits are leakage-free (grouped by spec / repository)." />
        <CardBody>
          <Table>
            <thead>
              <tr>
                <Th>Format</Th>
                <Th>All (zip)</Th>
                <Th>Train</Th>
                <Th>Validation</Th>
                <Th>Test</Th>
              </tr>
            </thead>
            <tbody>
              {[
                ["jsonl", "JSONL (full records)"],
                ["alpaca", "Alpaca"],
                ["sharegpt", "ShareGPT"],
              ].map(([f, label]) => (
                <Tr key={f}>
                  <Td>{label}</Td>
                  {["all", "train", "validation", "test"].map((s) => (
                    <Td key={s}>
                      <Button size="sm" variant="secondary" loading={busy === `${f}:${s}`} onClick={() => onExport(f, s)}>
                        <Download />
                      </Button>
                    </Td>
                  ))}
                </Tr>
              ))}
            </tbody>
          </Table>
        </CardBody>
      </Card>
    </div>
  );
}
