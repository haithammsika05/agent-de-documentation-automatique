import {
  Bot,
  BrainCircuit,
  CheckCircle2,
  FileCode2,
  FlaskConical,
  MessageSquarePlus,
  RefreshCw,
  Send,
  Server,
  Trash2,
  XCircle,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Empty, ErrorAlert, Spinner, Stat } from "@/components/ui/feedback";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Markdown, PageHeader, Table, Tabs, Td, Th, Tr } from "@/components/ui/misc";
import { api, type Analysis, type LlmStatus, type OllamaModel } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useProjects } from "@/lib/project-context";
import { useToast } from "@/lib/toast-context";
import { bytes, cn, formatDate, timeAgo } from "@/lib/utils";

interface SourceRef {
  name: string;
  path: string;
  lines?: string;
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: SourceRef[];
  durationMs?: number;
  createdAt: string;
}

interface Conversation {
  id: string;
  title: string;
  projectId: string | null;
  messages: ChatMessage[];
  updatedAt: string;
}

const CHAT_KEY = "docuagent.conversations.v1";

const SUGGESTIONS = [
  "Explique-moi ce projet.",
  "Explique l'architecture.",
  "Comment fonctionne ce module ?",
  "Où se trouve cette fonction ?",
  "Quels sont les endpoints disponibles ?",
  "Explique-moi ce fichier.",
];

const SAMPLE = `def apply_discount(price: float, percent: float = 10.0) -> float:
    if percent < 0 or percent > 100:
        raise ValueError("percent must be between 0 and 100")
    return round(price * (1 - percent / 100), 2)
`;

export default function Assistant() {
  const status = useApi<LlmStatus>("/api/llm/status");
  const models = useApi<OllamaModel[]>(status.data?.reachable ? "/api/llm/models" : null);
  const runs = useApi<{ id: number; model: string; task: string; duration_ms: number; success: boolean; error: string | null; created_at: string }[]>(
    "/api/llm/runs",
  );
  const [tab, setTab] = useState<"chat" | "ollama">("chat");

  const st = status.data;
  const names = (models.data ?? []).map((m) => m.name);

  return (
    <>
      <PageHeader
        icon={<Bot />}
        title="Assistant IA"
        description="Posez des questions sur le projet actif via Ollama (avec extraits réels de l'analyse statique) ou testez le modèle dans le playground."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Tabs
              value={tab}
              onChange={setTab}
              items={[
                { value: "chat", label: "Chatbot projet" },
                { value: "ollama", label: "Modèles Ollama & Playground" },
              ]}
            />
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                status.reload();
                models.reload();
                runs.reload();
              }}
            >
              <RefreshCw /> Actualiser
            </Button>
          </div>
        }
      />

      {status.loading && !st ? (
        <Spinner label="Vérification d'Ollama…" />
      ) : !st ? (
        <ErrorAlert error={status.error} />
      ) : (
        <div className="space-y-6">
          <div className="flex flex-wrap gap-2">
            <Badge tone={st.reachable ? "green" : "red"}>Ollama : {st.reachable ? `en ligne (v${st.server_version})` : "hors ligne"}</Badge>
            <Badge tone="violet">Modèle : {st.selected_model}</Badge>
          </div>

          {!st.reachable && (
            <Alert tone="warning" title="Ollama n'est pas joignable">
              {st.cli.installed
                ? "Démarrez Ollama (`ollama serve`) pour discuter avec le modèle local. L'analyse statique et la génération statique restent opérationnelles."
                : "Installez Ollama puis lancez `ollama serve`."}
            </Alert>
          )}

          {tab === "chat" ? (
            <ChatView status={st} modelNames={names} onSent={() => runs.reload()} />
          ) : (
            <OllamaPanel
              st={st}
              models={models.data ?? []}
              modelsLoading={models.loading}
              runs={runs.data ?? []}
              onSaved={() => status.reload()}
              onTested={() => runs.reload()}
            />
          )}
        </div>
      )}
    </>
  );
}

