"use client";

import { ArrowLeft, FlaskConical } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import type { WorkflowResponse } from "@/shared/api";
import { ROUTES } from "@/shared/routes";
import { RouteTabs, Tooltip } from "@/shared/ui";

import { EnabledSwitch } from "./enabled-switch";
import { WorkflowName } from "./workflow-name";

/**
 * The bar the Editor and Runs tabs share: back, name, the tabs, the on/off switch, then the tab's own actions. One
 * row from `xl` up; on a phone the tabs and the switch take a second row.
 */
export function WorkflowHeader({
  workflow,
  tab,
  status,
  children,
}: {
  workflow: WorkflowResponse;
  tab: "editor" | "runs";
  /** Short text beside the name, such as the save state. */
  status?: ReactNode;
  children?: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <header className="grid shrink-0 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-2 border-b border-border bg-surface px-3 py-2.5 xl:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)]">
      <div className="flex min-w-0 items-center gap-2">
        <Tooltip label={t("workflows.canvas.backToList")} side="bottom">
          <Link
            href={ROUTES.workflows}
            aria-label={t("workflows.canvas.backToList")}
            className="flex size-9 shrink-0 items-center justify-center rounded-control text-muted transition-colors hover-fill hover:text-foreground"
          >
            <ArrowLeft size={16} aria-hidden="true" />
          </Link>
        </Tooltip>
        <WorkflowName workflow={workflow} />
        <span role="status" className="shrink-0 text-xs text-muted max-sm:sr-only">
          {status}
        </span>
      </div>
      <RouteTabs
        ariaLabel={t("workflows.canvas.tabs")}
        variant="pill"
        className="justify-self-start rounded-control bg-foreground/5 p-1 max-xl:col-span-full max-xl:row-start-2 max-sm:[&_a]:px-2 max-sm:[&_a]:text-xs"
        items={[
          {
            href: ROUTES.workflow(workflow.id),
            label: t("workflows.canvas.editor"),
            active: tab === "editor",
          },
          {
            href: ROUTES.workflowRuns(workflow.id),
            label: t("workflows.runs"),
            active: tab === "runs",
          },
        ]}
      />
      <div className="contents xl:flex xl:items-center xl:justify-end xl:gap-2">
        <EnabledSwitch
          workflow={workflow}
          className="max-xl:col-start-2 max-xl:row-start-2 max-xl:justify-self-end max-sm:text-xs max-[360px]:[&>span:first-child]:sr-only"
        />
        <div className="flex items-center justify-end gap-1.5">
          <Tooltip label={t("evaluation.home.test")} side="bottom">
            <Link
              href={ROUTES.evaluationOf("workflow", workflow.id)}
              aria-label={t("evaluation.home.test")}
              className="flex size-9 shrink-0 items-center justify-center rounded-control text-muted transition-colors hover-fill hover:text-foreground"
            >
              <FlaskConical size={16} aria-hidden="true" />
            </Link>
          </Tooltip>
          {children}
        </div>
      </div>
    </header>
  );
}
