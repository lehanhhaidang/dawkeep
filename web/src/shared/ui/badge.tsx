import type { ReactNode } from "react";

import { cx } from "./class-names";

const tones = {
  neutral: "border-border bg-foreground/3 text-muted",
  success: "border-success/20 bg-success/8 text-success",
  warning: "border-warning/20 bg-warning/8 text-warning",
  danger: "border-danger/20 bg-danger/8 text-danger",
} as const;

export type BadgeTone = keyof typeof tones;

/** A short state next to a name. The text carries the meaning; the color only repeats it. */
export function Badge({ tone = "neutral", children }: { tone?: BadgeTone; children: ReactNode }) {
  return (
    <span
      className={cx(
        "inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap",
        tones[tone],
      )}
    >
      {children}
    </span>
  );
}
