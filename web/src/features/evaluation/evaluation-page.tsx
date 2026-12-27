"use client";

import { FlaskConical, ListChecks, Scale } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { type EvaluationResponse, useApiErrorText } from "@/shared/api";
import { useFormat } from "@/shared/i18n";
import { ROUTES } from "@/shared/routes";
import {
  Badge,
  CardGrid,
  FormError,
  GRID_CARD_CLASS,
  ListCard,
  ListCardSkeleton,
  PageHeader,
  Tabs,
} from "@/shared/ui";

import { approachNames, useApproachDetail } from "./approach-name";
import { useEvaluations } from "./evaluation-queries";
import { STATUS_TONES } from "./evaluation-style";
import { IdeasList } from "./ideas-list";
import { QuestionSets } from "./question-sets";

const TABS = ["ideas", "runs", "sets"] as const;
const ACTIONS = [
  { key: "test", Icon: FlaskConical, href: ROUTES.evaluationNew },
  { key: "compare", Icon: Scale, href: ROUTES.evaluationCompare },
  { key: "cases", Icon: ListChecks, href: ROUTES.questionSets },
] as const;

/** Where a test starts, what was tested so far, and the cases for it (specs P7-02 and EV-06). */
export function EvaluationPage() {
  const { t } = useTranslation();
  const wanted = useSearchParams().get("tab");
  const [tab, setTab] = useState<string>(TABS.find((name) => name === wanted) ?? "ideas");
  return (
    <>
      <PageHeader title={t("evaluation.title")} description={t("evaluation.description")} />
      <CardGrid>
        {ACTIONS.map(({ key, Icon, href }) => (
          <Link
            key={key}
            href={href}
            className={GRID_CARD_CLASS}
            onClick={key === "cases" ? () => setTab("sets") : undefined}
          >
            <Icon size={20} aria-hidden="true" className="text-primary dark:text-focus" />
            <span className="flex flex-col gap-1">
              <span className="font-semibold">{t(`evaluation.home.${key}`)}</span>
              <span className="text-sm text-muted">{t(`evaluation.home.${key}Hint`)}</span>
            </span>
          </Link>
        ))}
      </CardGrid>
      <Tabs
        label={t("evaluation.title")}
        value={tab}
        onValueChange={setTab}
        items={[
          {
            value: "ideas",
            label: t("evaluation.home.ideas"),
            content: <Evaluations as="ideas" />,
          },
          { value: "runs", label: t("evaluation.runs"), content: <Evaluations as="runs" /> },
          { value: "sets", label: t("evaluation.sets.title"), content: <QuestionSets /> },
        ]}
      />
    </>
  );
}

function Evaluations({ as }: { as: "ideas" | "runs" }) {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const evaluations = useEvaluations();
  if (evaluations.isError) return <FormError>{errorText(evaluations.error)}</FormError>;
  if (!evaluations.data) return <ListCardSkeleton label={t("common.loading")} />;
  if (evaluations.data.length === 0) {
    return (
      <p className="rounded-panel border border-border bg-surface px-4 py-8 text-center text-sm text-muted">
        {t("evaluation.empty")}
      </p>
    );
  }
  if (as === "ideas") return <IdeasList evaluations={evaluations.data} />;
  return (
    <ListCard>
      {evaluations.data.map((evaluation) => (
        <EvaluationRow key={evaluation.id} evaluation={evaluation} />
      ))}
    </ListCard>
  );
}

function EvaluationRow({ evaluation }: { evaluation: EvaluationResponse }) {
  const { t } = useTranslation();
  const format = useFormat();
  const detail = useApproachDetail();
  return (
    <div className="relative flex min-w-0 flex-wrap items-center gap-3 px-5 py-4 text-sm transition-colors hover-fill">
      <div className="flex min-w-0 flex-1 flex-col">
        <Link
          href={ROUTES.evaluation(evaluation.id)}
          className="truncate font-semibold after:absolute after:inset-0"
        >
          {approachNames(evaluation.approaches)} · {evaluation.question_set_name}
        </Link>
        <span className="truncate text-xs text-muted">
          {[...new Set(evaluation.approaches.map(detail))].join(", ")}
        </span>
      </div>
      <span className="hidden shrink-0 text-xs text-muted tabular-nums sm:block">
        {t("evaluation.progress", { done: evaluation.done, total: evaluation.answers })}
      </span>
      <Badge tone={STATUS_TONES[evaluation.status]}>
        {t(`evaluation.status.${evaluation.status}`)}
      </Badge>
      <span className="hidden w-40 shrink-0 text-right text-xs text-muted tabular-nums md:block">
        {format.dateTime(evaluation.created_at)}
      </span>
    </div>
  );
}
