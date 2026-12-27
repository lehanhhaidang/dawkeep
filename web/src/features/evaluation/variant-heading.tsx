"use client";

import { Bot, BookOpen, Workflow } from "lucide-react";

import type { ApproachResponse } from "@/shared/api";

import { useApproachDetail } from "./approach-name";
import { VARIANT_NAMES } from "./evaluation-style";

export const APPROACH_ICONS = { agent: Bot, workflow: Workflow, knowledge: BookOpen };

/** The head of a variant's column: its letter when there are several, its name, and its model or version. */
export function VariantHeading({
  approach,
  index,
  compares,
}: {
  approach: ApproachResponse;
  index: number;
  compares: boolean;
}) {
  const detail = useApproachDetail();
  const Icon = APPROACH_ICONS[approach.kind];
  return (
    <span className="inline-flex max-w-56 flex-col items-end">
      <span className="flex max-w-full items-center gap-1.5 text-foreground">
        <Icon size={13} aria-hidden="true" className="shrink-0 text-muted" />
        <span className="truncate">
          {compares ? `${VARIANT_NAMES[index]} · ` : null}
          {approach.name}
        </span>
      </span>
      <span className="max-w-full truncate font-normal">{detail(approach)}</span>
    </span>
  );
}
