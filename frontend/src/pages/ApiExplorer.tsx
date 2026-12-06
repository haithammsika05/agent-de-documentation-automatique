import { Download, FileJson, Search, Webhook } from "lucide-react";
import { useMemo, useState } from "react";
import { Badge, METHOD_TONE } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Empty, ErrorAlert, Spinner } from "@/components/ui/feedback";
import { Input, Select } from "@/components/ui/input";
import { CodeBlock, PageHeader, RequireProject, Table, Tabs, Td, Th, Tr } from "@/components/ui/misc";
import type { Endpoint } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { cn, downloadBlob } from "@/lib/utils";

interface OpenApiResponse {
  spec: Record<string, unknown>;
  warnings: string[];
  valid: boolean;
  errors: string[];
}

export default function ApiExplorer() {
  return (
    <>
      <PageHeader
        icon={<Webhook />}
        title="API Explorer"
        description="REST endpoints detected statically (FastAPI, Flask, Django REST, Express, Spring Boot) and the generated OpenAPI 3 specification. Imported code is never run, so requests cannot be sent to it."
      />
      <RequireProject>{(id) => <Explorer key={id} projectId={id} />}</RequireProject>
    </>
  );
}

function toYaml(v: unknown, indent = 0): string {
  const pad = "  ".repeat(indent);
  if (Array.isArray(v)) return v.length ? v.map((x) => `${pad}- ${toYaml(x, indent + 1).trimStart()}`).join("\n") : `${pad}[]`;
  if (v && typeof v === "object") {
    const entries = Object.entries(v as Record<string, unknown>);
    if (!entries.length) return `${pad}{}`;
    return entries
      .map(([k, x]) => (x && typeof x === "object" && Object.keys(x).length ? `${pad}${JSON.stringify(k)}:\n${toYaml(x, indent + 1)}` : `${pad}${JSON.stringify(k)}: ${toYaml(x, 0).trim()}`))
      .join("\n");
  }
  return pad + JSON.stringify(v);
}

