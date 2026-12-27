"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ModelChoiceFields } from "@/features/providers";
import { type MetricResponse, type QuestionSetResponse, useApiErrorText } from "@/shared/api";
import { useFormat } from "@/shared/i18n";
import { ROUTES } from "@/shared/routes";
import {
  Breadcrumbs,
  Button,
  CheckboxField,
  FormError,
  PageHeader,
  PairedModelFields,
  Panel,
  PanelSkeleton,
  SelectField,
  Switch,
} from "@/shared/ui";

import { ChecksFields } from "./checks-fields";
import { CriteriaFields } from "./criteria-fields";
import {
  costOf,
  EMPTY_DRAFT,
  type EvaluationCost,
  type EvaluationDraft,
  MAX_VARIANTS,
  needsJudge,
  REPEATS,
  requestOf,
  usableMetrics,
  type VariantDraft,
  withAnother,
} from "./evaluation-draft";
import {
  useEmbeddingProviders,
  useFactsOfVariants,
  useMetrics,
  useQuestionSets,
  useStartEvaluation,
} from "./evaluation-queries";
import { VARIANT_NAMES } from "./evaluation-style";
import { MetricFields } from "./metric-fields";
import { VariantFields } from "./variant-fields";

type Change = (change: Partial<EvaluationDraft>) => void;

/** Choose questions, what to ask them, and how to score it; the cost shows before anything runs. */
export function NewEvaluationPage() {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const metrics = useMetrics();
  const sets = useQuestionSets();
  const [draft, setDraft] = useState(EMPTY_DRAFT);
  const change: Change = (next) => setDraft((current) => ({ ...current, ...next }));
  const error = metrics.error ?? sets.error;
  const set = sets.data?.find((item) => item.id === draft.setId);

  return (
    <>
      <Breadcrumbs
        ariaLabel={t("nav.breadcrumb")}
        backHref={ROUTES.evaluations}
        backLabel={t("evaluation.title")}
        items={[
          { label: t("evaluation.title"), href: ROUTES.evaluations },
          { label: t("evaluation.new.title") },
        ]}
      />
      <PageHeader title={t("evaluation.new.title")} description={t("evaluation.new.description")} />
      <FormError>{error ? errorText(error) : null}</FormError>
      {!error && (!metrics.data || !sets.data) ? <PanelSkeleton lines={3} /> : null}
      {metrics.data && sets.data ? (
        <>
          <SubjectPanel
            draft={draft}
            sets={sets.data.filter((item) => item.status === "ready")}
            onChange={change}
          />
          <Variants
            variants={draft.variants}
            // What was confirmed belongs to the workflows chosen then.
            onChange={(variants) => change({ variants, confirmActions: false })}
          />
          <ScoringPanel draft={draft} metrics={metrics.data} set={set} onChange={change} />
          <StartPanel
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

function SubjectPanel({
  draft,
  sets,
  onChange,
}: {
  draft: EvaluationDraft;
  sets: QuestionSetResponse[];
  onChange: Change;
}) {
  const { t } = useTranslation();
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
        options={sets.map((set) => ({
          value: set.id,
          label: `${set.name} (${t("evaluation.sets.size", { count: set.questions })})`,
        }))}
      />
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

function Variants({
  variants,
  onChange,
}: {
  variants: VariantDraft[];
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
          description={compares && index === 0 ? t("evaluation.new.baselineHint") : undefined}
          value={variant}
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

function ScoringPanel({
  draft,
  metrics,
  set,
  onChange,
}: {
  draft: EvaluationDraft;
  metrics: MetricResponse[];
  set: QuestionSetResponse | undefined;
  onChange: Change;
}) {
  const { t } = useTranslation();
  const embeddings = useEmbeddingProviders();
  const usable = usableMetrics(draft, metrics, set);
  const facts = useFactsOfVariants(draft.variants);
  const steps = [
    ...new Map(
      [...facts.values()].flatMap((found) => found.steps).map((step) => [step.key, step]),
    ).values(),
  ];
  return (
    <Panel
      layout="split"
      title={t("evaluation.new.scoring")}
      description={t("evaluation.new.scoringHint")}
    >
      <MetricFields
        metrics={metrics}
        chosen={draft.metrics}
        hasExpectedAnswers={set === undefined || set.with_expected_answer > 0}
        onChange={(chosen) => onChange({ metrics: chosen })}
      />
      <CriteriaFields
        criteria={draft.criteria}
        ofQuestions={set?.with_criterion ?? 0}
        onChange={(criteria) => onChange({ criteria })}
      />
      <ChecksFields
        checks={draft.checks}
        steps={steps}
        onChange={(checks) => onChange({ checks })}
      />
      {needsJudge(draft, usable, set) ? (
        <fieldset className="flex min-w-0 flex-col gap-2.5">
          <legend className="mb-1 text-sm font-medium">{t("evaluation.new.judge")}</legend>
          <p className="text-xs text-muted">{t("evaluation.new.judgeHint")}</p>
          <ModelChoiceFields
            value={draft.judge ?? { provider: null, model: null }}
            emptyLabel={t("evaluation.new.chooseModel")}
            onCommit={({ provider, model }) =>
              onChange({ judge: provider && model ? { provider, model } : null })
            }
          />
        </fieldset>
      ) : null}
      {usable.some((metric) => metric.needs_embedding) ? (
        <fieldset className="flex min-w-0 flex-col gap-2.5">
          <legend className="mb-1 text-sm font-medium">{t("evaluation.new.embedding")}</legend>
          <p className="text-xs text-muted">{t("evaluation.new.embeddingHint")}</p>
          <PairedModelFields
            provider={draft.embedding?.provider ?? null}
            model={draft.embedding?.model ?? null}
            loading={!embeddings.data && !embeddings.isError}
            emptyLabel={t("evaluation.new.chooseModel")}
            options={(embeddings.data ?? []).map((item) => ({
              value: item.name,
              label: item.configured
                ? item.label
                : t("model.notConfigured", { provider: item.label }),
            }))}
            providerLabel={t("model.provider")}
            modelLabel={t("model.model")}
            modelPlaceholder="text-embedding-3-small"
            fixedModelsByProvider={Object.fromEntries(
              (embeddings.data ?? [])
                .filter((item) => item.models?.length)
                .map((item) => [item.name, item.models ?? []]),
            )}
            onCommit={({ provider, model }) =>
              onChange({ embedding: provider && model ? { provider, model } : null })
            }
          />
        </fieldset>
      ) : null}
    </Panel>
  );
}

function StartPanel({
  draft,
  metrics,
  set,
  onChange,
}: {
  draft: EvaluationDraft;
  metrics: MetricResponse[];
  set: QuestionSetResponse | undefined;
  onChange: Change;
}) {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const router = useRouter();
  const start = useStartEvaluation();
  const facts = useFactsOfVariants(draft.variants);
  const request = requestOf(draft, metrics, set, facts);
  const writes = [...new Set([...facts.values()].flatMap((found) => found.writes))];
  const cost = set ? costOf(draft, metrics, set) : null;

  return (
    <Panel>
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
