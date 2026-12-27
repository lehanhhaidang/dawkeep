"use client";

import { useState } from "react";
import { useTranslation } from "react-i18next";

import type { BoardAnswerResponse, OutcomeState, PartState, StepCountResponse } from "@/shared/api";
import { Button, cx, Panel } from "@/shared/ui";

import { useStepName } from "./step-name";

const DOTS: Record<PartState, string> = {
  good: "bg-success",
  wrong: "bg-danger",
  after: "bg-foreground/15",
  unsure: "border-2 border-warning",
};
const FILTERS = ["all", "wrong", "review", "good"] as const satisfies readonly (
  | OutcomeState
  | "all"
)[];
const PAGE = 25;

/** Every case with how each of its steps went. */
export function CasesCard({
  answers,
  steps,
  repeats,
  selected,
  onSelect,
}: {
  answers: readonly BoardAnswerResponse[];
  steps: readonly StepCountResponse[];
  repeats: number;
  selected: string | null;
  onSelect: (answerId: string) => void;
}) {
  const { t } = useTranslation();
  const nameOf = useStepName();
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>("all");
  const [shown, setShown] = useState(PAGE);
  const rows = answers.filter((answer) => filter === "all" || answer.outcome === filter);
  return (
    <Panel
      title={t("evaluation.board.cases")}
      actions={FILTERS.map((name) => (
        <Button
          key={name}
          size="sm"
          variant={filter === name ? "secondary" : "ghost"}
          aria-pressed={filter === name}
          onClick={() => {
            setFilter(name);
            setShown(PAGE);
          }}
        >
          {t(`evaluation.board.filters.${name}`)}
        </Button>
      ))}
    >
      <div className="relative overflow-x-scroll">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-border text-xs text-muted">
            <tr>
              <th className="min-w-56 py-2 pr-4 font-medium">{t("evaluation.board.cases")}</th>
              {steps.map((step) => (
                <th key={step.key} className="max-w-32 px-2 py-2 text-center font-medium">
                  <span className="line-clamp-2 break-words">{nameOf(step)}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {rows.slice(0, shown).map((answer) => (
              <tr key={answer.id} className={cx(selected === answer.id && "bg-primary/5")}>
                <th scope="row" className="py-2 pr-4 font-normal">
                  <button
                    type="button"
                    onClick={() => onSelect(answer.id)}
                    className="line-clamp-2 w-full cursor-pointer text-left break-words hover:underline"
                  >
                    {answer.position}
                    {repeats > 1 ? `.${answer.repeat}` : ""}. {answer.question}
                  </button>
                </th>
                {steps.map((step) => {
                  const state = answer.parts.find((part) => part.key === step.key)?.state;
                  return (
                    <td key={step.key} className="px-2 py-2 text-center">
                      {state ? (
                        <span
                          role="img"
                          aria-label={t(`evaluation.board.states.${state}`)}
                          title={t(`evaluation.board.states.${state}`)}
                          className={cx("inline-block size-3 rounded-full", DOTS[state])}
                        />
                      ) : (
                        <span className="text-muted">–</span>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > shown ? (
        <div>
          <Button size="sm" variant="secondary" onClick={() => setShown(shown + PAGE)}>
            {t("evaluation.board.more", { count: rows.length - shown })}
          </Button>
        </div>
      ) : null}
      {rows.length === 0 ? (
        <p className="text-sm text-muted">{t("evaluation.board.none")}</p>
      ) : null}
    </Panel>
  );
}
