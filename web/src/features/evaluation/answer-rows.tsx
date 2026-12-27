"use client";

import Link from "next/link";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import {
  type ApproachResponse,
  type CheckBody,
  type CheckKind,
  type CheckResultResponse,
  type EvaluationAnswerResponse,
  type EvaluationDetailResponse,
  type EvaluationRowResponse,
  type VerdictResponse,
  useApiErrorText,
} from "@/shared/api";
import { useFormat } from "@/shared/i18n";
import { ROUTES } from "@/shared/routes";
import {
  ListProgress,
  Badge,
  Button,
  cx,
  Disclosure,
  FormError,
  ListCard,
  ListCardSkeleton,
  Panel,
  Switch,
} from "@/shared/ui";

import { useCheckName } from "./checks-table";
import { isActive, ROWS_PER_PAGE, useEvaluationRows } from "./evaluation-queries";
import { scoreText, VARIANT_NAMES } from "./evaluation-style";

/** How the detail of a check reads: what was missing, or what was there. */
const DETAILS: Partial<Record<CheckKind, "missing" | "problem">> = {
  must_contain: "missing",
  found_documents: "missing",
  json: "problem",
};

/** Each question with the answers it got; opening one shows the answers side by side and why they scored so. */
export function AnswerRows({ evaluation }: { evaluation: EvaluationDetailResponse }) {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const [wantedPage, setPage] = useState(0);
  const [failedCriteria, setFailedCriteria] = useState(false);
  const questions = failedCriteria
    ? evaluation.failed_criteria
    : evaluation.answers / evaluation.variants.length / evaluation.repeats;
  const last = Math.max(0, Math.ceil(questions / ROWS_PER_PAGE) - 1);
  // Fewer questions can be left once answers are made again.
  const page = Math.min(wantedPage, last);
  const rows = useEvaluationRows(evaluation.id, {
    page,
    failedCriteria,
    active: isActive(evaluation.status),
  });

  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-base font-semibold">{t("evaluation.result.questions")}</h2>
        {evaluation.failed_criteria > 0 || failedCriteria ? (
          <label className="flex cursor-pointer items-center gap-2.5 text-sm">
            <Switch
              checked={failedCriteria}
              onCheckedChange={(checked) => {
                setFailedCriteria(checked);
                setPage(0);
              }}
            />
            {t("evaluation.result.onlyFailed", { count: evaluation.failed_criteria })}
          </label>
        ) : null}
      </div>
      <ListProgress pending={rows.isPlaceholderData} />
      <FormError>{rows.isError ? errorText(rows.error) : null}</FormError>
      {!rows.data && !rows.isError ? <ListCardSkeleton label={t("common.loading")} /> : null}
      {rows.data ? (
        <ListCard>
          {rows.data.map((row) => (
            <AnswerRow
              key={row.position}
              row={row}
              criteria={evaluation.criteria}
              checks={evaluation.checks}
              approaches={evaluation.approaches}
            />
          ))}
        </ListCard>
      ) : null}
      {last > 0 ? (
        <div className="flex items-center justify-end gap-3 text-sm text-muted">
          <span className="tabular-nums">
            {t("evaluation.result.page", { page: page + 1, total: last + 1 })}
          </span>
          <Button
            size="sm"
            variant="secondary"
            disabled={page === 0}
            onClick={() => setPage(page - 1)}
          >
            {t("evaluation.result.previous")}
          </Button>
          <Button
            size="sm"
            variant="secondary"
            disabled={page >= last}
            onClick={() => setPage(page + 1)}
          >
            {t("evaluation.result.next")}
          </Button>
        </div>
      ) : null}
    </section>
  );
}

