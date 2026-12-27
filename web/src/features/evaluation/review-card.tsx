"use client";

import Link from "next/link";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { type AnswerPartResponse, type LookedAnswerResponse, useApiErrorText } from "@/shared/api";
import { ROUTES } from "@/shared/routes";
import { Badge, Button, cx, Disclosure, FormError, Panel, PanelSkeleton } from "@/shared/ui";

import { useLookedAnswer, useMarkAnswer } from "./evaluation-queries";
import { ANSWER, useStepName } from "./step-name";

const TONES = { good: "success", wrong: "danger", review: "warning" } as const;

/** One answer at a time: good, or wrong and where. What is said here is remembered for later runs. */
export function ReviewCard({
  evaluationId,
  answerId,
  waiting,
  workflowId,
  onMarked,
}: {
  evaluationId: string;
  answerId: string | null;
  /** How many answers still need a look. */
  waiting: number;
  /** Of the workflow that gave it, for a link to its run. */
  workflowId: string | null;
  onMarked: () => void;
}) {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const answer = useLookedAnswer(evaluationId, answerId);
  return (
    <Panel
      title={t("evaluation.review.title")}
      description={t("evaluation.review.hint")}
      actions={
        waiting > 0 ? (
          <Badge tone="warning">{t("evaluation.review.left", { count: waiting })}</Badge>
        ) : null
      }
    >
      {answerId === null ? (
        <p className="text-sm text-muted">{t("evaluation.review.nothing")}</p>
      ) : null}
      <FormError>{answer.isError ? errorText(answer.error) : null}</FormError>
      {answerId !== null && answer.isPending ? <PanelSkeleton lines={4} /> : null}
      {answer.data ? (
        <Looked
          key={answer.data.id}
          evaluationId={evaluationId}
          answer={answer.data}
          workflowId={workflowId}
          onMarked={onMarked}
        />
      ) : null}
    </Panel>
  );
}

