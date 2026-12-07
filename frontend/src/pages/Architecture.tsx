import { Background, Controls, MarkerType, MiniMap, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Copy, Download, Network, RefreshCw, RotateCcw, Sparkles, ZoomIn, ZoomOut } from "lucide-react";
import mermaid from "mermaid";
import { useEffect, useId, useMemo, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Empty, ErrorAlert, Spinner } from "@/components/ui/feedback";
import { CodeBlock, Markdown, PageHeader, RequireProject, Tabs } from "@/components/ui/misc";
import { api, type LlmStatus } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useTheme } from "@/lib/theme-context";
import { useToast } from "@/lib/toast-context";
import { CHART_COLORS, downloadBlob } from "@/lib/utils";

interface ArchNode {
  id: string;
  label: string;
  path: string;
  layer: string;
  language: string;
  functions: number;
  classes: number;
  endpoints: number;
  position: { x: number; y: number };
}

interface Arch {
  layers: Record<string, string[]>;
  nodes: ArchNode[];
  edges: { id: string; source: string; target: string }[];
  layer_flows: { from: string; to: string; count: number }[];
  entry_points: string[];
  hubs: string[];
  mermaid: string;
  explanation: string;
}

export default function Architecture() {
  return (
    <>
      <PageHeader
        icon={<Network />}
        title="Architecture du projet"
        description="Couches logicielles, modules principaux, flux d'appels et diagramme Mermaid interactif générés à partir de l'analyse statique."
      />
      <RequireProject>{(id) => <ArchView key={id} projectId={id} />}</RequireProject>
    </>
  );
}

