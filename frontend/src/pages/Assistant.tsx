import { Bot, BrainCircuit, CheckCircle2, Cpu, FlaskConical, RefreshCw, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Empty, ErrorAlert, Spinner, Stat } from "@/components/ui/feedback";
import { Field, Select, Textarea } from "@/components/ui/input";
import { Markdown, PageHeader, Table, Td, Th, Tr } from "@/components/ui/misc";
import { api, type GenerationMode, type LlmStatus, type LocalModel } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useToast } from "@/lib/toast-context";
import { formatDate } from "@/lib/utils";

/**
 * Models trained in this project (DocGen from scratch, Qwen2.5-Coder-0.5B + LoRA), run locally by the backend.
 * No Ollama and no external LLM API: the playground documents one function with the chosen model.
 */

const SAMPLE = `def apply_discount(price: float, percent: float = 10.0) -> float:
    if percent < 0 or percent > 100:
        raise ValueError("percent must be between 0 and 100")
    return round(price * (1 - percent / 100), 2)
`;

const MODE_LABELS: Record<GenerationMode, string> = {
  docgen: "docgen — Transformer entraîné from scratch",
  finetuned: "finetuned — Qwen2.5-Coder-0.5B + LoRA (CodeSearchNet)",
  local_base: "local_base — Qwen2.5-Coder-0.5B d'origine (comparaison)",
  static: "static — analyse statique uniquement",
};

type Run = { id: number; model: string; task: string; duration_ms: number; success: boolean; error: string | null; created_at: string };

export default function Assistant() {
  const status = useApi<LlmStatus>("/api/llm/status");
  const runs = useApi<Run[]>("/api/llm/runs");
  const st = status.data;

  return (
    <>
      <PageHeader
        icon={<Bot />}
        title="Modèles IA entraînés"
        description="Les modèles entraînés dans ce projet, exécutés localement par le backend (sans Ollama ni API externe). Testez-les sur une fonction dans le playground."
        actions={
          <Button
            variant="secondary"
            size="sm"
            onClick={() => {
              status.reload();
              runs.reload();
            }}
          >
            <RefreshCw /> Actualiser
          </Button>
        }
      />

      {status.loading && !st ? (
        <Spinner label="Recherche des modèles entraînés…" />
      ) : !st ? (
        <ErrorAlert error={status.error} />
      ) : (
        <div className="space-y-6">
          <ModelsOverview st={st} onSaved={() => status.reload()} />
          <Playground models={st.models} onTested={() => runs.reload()} />
          <RunsTable runs={runs.data ?? []} />
        </div>
      )}
    </>
  );
}

