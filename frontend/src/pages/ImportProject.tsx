import { ArrowRight, CheckCircle2, FileArchive, ShieldCheck, Upload } from "lucide-react";
import { useEffect, useRef, useState, type DragEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, ErrorAlert, Progress } from "@/components/ui/feedback";
import { Field, Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/misc";
import { api, type Project } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useProjects } from "@/lib/project-context";
import { useToast } from "@/lib/toast-context";
import { bytes, cn } from "@/lib/utils";

type Stage = "idle" | "uploading" | "extracting" | "done";

export default function ImportProject() {
  const { refresh, select } = useProjects();
  const settings = useApi<{ static: { max_upload_mb?: number; max_files_per_project?: number } }>("/api/settings");
  const toast = useToast();
  const nav = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);

  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [autoAnalyze, setAutoAnalyze] = useState(true);
  const [autoRedirect, setAutoRedirect] = useState(true);
  const [drag, setDrag] = useState(false);
  const [stage, setStage] = useState<Stage>("idle");
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Project | null>(null);

  const maxMb = Number(settings.data?.static?.max_upload_mb ?? 50);

  useEffect(() => {
    if (stage !== "done" || !result || !autoRedirect) return;
    const t = setTimeout(() => nav("/analysis"), 1800);
    return () => clearTimeout(t);
  }, [stage, result, autoRedirect, nav]);

  const pick = (f?: File | null) => {
    setResult(null);
    setError(null);
    setStage("idle");
    setProgress(0);
    if (!f) return;
    if (!f.name.toLowerCase().endsWith(".zip")) {
      setError("Format invalide : seules les archives .zip sont acceptées.");
      return;
    }
    if (f.size > maxMb * 1024 * 1024) {
      setError(`Fichier trop volumineux (${bytes(f.size)}). Limite serveur : ${maxMb} Mo.`);
      return;
    }
    setFile(f);
    setName(f.name.replace(/\.zip$/i, ""));
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDrag(false);
    pick(e.dataTransfer.files?.[0]);
  };

  const upload = async () => {
    if (!file) return;
    setError(null);
    setResult(null);
    setStage("uploading");
    setProgress(0);

    const form = new FormData();
    form.append("file", file);
    if (name.trim()) form.append("name", name.trim());
    form.append("analyze", autoAnalyze ? "true" : "false");

    try {
      const project = await api.uploadWithProgress<Project>("/api/projects/upload", form, (p) => {
        setProgress(p);
        if (p >= 100) setStage("extracting");
      });
      setStage("done");
      setProgress(100);
      setResult(project);
      await refresh();
      select(project.id);
      toast.success("Projet importé", `${project.name} est prêt.`);
    } catch (e) {
      const msg = (e as Error).message;
      setStage("idle");
      setError(msg);
      toast.error("Échec de l'importation", msg);
    }
  };

  return (
    <>
      <PageHeader
        icon={<Upload />}
        title="Importer un projet"
        description="Déposez une archive .zip. Le Backend vérifie le format, extrait l'archive de manière sécurisée (aucun chemin absolu, ni lien symbolique) et analyse le code sans jamais l'exécuter."
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <Card>
          <CardHeader title="Archive ZIP du code source" icon={<FileArchive />} />
          <CardBody className="space-y-5">
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDrag(true);
              }}
              onDragLeave={() => setDrag(false)}
              onDrop={onDrop}
              onClick={() => inputRef.current?.click()}
              className={cn(
                "flex cursor-pointer flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed px-6 py-12 text-center transition",
                drag
                  ? "border-violet-400 bg-violet-500/10"
                  : "border-[var(--border-strong)] hover:border-violet-400/60 hover:bg-[var(--bg-subtle)]",
              )}
            >
              <div className="rounded-2xl bg-violet-500/15 p-4 text-violet-600 dark:text-violet-300">
                <FileArchive className="size-9" />
              </div>
              {file ? (
                <div className="space-y-1">
                  <div className="font-medium text-[var(--text-primary)]">{file.name}</div>
                  <div className="flex flex-wrap items-center justify-center gap-2 text-xs text-[var(--text-muted)]">
                    <Badge tone="green">Format .zip valide</Badge>
                    <span>Taille : {bytes(file.size)}</span>
                  </div>
                </div>
              ) : (
                <div className="space-y-1">
                  <div className="font-medium text-[var(--text-primary)]">Glissez-déposez un fichier .zip ici, ou cliquez pour parcourir</div>
                  <div className="text-xs text-[var(--text-muted)]">
                    Langages analysés : Python, JavaScript, TypeScript, Java · Limite max : {maxMb} Mo
                  </div>
                </div>
              )}
              <input ref={inputRef} type="file" accept=".zip" className="hidden" onChange={(e) => pick(e.target.files?.[0])} />
            </div>

            {stage !== "idle" && (
              <div className="space-y-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-4">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-[var(--text-primary)]">
                    {stage === "uploading" && "Envoi de l'archive vers le Backend…"}
                    {stage === "extracting" && "Extraction sécurisée et analyse statique en cours…"}
                    {stage === "done" && "Extraction et analyse terminées"}
                  </span>
                  <span className="tabular-nums text-[var(--text-muted)]">{progress} %</span>
                </div>
                <Progress value={progress} className={stage === "extracting" ? "animate-pulse-soft" : undefined} />
              </div>
            )}

            <ErrorAlert error={error} />

            {result && (
              <Alert tone="success" title={`Projet « ${result.name} » importé avec succès`}>
                <div className="mt-1 flex flex-wrap gap-2">
                  <Badge tone="blue">{result.file_count} fichier(s)</Badge>
                  {result.summary && (
                    <>
                      <Badge tone="violet">{result.summary.modules} module(s)</Badge>
                      <Badge tone="green">{result.summary.functions} fonction(s)</Badge>
                      <Badge tone="amber">{result.summary.endpoints} endpoint(s)</Badge>
                    </>
                  )}
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-3">
                  <Button size="sm" onClick={() => nav("/analysis")}>
                    Aller à l'analyse du code <ArrowRight />
                  </Button>
                  {autoRedirect && <span className="text-xs opacity-80">Redirection automatique vers l'analyse…</span>}
                </div>
              </Alert>
            )}
          </CardBody>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader title="Options d'importation" />
            <CardBody className="space-y-4">
              <Field label="Nom du projet" hint="Par défaut : nom de l'archive ZIP">
                <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="mon-projet-api" />
              </Field>
              <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                <input
                  type="checkbox"
                  className="accent-violet-500"
                  checked={autoAnalyze}
                  onChange={(e) => setAutoAnalyze(e.target.checked)}
                />
                Lancer l'analyse statique immédiatement
              </label>
              <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                <input
                  type="checkbox"
                  className="accent-violet-500"
                  checked={autoRedirect}
                  onChange={(e) => setAutoRedirect(e.target.checked)}
                />
                Rediriger vers l'analyse après importation
              </label>
              <Button className="w-full" disabled={!file || stage === "uploading" || stage === "extracting"} loading={stage === "uploading" || stage === "extracting"} onClick={upload}>
                <Upload /> Importer le projet
              </Button>
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Garanties de sécurité" icon={<ShieldCheck />} />
            <CardBody className="space-y-2 text-xs text-[var(--text-muted)]">
              <div className="flex items-start gap-2">
                <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-emerald-500" />
                <span>Protection anti Zip Slip, chemins absolus et liens symboliques.</span>
              </div>
              <div className="flex items-start gap-2">
                <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-emerald-500" />
                <span>Limites sur le nombre de fichiers ({settings.data?.static?.max_files_per_project ?? 5000}) et la taille ({maxMb} Mo).</span>
              </div>
              <div className="flex items-start gap-2">
                <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-emerald-500" />
                <span>Analyse 100 % statique : le code importé n'est jamais exécuté.</span>
              </div>
            </CardBody>
          </Card>
        </div>
      </div>
    </>
  );
}
