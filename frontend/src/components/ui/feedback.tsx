import { AlertTriangle, CheckCircle2, Info, Loader2, XCircle } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export function Spinner({ className, label }: { className?: string; label?: string }) {
  return (
    <div className={cn("flex items-center justify-center gap-2 py-10 text-sm text-[var(--text-muted)]", className)}>
      <Loader2 className="size-4 animate-spin text-violet-500" />
      {label ?? "Chargement…"}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-xl bg-[var(--bg-subtle-hover)]", className)} />;
}

export function DashboardSkeleton() {
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        {Array.from({ length: 8 }).map((_, i) => (
          <div key={i} className="glass p-4 space-y-3">
            <Skeleton className="h-3 w-24" />
            <Skeleton className="h-7 w-16" />
            <Skeleton className="h-3 w-32" />
          </div>
        ))}
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="glass p-5 lg:col-span-2 space-y-3">
          <Skeleton className="h-5 w-44" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </div>
        <div className="glass p-5 space-y-3">
          <Skeleton className="h-5 w-36" />
          <Skeleton className="h-36 w-full" />
        </div>
      </div>
    </div>
  );
}

const ALERT = {
  info: { icon: Info, cls: "border-sky-500/25 bg-sky-500/10 text-sky-900 dark:text-sky-100" },
  success: { icon: CheckCircle2, cls: "border-emerald-500/25 bg-emerald-500/10 text-emerald-900 dark:text-emerald-100" },
  warning: { icon: AlertTriangle, cls: "border-amber-500/30 bg-amber-500/10 text-amber-900 dark:text-amber-100" },
  error: { icon: XCircle, cls: "border-rose-500/30 bg-rose-500/10 text-rose-900 dark:text-rose-100" },
};

export function Alert({
  tone = "info",
  title,
  children,
  className,
}: {
  tone?: keyof typeof ALERT;
  title?: ReactNode;
  children?: ReactNode;
  className?: string;
}) {
  const { icon: Icon, cls } = ALERT[tone];
  return (
    <div className={cn("flex gap-3 rounded-xl border px-4 py-3 text-sm", cls, className)}>
      <Icon className="mt-0.5 size-4 shrink-0" />
      <div className="min-w-0 space-y-1">
        {title && <div className="font-medium">{title}</div>}
        {children && <div className="text-[13px] opacity-90">{children}</div>}
      </div>
    </div>
  );
}

export function ErrorAlert({ error }: { error?: string | { message: string } | null }) {
  if (!error) return null;
  return (
    <Alert tone="error" title="Erreur">
      {typeof error === "string" ? error : error.message}
    </Alert>
  );
}

export function Empty({ icon, title, children, action }: { icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-14 text-center">
      {icon && <div className="rounded-2xl bg-violet-500/10 p-4 text-violet-600 dark:text-violet-300 [&_svg]:size-7">{icon}</div>}
      <div className="font-medium text-[var(--text-primary)]">{title}</div>
      {children && <div className="max-w-md text-sm text-[var(--text-muted)]">{children}</div>}
      {action}
    </div>
  );
}

export function Progress({ value, className }: { value: number; className?: string }) {
  return (
    <div className={cn("h-2 w-full overflow-hidden rounded-full bg-[var(--bg-subtle-hover)]", className)}>
      <div
        className="h-full rounded-full bg-gradient-to-r from-violet-500 to-sky-400 transition-all duration-500"
        style={{ width: `${Math.max(0, Math.min(100, value))}%` }}
      />
    </div>
  );
}

const ACCENTS = {
  violet: ["from-violet-500/20", "text-violet-600 dark:text-violet-300"],
  blue: ["from-sky-500/20", "text-sky-600 dark:text-sky-300"],
  pink: ["from-fuchsia-500/20", "text-fuchsia-600 dark:text-fuchsia-300"],
  green: ["from-emerald-500/20", "text-emerald-600 dark:text-emerald-300"],
  amber: ["from-amber-500/20", "text-amber-600 dark:text-amber-300"],
};

export function Stat({
  label,
  value,
  hint,
  icon,
  accent = "violet",
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  icon?: ReactNode;
  accent?: keyof typeof ACCENTS;
}) {
  const [glow, text] = ACCENTS[accent];
  return (
    <div className="glass animate-fade-in relative overflow-hidden p-4">
      <div className={cn("pointer-events-none absolute -right-8 -top-8 size-28 rounded-full bg-gradient-to-br to-transparent blur-2xl", glow)} />
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-medium uppercase tracking-wider text-[var(--text-muted)]">{label}</span>
        {icon && <span className={cn("[&_svg]:size-4", text)}>{icon}</span>}
      </div>
      <div className="mt-2 text-2xl font-semibold tabular-nums text-[var(--text-primary)]">{value}</div>
      {hint && <div className="mt-1 text-xs text-[var(--text-muted)]">{hint}</div>}
    </div>
  );
}