function ArchView({ projectId }: { projectId: string }) {
  const { theme } = useTheme();
  const toast = useToast();
  const { data, error, loading, reload } = useApi<Arch>(`/api/projects/${projectId}/architecture`);
  const llmStatus = useApi<LlmStatus>("/api/llm/status");
  const [tab, setTab] = useState<"mermaid" | "graph" | "explanation">("mermaid");
  const [focus, setFocus] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [svgOutput, setSvgOutput] = useState<string>("");
  const [aiText, setAiText] = useState<string | null>(null);
  const [aiError, setAiError] = useState<string | null>(null);

  const layerColor = useMemo(() => {
    const m: Record<string, string> = {};
    Object.keys(data?.layers ?? {}).forEach((l, i) => (m[l] = CHART_COLORS[i % CHART_COLORS.length]));
    return m;
  }, [data]);

  const { nodes, edges } = useMemo(() => {
    if (!data) return { nodes: [] as Node[], edges: [] as Edge[] };
    const related = new Set<string>();
    if (focus) {
      related.add(focus);
      data.edges.forEach((e) => {
        if (e.source === focus) related.add(e.target);
        if (e.target === focus) related.add(e.source);
      });
    }
    const nodes: Node[] = data.nodes.map((n) => ({
      id: n.id,
      position: n.position,
      data: {
        label: (
          <div className="text-left">
            <div className="truncate font-mono text-[11px] font-semibold text-[var(--text-primary)]">{n.label}</div>
            <div className="truncate text-[9px] text-[var(--text-muted)]">{n.path}</div>
            <div className="mt-1 flex gap-2 text-[9px] text-[var(--text-secondary)]">
              <span>ƒ {n.functions}</span>
              <span>◇ {n.classes}</span>
              {n.endpoints > 0 && <span className="text-sky-500 dark:text-sky-300">⇄ {n.endpoints}</span>}
            </div>
          </div>
        ),
      },
      style: {
        width: 220,
        background: theme === "dark" ? "rgba(10,16,36,0.92)" : "#ffffff",
        border: `1px solid ${layerColor[n.layer]}${focus && !related.has(n.id) ? "33" : "aa"}`,
        borderLeft: `4px solid ${layerColor[n.layer]}`,
        borderRadius: 12,
        padding: 8,
        opacity: focus && !related.has(n.id) ? 0.3 : 1,
      },
    }));
    const edges: Edge[] = data.edges.map((e) => {
      const hot = focus && (e.source === focus || e.target === focus);
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        animated: !!hot,
        markerEnd: { type: MarkerType.ArrowClosed, color: hot ? "#8b5cf6" : "#64748b" },
        style: { stroke: hot ? "#8b5cf6" : theme === "dark" ? "#334155" : "#cbd5e1", strokeWidth: hot ? 2 : 1, opacity: focus && !hot ? 0.15 : 1 },
      };
    });
    return { nodes, edges };
  }, [data, focus, layerColor, theme]);

  const generateArchDoc = async () => {
    setBusy("generate");
    try {
      await api.post(`/api/projects/${projectId}/docs/generate`, { mode: "static" });
      await reload();
      toast.success("Architecture générée", "Le document ARCHITECTURE.md a été mis à jour.");
    } catch (e) {
      toast.error("Erreur de génération", (e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const refreshArch = async () => {
    setBusy("refresh");
    try {
      await reload();
      toast.info("Architecture actualisée");
    } finally {
      setBusy(null);
    }
  };

  const exportDiagram = () => {
    if (svgOutput) {
      downloadBlob(new Blob([svgOutput], { type: "image/svg+xml" }), "architecture-diagram.svg");
      toast.success("Diagramme exporté (SVG)");
    } else if (data?.mermaid) {
      downloadBlob(new Blob([data.mermaid], { type: "text/plain" }), "architecture.mmd");
      toast.success("Source Mermaid exportée (.mmd)");
    }
  };

  const generateAiSummary = async () => {
    if (!data || !llmStatus.data) return;
    setBusy("ai");
    setAiError(null);
    const context = [
      `Couches: ${Object.entries(data.layers).map(([k, v]) => `${k} (${v.length} modules)`).join(", ")}`,
      `Points d'entrée: ${data.entry_points.join(", ") || "aucun"}`,
      `Modules pivots: ${data.hubs.join(", ") || "aucun"}`,
      `Flux entre couches: ${data.layer_flows.map((f) => `${f.from} -> ${f.to} (${f.count})`).join("; ") || "aucun"}`,
      `Explication statique:\n${data.explanation}`,
    ].join("\n");
    try {
      const res = await api.post<{ text: string }>("/api/llm/test", {
        model: llmStatus.data.selected_model,
        task: "free",
        language: "python",
        code: context,
        prompt: "En français, explique clairement l'architecture de ce projet logiciel (rôle des couches, modules principaux et flux de communication) sans inventer aucun fichier.",
      });
      setAiText(res.text);
      toast.success("Explication IA générée");
    } catch (e) {
      setAiError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  if (loading && !data) return <Spinner label="Chargement de l'architecture…" />;
  if (error) return <ErrorAlert error={error} />;
  if (!data) return null;
  if (!data.nodes.length)
    return (
      <Card>
        <Empty icon={<Network />} title="Aucun module source détecté" />
      </Card>
    );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs
          value={tab}
          onChange={setTab}
          items={[
            { value: "mermaid", label: "Diagramme Mermaid" },
            { value: "graph", label: "Graphe interactif (React Flow)" },
            { value: "explanation", label: "Explication & Couches" },
          ]}
        />
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" onClick={refreshArch} loading={busy === "refresh"}>
            <RefreshCw /> Actualiser
          </Button>
          <Button size="sm" variant="secondary" onClick={exportDiagram}>
            <Download /> Exporter le diagramme
          </Button>
          <Button size="sm" onClick={generateArchDoc} loading={busy === "generate"}>
            <Sparkles /> Générer l'architecture
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap gap-3">
        {Object.entries(data.layers).map(([l, mods]) => (
          <div key={l} className="flex items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-subtle)] px-3 py-1 text-xs text-[var(--text-secondary)]">
            <span className="size-2.5 rounded-sm" style={{ background: layerColor[l] }} />
            <span className="font-medium">{l}</span>
            <span className="text-[var(--text-muted)]">({mods.length})</span>
          </div>
        ))}
      </div>

      {tab === "mermaid" && (
        <div className="grid gap-6 xl:grid-cols-[1fr_320px]">
          <MermaidCard code={data.mermaid} theme={theme} onSvg={setSvgOutput} />
          <SideSummary data={data} onFocus={(id) => { setFocus(id); setTab("graph"); }} />
        </div>
      )}

      {tab === "graph" && (
        <div className="grid gap-6 xl:grid-cols-[1fr_320px]">
          <Card className="h-[620px] overflow-hidden">
            <ReactFlow
              nodes={nodes}
              edges={edges}
              fitView
              minZoom={0.1}
              onNodeClick={(_, n) => setFocus(focus === n.id ? null : n.id)}
              onPaneClick={() => setFocus(null)}
              colorMode={theme}
            >
              <Background color={theme === "dark" ? "#1e293b" : "#cbd5e1"} gap={24} />
              <Controls />
              <MiniMap
                pannable
                zoomable
                nodeColor={(n) => layerColor[data.nodes.find((x) => x.id === n.id)?.layer ?? ""] ?? "#64748b"}
                maskColor={theme === "dark" ? "rgba(5,8,22,0.7)" : "rgba(241,245,249,0.7)"}
              />
            </ReactFlow>
          </Card>
          <SideSummary data={data} onFocus={setFocus} />
        </div>
      )}

      {tab === "explanation" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader title="Architecture détectée (analyse statique)" />
            <CardBody>
              <Markdown>{data.explanation}</Markdown>
            </CardBody>
          </Card>
          <Card>
            <CardHeader
              title="Explication textuelle par IA (Ollama)"
              description={
                llmStatus.data?.reachable
                  ? `Modèle : ${llmStatus.data.selected_model}`
                  : "Ollama hors ligne — démarrez Ollama pour générer une synthèse textuelle."
              }
              actions={
                <Button size="sm" onClick={generateAiSummary} loading={busy === "ai"} disabled={!llmStatus.data?.reachable}>
                  <Sparkles /> Générer avec l'IA
                </Button>
              }
            />
            <CardBody className="space-y-3">
              <ErrorAlert error={aiError} />
              {aiText ? (
                <Markdown>{aiText}</Markdown>
              ) : (
                <Alert tone="info">
                  Cliquez sur « Générer avec l'IA » pour obtenir une synthèse narrative basée uniquement sur les couches et modules détectés.
                </Alert>
              )}
            </CardBody>
          </Card>
        </div>
      )}
    </div>
  );
}

function MermaidCard({ code, theme, onSvg }: { code: string; theme: "dark" | "light"; onSvg: (svg: string) => void }) {
  const uid = useId().replace(/:/g, "");
  const [svg, setSvg] = useState<string>("");
  const [err, setErr] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1);
  const [showCode, setShowCode] = useState(false);
  const toast = useToast();

  useEffect(() => {
    let active = true;
    mermaid.initialize({
      startOnLoad: false,
      theme: theme === "dark" ? "dark" : "default",
      securityLevel: "strict",
    });
    mermaid
      .render(`arch_${uid}_${Date.now()}`, code)
      .then((res) => {
        if (!active) return;
        setSvg(res.svg);
        setErr(null);
        onSvg(res.svg);
      })
      .catch((e) => {
        if (!active) return;
        setErr((e as Error).message);
      });
    return () => {
      active = false;
    };
  }, [code, theme, uid, onSvg]);

  return (
    <Card>
      <CardHeader
        title="Diagramme global Mermaid.js"
        description="Zoomez ou exportez le diagramme vectoriel (SVG)"
        actions={
          <>
            <Button size="sm" variant="secondary" onClick={() => setZoom((z) => Math.max(0.4, +(z - 0.15).toFixed(2)))} title="Dézoomer">
              <ZoomOut />
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setZoom(1)} title="Réinitialiser le zoom">
              <RotateCcw />
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setZoom((z) => Math.min(2.5, +(z + 0.15).toFixed(2)))} title="Zoomer">
              <ZoomIn />
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setShowCode(!showCode)}>
              {showCode ? "Voir diagramme" : "Source .mmd"}
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={async () => {
                await navigator.clipboard.writeText(code);
                toast.success("Source Mermaid copiée");
              }}
            >
              <Copy />
            </Button>
          </>
        }
      />
      <CardBody>
        {err && <Alert tone="warning" className="mb-3">Rendu Mermaid impossible ({err}). Code source affiché ci-dessous.</Alert>}
        {showCode || err ? (
          <CodeBlock code={code} maxHeight="44rem" />
        ) : svg ? (
          <div className="max-h-[580px] overflow-auto rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-code)] p-4">
            <div style={{ transform: `scale(${zoom})`, transformOrigin: "top left", transition: "transform 0.15s ease" }} dangerouslySetInnerHTML={{ __html: svg }} />
          </div>
        ) : (
          <Spinner label="Rendu du diagramme Mermaid…" />
        )}
      </CardBody>
    </Card>
  );
}

