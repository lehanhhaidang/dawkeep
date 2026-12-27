"use client";

import { useTranslation } from "react-i18next";

import type { CheckKind, StepFactResponse } from "@/shared/api";
import { Button, Field, FieldControl, SelectField, TextareaField } from "@/shared/ui";

import { CHECK_KINDS, type CheckDraft, EMPTY_CHECK, MAX_CHECKS } from "./check-draft";

const MAX_TEXT = 500;

/** Rules for every answer that need no judge. */
export function ChecksFields({
  checks,
  steps,
  onChange,
}: {
  checks: readonly CheckDraft[];
  /** Steps of the chosen workflows whose value can be looked at. */
  steps: readonly StepFactResponse[];
  onChange: (checks: CheckDraft[]) => void;
}) {
  const { t } = useTranslation();
  return (
    <fieldset className="flex min-w-0 flex-col gap-3">
      <legend className="mb-1 text-sm font-medium">{t("evaluation.checks.title")}</legend>
      <p className="text-xs text-muted">{t("evaluation.checks.hint")}</p>
      {checks.map((check, index) => (
        <div
          key={check.id}
          className="flex flex-col gap-3 rounded-lg border border-border p-3 sm:flex-row sm:items-start"
        >
          <div className="flex min-w-0 flex-1 flex-col gap-3">
            <SelectField
              label={t("evaluation.checks.check", { number: index + 1 })}
              description={t(`evaluation.checks.kinds.${check.kind}.hint`)}
              value={check.kind}
              onValueChange={(kind) =>
                onChange(
                  checks.map((item) =>
                    item.id === check.id
                      ? { ...EMPTY_CHECK, id: item.id, kind: kind as CheckKind }
                      : item,
                  ),
                )
              }
              options={CHECK_KINDS.map((kind) => ({
                value: kind,
                label: t(`evaluation.checks.kinds.${kind}.name`),
              }))}
            />
            <CheckSetting
              check={check}
              steps={steps}
              onChange={(change) =>
                onChange(
                  checks.map((item) => (item.id === check.id ? { ...item, ...change } : item)),
                )
              }
            />
          </div>
          <Button
            size="sm"
            variant="ghost"
            aria-label={t("evaluation.checks.remove", { number: index + 1 })}
            onClick={() => onChange(checks.filter((item) => item.id !== check.id))}
          >
            {t("common.remove")}
          </Button>
        </div>
      ))}
      {checks.length < MAX_CHECKS ? (
        <div>
          <Button
            size="sm"
            variant="secondary"
            onClick={() =>
              onChange([
                ...checks,
                { ...EMPTY_CHECK, id: Math.max(-1, ...checks.map((item) => item.id)) + 1 },
              ])
            }
          >
            {t("evaluation.checks.add")}
          </Button>
        </div>
      ) : null}
    </fieldset>
  );
}

function CheckSetting({
  check,
  steps,
  onChange,
}: {
  check: CheckDraft;
  steps: readonly StepFactResponse[];
  onChange: (change: Partial<CheckDraft>) => void;
}) {
  const { t } = useTranslation();
  switch (check.kind) {
    case "contains":
    case "not_contains":
      return (
        <Field label={t("evaluation.checks.text")}>
          <FieldControl
            value={check.text}
            maxLength={MAX_TEXT}
            onChange={(event) => onChange({ text: event.target.value })}
          />
        </Field>
      );
    case "max_seconds":
    case "max_tokens":
      return (
        <Field
          label={t(`evaluation.checks.${check.kind === "max_seconds" ? "seconds" : "tokens"}`)}
        >
          <FieldControl
            type="number"
            min={0}
            step="any"
            value={check.number}
            onChange={(event) => onChange({ number: event.target.value })}
          />
        </Field>
      );
    case "json":
      return (
        <TextareaField
          label={t("evaluation.checks.schema")}
          description={t("evaluation.checks.schemaHint")}
          rows={4}
          value={check.schema}
          onChange={(event) => onChange({ schema: event.target.value })}
        />
      );
    case "step_gives": {
      const chosen = steps.find((step) => step.key === check.step);
      return (
        <div className="grid gap-3 sm:grid-cols-2">
          <SelectField
            label={t("evaluation.checks.step")}
            description={steps.length === 0 ? t("evaluation.checks.noSteps") : undefined}
            disabled={steps.length === 0}
            value={check.step}
            placeholder={t("evaluation.checks.chooseStep")}
            onValueChange={(step) =>
              onChange({ step, path: steps.find((item) => item.key === step)?.paths[0] ?? null })
            }
            options={steps.map((step) => ({ value: step.key, label: step.name }))}
          />
          <SelectField
            label={t("evaluation.checks.path")}
            disabled={!chosen}
            value={check.path}
            placeholder="–"
            onValueChange={(path) => onChange({ path })}
            options={(chosen?.paths ?? []).map((path) => ({ value: path, label: path }))}
          />
        </div>
      );
    }
    default:
      return null;
  }
}
