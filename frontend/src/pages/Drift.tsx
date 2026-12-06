import { Eye, EyeOff, GitCompareArrows, GitPullRequestArrow, Play, RefreshCw, ShieldCheck } from "lucide-react";
import { Fragment, useMemo, useState } from "react";
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, SEVERITY_TONE } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Empty, ErrorAlert, Spinner, Stat } from "@/components/ui/feedback";
import { Select } from "@/components/ui/input";
import { CodeBlock, DiffView, PageHeader, RequireProject, Table, Td, Th, Tr } from "@/components/ui/misc";
import { api, type DriftReport, type Preview, type Project } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useProjects } from "@/lib/project-context";
import { formatDate, timeAgo } from "@/lib/utils";

export default function Drift() {
  return (
    <>
      <PageHeader
        icon={<GitCompareArrows />}
        title="Drift Detection"
        description="Compares the code with its documentation: undocumented symbols, obsolete or missing parameters, type/return mismatches, missing or removed endpoints, outdated README, and changes since the previous analysis."
      />
      <RequireProject>{(id) => <DriftView key={id} projectId={id} />}</RequireProject>
    </>
  );
}

interface WatchEvents {
  watching: boolean;
  events: { changed_files: string[]; impacted_documents: string[]; issues: number; drift_score: number; analysis_id: number }[];
}

