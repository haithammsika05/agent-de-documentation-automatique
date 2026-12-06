import { Background, Controls, MarkerType, MiniMap, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Copy, Network } from "lucide-react";
import { useMemo, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Empty, ErrorAlert, Spinner } from "@/components/ui/feedback";
import { CodeBlock, Markdown, PageHeader, RequireProject, Tabs } from "@/components/ui/misc";
import { useApi } from "@/lib/hooks";
import { CHART_COLORS } from "@/lib/utils";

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
        title="Architecture"
        description="Modules grouped into layers (heuristic classification from folder and file names) and the internal import graph. Click a node to highlight its dependencies."
      />
      <RequireProject>{(id) => <ArchView key={id} projectId={id} />}</RequireProject>
    </>
  );
}

function ArchView({ projectId }: { projectId: string }) {
  const { data, error, loading } = useApi<Arch>(`/api/projects/${projectId}/architecture`);
  const [tab, setTab] = useState<"graph" | "explanation" | "mermaid">("graph");
  const [focus, setFocus] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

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
            <div className="truncate font-mono text-[11px] font-semibold text-white">{n.label}</div>
            <div className="truncate text-[9px] text-slate-400">{n.path}</div>
            <div className="mt-1 flex gap-2 text-[9px] text-slate-300">
              <span>ƒ {n.functions}</span>
              <span>◇ {n.classes}</span>
              {n.endpoints > 0 && <span className="text-sky-300">⇄ {n.endpoints}</span>}
            </div>
          </div>
        ),
      },
      style: {
        width: 220,
        background: "rgba(10,16,36,0.92)",
        border: `1px solid ${layerColor[n.layer]}${focus && !related.has(n.id) ? "33" : "aa"}`,
        borderLeft: `4px solid ${layerColor[n.layer]}`,
        borderRadius: 12,
        padding: 8,
        opacity: focus && !related.has(n.id) ? 0.3 : 1,
        color: "#e2e8f0",
      },
    }));
    const edges: Edge[] = data.edges.map((e) => {
      const hot = focus && (e.source === focus || e.target === focus);
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        animated: !!hot,
        markerEnd: { type: MarkerType.ArrowClosed, color: hot ? "#a78bfa" : "#475569" },
        style: { stroke: hot ? "#a78bfa" : "#334155", strokeWidth: hot ? 2 : 1, opacity: focus && !hot ? 0.15 : 1 },
      };
    });
    return { nodes, edges };
  }, [data, focus, layerColor]);

  if (loading) return <Spinner />;
  if (error) return <ErrorAlert error={error} />;
  if (!data) return null;
  if (!data.nodes.length)
    return (
      <Card>
        <Empty icon={<Network />} title="No source module" />
      </Card>
    );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs
          value={tab}
          onChange={setTab}
          items={[
            { value: "graph", label: "Dependency graph" },
            { value: "explanation", label: "Explanation" },
            { value: "mermaid", label: "Mermaid" },
          ]}
        />
        <div className="flex flex-wrap gap-2">
          {Object.entries(data.layers).map(([l, mods]) => (
            <span key={l} className="flex items-center gap-1.5 text-xs text-slate-300">
              <span className="size-2.5 rounded-sm" style={{ background: layerColor[l] }} />
              {l} ({mods.length})
            </span>
          ))}
        </div>
      </div>

      {tab === "graph" && (
        <div className="grid gap-6 xl:grid-cols-[1fr_300px]">
          <Card className="h-[640px] overflow-hidden">
            <ReactFlow
              nodes={nodes}
              edges={edges}
              fitView
              minZoom={0.1}
              onNodeClick={(_, n) => setFocus(focus === n.id ? null : n.id)}
              onPaneClick={() => setFocus(null)}
              colorMode="dark"
            >
              <Background color="#1e293b" gap={24} />
              <Controls />
              <MiniMap pannable zoomable nodeColor={(n) => layerColor[data.nodes.find((x) => x.id === n.id)?.layer ?? ""] ?? "#64748b"} maskColor="rgba(5,8,22,0.7)" />
            </ReactFlow>
          </Card>
          <div className="space-y-6">
            <Card>
              <CardHeader title="Layer flows" />
              <CardBody className="space-y-1.5 text-xs">
                {data.layer_flows.length ? (
                  data.layer_flows.map((f, i) => (
                    <div key={i} className="flex items-center justify-between gap-2">
                      <span className="text-slate-300">
                        {f.from} → {f.to}
                      </span>
                      <Badge>{f.count}</Badge>
                    </div>
                  ))
                ) : (
                  <div className="text-slate-500">No import between layers.</div>
                )}
              </CardBody>
            </Card>
            <Card>
              <CardHeader title="Entry points & hubs" />
              <CardBody className="space-y-3 text-xs">
                <div>
                  <div className="mb-1 text-slate-400">Entry points</div>
                  {data.entry_points.length ? data.entry_points.map((e) => <div key={e} className="font-mono text-violet-200">{e}</div>) : <div className="text-slate-500">None found</div>}
                </div>
                <div>
                  <div className="mb-1 text-slate-400">Most imported modules</div>
                  {data.hubs.map((h) => (
                    <button key={h} className="block font-mono text-sky-200 hover:underline" onClick={() => setFocus(h)}>
                      {h}
                    </button>
                  ))}
                </div>
              </CardBody>
            </Card>
          </div>
        </div>
      )}
      {tab === "explanation" && (
        <Card>
          <CardBody>
            <Markdown>{data.explanation}</Markdown>
          </CardBody>
        </Card>
      )}
      {tab === "mermaid" && (
        <Card>
          <CardHeader
            title="Mermaid diagram source"
            description="Paste into any Mermaid renderer (GitHub Markdown supports it natively)."
            actions={
              <Button
                size="sm"
                variant="secondary"
                onClick={async () => {
                  await navigator.clipboard.writeText(data.mermaid);
                  setCopied(true);
                  setTimeout(() => setCopied(false), 1500);
                }}
              >
                <Copy /> {copied ? "Copied" : "Copy"}
              </Button>
            }
          />
          <CardBody>
            <CodeBlock code={data.mermaid} maxHeight="50rem" />
          </CardBody>
        </Card>
      )}
    </div>
  );
}
