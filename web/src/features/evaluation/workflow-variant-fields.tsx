"use client";

import { useTranslation } from "react-i18next";

import { useApiErrorText } from "@/shared/api";
import { FormError, SelectField } from "@/shared/ui";

import { type WorkflowDraft, workflowProblem } from "./evaluation-draft";
import { useAskableWorkflows, useVersions, useWorkflowFacts } from "./evaluation-queries";

const DRAFT = "draft";

/** Which workflow a variant asks, which version of it, and where the question goes. */
export function WorkflowVariantFields({
  value,
  onChange,
}: {
  value: WorkflowDraft;
  onChange: (change: Partial<WorkflowDraft>) => void;
}) {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const workflows = useAskableWorkflows();
  const versions = useVersions(value.workflowId);
  const facts = useWorkflowFacts(value.workflowId, value.version);
  const problem = facts.data ? workflowProblem(facts.data, value.questionField) : null;
  const problemText =
    problem && problem !== "questionField"
      ? t(`evaluation.new.workflowProblems.${problem}`, { steps: facts.data?.waits.join(", ") })
      : null;
  const asksField = facts.data && !facts.data.takes_chat && facts.data.text_fields.length > 1;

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