function Explorer({ projectId }: { projectId: string }) {
  const eps = useApi<Endpoint[]>(`/api/projects/${projectId}/endpoints`);
  const oas = useApi<OpenApiResponse>(`/api/projects/${projectId}/openapi`);
  const [tab, setTab] = useState<"endpoints" | "openapi">("endpoints");
  const [q, setQ] = useState("");
  const [method, setMethod] = useState("");
  const [selected, setSelected] = useState<number | null>(null);

  const rows = useMemo(
    () =>
      (eps.data ?? []).filter(
        (e) => (!method || e.method === method) && (!q || `${e.path} ${e.handler} ${e.file}`.toLowerCase().includes(q.toLowerCase())),
      ),
    [eps.data, q, method],
  );
  if (eps.loading) return <Spinner />;
  if (eps.error) return <ErrorAlert error={eps.error} />;
  const all = eps.data ?? [];
  const sel = selected !== null ? rows[selected] : null;
  const frameworks = [...new Set(all.map((e) => e.framework))];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs
          value={tab}
          onChange={setTab}
          items={[
            { value: "endpoints", label: "Endpoints", count: all.length },
            { value: "openapi", label: "OpenAPI specification" },
          ]}
        />
        <div className="flex flex-wrap gap-2">
          {frameworks.map((f) => (
            <Badge key={f} tone="violet">
              {f}
            </Badge>
          ))}
        </div>
      </div>

      {tab === "endpoints" &&
        (all.length === 0 ? (
          <Card>
            <Empty icon={<Webhook />} title="No REST endpoint detected">
              Supported: FastAPI, Flask, Django REST Framework, Express (JS/TS) and Spring Boot.
            </Empty>
          </Card>
        ) : (
          <div className="grid gap-6 xl:grid-cols-[1fr_420px]">
            <Card className="min-w-0">
              <div className="flex flex-wrap gap-2 border-b border-white/[0.05] p-3">
                <div className="relative flex-1">
                  <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-500" />
                  <Input className="pl-9" placeholder="Search path, handler, file…" value={q} onChange={(e) => setQ(e.target.value)} />
                </div>
                <Select className="w-32" value={method} onChange={(e) => setMethod(e.target.value)}>
                  <option value="">All methods</option>
                  {["GET", "POST", "PUT", "PATCH", "DELETE", "ANY"].map((m) => (
                    <option key={m}>{m}</option>
                  ))}
                </Select>
              </div>
              <Table>
                <thead>
                  <tr>
                    <Th>Method</Th>
                    <Th>Path</Th>
                    <Th>Handler</Th>
                    <Th>Responses</Th>
                    <Th>Source</Th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((e, i) => (
                    <Tr key={i} className={cn("cursor-pointer", selected === i && "bg-violet-500/10")} onClick={() => setSelected(i)}>
                      <Td>
                        <Badge tone={METHOD_TONE[e.method] ?? "default"}>{e.method}</Badge>
                      </Td>
                      <Td className="font-mono text-xs text-slate-100">{e.path}</Td>
                      <Td className="font-mono text-xs">{e.handler}</Td>
                      <Td>
                        <div className="flex flex-wrap gap-1">
                          {e.responses.map((r) => (
                            <Badge key={r.status} tone={r.status.startsWith("2") ? "green" : r.status.startsWith("4") ? "amber" : "red"}>
                              {r.status}
                            </Badge>
                          ))}
                        </div>
                      </Td>
                      <Td className="font-mono text-[11px] text-slate-500">
                        {e.file}:{e.line}
                      </Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            </Card>
            <Card className="h-fit xl:sticky xl:top-20">
              {sel ? <EndpointDetail ep={sel} /> : <Empty title="Select an endpoint">Its parameters, body and responses appear here.</Empty>}
            </Card>
          </div>
        ))}

      {tab === "openapi" &&
        (oas.loading ? (
          <Spinner />
        ) : oas.error ? (
          <ErrorAlert error={oas.error} />
        ) : oas.data ? (
          <Card>
            <CardHeader
              title="openapi.json"
              icon={<FileJson />}
              description={`OpenAPI ${String(oas.data.spec.openapi)} · ${Object.keys((oas.data.spec.paths as object) ?? {}).length} path(s)`}
              actions={
                <>
                  <Button size="sm" variant="secondary" onClick={() => downloadBlob(new Blob([JSON.stringify(oas.data!.spec, null, 2)], { type: "application/json" }), "openapi.json")}>
                    <Download /> JSON
                  </Button>
                  <Button size="sm" variant="secondary" onClick={() => downloadBlob(new Blob([toYaml(oas.data!.spec) + "\n"], { type: "application/yaml" }), "openapi.yaml")}>
                    <Download /> YAML
                  </Button>
                </>
              }
            />
            <CardBody className="space-y-3">
              {oas.data.valid ? (
                <Alert tone="success">Valid OpenAPI document (checked with openapi-spec-validator).</Alert>
              ) : (
                <Alert tone="error" title="Invalid specification">
                  {oas.data.errors.join("; ")}
                </Alert>
              )}
              {oas.data.warnings.length > 0 && (
                <Alert tone="warning" title={`${oas.data.warnings.length} warning(s)`}>
                  <ul className="list-disc pl-5 text-xs">
                    {oas.data.warnings.map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </Alert>
              )}
              <CodeBlock code={JSON.stringify(oas.data.spec, null, 2)} maxHeight="60rem" />
            </CardBody>
          </Card>
        ) : null)}
    </div>
  );
}

function ParamTable({ title, params }: { title: string; params: Endpoint["path_params"] }) {
  return (
    <div>
      <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">{title}</h4>
      {params.length ? (
        <div className="space-y-1">
          {params.map((p) => (
            <div key={p.name} className="flex items-center gap-2 rounded-lg bg-white/[0.03] px-3 py-1.5 font-mono text-xs">
              <span className="text-slate-100">{p.name}</span>
              <span className="text-sky-300">{p.type ?? "unknown"}</span>
              {p.default !== null && p.default !== undefined ? <span className="ml-auto text-slate-500">= {p.default}</span> : <span className="ml-auto text-amber-300/80">required</span>}
            </div>
          ))}
        </div>
      ) : (
        <div className="text-xs text-slate-500">None</div>
      )}
    </div>
  );
}

function EndpointDetail({ ep }: { ep: Endpoint }) {
  return (
    <>
      <CardHeader
        title={
          <span className="flex items-center gap-2">
            <Badge tone={METHOD_TONE[ep.method] ?? "default"}>{ep.method}</Badge>
            <span className="font-mono text-sm">{ep.path}</span>
          </span>
        }
        description={`${ep.framework} · ${ep.handler} · ${ep.file}:${ep.line}`}
      />
      <CardBody className="space-y-4">
        <p className="text-sm text-slate-300">{ep.summary || <em className="text-slate-500">No summary in the source code.</em>}</p>
        <ParamTable title="Path parameters" params={ep.path_params} />
        <ParamTable title="Query parameters" params={ep.query_params} />
        <div>
          <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">Request body</h4>
          {ep.body ? (
            <div className="rounded-lg bg-white/[0.03] px-3 py-1.5 font-mono text-xs text-sky-300">{ep.body}</div>
          ) : (
            <div className="text-xs text-slate-500">None</div>
          )}
        </div>
        <div>
          <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">Responses</h4>
          <div className="space-y-1">
            {ep.responses.map((r) => (
              <div key={r.status} className="flex items-center gap-2 text-xs">
                <Badge tone={r.status.startsWith("2") ? "green" : r.status.startsWith("4") ? "amber" : "red"}>{r.status}</Badge>
                <span className="text-slate-300">{r.description}</span>
                {r.schema && <span className="ml-auto font-mono text-sky-300">{r.schema}</span>}
              </div>
            ))}
          </div>
        </div>
      </CardBody>
    </>
  );
}
