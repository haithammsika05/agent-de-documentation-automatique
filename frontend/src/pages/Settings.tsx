import { Download, Moon, Save, Server, Settings as SettingsIcon, ShieldCheck, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, ErrorAlert, Spinner } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/misc";
import { api, downloadFile, type LlmStatus, type RuntimeSettings } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useProjects } from "@/lib/project-context";
import { useTheme } from "@/lib/theme-context";
import { useToast } from "@/lib/toast-context";
import { downloadBlob } from "@/lib/utils";

interface SettingsData {
  runtime: RuntimeSettings;
  static: Record<string, string | number>;
}

export default function SettingsPage() {
  const { theme, setTheme } = useTheme();
  const { current } = useProjects();
  const toast = useToast();

  const health = useApi<{ status: string; app: string; version: string }>("/api/health");
  const { data, loading, error, reload } = useApi<SettingsData>("/api/settings");
  const llm = useApi<LlmStatus>("/api/llm/status");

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
      setMsg({ tone: "success", text: "Paramètres enregistrés dans SQLite et appliqués immédiatement." });
      toast.success("Paramètres enregistrés");
      reload();
      llm.reload();
    } catch (e) {
      const text = (e as Error).message;
      setMsg({ tone: "error", text });
      toast.error("Erreur", text);
    } finally {
      setBusy(null);
    }
  };

  const exportDocsZip = async () => {
    if (!current) return;
    setBusy("export_docs");
    try {
      const { blob, filename } = await downloadFile(`/api/projects/${current.id}/docs-export`);
      downloadBlob(blob, filename);
      toast.success("Documentation exportée", filename);
    } catch (e) {
      toast.error("Export impossible", (e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  if (loading || !form) return error ? <ErrorAlert error={error} /> : <Spinner />;
  const set = <K extends keyof RuntimeSettings>(k: K, v: RuntimeSettings[K]) => setForm({ ...form, [k]: v });

  return (
    <>
      <PageHeader
        icon={<SettingsIcon />}
        title="Paramètres"
        description="Connexion Backend, modèle de génération (modèles entraînés dans le projet), préférences d'interface et exportations."
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_390px]">
        <div className="space-y-6">
          <Card>
            <CardHeader
              title="Modèle de génération"
              icon={<Server />}
              description="Modèles entraînés dans ce projet, exécutés localement par le backend (aucun Ollama, aucune API externe)."
              actions={
                <Button size="sm" onClick={save} loading={busy === "save"}>
                  <Save /> Enregistrer
                </Button>
              }
            />
            <CardBody className="grid gap-4 md:grid-cols-2">
              <Field label="Mode de génération par défaut">
                <Select value={form.generation_mode} onChange={(e) => set("generation_mode", e.target.value as RuntimeSettings["generation_mode"])}>
                  <option value="docgen">docgen (Transformer entraîné from scratch, sans LLM pré-entraîné)</option>
                  <option value="finetuned">finetuned (Qwen2.5-Coder-0.5B + LoRA entraîné sur CodeSearchNet)</option>
                  <option value="local_base">local_base (Qwen2.5-Coder-0.5B d'origine, comparaison)</option>
                  <option value="static">static (analyse statique uniquement)</option>
                </Select>
              </Field>
              <Field label="Appels au modèle max par génération" hint="Limite le temps de génération sur CPU">
                <Input type="number" min={0} max={500} value={form.max_llm_items} onChange={(e) => set("max_llm_items", Number(e.target.value))} />
              </Field>
              <Field label="Modèles entraînés" className="md:col-span-2">
                <div className="flex min-h-[36px] flex-wrap items-center gap-1 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] px-3 py-1.5 text-xs">
                  {(llm.data?.models ?? []).map((m) => (
                    <Badge key={m.id} tone={m.available ? "green" : "red"}>
                      {m.mode} · {m.available ? "disponible" : "absent"}
                    </Badge>
                  ))}
                </div>
              </Field>
              {msg && (
                <Alert tone={msg.tone} className="md:col-span-2">
                  {msg.text}
                </Alert>
              )}
            </CardBody>
          </Card>
        </div>

        <div className="space-y-6">
          <Card>
            <CardHeader title="Connexion Backend" description="API REST FastAPI (proxy /api)" />
            <CardBody className="space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-[var(--text-muted)]">Statut</span>
                {health.data?.status === "ok" ? <Badge tone="green">Connecté · v{health.data.version}</Badge> : <Badge tone="red">Hors ligne</Badge>}
              </div>
              {Object.entries(data!.static).map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3">
                  <span className="text-[var(--text-muted)]">{k}</span>
                  <span className="truncate font-mono text-[var(--text-primary)]" title={String(v)}>
                    {String(v)}
                  </span>
                </div>
              ))}
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Préférences de l'interface" />
            <CardBody className="space-y-3">
              <div className="text-xs text-[var(--text-muted)]">Thème visuel de l'application</div>
              <div className="grid grid-cols-2 gap-2">
                <Button variant={theme === "dark" ? "default" : "secondary"} size="sm" onClick={() => setTheme("dark")}>
                  <Moon /> Mode sombre
                </Button>
                <Button variant={theme === "light" ? "default" : "secondary"} size="sm" onClick={() => setTheme("light")}>
                  <Sun /> Mode clair
                </Button>
              </div>
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Exportation rapide" icon={<Download />} />
            <CardBody className="space-y-2">
              <Button className="w-full" variant="secondary" disabled={!current} loading={busy === "export_docs"} onClick={exportDocsZip}>
                <Download /> Exporter la doc du projet actif (.zip)
              </Button>
              {!current && <div className="text-xs text-[var(--text-muted)]">Sélectionnez un projet pour activer l'exportation.</div>}
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Garanties de sécurité" icon={<ShieldCheck />} />
            <CardBody className="space-y-1.5 text-xs text-[var(--text-muted)]">
              <p>• Code importé analysé statiquement (AST / Tree-sitter), jamais exécuté.</p>
              <p>• Extraction ZIP protégée (anti Zip Slip, liens symboliques, limites de taille).</p>
              <p>• Écritures dans le projet uniquement après validation et sauvegarde.</p>
            </CardBody>
          </Card>
        </div>
      </div>
    </>
  );
}