function SideSummary({ data, onFocus }: { data: Arch; onFocus: (id: string) => void }) {
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader title="Flux de communication" description="Imports entre couches détectées" />
        <CardBody className="space-y-2 text-xs">
          {data.layer_flows.length ? (
            data.layer_flows.map((f, i) => (
              <div key={i} className="flex items-center justify-between gap-2 rounded-lg bg-[var(--bg-subtle)] px-2.5 py-1.5">
                <span className="text-[var(--text-secondary)]">
                  {f.from} → {f.to}
                </span>
                <Badge>{f.count}</Badge>
              </div>
            ))
          ) : (
            <div className="text-[var(--text-muted)]">Aucun import inter-couches détecté.</div>
          )}
        </CardBody>
      </Card>
      <Card>
        <CardHeader title="Points d'entrée & modules pivots" />
        <CardBody className="space-y-3 text-xs">
          <div>
            <div className="mb-1 text-[var(--text-muted)]">Points d'entrée</div>
            {data.entry_points.length ? (
              data.entry_points.map((e) => (
                <div key={e} className="font-mono text-violet-600 dark:text-violet-300">
                  {e}
                </div>
              ))
            ) : (
              <div className="text-[var(--text-muted)]">Aucun détecté</div>
            )}
          </div>
          <div>
            <div className="mb-1 text-[var(--text-muted)]">Modules les plus importés</div>
            {data.hubs.length ? (
              data.hubs.map((h) => (
                <button key={h} type="button" className="block font-mono text-sky-600 hover:underline dark:text-sky-300" onClick={() => onFocus(h)}>
                  {h}
                </button>
              ))
            ) : (
              <div className="text-[var(--text-muted)]">Aucun</div>
            )}
          </div>
        </CardBody>
      </Card>
    </div>
  );
}