/** One variant's answers to a question in a few words. Repeats count together. */
function useSummary() {
  const { t, i18n } = useTranslation();
  return (answers: EvaluationAnswerResponse[]) => {
    const done = answers.filter((answer) => answer.status === "done");
    const scores = new Map<string, number[]>();
    for (const [metric, score] of done.flatMap((answer) => Object.entries(answer.scores))) {
      scores.set(metric, [...(scores.get(metric) ?? []), score]);
    }
    const found = [...scores.values()].map((all) =>
      scoreText(all.reduce((sum, score) => sum + score, 0) / all.length, i18n.language),
    );
    const judged = done
      .flatMap((answer) => answer.verdicts)
      .filter(({ passed }) => passed !== null);
    if (judged.length > 0) {
      found.push(
        t("evaluation.result.criteriaMet", {
          passed: judged.filter(({ passed }) => passed).length,
          judged: judged.length,
        }),
      );
    }
    const checked = done.flatMap((answer) => answer.checks);
    if (checked.length > 0) {
      found.push(
        t("evaluation.checks.met", {
          passed: checked.filter(({ passed }) => passed).length,
          checked: checked.length,
        }),
      );
    }
    const other = answers.find((answer) => answer.status !== "done") ?? answers[0];
    return found.length > 0 || !other
      ? found.join(" · ")
      : t(`evaluation.answerStatus.${other.status}`);
  };
}

function AnswerRow({
  row,
  criteria,
  checks,
  approaches,
}: {
  row: EvaluationRowResponse;
  criteria: string[];
  checks: CheckBody[];
  approaches: ApproachResponse[];
}) {
  const { t } = useTranslation();
  const summaryOf = useSummary();
  const compares = row.answers.length > 1;
  const repeats = row.answers.some((answer) => answer.repeat > 1);
  const nameOf = ({ variant, repeat }: EvaluationAnswerResponse) =>
    `${VARIANT_NAMES[variant]}${repeats ? ` ${repeat}` : ""}`;
  return (
    <div className="px-4 pb-3 [&>div]:border-t-0">
      <Disclosure
        variant="inline"
        title={
          <span className="line-clamp-2 break-words">
            {row.position}. {row.question}
          </span>
        }
        description={approaches
          .map((_, variant) => {
            const answers = row.answers.filter((answer) => answer.variant === variant);
            return compares
              ? `${VARIANT_NAMES[variant]}: ${summaryOf(answers)}`
              : summaryOf(answers);
          })
          .join(" | ")}
      >
        {row.expected_answer ? (
          <Block title={t("evaluation.result.expected")} text={row.expected_answer} />
        ) : null}
        <div className={cx("grid gap-4", compares && "md:grid-cols-2")}>
          {row.answers.map((answer, index) => (
            <Answer
              key={index}
              answer={answer}
              checks={checks}
              approach={approaches[answer.variant]}
              criterionOf={({ criterion }) =>
                (criterion === null ? row.criterion : criteria[criterion]) ?? "–"
              }
              name={compares ? nameOf(answer) : undefined}
            />
          ))}
        </div>
      </Disclosure>
    </div>
  );
}