function loadChats(): Conversation[] {
  try {
    const raw = localStorage.getItem(CHAT_KEY);
    return raw ? (JSON.parse(raw) as Conversation[]) : [];
  } catch {
    return [];
  }
}

function ChatView({ status, modelNames, onSent }: { status: LlmStatus; modelNames: string[]; onSent: () => void }) {
  const { current } = useProjects();
  const toast = useToast();
  const analysis = useApi<Analysis>(current ? `/api/projects/${current.id}/analysis` : null);
  const [selectedFile, setSelectedFile] = useState<string>("");
  const fileRes = useApi<{ path: string; content: string }>(
    current && selectedFile ? `/api/projects/${current.id}/file?path=${encodeURIComponent(selectedFile)}` : null,
  );

  const [chats, setChats] = useState<Conversation[]>(loadChats);
  const [activeId, setActiveId] = useState<string>(() => loadChats()[0]?.id ?? "");
  const [input, setInput] = useState("");
  const [model, setModel] = useState(status.selected_model);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => setModel(status.selected_model), [status.selected_model]);
  useEffect(() => {
    localStorage.setItem(CHAT_KEY, JSON.stringify(chats.slice(0, 20)));
  }, [chats]);

  const activeChat = useMemo(() => chats.find((c) => c.id === activeId) ?? null, [chats, activeId]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [activeChat?.messages.length, busy]);

  const newChat = () => {
    const id = `chat_${Date.now()}`;
    const c: Conversation = {
      id,
      title: current ? `Discussion · ${current.name}` : "Nouvelle conversation",
      projectId: current?.id ?? null,
      messages: [],
      updatedAt: new Date().toISOString(),
    };
    setChats((prev) => [c, ...prev]);
    setActiveId(id);
    setErr(null);
  };

  const deleteChat = (id: string) => {
    setChats((prev) => prev.filter((c) => c.id !== id));
    if (activeId === id) setActiveId("");
  };

  const buildProjectContext = (): { contextText: string; sources: SourceRef[] } => {
    const sources: SourceRef[] = [];
    const lines: string[] = [];

    if (!current || !analysis.data) {
      return {
        contextText: "Aucun projet sélectionné ou analysé. Réponds de manière générale sans inventer de fichiers.",
        sources,
      };
    }

    const a = analysis.data;
    lines.push(`Projet: ${a.project_name}`);
    lines.push(`Langages: ${Object.entries(a.languages).map(([k, v]) => `${k} (${v})`).join(", ")}`);
    lines.push(
      `Résumé: ${a.summary.modules} modules, ${a.summary.functions} fonctions, ${a.summary.classes} classes, ${a.summary.endpoints} endpoints, couverture doc ${a.summary.doc_score}%`,
    );

    if (fileRes.data && selectedFile) {
      const mod = a.modules.find((m) => m.path === selectedFile);
      const codeLines = fileRes.data.content.split("\n");
      const excerpt = codeLines.slice(0, 120).join("\n");
      lines.push(`\n--- Fichier sélectionné (${selectedFile}, L1-L${Math.min(120, codeLines.length)}) ---\n${excerpt}`);
      sources.push({
        name: selectedFile.split("/").pop() ?? selectedFile,
        path: selectedFile,
        lines: `L1–L${Math.min(120, codeLines.length)}`,
      });
      if (mod) {
        lines.push(
          `Symboles dans ${selectedFile}: fonctions=[${mod.functions.map((f) => `${f.name} (L${f.start_line}-${f.end_line})`).join(", ")}], classes=[${mod.classes.map((c) => `${c.name} (L${c.start_line}-${c.end_line})`).join(", ")}]`,
        );
      }
    }

    lines.push("\n--- Modules détectés ---");
    for (const m of a.modules.slice(0, 20)) {
      const fns = m.functions.map((f) => `${f.name}(L${f.start_line}-${f.end_line})`).join(", ");
      const cls = m.classes.map((c) => `${c.name}(L${c.start_line}-${c.end_line})`).join(", ");
      lines.push(`- ${m.path} [${m.language}, ${m.lines} lignes] | fns: ${fns || "—"} | classes: ${cls || "—"}`);
      if (!selectedFile && sources.length < 6) {
        sources.push({ name: m.path.split("/").pop() ?? m.path, path: m.path, lines: `L1–L${m.lines}` });
      }
    }

    if (a.endpoints.length > 0) {
      lines.push("\n--- Endpoints REST ---");
      for (const ep of a.endpoints.slice(0, 25)) {
        lines.push(`- ${ep.method} ${ep.path} -> ${ep.handler} (${ep.file}:${ep.line})`);
      }
    }

    return { contextText: lines.join("\n"), sources };
  };

  const send = async (question?: string) => {
    const text = (question ?? input).trim();
    if (!text || busy) return;
    if (!status.reachable) {
      toast.error("Ollama hors ligne", "Démarrez Ollama pour poser une question.");
      return;
    }

    let chatId = activeId;
    if (!chatId || !chats.some((c) => c.id === chatId)) {
      chatId = `chat_${Date.now()}`;
      const created: Conversation = {
        id: chatId,
        title: text.slice(0, 38) + (text.length > 38 ? "…" : ""),
        projectId: current?.id ?? null,
        messages: [],
        updatedAt: new Date().toISOString(),
      };
      setChats((prev) => [created, ...prev]);
      setActiveId(chatId);
    }

    const userMsg: ChatMessage = {
      id: `u_${Date.now()}`,
      role: "user",
      content: text,
      createdAt: new Date().toISOString(),
    };

    setChats((prev) =>
      prev.map((c) =>
        c.id === chatId
          ? {
              ...c,
              title: c.messages.length === 0 ? text.slice(0, 40) + (text.length > 40 ? "…" : "") : c.title,
              messages: [...c.messages, userMsg],
              updatedAt: new Date().toISOString(),
            }
          : c,
      ),
    );
    if (!question) setInput("");
    setBusy(true);
    setErr(null);

    const { contextText, sources } = buildProjectContext();
    const recentHistory = (activeChat?.messages ?? [])
      .slice(-4)
      .map((m) => `${m.role === "user" ? "Utilisateur" : "Assistant"}: ${m.content}`)
      .join("\n");

    const prompt = [
      "Tu es l'assistant technique de DocuAgent AI. Réponds en français de façon claire et structurée.",
      "N'invente aucun fichier, fonction ou endpoint absent du contexte fourni ci-dessous.",
      recentHistory ? `Historique récent:\n${recentHistory}` : "",
      `Question de l'utilisateur: ${text}`,
    ]
      .filter(Boolean)
      .join("\n\n");

    try {
      const res = await api.post<{ text: string; duration_ms: number }>("/api/llm/test", {
        model,
        task: "free",
        language: "python",
        code: contextText,
        prompt,
        temperature: 0.2,
      });
      const botMsg: ChatMessage = {
        id: `a_${Date.now()}`,
        role: "assistant",
        content: res.text,
        sources,
        durationMs: res.duration_ms,
        createdAt: new Date().toISOString(),
      };
      setChats((prev) =>
        prev.map((c) => (c.id === chatId ? { ...c, messages: [...c.messages, botMsg], updatedAt: new Date().toISOString() } : c)),
      );
      onSent();
    } catch (e) {
      const msg = (e as Error).message;
      setErr(msg);
      toast.error("Erreur Ollama", msg);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-[270px_1fr]">
      {/* Historique des conversations */}
      <Card className="flex h-[70vh] flex-col overflow-hidden">
        <CardHeader
          title="Conversations"
          className="py-3"
          actions={
            <Button size="sm" onClick={newChat}>
              <MessageSquarePlus /> Nouvelle
            </Button>
          }
        />
        <div className="flex-1 space-y-1 overflow-auto p-2">
          {chats.length ? (
            chats.map((c) => (
              <div
                key={c.id}
                className={cn(
                  "group flex items-center gap-2 rounded-xl px-3 py-2 text-xs transition",
                  c.id === activeId ? "bg-violet-500/20 text-[var(--text-primary)]" : "text-[var(--text-muted)] hover:bg-[var(--bg-subtle)]",
                )}
              >
                <button type="button" className="min-w-0 flex-1 text-left" onClick={() => setActiveId(c.id)}>
                  <div className="truncate font-medium">{c.title}</div>
                  <div className="text-[10px] opacity-75">
                    {c.messages.length} msg · {timeAgo(c.updatedAt)}
                  </div>
                </button>
                <button
                  type="button"
                  className="opacity-0 transition group-hover:opacity-100 hover:text-rose-500"
                  onClick={() => deleteChat(c.id)}
                  title="Supprimer"
                >
                  <Trash2 className="size-3.5" />
                </button>
              </div>
            ))
          ) : (
            <Empty title="Aucune conversation">Posez une question ci-contre pour démarrer.</Empty>
          )}
        </div>
      </Card>

      {/* Fenêtre de chat */}
      <Card className="flex h-[70vh] min-w-0 flex-col overflow-hidden">
        <CardHeader
          title={current ? `Contexte : ${current.name}` : "Aucun projet sélectionné"}
          description="Chat connecté à Ollama (/api/llm/test) avec contexte extrait de l'analyse statique du projet"
          className="py-3"
          actions={
            <div className="flex flex-wrap gap-2">
              {analysis.data && (
                <Select className="h-8 w-48 text-xs" value={selectedFile} onChange={(e) => setSelectedFile(e.target.value)}>
                  <option value="">Contexte global du projet</option>
                  {analysis.data.modules.map((m) => (
                    <option key={m.path} value={m.path}>
                      Fichier : {m.path}
                    </option>
                  ))}
                </Select>
              )}
              <Select className="h-8 w-44 text-xs" value={model} onChange={(e) => setModel(e.target.value)}>
                {(modelNames.length ? modelNames : [status.selected_model]).map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </Select>
            </div>
          }
        />

        <div className="flex-1 space-y-4 overflow-auto p-4">
          {!activeChat || activeChat.messages.length === 0 ? (
            <div className="space-y-4 py-6 text-center">
              <div className="mx-auto flex size-12 items-center justify-center rounded-2xl bg-violet-500/15 text-violet-500">
                <Bot className="size-6" />
              </div>
              <div>
                <div className="font-medium text-[var(--text-primary)]">Comment puis-je vous aider sur ce projet ?</div>
                <div className="mt-1 text-xs text-[var(--text-muted)]">
                  Sélectionnez une suggestion ou posez votre question ci-dessous.
                </div>
              </div>
              <div className="mx-auto flex max-w-2xl flex-wrap justify-center gap-2">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => send(s)}
                    disabled={!status.reachable || busy}
                    className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] px-3 py-1.5 text-xs text-[var(--text-secondary)] transition hover:border-violet-400/50 hover:text-[var(--text-primary)] disabled:opacity-40"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            activeChat.messages.map((m) => (
              <div key={m.id} className={cn("flex", m.role === "user" ? "justify-end" : "justify-start")}>
                <div
                  className={cn(
                    "max-w-[85%] rounded-2xl px-4 py-3 text-sm",
                    m.role === "user"
                      ? "bg-gradient-to-r from-violet-600 to-indigo-600 text-white"
                      : "border border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[var(--text-primary)]",
                  )}
                >
                  {m.role === "user" ? <div className="whitespace-pre-wrap">{m.content}</div> : <Markdown>{m.content}</Markdown>}
                  {m.sources && m.sources.length > 0 && (
                    <div className="mt-3 border-t border-[var(--border-subtle)] pt-2">
                      <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                        Sources utilisées (analyse statique)
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {m.sources.map((src, idx) => (
                          <Badge key={idx} tone="blue" className="font-mono text-[10px]">
                            <FileCode2 className="size-3" /> {src.name} ({src.path}
                            {src.lines ? ` · ${src.lines}` : ""})
                          </Badge>
                        ))}
                      </div>
                    </div>
                  )}
                  {m.durationMs !== undefined && (
                    <div className="mt-1 text-right text-[10px] text-[var(--text-muted)]">{(m.durationMs / 1000).toFixed(1)} s</div>
                  )}
                </div>
              </div>
            ))
          )}
          {busy && <Spinner label="Génération de la réponse par Ollama en cours (sur CPU cela peut prendre 1–3 min)…" />}
          <ErrorAlert error={err} />
          <div ref={endRef} />
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            send();
          }}
          className="flex items-center gap-2 border-t border-[var(--border-subtle)] p-3"
        >
          <Input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={status.reachable ? "Posez une question sur le code, l'architecture ou les endpoints…" : "Ollama hors ligne…"}
            disabled={!status.reachable || busy}
          />
          <Button type="submit" loading={busy} disabled={!status.reachable || !input.trim()}>
            <Send /> Envoyer
          </Button>
        </form>
      </Card>
    </div>
  );
}

