"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { type QuestionSetResponse, useApiErrorText } from "@/shared/api";
import { ROUTES } from "@/shared/routes";
import {
  PageTrail,
  Button,
  FormError,
  PageHeader,
  Panel,
  PanelSkeleton,
  SelectField,
  Switch,
} from "@/shared/ui";

import {
  draftFrom,
  type EvaluationDraft,
  MAX_VARIANTS,
  REPEATS,
  usableMetrics,
  type VariantDraft,
  withAnother,
} from "./evaluation-draft";
import { useInputColumns, useMetrics, useQuestionSets } from "./evaluation-queries";
import { QUIET_LINK_BUTTON_CLASS, VARIANT_NAMES } from "./evaluation-style";
import { ScoringCards } from "./scoring-cards";
import { StartCard } from "./start-card";
import { VariantFields } from "./variant-fields";

/** Fewer cases first: one shows whether the setup works at all. */
const FIRST = [1, 5] as const;

/** One card per question: what to test, on which cases, how to check, and what it costs. */
export function NewEvaluationPage() {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const params = useSearchParams();
  const metrics = useMetrics();
  const sets = useQuestionSets();
  const [draft, setDraft] = useState(() =>
    draftFrom({
      compare: params.get("mode") === "compare",
      agent: params.get("agent"),
      workflow: params.get("workflow"),
    }),
  );
  const change = (next: Partial<EvaluationDraft>) =>
    setDraft((current) => ({ ...current, ...next }));
  const columns = useInputColumns(draft.setId);
  const error = metrics.error ?? sets.error;
  const set = sets.data?.find((item) => item.id === draft.setId);
  const title = t(draft.variants.length > 1 ? "evaluation.home.compare" : "evaluation.home.test");

  return (
    <>
      <PageTrail items={[{ label: title }]} />
      <PageHeader title={title} description={t("evaluation.new.description")} />
      <FormError>{error ? errorText(error) : null}</FormError>
      {!error && (!metrics.data || !sets.data) ? <PanelSkeleton lines={3} /> : null}
      {metrics.data && sets.data ? (
        <>
          <Variants
            variants={draft.variants}
            columns={columns}
            // What was confirmed belongs to the workflows chosen then.
            onChange={(variants) => change({ variants, confirmActions: false })}
          />
          <CasesPanel
            draft={draft}
            sets={sets.data.filter((item) => item.status === "ready")}
            onChange={change}
          />
          <ScoringCards draft={draft} metrics={metrics.data} set={set} onChange={change} />
          <StartCard
            draft={draft}
            metrics={usableMetrics(draft, metrics.data, set)}
            set={set}
            onChange={change}
          />
        </>
      ) : null}
    </>
  );
}

function Variants({
  variants,
  columns,
  onChange,
}: {
  variants: VariantDraft[];
  columns: readonly string[] | undefined;
  onChange: (variants: VariantDraft[]) => void;
}) {
  const { t } = useTranslation();
  const compares = variants.length > 1;
  return (
    <>
      {variants.map((variant, index) => (
        <VariantFields
          key={variant.id}
          title={
            compares
              ? t("evaluation.variant", { name: VARIANT_NAMES[index] })
              : t("evaluation.new.answersWith")
          }
          description={
            compares
              ? index === 0
                ? t("evaluation.new.baselineHint")
                : undefined
              : t("evaluation.new.answersWithHint")
          }
          value={variant}
          columns={columns}
          onChange={(next) =>
            onChange(variants.map((current) => (current.id === variant.id ? next : current)))
          }
          actions={
            compares ? (
              <Button
                size="sm"
                variant="secondary"
                onClick={() => onChange(variants.filter(({ id }) => id !== variant.id))}
              >
                {t("common.remove")}
              </Button>
            ) : null
          }
        />
      ))}
      {variants.length < MAX_VARIANTS ? (
        <div>
          <Button variant="secondary" onClick={() => onChange(withAnother(variants))}>
            {t("evaluation.new.compare")}
          </Button>
        </div>
      ) : null}
    </>
  );
}

function CasesPanel({
  draft,
  sets,
  onChange,
}: {
  draft: EvaluationDraft;
  sets: QuestionSetResponse[];
  onChange: (change: Partial<EvaluationDraft>) => void;
}) {
  const { t } = useTranslation();
  const workflow = draft.variants.find((variant) => variant.kind === "workflow");
  const set = sets.find((item) => item.id === draft.setId);
  const version = workflow?.version ? `?version=${workflow.version}` : "";
  return (
    <Panel
      layout="split"
      title={t("evaluation.new.subject")}
      description={t("evaluation.new.subjectHint")}
    >
      <SelectField
        label={t("evaluation.new.questions")}
        description={sets.length === 0 ? t("evaluation.new.noSets") : undefined}
        value={draft.setId}
        disabled={sets.length === 0}
        placeholder={t("evaluation.new.chooseQuestions")}
        onValueChange={(setId) => onChange({ setId })}
        options={sets.map((item) => ({
          value: item.id,
          label: `${item.name} (${t("evaluation.sets.size", { count: item.questions })})`,
        }))}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        {set && set.questions > 1 ? (
          <SelectField
            label={t("evaluation.new.first")}
            description={t("evaluation.new.firstHint")}
            value={String(draft.first ?? "all")}
            onValueChange={(first) => onChange({ first: first === "all" ? null : Number(first) })}
            options={[
              { value: "all", label: t("evaluation.new.allCases", { count: set.questions }) },
              ...FIRST.filter((count) => count < set.questions).map((count) => ({
                value: String(count),
                label: t("evaluation.new.firstCases", { count }),
              })),
            ]}
          />
        ) : null}
        <SelectField
          label={t("evaluation.new.repeats")}
          description={t("evaluation.new.repeatsHint")}
          value={String(draft.repeats)}
          onValueChange={(repeats) => onChange({ repeats: Number(repeats) })}
          options={REPEATS.map((count) => ({
            value: String(count),
            label: t("evaluation.new.times", { count }),
          }))}
        />
      </div>
      <div className="flex flex-wrap gap-2">
        <a href={ROUTES.questionSets} className={QUIET_LINK_BUTTON_CLASS}>
          {t("evaluation.new.addCases")}
        </a>
        {workflow?.workflowId ? (
          <a
            href={`/console/api/evaluation/workflows/${workflow.workflowId}/template${version}`}
            download
            className={QUIET_LINK_BUTTON_CLASS}
          >
            {t("evaluation.new.workflowTemplate")}
          </a>
        ) : null}
      </div>
      {draft.variants.some((variant) => variant.kind === "agent") ? (
        <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-border p-3 text-sm transition-colors hover-fill has-checked:border-primary/45 has-checked:bg-primary/5">
          <Switch
            checked={draft.useTools}
            onCheckedChange={(useTools) => onChange({ useTools })}
            aria-label={t("evaluation.new.useTools")}
          />
          <span className="flex flex-col gap-0.5">
            <span className="font-medium">{t("evaluation.new.useTools")}</span>
            <span className="text-xs text-muted">{t("evaluation.new.useToolsHint")}</span>
          </span>
        </label>
      ) : null}
    </Panel>
  );
}
