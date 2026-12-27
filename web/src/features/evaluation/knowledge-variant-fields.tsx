"use client";

import { useTranslation } from "react-i18next";

import { CheckboxField, Field, FieldControl, SelectField } from "@/shared/ui";

import type { KnowledgeDraft } from "./evaluation-draft";
import { useSearchableBases } from "./evaluation-queries";

const METHODS = ["hybrid", "vector", "full_text"] as const;

/** Search on its own: which knowledge bases, and how they are searched. */
export function KnowledgeVariantFields({
  value,
  onChange,
}: {
  value: KnowledgeDraft;
  onChange: (change: Partial<KnowledgeDraft>) => void;
}) {
  const { t } = useTranslation();
  const bases = useSearchableBases();
  return (
    <>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1.5 text-sm font-medium">{t("evaluation.new.knowledgeBases")}</legend>
        {bases.data?.length === 0 ? (
          <p className="text-xs text-muted">{t("evaluation.new.noKnowledgeBases")}</p>
        ) : null}
        {(bases.data ?? []).map((base) => (
          <CheckboxField
            key={base.id}
            label={base.name}
            checked={value.baseIds.includes(base.id)}
            onCheckedChange={(checked) =>
              onChange({
                baseIds: checked
                  ? [...value.baseIds, base.id]
                  : value.baseIds.filter((id) => id !== base.id),
              })
            }
          />
        ))}
        <p className="text-xs text-muted">{t("evaluation.new.searchHint")}</p>
      </fieldset>
      <div className="grid gap-4 sm:grid-cols-3">
        <SelectField
          label={t("evaluation.new.method")}
          value={value.method}
          onValueChange={(method) => onChange({ method: method as KnowledgeDraft["method"] })}
          options={METHODS.map((method) => ({
            value: method,
            label: t(`evaluation.new.methods.${method}`),
          }))}
        />
        <Field label={t("evaluation.new.topK")}>
          <FieldControl
            type="number"
            min={1}
            max={20}
            value={value.topK}
            onChange={(event) => onChange({ topK: event.target.value })}
          />
        </Field>
        <Field label={t("evaluation.new.threshold")}>
          <FieldControl
            type="number"
            min={0}
            max={1}
            step={0.05}
            value={value.threshold}
            onChange={(event) => onChange({ threshold: event.target.value })}
          />
        </Field>
      </div>
    </>
  );
}
