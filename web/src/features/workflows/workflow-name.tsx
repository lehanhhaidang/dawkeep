"use client";

import { Pencil } from "lucide-react";
import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { useApiErrorText, type WorkflowResponse } from "@/shared/api";
import { Input, Tooltip, useToast } from "@/shared/ui";

import { useRenameWorkflow } from "./workflow-queries";

const MAX_NAME = 100;

/** The workflow's name, renamed in place: Enter or leaving the field saves, Escape keeps the old name. */
export function WorkflowName({ workflow }: { workflow: WorkflowResponse }) {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const toast = useToast();
  const rename = useRenameWorkflow();
  const [editing, setEditing] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const refocus = useRef(false);
  /** The last name the API refused, which was reported already. */
  const refused = useRef<string | null>(null);

  /** The focus goes back to the name, unless the admin already moved on. */
  function close() {
    refocus.current = document.activeElement === input.current;
    refused.current = null;
    setEditing(false);
  }

  function save({ leaving = false } = {}) {
    if (rename.isPending || !input.current) return;
    const name = input.current.value.trim();
    if (!name || name === workflow.name || (leaving && name === refused.current)) {
      close();
      return;
    }
    rename.mutate(
      // The API replaces both fields, so the description goes along unchanged.
      { path: { workflow_id: workflow.id }, body: { name, description: workflow.description } },
      {
        onSuccess: close,
        onError: (error) => {
          refused.current = name;
          toast.add({ title: errorText(error) });
        },
      },
    );
  }

  if (!editing) {
    return (
      <h1 className="min-w-0 text-[15px] font-semibold tracking-tight">
        <Tooltip label={t("workflows.rename")} side="bottom">
          <button
            type="button"
            ref={(button) => {
              if (button && refocus.current) button.focus();
              refocus.current = false;
            }}
            onClick={() => setEditing(true)}
            className="group flex max-w-full cursor-text items-center gap-1.5 rounded-control px-1.5 py-1 hover-fill"
          >
            <span className="truncate">{workflow.name}</span>
            <Pencil
              size={13}
              aria-hidden="true"
              className="shrink-0 text-muted opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100"
            />
          </button>
        </Tooltip>
      </h1>
    );
  }
  return (
    <form
      className="min-w-0 flex-1"
      onSubmit={(event) => {
        event.preventDefault();
        save();
      }}
    >
      <Input
        ref={input}
        aria-label={t("fields.name")}
        defaultValue={workflow.name}
        maxLength={MAX_NAME}
        readOnly={rename.isPending}
        autoFocus
        autoComplete="off"
        onFocus={(event) => event.currentTarget.select()}
        onKeyDown={(event) => {
          if (event.key === "Escape" && !rename.isPending) close();
        }}
        onBlur={() => save({ leaving: true })}
        className="max-w-80 font-semibold"
      />
    </form>
  );
}
