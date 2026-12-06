import { CheckCircle2, Eye, EyeOff, FileArchive, FolderKanban, RefreshCw, Trash2, Upload } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Empty, ErrorAlert, Progress } from "@/components/ui/feedback";
import { Field, Input } from "@/components/ui/input";
import { PageHeader, Table, Td, Th, Tr } from "@/components/ui/misc";
import { api, type Project } from "@/lib/api";
import { useProjects } from "@/lib/project-context";
import { cn, formatDate } from "@/lib/utils";

export default function Projects() {
  const { projects, refresh, select, current, error: listError } = useProjects();
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<Project | null>(null);
  const [drag, setDrag] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const nav = useNavigate();

  const pick = (f?: File | null) => {
    setDone(null);
    setError(null);
    if (!f) return;
    if (!f.name.toLowerCase().endsWith(".zip")) {
      setError("Only .zip archives are accepted.");
      return;
    }
    setFile(f);
    if (!name) setName(f.name.replace(/\.zip$/i, ""));
  };

  const upload = async () => {
    if (!file) return;
    setBusy("upload");
    setError(null);
    const form = new FormData();
    form.append("file", file);
    if (name.trim()) form.append("name", name.trim());
    form.append("analyze", "true");
    try {
      const p = await api.upload<Project>("/api/projects/upload", form);
      setDone(p);
      setFile(null);
      setName("");
      await refresh();
      select(p.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const act = async (id: string, what: "analyze" | "delete" | "watch") => {
    setBusy(`${what}:${id}`);
    setError(null);
    try {
      if (what === "analyze") await api.post(`/api/projects/${id}/analyze`);
      if (what === "delete") {
        if (!confirm("Delete this project, its analyses and generated documentation? The original archive is not kept.")) return;
        await api.del(`/api/projects/${id}`);
      }
      if (what === "watch") {
        const p = projects.find((x) => x.id === id);
        await api.post(`/api/projects/${id}/watch/${p?.watching ? "stop" : "start"}`);
      }
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDrag(false);
    pick(e.dataTransfer.files?.[0]);
  };

  return (
    <>
      <PageHeader
        icon={<FolderKanban />}
        title="Projects"
        description="Import a code base as a ZIP archive. It is extracted safely (no path traversal, no symlinks, size limits) and only parsed — never executed."
      />
      <Card>
        <CardHeader title="Import a ZIP archive" icon={<Upload />} />
        <CardBody className="grid gap-5 md:grid-cols-[1fr_320px]">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDrag(true);
            }}
            onDragLeave={() => setDrag(false)}
            onDrop={onDrop}
            onClick={() => inputRef.current?.click()}
            className={cn(
              "flex cursor-pointer flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed px-6 py-10 text-center transition",
              drag ? "border-violet-400 bg-violet-500/10" : "border-white/10 hover:border-violet-400/50 hover:bg-white/[0.02]",
            )}
          >
            <div className="rounded-2xl bg-violet-500/15 p-4 text-violet-300">
              <FileArchive className="size-8" />
            </div>
            {file ? (
              <div>
                <div className="font-medium text-white">{file.name}</div>
                <div className="text-xs text-slate-400">{(file.size / 1024 / 1024).toFixed(2)} MB</div>
              </div>
            ) : (
              <div>
                <div className="font-medium text-white">Drop a .zip here or click to browse</div>
                <div className="text-xs text-slate-400">Python, JavaScript, TypeScript and Java are analysed</div>
              </div>
            )}
            <input ref={inputRef} type="file" accept=".zip" className="hidden" onChange={(e) => pick(e.target.files?.[0])} />
          </div>
          <div className="space-y-4">
            <Field label="Project name" hint="Defaults to the archive name">
              <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="my-api" />
            </Field>
            <Button className="w-full" disabled={!file} loading={busy === "upload"} onClick={upload}>
              <Upload /> Import and analyse
            </Button>
            {busy === "upload" && <Progress value={60} className="animate-pulse-soft" />}
            {done && (
              <Alert tone="success" title={`${done.name} imported`}>
                {done.summary?.source_files ?? 0} source files, {done.summary?.functions ?? 0} functions, {done.summary?.endpoints ?? 0} endpoints.{" "}
                <button className="underline" onClick={() => nav("/analysis")}>
                  Open the analysis →
                </button>
              </Alert>
            )}
            <ErrorAlert error={error} />
          </div>
        </CardBody>
      </Card>

      <Card className="mt-6">
        <CardHeader title="Imported projects" description={`${projects.length} project(s)`} icon={<FolderKanban />} />
        <ErrorAlert error={listError} />
        {projects.length ? (
          <Table>
            <thead>
              <tr>
                <Th>Name</Th>
                <Th>Status</Th>
                <Th>Languages</Th>
                <Th className="text-right">Files</Th>
                <Th className="text-right">Functions</Th>
                <Th className="text-right">Endpoints</Th>
                <Th className="text-right">Doc %</Th>
                <Th>Imported</Th>
                <Th className="text-right">Actions</Th>
              </tr>
            </thead>
            <tbody>
              {projects.map((p) => (
                <Tr key={p.id} className={cn(current?.id === p.id && "bg-violet-500/[0.06]")}>
                  <Td>
                    <button className="flex items-center gap-2 font-medium text-white hover:text-violet-200" onClick={() => select(p.id)}>
                      {current?.id === p.id && <CheckCircle2 className="size-4 text-violet-300" />}
                      {p.name}
                    </button>
                  </Td>
                  <Td>
                    <div className="flex gap-1">
                      <Badge tone={p.status === "documented" ? "green" : p.status === "analyzed" ? "blue" : "default"}>{p.status}</Badge>
                      {p.watching && <Badge tone="violet">watching</Badge>}
                    </div>
                  </Td>
                  <Td>
                    <div className="flex flex-wrap gap-1">
                      {Object.entries(p.languages ?? {}).map(([l, n]) => (
                        <Badge key={l}>
                          {l} {n}
                        </Badge>
                      ))}
                    </div>
                  </Td>
                  <Td className="text-right tabular-nums">{p.file_count}</Td>
                  <Td className="text-right tabular-nums">{p.summary?.functions ?? "—"}</Td>
                  <Td className="text-right tabular-nums">{p.summary?.endpoints ?? "—"}</Td>
                  <Td className="text-right tabular-nums">{p.summary?.doc_score ?? "—"}</Td>
                  <Td className="text-xs text-slate-400">{formatDate(p.created_at)}</Td>
                  <Td>
                    <div className="flex justify-end gap-1">
                      <Button size="sm" variant="ghost" title="Re-analyse" loading={busy === `analyze:${p.id}`} onClick={() => act(p.id, "analyze")}>
                        <RefreshCw />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        title={p.watching ? "Stop watching" : "Watch for changes"}
                        loading={busy === `watch:${p.id}`}
                        onClick={() => act(p.id, "watch")}
                      >
                        {p.watching ? <EyeOff /> : <Eye />}
                      </Button>
                      <Button size="sm" variant="ghost" title="Delete" loading={busy === `delete:${p.id}`} onClick={() => act(p.id, "delete")}>
                        <Trash2 className="text-rose-300" />
                      </Button>
                    </div>
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        ) : (
          <Empty icon={<FolderKanban />} title="No project imported yet">
            Use the form above to import your first code base.
          </Empty>
        )}
      </Card>
    </>
  );
}