function Answer({
  answer,
  checks,
  approach,
  criterionOf,
  name,
}: {
  answer: EvaluationAnswerResponse;
  checks: CheckBody[];
  approach: ApproachResponse | undefined;
  criterionOf: (verdict: VerdictResponse) => string;
  name?: string;
}) {
  const { t, i18n } = useTranslation();
  const format = useFormat();
  const code = answer.error_code;
  const errorKey = `evaluation.answerErrors.${code}`;
  return (
    <Panel className="p-4!">
      {code ? (
        <p className="text-sm text-danger">
          {i18n.exists(errorKey)
            ? // The code comes from the server, so the key is only known at run time.
              t(errorKey as "evaluation.answerErrors.internal_error")
            : t("evaluation.answerFailed", { code })}
        </p>
      ) : null}
      <Block
        title={name ? `${name} · ${approach?.name ?? ""}` : t("evaluation.result.answer")}
        text={
          answer.answer ||
          (approach?.kind === "knowledge" ? t("evaluation.result.onlySearch") : "–")
        }
      />
      <div className="flex flex-wrap gap-1.5">
        {Object.entries(answer.scores).map(([metric, score]) => (
          <Badge key={metric}>
            {t(`evaluation.metrics.${metric as keyof EvaluationAnswerResponse["scores"]}.name`)}{" "}
            {scoreText(score, i18n.language)}
          </Badge>
        ))}
        {answer.problems.map(({ metric, problem }) => (
          <Badge key={metric} tone="warning">
            {t(`evaluation.metrics.${metric}.name`)}: {t(`evaluation.problems.${problem}`)}
          </Badge>
        ))}
      </div>
      {answer.checks.length > 0 ? <CheckResults results={answer.checks} checks={checks} /> : null}
      {answer.verdicts.length > 0 ? (
        <ul className="flex flex-col gap-3 text-sm">
          {answer.verdicts.map((verdict, index) => (
            <li key={index} className="flex flex-col items-start gap-1">
              <Verdict passed={verdict.passed} />
              <span className="font-medium break-words">{criterionOf(verdict)}</span>
              <span className="text-xs break-words text-muted">
                {verdict.problem ? t(`evaluation.problems.${verdict.problem}`) : verdict.reason}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
      <p className="flex flex-wrap gap-x-3 text-xs text-muted tabular-nums">
        <span>
          {t("evaluation.result.usageOfAnswer", {
            seconds: format.number(Math.round(answer.latency_ms / 100) / 10),
            tokens: format.number(answer.input_tokens + answer.output_tokens),
          })}
        </span>
        {approach?.kind === "workflow" && approach.id && answer.workflow_run_id ? (
          <Link
            href={ROUTES.workflowRuns(approach.id, answer.workflow_run_id)}
            className="text-primary hover:underline"
          >
            {t("evaluation.result.openRun")}
          </Link>
        ) : null}
      </p>
      {answer.tools.length > 0 ? (
        <p className="text-xs break-words text-muted">
          {t("evaluation.result.tools", { tools: answer.tools.join(", ") })}
        </p>
      ) : null}
      {answer.contexts.length > 0 ? (
        <Disclosure
          variant="inline"
          title={t("evaluation.result.contexts", { count: answer.contexts.length })}
        >
          <ol className="flex flex-col gap-3 text-xs text-muted">
            {answer.contexts.map((context, index) => (
              <li key={index} className="break-words whitespace-pre-wrap">
                {answer.documents[index] ? (
                  <span className="block font-medium text-foreground">
                    {answer.documents[index]}
                  </span>
                ) : null}
                {index + 1}. {context}
              </li>
            ))}
          </ol>
        </Disclosure>
      ) : null}
    </Panel>
  );
}

function CheckResults({
  results,
  checks,
}: {
  results: CheckResultResponse[];
  checks: CheckBody[];
}) {
  const { t } = useTranslation();
  const nameOf = useCheckName();
  return (
    <ul className="flex flex-col gap-2 text-sm">
      {results.map(({ check, passed, detail }) => {
        const chosen = checks[check];
        if (!chosen) return null;
        return (
          <li key={check} className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <Verdict passed={passed} />
            <span className="font-medium break-words">{nameOf(chosen)}</span>
            {detail ? (
              <span className="text-xs break-words text-muted">
                {t(`evaluation.checks.details.${DETAILS[chosen.kind] ?? "found"}`, { detail })}
              </span>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

function Verdict({ passed }: { passed: boolean | null }) {
  const { t } = useTranslation();
  if (passed === null) return <Badge tone="warning">{t("evaluation.result.notJudged")}</Badge>;
  return passed ? (
    <Badge tone="success">{t("evaluation.result.pass")}</Badge>
  ) : (
    <Badge tone="danger">{t("evaluation.result.fail")}</Badge>
  );
}

function Block({ title, text }: { title: string; text: string }) {
  return (
    <div className="flex flex-col gap-1 text-sm">
      <span className="text-xs font-medium text-muted">{title}</span>
      <p className="break-words whitespace-pre-wrap">{text}</p>
    </div>
  );
}
