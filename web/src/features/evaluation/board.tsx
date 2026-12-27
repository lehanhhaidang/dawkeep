"use client";

import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { type EvaluationDetailResponse, useApiErrorText } from "@/shared/api";
import { FormError, PanelSkeleton, SelectField } from "@/shared/ui";

import { OutcomeCard, SignalsCard, SinceLastCard, StepsCard } from "./board-cards";
import { CasesCard } from "./cases-card";
import { isActive, useBoard } from "./evaluation-queries";
import { VARIANT_NAMES } from "./evaluation-style";
import { ReviewCard } from "./review-card";

/** Where one approach goes wrong, each question in a card of its own (spec EV-06). */
export function Board({ evaluation }: { evaluation: EvaluationDetailResponse }) {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const board = useBoard(evaluation.id, isActive(evaluation.status));
  const [variant, setVariant] = useState(0);
  const [chosen, setChosen] = useState<string | null>(null);
  const review = useRef<HTMLDivElement>(null);
  if (board.isError) return <FormError>{errorText(board.error)}</FormError>;
  if (!board.data) return <PanelSkeleton lines={5} />;
  const found = board.data.variants[variant];
  // Evaluations from before the results of steps were kept have nothing to show here.
  if (!found || board.data.variants.every((item) => item.steps.length === 0)) return null;

  const answers = board.data.answers.filter((answer) => answer.variant === variant);
  const waiting = answers.filter((answer) => answer.outcome === "review");
  const shown = chosen ?? waiting[0]?.id ?? null;
  const open = (answerId: string) => {
    setChosen(answerId);
    review.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  const openCase = (position: number) => {
    const answer = answers.find((item) => item.position === position);
    if (answer) open(answer.id);
  };
  return (
    <>
      {board.data.variants.length > 1 ? (
        <SelectField
          label={t("evaluation.board.approach")}
          value={String(variant)}
          onValueChange={(next) => {
            setVariant(Number(next));
            setChosen(null);
          }}
          options={board.data.variants.map(({ approach }, index) => ({
            value: String(index),
            label: `${VARIANT_NAMES[index]} · ${approach.name}`,
          }))}
        />
      ) : null}
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <div className="grid min-w-0 gap-4">
          <OutcomeCard board={found} />
          <StepsCard board={found} />
        </div>
        <div className="grid min-w-0 gap-4">
          <SinceLastCard since={found.since_last} onOpen={openCase} />
          <SignalsCard board={found} onOpen={openCase} />
        </div>
      </div>
      <div ref={review} className="scroll-mt-20">
        <ReviewCard
          evaluationId={evaluation.id}
          answerId={shown}
          waiting={waiting.length}
          workflowId={found.approach.kind === "workflow" ? found.approach.id : null}
          onMarked={() => setChosen(null)}
        />
      </div>
      <CasesCard
        answers={answers}
        steps={found.steps}
        repeats={evaluation.repeats}
        selected={shown}
        onSelect={open}
      />
    </>
  );
}