function Looked({
  evaluationId,
  answer,
  workflowId,
  onMarked,
}: {
  evaluationId: string;
  answer: LookedAnswerResponse;
  workflowId: string | null;
  onMarked: () => void;
}) {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const mark = useMarkAnswer();
  const [asking, setAsking] = useState(false);
  const inputs = Object.entries(answer.inputs);
  const given = answer.parts.find((part) => part.key === ANSWER);
  const steps = answer.parts.filter((part) => part.key !== ANSWER);
  const say = (good: boolean, step: string | null) =>
    mark.mutate(
      { path: { evaluation_id: evaluationId, answer_id: answer.id }, body: { good, step } },
      { onSuccess: onMarked },
    );
  return (
    <div className="grid min-w-0 gap-5 lg:grid-cols-2">
      <div className="flex min-w-0 flex-col gap-4">
        <Text title={t("evaluation.board.case", { number: answer.position })}>
          {inputs.length > 0 ? null : answer.question}
        </Text>
        {inputs.map(([name, text]) => (
          <Text key={name} title={name}>
            {text}
          </Text>
        ))}
        {answer.expected_answer ? (
          <Text title={t("evaluation.result.expected")}>{answer.expected_answer}</Text>
        ) : null}
        {steps.length > 0 ? <Steps steps={steps} broken={answer.step} /> : null}
        {workflowId && answer.workflow_run_id ? (
          <Link
            href={ROUTES.workflowRuns(workflowId, answer.workflow_run_id)}
            className="w-fit text-sm text-primary hover:underline"
          >
            {t("evaluation.result.openRun")}
          </Link>
        ) : null}
      </div>
      <div className="flex min-w-0 flex-col gap-4">
        {given ? (
          <Value part={given} title={t("evaluation.board.answer")} />
        ) : (
          <p className="text-sm text-muted">{t("evaluation.review.noAnswer")}</p>
        )}
        <Decided answer={answer} />
        <FormError>{mark.isError ? errorText(mark.error) : null}</FormError>
        {asking ? (
          <WhereWrong
            parts={answer.parts}
            pending={mark.isPending}
            onChoose={(step) => say(false, step)}
            onCancel={() => setAsking(false)}
          />
        ) : (
          <div className="flex flex-wrap gap-2">
            <Button disabled={mark.isPending} onClick={() => say(true, null)}>
              {t("evaluation.review.good")}
            </Button>
            <Button
              variant="secondary"
              disabled={mark.isPending}
              onClick={() => (steps.length > 0 ? setAsking(true) : say(false, ANSWER))}
            >
              {t("evaluation.review.wrong")}
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}

function Decided({ answer }: { answer: LookedAnswerResponse }) {
  const { t } = useTranslation();
  const nameOf = useStepName();
  if (!answer.outcome || !answer.decided_by) return null;
  const step = answer.parts.find((part) => part.key === answer.step);
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <Badge tone={TONES[answer.outcome]}>{t(`evaluation.board.filters.${answer.outcome}`)}</Badge>
      <span className="text-muted">
        {t(`evaluation.review.by.${answer.decided_by}`)}
        {step ? ` · ${t("evaluation.review.at", { step: nameOf(step) })}` : null}
      </span>
      {answer.reason ? <span className="w-full break-words">{answer.reason}</span> : null}
    </div>
  );
}

function WhereWrong({
  parts,
  pending,
  onChoose,
  onCancel,
}: {
  parts: readonly AnswerPartResponse[];
  pending: boolean;
  onChoose: (step: string | null) => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const nameOf = useStepName();
  return (
    <fieldset className="flex flex-col gap-2 rounded-lg border border-border p-4">
      <legend className="px-1 text-sm font-medium">{t("evaluation.review.where")}</legend>
      <p className="text-xs text-muted">{t("evaluation.review.whereHint")}</p>
      <div className="flex flex-wrap gap-2">
        {parts.map((part) => (
          <Button
            key={part.key}
            size="sm"
            variant="secondary"
            disabled={pending}
            onClick={() => onChoose(part.key)}
          >
            {nameOf(part)}
          </Button>
        ))}
        <Button size="sm" variant="secondary" disabled={pending} onClick={() => onChoose(null)}>
          {t("evaluation.review.notSure")}
        </Button>
        <Button size="sm" variant="ghost" disabled={pending} onClick={onCancel}>
          {t("common.cancel")}
        </Button>
      </div>
    </fieldset>
  );
}

function Steps({ steps, broken }: { steps: readonly AnswerPartResponse[]; broken: string | null }) {
  const { t } = useTranslation();
  const nameOf = useStepName();
  return (
    <section className="flex min-w-0 flex-col gap-2">
      <h3 className="text-xs font-medium text-muted">{t("evaluation.review.steps")}</h3>
      {steps.map((part) => (
        <Disclosure
          key={part.key}
          variant="inline"
          title={nameOf(part)}
          badge={
            part.problem
              ? t(`evaluation.signals.short.${part.problem}`)
              : part.key === broken
                ? t("evaluation.board.states.wrong")
                : undefined
          }
          defaultOpen={part.problem !== null || part.key === broken}
        >
          <Value part={part} />
        </Disclosure>
      ))}
    </section>
  );
}

function Value({ part, title }: { part: AnswerPartResponse; title?: string }) {
  const { t } = useTranslation();
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <Text title={title} strong={title !== undefined}>
        {part.value || t("evaluation.review.empty")}
      </Text>
      {part.good_before !== null ? (
        <Text title={t("evaluation.review.goodBefore")} quiet>
          {part.good_before}
        </Text>
      ) : null}
    </div>
  );
}

function Text({
  title,
  strong = false,
  quiet = false,
  children,
}: {
  title?: string;
  strong?: boolean;
  quiet?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      {title ? <h3 className="text-xs font-medium text-muted">{title}</h3> : null}
      {children ? (
        <p
          className={cx(
            "max-h-80 overflow-y-auto text-sm break-words whitespace-pre-wrap",
            strong && "rounded-lg border border-border bg-background p-3",
            quiet && "rounded-lg border border-dashed border-border p-3 text-muted",
          )}
        >
          {children}
        </p>
      ) : null}
    </div>
  );
}