function ModelsOverview({ st, onSaved }: { st: LlmStatus; onSaved: () => void }) {
  const toast = useToast();
  const [mode, setMode] = useState<GenerationMode>(st.generation_mode);
  const [saving, setSaving] = useState(false);
  useEffect(() => setMode(st.generation_mode), [st.generation_mode]);

  const ready = st.models.filter((m) => m.available).length;
  const save = async () => {
    setSaving(true);
    try {
      await api.post("/api/llm/select", { generation_mode: mode });
      toast.success("Mode de génération enregistré");
      onSaved();
    } catch (e) {
      toast.error("Erreur", (e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat label="Modèles disponibles" value={`${ready} / ${st.models.length}`} icon={<BrainCircuit />} accent="violet" />
        <Stat label="Mode par défaut" value={st.generation_mode} accent="amber" />
        <Stat
          label="DocGen (from scratch)"
          value={st.local_models.docgen ? "Entraîné" : "Non entraîné"}
          accent={st.local_models.docgen ? "green" : "pink"}
        />
        <Stat label="Exécution" value="Locale" hint="CPU, en mémoire du backend" icon={<Cpu />} accent="blue" />
      </div>

      {!st.mode_ready && (
        <Alert tone="warning" title="Le modèle du mode par défaut n'est pas encore disponible">
          {st.generation_mode === "docgen"
            ? "Entraînez DocGen : .\\.venv\\Scripts\\python -m training.docgen.train (le modèle est promu dans models/docgen)."
            : "Entraînez l'adaptateur LoRA : .\\.venv\\Scripts\\python -m training.scripts.train."}
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <Card>
          <CardHeader title="Modèles du projet" icon={<BrainCircuit />} />
          <Table>
            <thead>
              <tr>
                <Th>Modèle</Th>
                <Th>Mode</Th>
                <Th>Poids</Th>
                <Th>Statut</Th>
              </tr>
            </thead>
            <tbody>
              {st.models.map((m) => (
                <Tr key={m.id}>
                  <Td className="text-[var(--text-primary)]">{m.label}</Td>
                  <Td className="font-mono text-xs">{m.mode}</Td>
                  <Td className="font-mono text-xs">{m.path}</Td>
                  <Td>{m.available ? <Badge tone="green">disponible</Badge> : <Badge tone="red">absent</Badge>}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </Card>

        <Card>
          <CardHeader title="Mode de génération par défaut" />
          <CardBody className="space-y-4">
            <Field label="Utilisé par la page Documentation">
              <Select value={mode} onChange={(e) => setMode(e.target.value as GenerationMode)}>
                {(Object.keys(MODE_LABELS) as GenerationMode[]).map((k) => (
                  <option key={k} value={k}>
                    {MODE_LABELS[k]}
                  </option>
                ))}
              </Select>
            </Field>
            <Button onClick={save} loading={saving}>
              Enregistrer
            </Button>
          </CardBody>
        </Card>
      </div>
    </>
  );
}

function Playground({ models, onTested }: { models: LocalModel[]; onTested: () => void }) {
  const firstReady = models.find((m) => m.available)?.id ?? "docgen:scratch";
  const [model, setModel] = useState<LocalModel["id"]>(firstReady);
  const [code, setCode] = useState(SAMPLE);
  const [testing, setTesting] = useState(false);
  const [res, setRes] = useState<{ markdown: string; rejected: string[]; duration_ms: number; total_ms: number } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const selected = models.find((m) => m.id === model);

  const run = async () => {
    setTesting(true);
    setErr(null);
    setRes(null);
    try {
      setRes(await api.post("/api/llm/test", { model, language: "python", code }));
      onTested();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setTesting(false);
    }
  };

  return (
    <Card>
      <CardHeader
        title="Playground (/api/llm/test)"
        icon={<FlaskConical />}
        description="Documente la première fonction Python du code avec le modèle choisi. Les paramètres ou exceptions inventés par le modèle sont rejetés."
      />
      <CardBody className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-3">
          <Field label="Modèle">
            <Select value={model} onChange={(e) => setModel(e.target.value as LocalModel["id"])}>
              {models.map((m) => (
                <option key={m.id} value={m.id} disabled={!m.available}>
                  {m.label}
                  {m.available ? "" : " (absent)"}
                </option>
              ))}
            </Select>
          </Field>
          <Textarea rows={10} value={code} onChange={(e) => setCode(e.target.value)} spellCheck={false} />
          <Button onClick={run} loading={testing} disabled={!selected?.available || !code.trim()}>
            <FlaskConical /> Documenter
          </Button>
        </div>
        <div className="space-y-3">
          <ErrorAlert error={err} />
          {testing && <Spinner label="Inférence locale en cours (le premier appel charge le modèle)…" />}
          {res && (
            <>
              <div className="flex flex-wrap gap-2 text-xs">
                <Badge>génération {Math.round(res.duration_ms)} ms</Badge>
                <Badge>total {Math.round(res.total_ms)} ms</Badge>
                {res.rejected.length > 0 && <Badge tone="amber">{res.rejected.length} élément(s) inventé(s) rejeté(s)</Badge>}
              </div>
              <div className="max-h-96 overflow-auto rounded-xl border border-[var(--border-subtle)] p-4">
                <Markdown>{res.markdown}</Markdown>
              </div>
            </>
          )}
          {!res && !testing && !err && <Empty title="Aucun résultat" />}
        </div>
      </CardBody>
    </Card>
  );
}

function RunsTable({ runs }: { runs: Run[] }) {
  return (
    <Card>
      <CardHeader title="Appels récents aux modèles" />
      {runs.length ? (
        <div className="max-h-80 overflow-auto">
          <Table>
            <thead>
              <tr>
                <Th>Date</Th>
                <Th>Modèle</Th>
                <Th>Tâche</Th>
                <Th className="text-right">ms</Th>
                <Th>Statut</Th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <Tr key={r.id} title={r.error ?? undefined}>
                  <Td className="text-xs">{formatDate(r.created_at)}</Td>
                  <Td className="font-mono text-xs">{r.model}</Td>
                  <Td className="text-xs">{r.task}</Td>
                  <Td className="text-right tabular-nums">{Math.round(r.duration_ms)}</Td>
                  <Td>{r.success ? <CheckCircle2 className="size-4 text-emerald-500" /> : <XCircle className="size-4 text-rose-500" />}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </div>
      ) : (
        <Empty title="Aucun appel enregistré" />
      )}
    </Card>
  );
}
