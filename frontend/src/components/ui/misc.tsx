import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { FolderOpen } from "lucide-react";
import type { HTMLAttributes, ReactNode, TdHTMLAttributes, ThHTMLAttributes } from "react";
import { Link } from "react-router-dom";
import { useProjects } from "@/lib/project-context";
import { cn } from "@/lib/utils";
import { Button } from "./button";
import { Card } from "./card";
import { Empty, Spinner } from "./feedback";

/* ------------------------------------------------------------ tabs */
export function Tabs<T extends string>({
  value,
  onChange,
  items,
  className,
}: {
  value: T;
  onChange: (v: T) => void;
  items: { value: T; label: ReactNode; count?: number; disabled?: boolean }[];
  className?: string;
}) {
  return (
    <div className={cn("inline-flex flex-wrap gap-1 rounded-xl border border-white/[0.07] bg-night-950/50 p-1", className)}>
      {items.map((it) => (
        <button
          key={it.value}
          disabled={it.disabled}
          onClick={() => onChange(it.value)}
          className={cn(
            "flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition disabled:opacity-40",
            value === it.value ? "bg-violet-500/20 text-white" : "text-slate-400 hover:text-slate-100",
          )}
        >
          {it.label}
          {it.count !== undefined && <span className="rounded-md bg-white/[0.08] px-1.5 text-[10px] tabular-nums">{it.count}</span>}
        </button>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------ table */
export function Table({ className, ...p }: HTMLAttributes<HTMLTableElement>) {
  return (
    <div className="overflow-x-auto">
      <table className={cn("w-full border-collapse text-left text-sm", className)} {...p} />
    </div>
  );
}
export function Th({ className, ...p }: ThHTMLAttributes<HTMLTableCellElement>) {
  return <th className={cn("border-b border-white/[0.08] px-3 py-2.5 text-xs font-medium uppercase tracking-wider text-slate-400", className)} {...p} />;
}
export function Td({ className, ...p }: TdHTMLAttributes<HTMLTableCellElement>) {
  return <td className={cn("border-b border-white/[0.04] px-3 py-2.5 align-top text-slate-300", className)} {...p} />;
}
export function Tr({ className, ...p }: HTMLAttributes<HTMLTableRowElement>) {
  return <tr className={cn("transition hover:bg-white/[0.025]", className)} {...p} />;
}

/* ------------------------------------------------------------ markdown / code / diff */
export function Markdown({ children, className }: { children: string; className?: string }) {
  return (
    <div className={cn("prose-doc", className)}>
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{children}</ReactMarkdown>
    </div>
  );
}

export function CodeBlock({ code, className, maxHeight = "28rem" }: { code: string; className?: string; maxHeight?: string }) {
  return (
    <pre
      className={cn("overflow-auto rounded-xl border border-white/[0.07] bg-night-950/80 p-4 font-mono text-[12.5px] leading-relaxed text-slate-200", className)}
      style={{ maxHeight }}
    >
      {code}
    </pre>
  );
}

export function DiffView({ diff, maxHeight = "32rem" }: { diff: string; maxHeight?: string }) {
  if (!diff.trim()) return <div className="rounded-xl border border-white/[0.07] bg-night-950/60 p-4 text-sm text-slate-400">No difference.</div>;
  return (
    <pre className="overflow-auto rounded-xl border border-white/[0.07] bg-night-950/80 py-3 font-mono text-[12px] leading-relaxed" style={{ maxHeight }}>
      {diff.split("\n").map((ln, i) => (
        <div
          key={i}
          className={cn(
            "px-4",
            ln.startsWith("+") && !ln.startsWith("+++") && "bg-emerald-500/10 text-emerald-200",
            ln.startsWith("-") && !ln.startsWith("---") && "bg-rose-500/10 text-rose-200",
            ln.startsWith("@@") && "text-violet-300",
            !/^[+\-@]/.test(ln) && "text-slate-400",
          )}
        >
          {ln || " "}
        </div>
      ))}
    </pre>
  );
}

/* ------------------------------------------------------------ page scaffolding */
export function PageHeader({ title, description, actions, icon }: { title: string; description?: ReactNode; actions?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="flex items-center gap-3">
        {icon && <div className="rounded-2xl bg-gradient-to-br from-violet-500/30 to-sky-500/20 p-2.5 text-violet-100 ring-1 ring-white/10 [&_svg]:size-5">{icon}</div>}
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">{title}</h1>
          {description && <p className="mt-1 max-w-3xl text-sm text-slate-400">{description}</p>}
        </div>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

/** Renders children only when a project is selected; otherwise invites the user to import one. */
export function RequireProject({ children }: { children: (projectId: string) => ReactNode }) {
  const { current, loading } = useProjects();
  if (loading) return <Spinner />;
  if (!current)
    return (
      <Card>
        <Empty
          icon={<FolderOpen />}
          title="No project yet"
          action={
            <Link to="/projects">
              <Button>Import a project</Button>
            </Link>
          }
        >
          Import a ZIP archive of a code base from the Projects page to analyse it.
        </Empty>
      </Card>
    );
  return <>{children(current.id)}</>;
}
