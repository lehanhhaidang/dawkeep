"use client";

import { useQueries } from "@tanstack/react-query";
import { useState } from "react";
import { Box, LayoutGrid, List, Radio } from "lucide-react";
import Link from "next/link";
import { useTranslation } from "react-i18next";

import { type AppResponse, getAppReadinessOptions, useApiErrorText } from "@/shared/api";
import { useFormat } from "@/shared/i18n";
import { TemplateSection } from "@/features/templates";
import {
  AgentAvatar,
  CatalogToolbar,
  NoResults,
  useCatalog,
  cx,
  CardGridSkeleton,
  FormError,
  PageHeader,
} from "@/shared/ui";

import { useAppDeployments, useApps } from "./app-queries";
import { toFix } from "./app-readiness";
import { CreateAppDialog } from "./create-app-dialog";

export function AppsPage() {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const apps = useApps();

  return (
    <>
      <PageHeader title={t("apps.title")} actions={<CreateAppDialog />} />
      <FormError>{apps.isError ? errorText(apps.error) : null}</FormError>
      {!apps.data && !apps.isError ? (
        <CardGridSkeleton cards={3} label={t("common.loading")} />
      ) : null}
      {apps.data?.length === 0 ? (
        <p className="rounded-panel border border-border bg-surface px-4 py-8 text-center text-sm text-muted">
          {t("apps.empty")}
        </p>
      ) : null}
      {apps.data?.length ? <AppsGrid apps={apps.data} /> : null}
      <TemplateSection kind="agent" />
    </>
  );
}

function AppsGrid({ apps }: { apps: AppResponse[] }) {
  const { t } = useTranslation();
  const catalog = useCatalog();
  const [list, setList] = useState(false);
  const queries = useQueries({
    queries: apps.map((app) => getAppReadinessOptions({ path: { app_id: app.id } })),
  });
  const rows = apps.map((app, index) => {
    const result = queries[index];
    const fixes = result?.data ? toFix(result.data) : undefined;
    const state = readinessState(fixes);
    return { app, state, fixes, loading: result?.isPending };
  });
  const visible = rows.filter(({ app, state }) =>
    catalog.matches(state, app.name + " " + (app.model.model ?? "")),
  );
  return (
    <>
      <CatalogToolbar
        catalog={catalog}
        search={t("catalog.searchAgents")}
        filters={[
          { value: "all", label: t("catalog.all"), count: apps.length },
          {
            value: "ready",
            label: t("readiness.ready"),
            count: rows.filter((x) => x.state === "ready").length,
          },
          {
            value: "setup",
            label: t("catalog.setup"),
            count: rows.filter((x) => x.state === "setup").length,
          },
        ]}
      >
        <LayoutSwitch list={list} setList={setList} />
      </CatalogToolbar>
      {!visible.length && <NoResults reset={catalog.reset} />}
      <div className={list ? "grid gap-2" : "grid gap-4 sm:grid-cols-2 xl:grid-cols-3"}>
        {visible.map(({ app, fixes, loading }) => (
          <AgentCard key={app.id} app={app} list={list} fixes={fixes} loading={loading} />
        ))}
      </div>
    </>
  );
}

function readinessState(fixes: number | undefined) {
  if (fixes === undefined) return "unknown";
  return fixes > 0 ? "setup" : "ready";
}

function LayoutSwitch({ list, setList }: { list: boolean; setList: (value: boolean) => void }) {
  const { t } = useTranslation();
  return (
    <div className="flex rounded-lg border border-border p-0.5">
      {([LayoutGrid, List] as const).map((Icon, i) => (
        <button
          type="button"
          key={i}
          aria-label={i ? t("catalog.list") : t("catalog.grid")}
          aria-pressed={list === Boolean(i)}
          onClick={() => setList(Boolean(i))}
          className="cursor-pointer rounded-control p-2 text-muted transition-[color,background-color,scale] duration-150 hover:text-foreground active:scale-95 aria-pressed:bg-foreground/8 aria-pressed:text-foreground motion-reduce:transition-none motion-reduce:active:scale-100"
        >
          <Icon size={16} />
        </button>
      ))}
    </div>
  );
}

function AgentStatus({
  fixes,
  loading,
  list,
}: {
  fixes?: number;
  loading?: boolean;
  list: boolean;
}) {
  const { t } = useTranslation();
  const unknown = loading ? t("catalog.checking") : t("catalog.unknown");
  const status = fixes === 0 ? t("readiness.ready") : t("readiness.toFix", { count: fixes ?? 0 });
  const tone = { unknown: "text-muted", setup: "text-danger", ready: "text-success" };
  return (
    <span
      className={cx(
        "flex items-center gap-1.5 text-xs font-medium",
        list ? "col-start-2 row-start-2 lg:col-start-3 lg:row-start-1" : "justify-self-end",
        tone[readinessState(fixes)],
      )}
    >
      <span className="size-1.5 rounded-full bg-current" />
      {fixes === undefined ? unknown : status}
    </span>
  );
}

function AgentCard({
  app,
  list,
  fixes,
  loading,
}: {
  app: AppResponse;
  list: boolean;
  fixes?: number;
  loading?: boolean;
}) {
  const { t } = useTranslation();
  const format = useFormat();
  return (
    <Link
      href={`/agents/${app.id}`}
      className={cx(
        "grid min-w-0 items-center gap-x-3 rounded-xl border border-border bg-surface shadow-xs transition-colors hover:border-primary/50 motion-reduce:transition-none",
        list
          ? "grid-cols-[auto_minmax(0,1fr)] gap-y-2 p-4 lg:grid-cols-[auto_minmax(0,1fr)_auto_auto]"
          : "grid-cols-[auto_1fr] gap-y-4 p-5 pb-0",
      )}
    >
      <AgentAvatar id={app.id} small={list} />
      <AgentStatus fixes={fixes} loading={loading} list={list} />
      <div
        className={list ? "col-start-2 row-start-1 min-w-0" : "col-span-full min-w-0 self-start"}
      >
        <h2 className="font-semibold tracking-tight wrap-anywhere">{app.name}</h2>
        <p className="mt-1 flex items-center gap-1.5 text-[13px] text-muted wrap-anywhere">
          <Box size={15} className="shrink-0" />
          {app.model.model ?? "—"}
        </p>
      </div>
      <div
        className={cx(
          "flex flex-wrap items-center justify-between gap-2 text-xs text-muted tabular-nums",
          list
            ? "col-span-full lg:col-span-1 lg:ml-5 lg:flex-col lg:items-end"
            : "col-span-full mt-auto border-t border-border py-3.5",
        )}
      >
        <time dateTime={app.created_at} title={t("apps.created")}>
          {format.dateTime(app.created_at)}
        </time>
        <EnabledDeployments appId={app.id} />
      </div>
    </Link>
  );
}

function EnabledDeployments({ appId }: { appId: string }) {
  const { t } = useTranslation();
  const deployments = useAppDeployments(appId);
  if (!deployments.data) return null;
  const count = deployments.data.filter((deployment) => deployment.enabled).length;
  return (
    <span className="inline-flex items-center gap-1.5">
      <Radio size={15} />
      {t("apps.deploymentsOn")}: {count}
    </span>
  );
}
