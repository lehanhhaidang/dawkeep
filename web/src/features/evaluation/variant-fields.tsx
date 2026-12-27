"use client";

import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useApps } from "@/features/apps";
import { ModelChoiceFields } from "@/features/providers";
import { Panel, SelectField, TextareaField } from "@/shared/ui";

import {
  type AgentDraft,
  EMPTY_AGENT,
  EMPTY_KNOWLEDGE,
  EMPTY_WORKFLOW,
  type KnowledgeDraft,
  type VariantDraft,
  type WorkflowDraft,
} from "./evaluation-draft";
import { useAgentPrompt } from "./evaluation-queries";
import { KnowledgeVariantFields } from "./knowledge-variant-fields";
import { WorkflowVariantFields } from "./workflow-variant-fields";

const EMPTY = { agent: EMPTY_AGENT, workflow: EMPTY_WORKFLOW, knowledge: EMPTY_KNOWLEDGE };
const MAX_PROMPT_LENGTH = 100_000;

/** What one variant asks: an agent, with its own or another prompt and model, or a workflow. */
export function VariantFields({
  title,
  description,
  value,
  columns,
  actions,
  onChange,
}: {
  title: string;
  description?: string;
  value: VariantDraft;
  /** Inputs of the chosen cases; undefined while none are chosen. */
  columns: readonly string[] | undefined;
  actions?: React.ReactNode;
  onChange: (value: VariantDraft) => void;
}) {
  const { t } = useTranslation();
  return (
    <Panel title={title} description={description} actions={actions} layout="split">
      <SelectField
        label={t("evaluation.new.kind")}
        value={value.kind}
        onValueChange={(kind) => onChange({ id: value.id, ...EMPTY[kind as VariantDraft["kind"]] })}
        options={[
          { value: "agent", label: t("evaluation.new.agent") },
          { value: "workflow", label: t("evaluation.new.workflow") },
          { value: "knowledge", label: t("evaluation.new.knowledge") },
        ]}
      />
      {value.kind === "agent" ? (
        <AgentFields
          value={value}
          onChange={(change: Partial<AgentDraft>) => onChange({ ...value, ...change })}
        />
      ) : null}
      {value.kind === "workflow" ? (
        <WorkflowVariantFields
          value={value}
          columns={columns}
          onChange={(change: Partial<WorkflowDraft>) => onChange({ ...value, ...change })}
        />
      ) : null}
      {value.kind === "knowledge" ? (
        <KnowledgeVariantFields
          value={value}
          onChange={(change: Partial<KnowledgeDraft>) => onChange({ ...value, ...change })}
        />
      ) : null}
    </Panel>
  );
}

function AgentFields({
  value,
  onChange,
}: {
  value: AgentDraft;
  onChange: (change: Partial<AgentDraft>) => void;
}) {
  const { t } = useTranslation();
  const apps = useApps();
  const prompt = useAgentPrompt(value.appId);
  const [half, setHalf] = useState(value.model);
  return (
    <>
      <SelectField
        label={t("evaluation.new.agent")}
        value={value.appId}
        placeholder={t("evaluation.new.chooseAgent")}
        // Another agent has another prompt, so the one tried with the last agent no longer fits.
        onValueChange={(appId) => onChange({ appId, prompt: null })}
        options={(apps.data ?? []).map((app) => ({ value: app.id, label: app.name }))}
      />
      {value.appId ? (
        <>
          <SelectField
            label={t("evaluation.new.prompt")}
            value={value.prompt === null ? "published" : "custom"}
            disabled={!prompt.data}
            onValueChange={(next) =>
              // The draft is what the admin is most likely trying out.
              onChange({ prompt: next === "custom" ? (prompt.data?.draft ?? "") : null })
            }
            options={[
              { value: "published", label: t("evaluation.new.publishedPrompt") },
              { value: "custom", label: t("evaluation.new.customPrompt") },
            ]}
          />
          {value.prompt === null ? null : (
            <TextareaField
              label={t("evaluation.new.customPrompt")}
              description={t("evaluation.new.customPromptHint")}
              rows={8}
              maxLength={MAX_PROMPT_LENGTH}
              value={value.prompt}
              onChange={(event) => onChange({ prompt: event.target.value })}
            />
          )}
          <ModelChoiceFields
            value={half ?? { provider: null, model: null }}
            emptyLabel={t("evaluation.new.agentModel")}
            onCommit={({ provider, model }) => {
              const chosen = provider && model ? { provider, model } : null;
              setHalf(chosen);
              onChange({ model: chosen });
            }}
          />
        </>
      ) : null}
    </>
  );
}
