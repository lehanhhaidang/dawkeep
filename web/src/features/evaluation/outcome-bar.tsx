"use client";

import { useTranslation } from "react-i18next";

import type { OutcomeCountsResponse } from "@/shared/api";
import { cx } from "@/shared/ui";

const PARTS = [
  { key: "good", bar: "bg-success", dot: "bg-success" },
  { key: "wrong", bar: "bg-danger", dot: "bg-danger" },
  { key: "review", bar: "bg-warning", dot: "bg-warning" },
] as const;

/** How many are good, wrong, and still to look at, as one bar with its numbers in words. */
export function OutcomeBar({
  counts,
  large = false,
}: {
  counts: OutcomeCountsResponse;
  large?: boolean;
}) {
  const { t } = useTranslation();
  const total = counts.good + counts.wrong + counts.review;
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <div
        aria-hidden="true"
        className={cx("flex overflow-hidden rounded-full bg-foreground/8", large ? "h-3" : "h-1.5")}
      >
        {PARTS.map(({ key, bar }) =>
          counts[key] > 0 ? (
            <span key={key} className={bar} style={{ width: `${(counts[key] / total) * 100}%` }} />
          ) : null,
        )}
      </div>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted tabular-nums">
        {PARTS.map(({ key, dot }) => (
          <li key={key} className="inline-flex items-center gap-1.5">
            <span aria-hidden="true" className={cx("size-2 rounded-full", dot)} />
            <span className={large ? "text-sm text-foreground" : undefined}>
              {t(`evaluation.outcome.${key}`, { count: counts[key] })}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
