"use client";

import { useTranslation } from "react-i18next";

import { useApiErrorText } from "@/shared/api";
import { FormError, SelectField } from "@/shared/ui";

import { missingFields, type WorkflowDraft, workflowProblem } from "./evaluation-draft";
import { useAskableWorkflows, useVersions, useWorkflowFacts } from "./evaluation-queries";

const DRAFT = "draft";

/** Which workflow a variant asks, which version of it, and where the question goes. */
export function WorkflowVariantFields({
  value,
  columns,
  onChange,
}: {
  value: WorkflowDraft;
  /** Inputs of the chosen cases; undefined while none are chosen. */
  columns: readonly string[] | undefined;
  onChange: (change: Partial<WorkflowDraft>) => void;
}) {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const workflows = useAskableWorkflows();
  const versions = useVersions(value.workflowId);
  const facts = useWorkflowFacts(value.workflowId, value.version);
  const problem = facts.data
    ? workflowProblem(facts.data, value.questionField, columns ?? [])
    : null;
  // Which fields are still empty is only known with the cases.
  const shown = problem === "otherInputs" && !columns ? null : problem;
  const problemText =
    facts.data && shown && shown !== "questionField"
      ? t(`evaluation.new.workflowProblems.${shown}`, {
          steps: facts.data.waits.join(", "),
          fields: missingFields(facts.data, columns ?? []).join(", "),
        })
      : null;
  const asksField =
    facts.data &&
    !facts.data.takes_chat &&
    facts.data.text_fields.length > 1 &&
    (value.questionField !== null || problem === "questionField");

  return (
    <>
      <SelectField
        label={t("evaluation.new.workflow")}
        value={value.workflowId}
        placeholder={t("evaluation.new.chooseWorkflow")}
        onValueChange={(workflowId) => {
          const chosen = workflows.data?.find((item) => item.id === workflowId);
          onChange({
            workflowId,
            version: chosen?.published_version ?? null,
            questionField: null,
          });
        }}
        options={(workflows.data ?? []).map((item) => ({ value: item.id, label: item.name }))}
      />
      {value.workflowId ? (
        <SelectField
          label={t("evaluation.new.version")}
          value={value.version === null ? DRAFT : String(value.version)}
          onValueChange={(next) =>
            onChange({ version: next === DRAFT ? null : Number(next), questionField: null })
          }
          options={[
            { value: DRAFT, label: t("evaluation.draftVersion") },
            ...(versions.data ?? []).map(({ version }) => ({
              value: String(version),
              label: t("workflows.version", { version }),
            })),
          ]}
        />
      ) : null}
      {asksField ? (
        <SelectField
          label={t("evaluation.new.questionField")}
          description={t("evaluation.new.questionFieldHint")}
          value={value.questionField ?? facts.data.default_field}
          placeholder={t("evaluation.new.chooseField")}
          onValueChange={(questionField) => onChange({ questionField })}
          options={facts.data.text_fields.map((name) => ({ value: name, label: name }))}
        />
      ) : null}
      <FormError>{facts.isError ? errorText(facts.error) : problemText}</FormError>
    </>
  );
}