function DriftView({ projectId }: { projectId: string }) {
  const { projects, refresh } = useProjects();
  const project = projects.find((p) => p.id === projectId) as Project;
  const report = useApi<DriftReport>(`/api/projects/${projectId}/drift`);
  const history = useApi<Omit<DriftReport, "issues">[]>(`/api/projects/${projectId}/drift/history`);
  const watch = useApi<WatchEvents>(`/api/projects/${projectId}/watch/events`, project?.watching ? 4000 : undefined);
  const [type, setType] = useState("");
  const [severity, setSeverity] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [proposals, setProposals] = useState<Preview[] | null>(null);
  const [applied, setApplied] = useState<string | null>(null);
  const [openIssue, setOpenIssue] = useState<number | null>(null);

  const issues = useMemo(
    () => (report.data?.issues ?? []).filter((i) => (!type || i.type === type) && (!severity || i.severity === severity)),
    [report.data, type, severity],
  );

  const run = async (what: "run" | "propose" | "watch") => {
    setBusy(what);
    setError(null);
    try {
      if (what === "run") {
        await api.post(`/api/projects/${projectId}/drift/run`);
        await Promise.all([report.reload(), history.reload(), refresh()]);
      }
      if (what === "propose") {
        setApplied(null);
        setProposals(await api.post<Preview[]>(`/api/projects/${projectId}/drift/propose`));
      }
      if (what === "watch") {
        await api.post(`/api/projects/${projectId}/watch/${project?.watching ? "stop" : "start"}`);
        await refresh();
        await watch.reload();
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const apply = async (kind: string) => {
    if (!confirm("Write this update into the project? The current file is backed up first.")) return;
    setBusy(`apply:${kind}`);
    try {
      const r = await api.post<{ written: string[]; refused: { reason: string }[]; backup: string | null }>(`/api/projects/${projectId}/docs/apply`, { kinds: [kind] });
      setApplied(r.written.length ? `Written: ${r.written.join(", ")}` : r.refused.map((x) => x.reason).join("; "));
      await run("run");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  if (report.loading) return <Spinner />;
  if (report.error)
    return (
      <Card>
        <Empty title="No drift report" action={<Button onClick={() => run("run")} loading={busy === "run"}>Run detection</Button>}>
          {report.error.message}
        </Empty>
      </Card>
    );
  const r = report.data!;
  const trend = [...(history.data ?? [])].reverse().map((h) => ({ t: formatDate(h.created_at), score: h.score, issues: h.total }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap justify-end gap-2">
        <Button variant="secondary" onClick={() => run("watch")} loading={busy === "watch"}>
          {project?.watching ? <EyeOff /> : <Eye />} {project?.watching ? "Stop watching" : "Watch for changes"}
        </Button>
        <Button variant="secondary" onClick={() => run("propose")} loading={busy === "propose"}>
          <GitPullRequestArrow /> Propose updates
        </Button>
        <Button onClick={() => run("run")} loading={busy === "run"}>
          <Play /> Run detection
        </Button>
      </div>
      <ErrorAlert error={error} />

      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat label="Consistency score" value={r.score} hint="100 = no drift" icon={<ShieldCheck />} accent={r.score >= 80 ? "green" : r.score >= 50 ? "amber" : "pink"} />
        <Stat label="Issues" value={r.total} accent="amber" />
        <Stat label="High severity" value={r.by_severity.high ?? 0} accent="pink" />
        <Stat label="Last run" value={<span className="text-base">{timeAgo(r.created_at)}</span>} hint={`trigger: ${r.trigger}`} accent="blue" />
      </div>

      {project?.watching && (
        <Card>
          <CardHeader
            title="Live watcher"
            icon={<RefreshCw className="animate-spin [animation-duration:3s]" />}
            description="Edits to source files (not generated docs) trigger re-analysis, drift detection and a documentation proposal."
          />
          <CardBody>
            {watch.data?.events.length ? (
              <div className="space-y-2">
                {watch.data.events.map((e, i) => (
                  <div key={i} className="rounded-xl bg-white/[0.03] p-3 text-xs">
                    <div className="text-slate-200">Changed: {e.changed_files.join(", ")}</div>
                    <div className="mt-1 text-slate-400">
                      Impacted docs: {e.impacted_documents.join(", ") || "none"} · {e.issues} related issue(s) · score {e.drift_score}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-sm text-slate-400">Waiting for file changes in the project folder…</div>
            )}
          </CardBody>
        </Card>
      )}

      {proposals && (
        <Card>
          <CardHeader title="Proposed documentation updates" icon={<GitPullRequestArrow />} description="Regenerated from the current code; review the diff before applying." />
          <CardBody className="space-y-5">
            {applied && <Alert tone="success">{applied}</Alert>}
            {proposals.map((p) => (
              <div key={p.kind}>
                <div className="mb-2 flex flex-wrap items-center gap-2">
                  <span className="font-mono text-sm text-white">{p.target}</span>
                  <Badge tone={p.exists ? "amber" : "green"}>{p.exists ? "update" : "new file"}</Badge>
                  {!p.valid && <Badge tone="red">invalid</Badge>}
                  <Button size="sm" className="ml-auto" disabled={!p.valid || !p.diff.trim()} loading={busy === `apply:${p.kind}`} onClick={() => apply(p.kind)}>
                    Apply
                  </Button>
                </div>
                <DiffView diff={p.diff} maxHeight="20rem" />
              </div>
            ))}
          </CardBody>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader
            title="Issues"
            description={`${issues.length} shown`}
            actions={
              <>
                <Select className="h-8 w-48 text-xs" value={type} onChange={(e) => setType(e.target.value)}>
                  <option value="">All types</option>
                  {Object.entries(r.by_type).map(([t, n]) => (
                    <option key={t} value={t}>
                      {t} ({n})
                    </option>
                  ))}
                </Select>
                <Select className="h-8 w-32 text-xs" value={severity} onChange={(e) => setSeverity(e.target.value)}>
                  <option value="">All severities</option>
                  {Object.keys(r.by_severity).map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </Select>
              </>
            }
          />
          {issues.length ? (
            <Table>
              <thead>
                <tr>
                  <Th>Severity</Th>
                  <Th>Type</Th>
                  <Th>Element</Th>
                  <Th>Message</Th>
                </tr>
              </thead>
              <tbody>
                {issues.map((i, k) => (
                  <Fragment key={k}>
                    <Tr className="cursor-pointer" onClick={() => setOpenIssue(openIssue === k ? null : k)}>
                      <Td>
                        <Badge tone={SEVERITY_TONE[i.severity] ?? "default"}>{i.severity}</Badge>
                      </Td>
                      <Td className="text-xs">{i.type.replace(/_/g, " ")}</Td>
                      <Td className="font-mono text-xs text-slate-100">
                        {i.element}
                        <div className="text-[10px] text-slate-500">
                          {i.file}:{i.line}
                        </div>
                      </Td>
                      <Td className="text-xs">{i.message}</Td>
                    </Tr>
                    {openIssue === k && (
                      <tr>
                        <td colSpan={4} className="bg-night-950/40 px-4 py-3">
                          <div className="grid gap-3 md:grid-cols-2">
                            {i.expected !== undefined && (
                              <div>
                                <div className="mb-1 text-[11px] uppercase text-slate-500">Code says</div>
                                <CodeBlock code={JSON.stringify(i.expected, null, 2)} maxHeight="10rem" />
                              </div>
                            )}
                            {i.found !== undefined && (
                              <div>
                                <div className="mb-1 text-[11px] uppercase text-slate-500">Documentation says</div>
                                <CodeBlock code={JSON.stringify(i.found, null, 2)} maxHeight="10rem" />
                              </div>
                            )}
                          </div>
                          {i.suggestion && (
                            <div className="mt-3">
                              <div className="mb-1 text-[11px] uppercase text-slate-500">Suggested update</div>
                              <CodeBlock code={i.suggestion} maxHeight="16rem" />
                            </div>
                          )}
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </Table>
          ) : (
            <Empty icon={<ShieldCheck />} title="No drift">
              Code and documentation are consistent for the selected filters.
            </Empty>
          )}
        </Card>
        <Card>
          <CardHeader title="Score history" />
          <CardBody className="h-64">
            {trend.length > 1 ? (
              <ResponsiveContainer>
                <AreaChart data={trend}>
                  <defs>
                    <linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#8b5cf6" stopOpacity={0.5} />
                      <stop offset="100%" stopColor="#8b5cf6" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <XAxis dataKey="t" hide />
                  <YAxis domain={[0, 100]} tick={{ fill: "#94a3b8", fontSize: 11 }} width={30} />
                  <Tooltip contentStyle={{ background: "#0a1024", border: "1px solid rgba(255,255,255,.1)", borderRadius: 12, fontSize: 12 }} />
                  <Area dataKey="score" stroke="#a78bfa" fill="url(#g)" />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div className="text-sm text-slate-500">Run detection again (or edit the code with the watcher on) to build a history.</div>
            )}
          </CardBody>
        </Card>
      </div>
    </div>
  );
}