function OllamaPanel({
  st,
  models,
  modelsLoading,
  runs,
  onSaved,
  onTested,
}: {
  st: LlmStatus;
  models: OllamaModel[];
  modelsLoading: boolean;
  runs: { id: number; model: string; task: string; duration_ms: number; success: boolean; error: string | null; created_at: string }[];
  onSaved: () => void;
  onTested: () => void;
}) {
  const toast = useToast();
  const [sel, setSel] = useState({
    ollama_model: st.selected_model,
    generation_mode: st.generation_mode === "ollama" ? "ollama" : "static",
  });
  const [saving, setSaving] = useState(false);

  const [pgModel, setPgModel] = useState(st.selected_model);
  const [task, setTask] = useState<"function" | "free">("function");
  const [language, setLanguage] = useState("python");
  const [code, setCode] = useState(SAMPLE);
  const [prompt, setPrompt] = useState("Explique ce code et documente-le en Markdown.");
  const [testing, setTesting] = useState(false);
  const [fnRes, setFnRes] = useState<{
    markdown: string;
    static_markdown: string;
    rejected: string[];
    duration_ms: number;
    total_ms: number;
  } | null>(null);
  const [freeRes, setFreeRes] = useState<{ text: string; duration_ms: number; tokens_per_sec: number | null } | null>(null);
  const [pgErr, setPgErr] = useState<string | null>(null);

  const names = models.map((m) => m.name);

  const saveSelection = async () => {
    setSaving(true);
    try {
      await api.post("/api/llm/select", sel);
      toast.success("Configuration LLM enregistrée");
      onSaved();
    } catch (e) {
      toast.error("Erreur", (e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const runPlayground = async () => {
    setTesting(true);
    setPgErr(null);
    setFnRes(null);
    setFreeRes(null);
    try {
      const body = { model: pgModel, task, language, code, prompt: task === "free" ? prompt : null };
      if (task === "function") setFnRes(await api.post("/api/llm/test", body));
      else setFreeRes(await api.post("/api/llm/test", body));
      onTested();
    } catch (e) {
      setPgErr((e as Error).message);
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat label="Serveur" value={st.reachable ? "En ligne" : "Hors ligne"} hint={st.reachable ? `v${st.server_version} · ${st.latency_ms} ms` : st.url} icon={<Server />} accent={st.reachable ? "green" : "pink"} />
        <Stat label="CLI Ollama" value={st.cli.installed ? "Installé" : "Absent"} hint={st.cli.version ? `ollama ${st.cli.version}` : st.cli.path ?? "non trouvé"} accent="blue" />
        <Stat label="Modèles installés" value={st.model_count} accent="violet" />
        <Stat label="Mode par défaut" value={st.generation_mode} accent="amber" />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Modèles installés dans Ollama" icon={<BrainCircuit />} />
          {modelsLoading ? (
            <Spinner />
          ) : names.length ? (
            <Table>
              <thead>
                <tr>
                  <Th>Nom</Th>
                  <Th>Paramètres</Th>
                  <Th>Quant.</Th>
                  <Th>Taille</Th>
                  <Th>Modifié</Th>
                </tr>
              </thead>
              <tbody>
                {models.map((m) => (
                  <Tr key={m.name}>
                    <Td className="font-mono text-xs text-[var(--text-primary)]">{m.name}</Td>
                    <Td>{m.parameter_size ?? "—"}</Td>
                    <Td>{m.quantization ?? "—"}</Td>
                    <Td>{bytes(m.size_bytes)}</Td>
                    <Td className="text-xs">{timeAgo(m.modified_at)}</Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          ) : (
            <Empty title={st.reachable ? "Aucun modèle installé" : "Serveur hors ligne"} />
          )}
        </Card>

        <Card>
          <CardHeader title="Sélection rapide du modèle" />
          <CardBody className="space-y-4">
            <Field label="Modèle Ollama actif">
              <Input list="ollama-models-list" value={sel.ollama_model} onChange={(e) => setSel({ ...sel, ollama_model: e.target.value })} />
            </Field>
            <datalist id="ollama-models-list">
              {names.map((n) => (
                <option key={n} value={n} />
              ))}
            </datalist>
            <Field label="Mode par défaut">
              <Select value={sel.generation_mode} onChange={(e) => setSel({ ...sel, generation_mode: e.target.value })}>
                <option value="static">static — analyse statique uniquement</option>
                <option value="ollama">ollama — modèle local</option>
              </Select>
            </Field>
            <Button onClick={saveSelection} loading={saving}>
              Enregistrer la sélection
            </Button>
          </CardBody>
        </Card>
      </div>

      <Card>
        <CardHeader title="Playground de test (/api/llm/test)" icon={<FlaskConical />} description="Testez la documentation d'une fonction avec validation anti-hallucination ou un prompt libre." />
        <CardBody className="grid gap-6 lg:grid-cols-2">
          <div className="space-y-3">
            <div className="grid grid-cols-3 gap-2">
              <Field label="Modèle">
                <Input list="ollama-models-list" value={pgModel} onChange={(e) => setPgModel(e.target.value)} />
              </Field>
              <Field label="Tâche">
                <Select value={task} onChange={(e) => setTask(e.target.value as "function" | "free")}>
                  <option value="function">Documenter fonction</option>
                  <option value="free">Prompt libre</option>
                </Select>
              </Field>
              <Field label="Langage">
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
            <Textarea rows={10} value={code} onChange={(e) => setCode(e.target.value)} spellCheck={false} />
            <Button onClick={runPlayground} loading={testing} disabled={!st.reachable || !code.trim()}>
              <FlaskConical /> Tester sur {pgModel}
            </Button>
          </div>
          <div className="space-y-3">
            <ErrorAlert error={pgErr} />
            {testing && <Spinner label="Inférence Ollama en cours…" />}
            {fnRes && (
              <>
                <div className="flex flex-wrap gap-2 text-xs">
                  <Badge tone="green">JSON valide</Badge>
                  <Badge>{Math.round(fnRes.duration_ms)} ms</Badge>
                  {fnRes.rejected.length > 0 && <Badge tone="amber">{fnRes.rejected.length} élément(s) inventé(s) rejeté(s)</Badge>}
                </div>
                <div className="max-h-96 overflow-auto rounded-xl border border-[var(--border-subtle)] p-4">
                  <Markdown>{fnRes.markdown}</Markdown>
                </div>
              </>
            )}
            {freeRes && (
              <>
                <div className="flex gap-2 text-xs">
                  <Badge>{Math.round(freeRes.duration_ms)} ms</Badge>
                  {freeRes.tokens_per_sec && <Badge>{freeRes.tokens_per_sec} tok/s</Badge>}
                </div>
                <div className="max-h-96 overflow-auto rounded-xl border border-[var(--border-subtle)] p-4">
                  <Markdown>{freeRes.text}</Markdown>
                </div>
              </>
            )}
            {!fnRes && !freeRes && !testing && !pgErr && <Empty title="Aucun résultat" />}
          </div>
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Appels LLM récents" />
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
    </div>
  );
}
