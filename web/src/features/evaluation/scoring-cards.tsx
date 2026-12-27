"use client";

import { useTranslation } from "react-i18next";

import { ModelChoiceFields } from "@/features/providers";
import type { MetricResponse, QuestionSetResponse } from "@/shared/api";
import { CheckboxField, Disclosure, PairedModelFields, Panel, SelectField } from "@/shared/ui";

import { ChecksFields } from "./checks-fields";
import { CriteriaFields } from "./criteria-fields";
import {
  type EvaluationDraft,
  needsJudge,
  REPEATS,
  usableMetrics,
  writtenCriteria,
} from "./evaluation-draft";
import { useEmbeddingProviders, useFactsOfVariants } from "./evaluation-queries";
import { MetricFields } from "./metric-fields";

type Props = {
  draft: EvaluationDraft;
  metrics: MetricResponse[];
  set: QuestionSetResponse | undefined;
  onChange: (change: Partial<EvaluationDraft>) => void;
};

/** Ways to check that need nobody, each in a card that stays closed until it is wanted. */
export function ScoringCards({ draft, metrics, set, onChange }: Props) {
  const { t } = useTranslation();
  const facts = useFactsOfVariants(draft.variants);
  const steps = [
    ...new Map(
      [...facts.values()].flatMap((found) => found.steps).map((step) => [step.key, step]),
    ).values(),
  ];
  const chosen = (count: number) => (count > 0 ? t("evaluation.new.chosen", { count }) : undefined);
  return (
    <>
      <Panel title={t("evaluation.new.scoring")} description={t("evaluation.new.scoringHint")}>
        <CheckboxField
          label={t("evaluation.new.sameMeaning")}
          checked={draft.sameMeaning}
          onCheckedChange={(sameMeaning) => onChange({ sameMeaning })}
        />
        <p className="text-xs text-muted">{t("evaluation.new.sameMeaningHint")}</p>
      </Panel>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Disclosure
          title={t("evaluation.checks.title")}
          description={t("evaluation.checks.hint")}
          badge={chosen(draft.checks.length)}
        >
          <ChecksFields
            checks={draft.checks}
            steps={steps}
            onChange={(checks) => onChange({ checks })}
          />
        </Disclosure>
        <Disclosure
          title={t("evaluation.new.criteria")}
          description={t("evaluation.new.criteriaHint")}
          badge={chosen(writtenCriteria(draft).length)}
        >
          <CriteriaFields
            criteria={draft.criteria}
            ofQuestions={set?.with_criterion ?? 0}
            onChange={(criteria) => onChange({ criteria })}
          />
        </Disclosure>
        <Disclosure
          title={t("evaluation.new.scores")}
          description={t("evaluation.new.scoresHint")}
          badge={chosen(draft.metrics.length)}
        >
          <MetricFields
            metrics={metrics}
            chosen={draft.metrics}
            hasExpectedAnswers={set === undefined || set.with_expected_answer > 0}
            onChange={(next) => onChange({ metrics: next })}
          />
        </Disclosure>
        <Disclosure
          title={t("evaluation.new.repeats")}
          description={t("evaluation.new.repeatsHint")}
          badge={
            draft.repeats > 1 ? t("evaluation.new.times", { count: draft.repeats }) : undefined
          }
        >
          <SelectField
            label={t("evaluation.new.repeats")}
            value={String(draft.repeats)}
            onValueChange={(repeats) => onChange({ repeats: Number(repeats) })}
            options={REPEATS.map((count) => ({
              value: String(count),
              label: t("evaluation.new.times", { count }),
            }))}
          />
        </Disclosure>
      </div>
      <Models draft={draft} metrics={metrics} set={set} onChange={onChange} />
    </>
  );
}

/** Only shown while something chosen above needs a model. */
function Models({ draft, metrics, set, onChange }: Props) {
  const { t } = useTranslation();
  const embeddings = useEmbeddingProviders();
  const usable = usableMetrics(draft, metrics, set);
  const embeds = usable.some((metric) => metric.needs_embedding);
  return (
    <>
      {needsJudge(draft, usable, set) ? (
        <Panel
          layout="split"
          title={t("evaluation.new.judge")}
          description={t("evaluation.new.judgeHint")}
        >
          <ModelChoiceFields
            value={draft.judge ?? { provider: null, model: null }}
            emptyLabel={t("evaluation.new.chooseModel")}
            onCommit={({ provider, model }) =>
              onChange({ judge: provider && model ? { provider, model } : null })
            }
          />
        </Panel>
      ) : null}
      {embeds ? (
        <Panel
          layout="split"
          title={t("evaluation.new.embedding")}
          description={t("evaluation.new.embeddingHint")}
        >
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
        </Panel>
      ) : null}
    </>
  );
}
