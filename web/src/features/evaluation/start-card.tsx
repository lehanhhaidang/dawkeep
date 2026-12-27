"use client";

import { useRouter } from "next/navigation";
import { useTranslation } from "react-i18next";

import { type MetricResponse, type QuestionSetResponse, useApiErrorText } from "@/shared/api";
import { useFormat } from "@/shared/i18n";
import { ROUTES } from "@/shared/routes";
import { Button, CheckboxField, FormError, Panel } from "@/shared/ui";

import { costOf, type EvaluationCost, type EvaluationDraft, requestOf } from "./evaluation-draft";
import { useFactsOfVariants, useInputColumns, useStartEvaluation } from "./evaluation-queries";
import { SetupWarnings } from "./setup-warnings";

/** What is missing or looks wrong, what it costs, and the button. */
export function StartCard({
  draft,
  metrics,
  set,
  onChange,
}: {
  draft: EvaluationDraft;
  metrics: MetricResponse[];
  set: QuestionSetResponse | undefined;
  onChange: (change: Partial<EvaluationDraft>) => void;
}) {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const router = useRouter();
  const start = useStartEvaluation();
  const facts = useFactsOfVariants(draft.variants);
  const columns = useInputColumns(draft.setId);
  const request = requestOf(draft, metrics, set, { facts, columns });
  const writes = [...new Set([...facts.values()].flatMap((found) => found.writes))];
  const cost = set ? costOf(draft, metrics, set) : null;

  return (
    <Panel title={t("evaluation.new.run")}>
      <SetupWarnings body={"gap" in request ? null : request.body} />
      {writes.length > 0 ? (
        <CheckboxField
          label={t("evaluation.new.confirmActions", { steps: writes.join(", ") })}
          checked={draft.confirmActions}
          onCheckedChange={(confirmActions) => onChange({ confirmActions })}
        />
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <p role="status" className="text-sm text-muted">
          {"gap" in request || !cost ? (
            t(`evaluation.new.gaps.${"gap" in request ? request.gap : "questions"}`)
          ) : (
            <CostText cost={cost} />
          )}
        </p>
        <Button
          disabled={"gap" in request || start.isPending}
          onClick={() => {
            if ("gap" in request) return;
            start.mutate(
              { body: request.body },
              { onSuccess: (evaluation) => router.push(ROUTES.evaluation(evaluation.id)) },
            );
          }}
        >
          {t("evaluation.new.start")}
        </Button>
      </div>
      <FormError>{start.isError ? errorText(start.error) : null}</FormError>
    </Panel>
  );
}

function CostText({ cost }: { cost: EvaluationCost }) {
  const { t } = useTranslation();
  const format = useFormat();
  return [
    t("evaluation.new.costAnswers", { answers: format.number(cost.answers) }),
    cost.judgeCalls > 0
      ? t("evaluation.new.costJudge", { calls: format.number(cost.judgeCalls) })
      : t("evaluation.new.costNoJudge"),
    cost.workflowRuns > 0
      ? t("evaluation.new.costWorkflows", { runs: format.number(cost.workflowRuns) })
      : null,
    cost.searches > 0
      ? t("evaluation.new.costSearches", { searches: format.number(cost.searches) })
      : null,
  ]
    .filter(Boolean)
    .join(" ");
}
