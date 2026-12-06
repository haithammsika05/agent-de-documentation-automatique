import { AlertTriangle, CheckCircle2, Info, Loader2, XCircle } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export function Spinner({ className, label }: { className?: string; label?: string }) {
  return (
    <div className={cn("flex items-center justify-center gap-2 py-10 text-sm text-slate-400", className)}>
      <Loader2 className="size-4 animate-spin text-violet-400" />
      {label ?? "Loading…"}
    </div>
  );
}

const ALERT = {
  info: { icon: Info, cls: "border-sky-400/20 bg-sky-500/10 text-sky-100" },
  success: { icon: CheckCircle2, cls: "border-emerald-400/20 bg-emerald-500/10 text-emerald-100" },
  warning: { icon: AlertTriangle, cls: "border-amber-400/25 bg-amber-500/10 text-amber-100" },
  error: { icon: XCircle, cls: "border-rose-400/25 bg-rose-500/10 text-rose-100" },
};

export function Alert({ tone = "info", title, children, className }: { tone?: keyof typeof ALERT; title?: ReactNode; children?: ReactNode; className?: string }) {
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
  return <Alert tone="error" title="Error">{typeof error === "string" ? error : error.message}</Alert>;
}

export function Empty({ icon, title, children, action }: { icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-14 text-center">
      {icon && <div className="rounded-2xl bg-violet-500/10 p-4 text-violet-300 [&_svg]:size-7">{icon}</div>}
      <div className="font-medium text-white">{title}</div>
      {children && <div className="max-w-md text-sm text-slate-400">{children}</div>}
      {action}
    </div>
  );
}

export function Progress({ value, className }: { value: number; className?: string }) {
  return (
    <div className={cn("h-2 w-full overflow-hidden rounded-full bg-white/[0.06]", className)}>
      <div className="h-full rounded-full bg-gradient-to-r from-violet-500 to-sky-400 transition-all duration-500" style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
    </div>
  );
}

const ACCENTS = {
  violet: ["from-violet-500/25", "text-violet-200"],
  blue: ["from-sky-500/25", "text-sky-200"],
  pink: ["from-fuchsia-500/25", "text-fuchsia-200"],
  green: ["from-emerald-500/25", "text-emerald-200"],
  amber: ["from-amber-500/25", "text-amber-200"],
};

export function Stat({ label, value, hint, icon, accent = "violet" }: { label: string; value: ReactNode; hint?: ReactNode; icon?: ReactNode; accent?: keyof typeof ACCENTS }) {
  const [glow, text] = ACCENTS[accent];
  return (
    <div className="glass animate-fade-in relative overflow-hidden p-4">
      <div className={cn("pointer-events-none absolute -right-8 -top-8 size-28 rounded-full bg-gradient-to-br to-transparent blur-2xl", glow)} />
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium uppercase tracking-wider text-slate-400">{label}</span>
        {icon && <span className={cn("[&_svg]:size-4", text)}>{icon}</span>}
      </div>
      <div className="mt-2 text-2xl font-semibold tabular-nums text-white">{value}</div>
      {hint && <div className="mt-1 text-xs text-slate-400">{hint}</div>}
    </div>
  );
}
