import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { cn } from "./utils";

export type ToastTone = "success" | "error" | "warning" | "info";

interface ToastItem {
  id: number;
  tone: ToastTone;
  title: string;
  description?: string;
}

interface ToastCtx {
  notify: (tone: ToastTone, title: string, description?: string) => void;
  success: (title: string, description?: string) => void;
  error: (title: string, description?: string) => void;
  info: (title: string, description?: string) => void;
  warning: (title: string, description?: string) => void;
}

const ToastContext = createContext<ToastCtx | null>(null);

const STYLES: Record<ToastTone, { icon: typeof Info; cls: string }> = {
  success: { icon: CheckCircle2, cls: "border-emerald-500/35 bg-emerald-500/15 text-emerald-500" },
  error: { icon: XCircle, cls: "border-rose-500/35 bg-rose-500/15 text-rose-500" },
  warning: { icon: AlertTriangle, cls: "border-amber-500/35 bg-amber-500/15 text-amber-500" },
  info: { icon: Info, cls: "border-sky-500/35 bg-sky-500/15 text-sky-500" },
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: number) => {
    setItems((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const notify = useCallback((tone: ToastTone, title: string, description?: string) => {
    const id = Date.now() + Math.floor(Math.random() * 1000);
    setItems((prev) => [...prev.slice(-4), { id, tone, title, description }]);
    setTimeout(() => dismiss(id), 4500);
  }, [dismiss]);

  const value: ToastCtx = {
    notify,
    success: (t, d) => notify("success", t, d),
    error: (t, d) => notify("error", t, d),
    info: (t, d) => notify("info", t, d),
    warning: (t, d) => notify("warning", t, d),
  };

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-full max-w-sm flex-col gap-2 px-4 sm:px-0">
        {items.map((item) => {
          const { icon: Icon, cls } = STYLES[item.tone];
          return (
            <div
              key={item.id}
              className="glass pointer-events-auto flex items-start gap-3 p-3.5 shadow-xl animate-fade-in"
              role="status"
            >
              <div className={cn("mt-0.5 rounded-lg border p-1.5", cls)}>
                <Icon className="size-4" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="text-sm font-medium text-[var(--text-primary)]">{item.title}</div>
                {item.description && <div className="mt-0.5 text-xs text-[var(--text-secondary)]">{item.description}</div>}
              </div>
              <button
                onClick={() => dismiss(item.id)}
                className="rounded-lg p-1 text-[var(--text-muted)] transition hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
                aria-label="Fermer la notification"
              >
                <X className="size-3.5" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used inside ToastProvider");
  return ctx;
}
