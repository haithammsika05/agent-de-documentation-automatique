import { BrainCircuit, Database, Download, FlaskConical, Play, RefreshCw, ShieldCheck, Square } from "lucide-react";
import { useEffect, useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, type Tone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, ErrorAlert, Progress, Stat } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/input";
import { CodeBlock, PageHeader, Table, Td, Th, Tr } from "@/components/ui/misc";
import {
  api,
  type DatasetSample,
  type DatasetStatus,
  type DatasetVerifyReport,
  type EvaluationSummary,
  type LossPoint,
  type ModelsStatus,
  type RuntimeSettings,
  type TrainingStatus,
} from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { useToast } from "@/lib/toast-context";
import { formatDate } from "@/lib/utils";

const fmt = (n?: number | null) => (n === null || n === undefined ? "—" : n.toLocaleString("fr-FR"));
const mb = (b?: number | null) => (b ? `${(b / 1024 / 1024).toFixed(0)} Mo` : "—");
const STATE_TONE: Record<string, Tone> = {
  completed: "green",
  training: "blue",
  evaluating_base: "blue",
  validating: "violet",
  loading: "violet",
  failed: "red",
  refused: "red",
  interrupted: "amber",
  dry_run_ok: "green",
  dry_run_failed: "red",
};

export default function DatasetTraining() {
  const { notify } = useToast();
  const ds = useApi<DatasetStatus>("/api/dataset/status", 4000);
  const tr = useApi<TrainingStatus>("/api/training/status", 4000);
  const trCfg = useApi<{ config: { training?: { max_train_samples?: number | null; epochs?: number } } }>("/api/training/config");
  const loss = useApi<LossPoint[]>("/api/training/loss", 8000);
  const models = useApi<ModelsStatus>("/api/training/models", 10000);
  const ev = useApi<EvaluationSummary | { available: false }>("/api/evaluation/latest", 15000);
  const evStatus = useApi<{ state: string; done?: number; total?: number; model?: string; process_running: boolean }>(
    "/api/evaluation/status",
    5000,
  );
  const settings = useApi<{ runtime: RuntimeSettings }>("/api/settings");

  const d = ds.data;
  const t = tr.data;
  const m = models.data;
  const running = !!t?.process_running;
  const jobRunning = !!d?.job?.running;
  const datasetReady = !!d?.processed && !!d?.valid && (d?.counts?.train ?? 0) > 0 && (d?.counts?.validation ?? 0) > 0;

  const [previewSplit, setPreviewSplit] = useState<"train" | "validation" | "test">("train");
  const examples = useApi<{ total: number; items: DatasetSample[] }>(
    datasetReady ? `/api/dataset/examples?split=${previewSplit}&page=1&page_size=5` : null,
  );

  const [samples, setSamples] = useState(256);
  const [epochs, setEpochs] = useState(1);
  const [cfgSynced, setCfgSynced] = useState(false);
  const [evalN, setEvalN] = useState(100);
  const [verifyReport, setVerifyReport] = useState<DatasetVerifyReport | null>(null);

  useEffect(() => {
    const tc = trCfg.data?.config?.training;
    if (tc && !cfgSynced) {
      if (typeof tc.max_train_samples === "number" && tc.max_train_samples >= 8) setSamples(tc.max_train_samples);
      if (typeof tc.epochs === "number" && tc.epochs >= 1) setEpochs(tc.epochs);
      setCfgSynced(true);
    }
  }, [trCfg.data, cfgSynced]);

  const job = useAction((step: string) => api.post("/api/dataset/jobs", { step }));
  const verify = useAction(() => api.post<DatasetVerifyReport>("/api/dataset/verify"));
  const train = useAction((dry: boolean) =>
    api.post<{ refused?: boolean; blockers?: string[] }>("/api/training/start", { dry_run: dry, max_samples: samples, epochs }),
  );
  const stop = useAction(() => api.post("/api/training/stop"));
  const evaluate = useAction(() => api.post("/api/evaluation/run", { num_samples: evalN }));
  const setMode = useAction((mode: string) => api.put("/api/settings", { generation_mode: mode }));

  const evalData = ev.data && "results" in ev.data ? ev.data : null;
  const mode = settings.data?.runtime.generation_mode ?? "static";

  const totalValid =
    d?.counts && d.processed
      ? d.counts.train + d.counts.validation + d.counts.test
      : (d?.statistics?.total_examples ?? null);
  const removedCount = d?.statistics
    ? (d.statistics.invalid_samples ?? 0) + (d.statistics.duplicates_removed ?? 0)
    : null;
  const columns = verifyReport?.columns?.length ? verifyReport.columns : (d?.columns ?? []);
  const previewSamples =
    verifyReport && previewSplit === "train" && verifyReport.samples.length > 0
      ? verifyReport.samples
      : (examples.data?.items ?? []);

  const runVerify = async () => {
    const rep = await verify.run();
    if (rep) {
      setVerifyReport(rep);
      ds.reload();
      if (rep.valid) {
        notify("success", "Dataset vérifié", `${fmt(rep.valid_examples)} exemples exploitables (${fmt(rep.train_examples)} train).`);
      } else {
        notify("error", "Dataset invalide ou vide", rep.errors.join(" ; "));
      }
    }
  };

  return (
    <>
      <PageHeader
        icon={<BrainCircuit />}
        title="Dataset & Entraînement"
        description="Jeu de données CodeSearchNet-Python, vérification réelle des données, fine-tuning LoRA du modèle Qwen2.5-Coder et évaluation."
        actions={
          <Button
            variant="secondary"
            size="sm"
            onClick={() => [ds, tr, loss, models, ev, examples].forEach((x) => x.reload())}
          >
            <RefreshCw /> Actualiser
          </Button>
        }
      />

      {/* ------------------------------------------------------------- dataset */}
      <Card className="mb-5">
        <CardHeader
          icon={<Database />}
          title="Dataset"
          description={d ? <a className="underline" href={d.url} target="_blank" rel="noreferrer">{d.name}</a> : "…"}
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={d?.downloaded ? "green" : "amber"}>{d?.downloaded ? "Téléchargé" : "Non téléchargé"}</Badge>
              <Badge tone={datasetReady ? "green" : d?.processed ? "red" : "amber"}>
                {datasetReady ? "Valide" : d?.processed ? "Invalide / vide" : "Non prétraité"}
              </Badge>
              <Button size="sm" variant="secondary" loading={verify.busy} disabled={jobRunning} onClick={runVerify}>
                <ShieldCheck /> Vérifier le dataset
              </Button>
              <Button
                size="sm"
                variant="secondary"
                disabled={jobRunning || job.busy}
                onClick={async () => {
                  setVerifyReport(null);
                  await job.run("all");
                  ds.reload();
                }}
              >
                <Download /> Télécharger & prétraiter
              </Button>
            </div>
          }
        />
        <CardBody className="space-y-4">
          <ErrorAlert error={ds.error || job.error || verify.error || d?.job?.error} />
          {(d?.errors?.length ?? 0) > 0 && (
            <Alert tone="error" title="Problème détecté sur le dataset">
              <ul className="list-disc pl-4 space-y-0.5">
                {d!.errors!.map((err, i) => (
                  <li key={i}>{err}</li>
                ))}
              </ul>
            </Alert>
          )}

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
            <Stat label="Exemples bruts" value={fmt(d?.raw_rows)} hint={mb(d?.raw_size_bytes)} />
            <Stat label="Exemples valides" value={fmt(totalValid)} accent="green" hint="après preprocessing" />
            <Stat label="Supprimés" value={fmt(removedCount)} accent="amber" hint="invalides + doublons" />
            <Stat label="Entraînement" value={fmt(d?.counts?.train)} accent="blue" />
            <Stat label="Validation" value={fmt(d?.counts?.validation)} accent="violet" />
            <Stat label="Test" value={fmt(d?.counts?.test)} accent="pink" />
          </div>

          <div className="space-y-1 text-xs text-[var(--text-muted)]">
            {d?.statistics && (
              <p>
                {fmt(d.statistics.invalid_samples)} exemples invalides retirés ·{" "}
                {fmt(d.statistics.duplicates_removed)} doublons retirés · séparation selon la colonne <code>partition</code> ·{" "}
                prétraité le {formatDate(d.processed_at ?? "")}
              </p>
            )}
            {columns.length > 0 && (
              <p>
                Colonnes disponibles : <code>{columns.join(", ")}</code>
              </p>
            )}
          </div>

          {verifyReport && (
            <Alert
              tone={verifyReport.valid ? "success" : "error"}
              title={`Vérification du ${formatDate(verifyReport.checked_at)} : ${verifyReport.valid ? "Dataset exploitable" : "Dataset invalide"}`}
            >
              <div className="space-y-1">
                <div>
                  Bruts : {fmt(verifyReport.total_examples)} · Valides : {fmt(verifyReport.valid_examples)} · Supprimés/vides :{" "}
                  {fmt(verifyReport.removed_examples)} (train {fmt(verifyReport.train_examples)}, validation{" "}
                  {fmt(verifyReport.validation_examples)}, test {fmt(verifyReport.test_examples)})
                </div>
                {verifyReport.errors.length > 0 && (
                  <ul className="list-disc pl-4">
                    {verifyReport.errors.map((e, i) => (
                      <li key={i}>{e}</li>
                    ))}
                  </ul>
                )}
              </div>
            </Alert>
          )}

          {d?.job?.log && d.job.log.length > 0 && <CodeBlock code={d.job.log.slice(-12).join("\n")} maxHeight="14rem" />}

          {/* Aperçu d'exemples réels */}
          <div className="pt-2 border-t border-[var(--border-subtle)]">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="text-sm font-medium text-[var(--text-primary)]">
                Exemples réels du dataset prétraité (code Python → summary)
              </div>
              <Select
                className="h-8 w-40 text-xs"
                value={previewSplit}
                onChange={(e) => setPreviewSplit(e.target.value as "train" | "validation" | "test")}
                disabled={!datasetReady}
              >
                <option value="train">Split : train</option>
                <option value="validation">Split : validation</option>
                <option value="test">Split : test</option>
              </Select>
            </div>
            <ErrorAlert error={examples.error} />
            {previewSamples.length > 0 ? (
              <div className="space-y-3">
                {previewSamples.slice(0, 5).map((ex) => (
                  <div key={ex.id} className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-3 text-xs space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono font-medium text-[var(--text-primary)]">{ex.func_name}</span>
                      <span className="text-[var(--text-muted)]">{ex.repo}</span>
                    </div>
                    <CodeBlock code={ex.code} maxHeight="10rem" />
                    <div className="rounded-lg bg-emerald-500/10 px-3 py-2 text-[var(--text-primary)]">
                      <span className="font-semibold text-emerald-600 dark:text-emerald-300">Summary : </span>
                      {ex.summary || ex.target}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-[var(--text-muted)]">
                Aucun exemple exploitable chargé pour ce split. Cliquez sur « Vérifier le dataset » ou « Télécharger & prétraiter ».
              </p>
            )}
          </div>
        </CardBody>
      </Card>

      {/* ------------------------------------------------------------- training */}
      <Card className="mb-5">
        <CardHeader
          icon={<FlaskConical />}
          title="Fine-tuning LoRA"
          description={`${m?.base.name ?? "…"} · ${t?.device ?? "cpu/cuda auto"}`}
          actions={<Badge tone={STATE_TONE[t?.state ?? ""] ?? "default"}>{t?.state ?? "never_run"}</Badge>}
        />
        <CardBody>
          <ErrorAlert error={tr.error || train.error || stop.error} />
          {!datasetReady && (
            <Alert tone="warning" title="Entraînement bloqué" className="mb-4">
              Le dataset est absent, vide (headers uniquement) ou invalide. Téléchargez, prétraitez et vérifiez le dataset avant de lancer l'entraînement.
            </Alert>
          )}
          <div className="mb-4 flex flex-wrap items-end gap-3">
            <Field label="Exemples d'entraînement" className="w-48">
              <Input type="number" min={8} value={samples} onChange={(e) => setSamples(Number(e.target.value))} />
            </Field>
            <Field label="Époques" className="w-28">
              <Input type="number" min={1} max={20} value={epochs} onChange={(e) => setEpochs(Number(e.target.value))} />
            </Field>
            <Button variant="secondary" disabled={running || train.busy || !datasetReady} onClick={() => train.run(true).then(() => tr.reload())}>
              Dry-run
            </Button>
            <Button
              disabled={running || train.busy || !datasetReady}
              onClick={async () => {
                const r = await train.run(false);
                if (r?.refused) notify("error", "Entraînement refusé", r.blockers?.join(" ; "));
                tr.reload();
              }}
            >
              <Play /> Lancer l'entraînement
            </Button>
            {running && (
              <Button variant="destructive" onClick={() => stop.run().then(() => tr.reload())}>
                <Square /> Arrêter
              </Button>
            )}
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <Stat label="Progression" value={t?.progress !== undefined ? `${Math.round((t.progress ?? 0) * 100)} %` : "—"} hint={t?.max_steps ? `étape ${t.step}/${t.max_steps}` : undefined} />
            <Stat label="Époque" value={t?.epoch ?? "—"} accent="blue" />
            <Stat label="Loss entraînement" value={t?.train_loss ?? "—"} accent="amber" />
            <Stat label="Loss validation" value={t?.eval_loss ?? "—"} accent="green" hint={t?.base_eval_loss ? `modèle d'origine : ${t.base_eval_loss}` : undefined} />
            <Stat label="Exemples" value={fmt(t?.planned?.train_examples ?? t?.max_train_samples)} accent="pink" hint={t?.planned?.full_training ? "split complet" : "sous-ensemble expérimental"} />
          </div>
          {t?.progress !== undefined && <Progress className="mt-4" value={(t.progress ?? 0) * 100} />}
          {t?.state === "refused" && t.blockers && <Alert tone="error" title="Entraînement refusé">{t.blockers.join(" ; ")}</Alert>}
          {t?.error && <Alert tone="error" title="Échec">{t.error}</Alert>}
          {(loss.data?.length ?? 0) > 0 && (
            <div className="mt-5 h-64">
              <ResponsiveContainer>
                <LineChart data={loss.data ?? []}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="step" />
                  <YAxis domain={["auto", "auto"]} />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="train_loss" name="loss entraînement" stroke="#8b5cf6" dot={false} connectNulls />
                  <Line type="monotone" dataKey="eval_loss" name="loss validation" stroke="#10b981" connectNulls />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
          {running && (t?.output?.length ?? 0) > 0 && <CodeBlock code={(t?.output ?? []).slice(-10).join("\n")} className="mt-3" maxHeight="14rem" />}
        </CardBody>
      </Card>

      {/* ------------------------------------------------------------- models + selection */}
      <Card className="mb-5">
        <CardHeader icon={<BrainCircuit />} title="Modèles disponibles" description="Le modèle d'origine n'est jamais modifié ; l'adaptateur n'est promu qu'après validation." />
        <CardBody className="space-y-3">
          <div className="flex flex-wrap gap-2 text-sm">
            <Badge tone={m?.base.available ? "green" : "amber"}>Modèle d'origine : {m?.base.available ? "disponible" : "non téléchargé"}</Badge>
            <Badge tone={m?.finetuned.available ? "green" : "amber"}>Modèle fine-tuné : {m?.finetuned.available ? "validé" : "aucun"}</Badge>
          </div>
          {m?.finetuned.model_card && (
            <p className="text-xs text-[var(--text-muted)]">
              Run {m.finetuned.model_card.run_id} · {fmt(m.finetuned.model_card.train_examples)} exemples ·{" "}
              {m.finetuned.model_card.epochs} époque(s) · {m.finetuned.model_card.full_training ? "entraînement complet" : "sous-ensemble expérimental"} ·
              loss validation {m.finetuned.model_card.base_eval_loss} → {m.finetuned.model_card.finetuned_eval_loss}
            </p>
          )}
          <Field label="Modèle utilisé pour générer la documentation" className="max-w-md">
            <Select value={mode} onChange={async (e) => { await setMode.run(e.target.value); settings.reload(); notify("success", "Mode de génération mis à jour"); }}>
              <option value="static">static — analyse statique seule</option>
              <option value="docgen">docgen — Transformer entraîné from scratch</option>
              <option value="local_base" disabled={!m?.base.available}>local_base — Qwen2.5-Coder-0.5B d'origine</option>
              <option value="finetuned" disabled={!m?.finetuned.available}>finetuned — Qwen2.5-Coder-0.5B fine-tuné</option>
            </Select>
          </Field>
        </CardBody>
      </Card>

      {/* ------------------------------------------------------------- evaluation */}
      <Card>
        <CardHeader
          icon={<FlaskConical />}
          title="Évaluation : origine vs fine-tuné"
          description="Mêmes exemples de test jamais vus à l'entraînement. Résultats mesurés par training/scripts/evaluate.py."
          actions={
            <>
              <Input className="h-8 w-24" type="number" min={1} value={evalN} onChange={(e) => setEvalN(Number(e.target.value))} />
              <Button size="sm" disabled={evStatus.data?.process_running || running || evaluate.busy || !datasetReady} onClick={() => evaluate.run().then(() => evStatus.reload())}>
                <Play /> Évaluer
              </Button>
            </>
          }
        />
        <CardBody>
          <ErrorAlert error={evaluate.error} />
          {evStatus.data?.process_running && (
            <p className="mb-3 text-sm">
              En cours : {evStatus.data.model} {evStatus.data.done}/{evStatus.data.total}
            </p>
          )}
          {evalData ? (
            <>
              <Table>
                <thead>
                  <tr>
                    <Th>Modèle</Th>
                    <Th>Statut</Th>
                    <Th>ROUGE-L</Th>
                    <Th>BLEU-4</Th>
                    <Th>Exact match</Th>
                    <Th>Loss validation</Th>
                    <Th>Temps / ex. (s)</Th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(evalData.results).map(([name, r]) => (
                    <Tr key={name}>
                      <Td className="font-medium">{name}</Td>
                      <Td>{r.status}</Td>
                      <Td>{r.rouge_l_f1 ?? "—"}</Td>
                      <Td>{r.bleu4_sentence_avg ?? "—"}</Td>
                      <Td>{r.exact_match ?? "—"}</Td>
                      <Td>{r.validation_loss ?? "—"}</Td>
                      <Td>{r.mean_inference_sec ?? "—"}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
              <p className="mt-2 text-xs text-[var(--text-muted)]">
                {evalData.num_samples} exemples de test · {formatDate(evalData.created_at)} · rapports CSV dans <code>reports/</code>
              </p>
            </>
          ) : (
            <p className="text-sm text-[var(--text-muted)]">Aucune évaluation n'a encore été exécutée.</p>
          )}
        </CardBody>
      </Card>
    </>
  );
}
