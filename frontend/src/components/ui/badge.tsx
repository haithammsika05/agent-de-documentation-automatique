import { cva, type VariantProps } from "class-variance-authority";
import type { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

const badgeVariants = cva("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium", {
  variants: {
    tone: {
      default: "border-white/10 bg-white/[0.06] text-slate-300",
      violet: "border-violet-400/30 bg-violet-500/15 text-violet-200",
      blue: "border-sky-400/30 bg-sky-500/15 text-sky-200",
      green: "border-emerald-400/30 bg-emerald-500/15 text-emerald-200",
      amber: "border-amber-400/30 bg-amber-500/15 text-amber-200",
      red: "border-rose-400/30 bg-rose-500/15 text-rose-200",
    },
  },
  defaultVariants: { tone: "default" },
});

export type Tone = NonNullable<VariantProps<typeof badgeVariants>["tone"]>;

export function Badge({ className, tone, ...props }: HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}

export const METHOD_TONE: Record<string, Tone> = { GET: "blue", POST: "green", PUT: "amber", PATCH: "violet", DELETE: "red" };

export const SEVERITY_TONE: Record<string, Tone> = {
  high: "red",
  error: "red",
  medium: "amber",
  warning: "amber",
  low: "blue",
  info: "default",
};
