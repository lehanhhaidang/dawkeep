"use client";

import { Gauge, ListChecks, MessageSquareText } from "lucide-react";
import { useTranslation } from "react-i18next";

import { ModelChoiceFields } from "@/features/providers";
import type { MetricResponse, QuestionSetResponse } from "@/shared/api";
import { PairedModelFields, Panel, Switch } from "@/shared/ui";

import { CheckTiles } from "./check-tiles";
import { ChecksFields } from "./checks-fields";
import { CriteriaFields } from "./criteria-fields";
import {
  type EvaluationDraft,
  needsJudge,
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

/** Ways to check that need nobody, each in a tile that stays closed until it is wanted. */
export function ScoringCards({ draft, metrics, set, onChange }: Props) {
  const { t } = useTranslation();
  const facts = useFactsOfVariants(draft.variants);
  const steps = [
    ...new Map(
      [...facts.values()].flatMap((found) => found.steps).map((step) => [step.key, step]),
    ).values(),
  ];
  return (
    <>
      <Panel title={t("evaluation.new.scoring")} description={t("evaluation.new.scoringHint")}>
        <label className="flex cursor-pointer items-start gap-3 text-sm">
          <Switch
            checked={draft.sameMeaning}
            onCheckedChange={(sameMeaning) => onChange({ sameMeaning })}
            aria-label={t("evaluation.new.sameMeaning")}
          />
          <span className="flex flex-col gap-0.5">
            <span className="font-medium">{t("evaluation.new.sameMeaning")}</span>
            <span className="text-xs text-muted">{t("evaluation.new.sameMeaningHint")}</span>
          </span>
        </label>
      </Panel>
      <CheckTiles
        tiles={[
          {
            key: "checks",
            icon: ListChecks,
            title: t("evaluation.checks.title"),
            hint: t("evaluation.new.checksShort"),
            count: draft.checks.length,
            settings: (
              <ChecksFields
                checks={draft.checks}
                steps={steps}
                onChange={(checks) => onChange({ checks })}
              />
            ),
          },
          {
            key: "criteria",
            icon: MessageSquareText,
            title: t("evaluation.new.criteria"),
            hint: t("evaluation.new.criteriaShort"),
            count: writtenCriteria(draft).length,
            settings: (
              <CriteriaFields
                criteria={draft.criteria}
                ofQuestions={set?.with_criterion ?? 0}
                onChange={(criteria) => onChange({ criteria })}
              />
            ),
          },
          {
            key: "scores",
            icon: Gauge,
            title: t("evaluation.new.scores"),
            hint: t("evaluation.new.scoresHint"),
            count: draft.metrics.length,
            settings: (
              <div className="grid gap-6 lg:grid-cols-2">
                <MetricFields
                  metrics={metrics}
                  chosen={draft.metrics}
                  hasExpectedAnswers={set === undefined || set.with_expected_answer > 0}
                  onChange={(next) => onChange({ metrics: next })}
                />
              </div>
            ),
          },
        ]}
      />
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
