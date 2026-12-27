"use client";

import Link from "next/link";
import { useTranslation } from "react-i18next";

import type { EvaluationResponse } from "@/shared/api";
import { useFormat } from "@/shared/i18n";
import { ROUTES } from "@/shared/routes";
import { Badge, CardGrid, GRID_CARD_CLASS } from "@/shared/ui";

import { useApproachDetail } from "./approach-name";
import { isActive } from "./evaluation-queries";
import { STATUS_TONES } from "./evaluation-style";
import { ideasOf } from "./ideas";
import { OutcomeBar } from "./outcome-bar";
import { APPROACH_ICONS } from "./variant-heading";

/** One card per tested agent or workflow, with how its newest run went. */
export function IdeasList({ evaluations }: { evaluations: readonly EvaluationResponse[] }) {
  const { t } = useTranslation();
  const format = useFormat();
  const detail = useApproachDetail();
  return (
    <CardGrid>
      {ideasOf(evaluations).map(({ approach, evaluation, counts, runs }) => {
        const Icon = APPROACH_ICONS[approach.kind];
        const judged = counts.good + counts.wrong + counts.review > 0;
        return (
          <Link
            key={approach.id ?? approach.name}
            href={ROUTES.evaluation(evaluation.id)}
            className={GRID_CARD_CLASS}
          >
            <span className="flex min-w-0 items-start gap-3">
              <Icon size={18} aria-hidden="true" className="mt-0.5 shrink-0 text-muted" />
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="truncate font-semibold">{approach.name}</span>
                <span className="truncate text-xs text-muted">
                  {detail(approach)} · {evaluation.question_set_name}
                </span>
              </span>
              {isActive(evaluation.status) || evaluation.status === "failed" ? (
                <Badge tone={STATUS_TONES[evaluation.status]}>
                  {t(`evaluation.status.${evaluation.status}`)}
                </Badge>
              ) : null}
            </span>
            {judged ? (
              <OutcomeBar counts={counts} />
            ) : (
              <span className="text-sm text-muted">
                {t("evaluation.progress", { done: evaluation.done, total: evaluation.answers })}
              </span>
            )}
            <span className="mt-auto text-xs text-muted tabular-nums">
              {t("evaluation.home.runs", { count: runs })} ·{" "}
              {format.dateTime(evaluation.created_at)}
            </span>
          </Link>
        );
      })}
    </CardGrid>
  );
}
