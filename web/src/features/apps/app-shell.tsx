"use client";

import { Menu } from "@base-ui/react/menu";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  BarChart3,
  BookOpen,
  Check,
  ChevronsUpDown,
  Cpu,
  FlaskConical,
  Globe,
  MessagesSquare,
  Settings,
  Sparkles,
  Wrench,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { type MouseEvent, type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";

import { type AppResponse, listAppDeploymentsOptions, useApiErrorText } from "@/shared/api";
import { ROUTES } from "@/shared/routes";
import {
  PendingDestination,
  AgentAvatar,
  Breadcrumbs,
  type BreadcrumbItem,
  cx,
  FormError,
  ListCardSkeleton,
  revealNavigationLink,
  Skeleton,
} from "@/shared/ui";

import { useApp, useApps } from "./app-queries";
import { ReadinessBadge, useRefreshReadinessOnChange } from "./app-readiness";

/** Sections of an app, grouped like Vercel's project sidebar: what you build, then what you ship. */
const APP_NAV_GROUPS = [
  {
    label: "appNav.build",
    items: [
      { segment: "", label: "appNav.overview", icon: Activity },
      { segment: "prompt", label: "appNav.prompt", icon: Sparkles },
      { segment: "model", label: "appNav.model", icon: Cpu },
      { segment: "knowledge", label: "appNav.knowledge", icon: BookOpen },
      { segment: "tools", label: "appNav.tools", icon: Wrench },
    ],
  },
  {
    label: "appNav.ship",
    items: [
      { segment: "deployments", label: "appNav.deployments", icon: Globe },
      { segment: "conversations", label: "appNav.conversations", icon: MessagesSquare },
      { segment: "usage", label: "appNav.usage", icon: BarChart3 },
      { segment: "settings", label: "appNav.settings", icon: Settings },
    ],
  },
] as const;
const APP_NAV = [...APP_NAV_GROUPS[0].items, ...APP_NAV_GROUPS[1].items] as const;

/** Top-level section of the current app path, e.g. `deployments` for `/agents/1/deployments/2`. */
function sectionOf(pathname: string, base: string): string {
  if (!pathname.startsWith(`${base}/`)) return "";
  return pathname.slice(base.length + 1).split("/")[0] ?? "";
}

function isPlainLeftClick(event: MouseEvent<HTMLAnchorElement>): boolean {
  return event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey;
}

/** Frame of every page inside an app: flush section panel on the left, one top bar + canvas on the right. */
export function AppShell({ appId, children }: { appId: string; children: ReactNode }) {
  const errorText = useApiErrorText();
  const app = useApp(appId);
  const pathname = usePathname();
  useRefreshReadinessOnChange(appId);
  const base = `/agents/${appId}`;
  const widthClass = sectionOf(pathname, base) === "prompt" ? "max-w-6xl" : "max-w-5xl";

  return (
    <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
      <aside className="flex min-w-0 shrink-0 flex-col gap-2 border-b border-border bg-surface px-3 py-3 lg:sticky lg:top-0 lg:h-screen lg:w-[210px] lg:gap-5 lg:overflow-y-auto lg:border-r lg:border-b-0">
        <AppSwitcher appId={appId} appName={app.data?.name} />
        <AppNav base={base} />
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <AppTopBar
          appId={appId}
          appLabel={app.data ? app.data.name : <Skeleton className="h-4 w-24" />}
          widthClass={widthClass}
        />
        <div
          key={pathname}
          className={cx(
            "mx-auto flex w-full min-w-0 flex-1 flex-col gap-6 px-4 py-6 animate-tab-in motion-reduce:animate-none md:px-8",
            widthClass,
          )}
        >
          <FormError>{app.isError ? errorText(app.error) : null}</FormError>
          {children}
        </div>
      </div>
    </div>
  );
}

/** Grouped section links; the clicked link highlights at once, before the route finishes loading. */
function AppNav({ base }: { base: string }) {
  const { t } = useTranslation();
  const pathname = usePathname();
  const [pending, setPending] = useState<{ from: string; to: string } | null>(null);
  const current = sectionOf(pathname, base);
  const visual = pending && pending.from === pathname ? pending.to : current;

  return (
    <nav
      data-navigation-strip=""
      aria-label={t("appNav.label")}
      className="relative flex min-w-0 gap-2 max-lg:overflow-x-scroll lg:flex-col lg:gap-5"
    >
      {APP_NAV_GROUPS.map((group) => (
        <div key={group.label} className="flex shrink-0 gap-0.5 lg:flex-col">
          <span className="px-2.5 pb-1 text-xs font-medium text-muted max-lg:sr-only">
            {t(group.label)}
          </span>
          {group.items.map((item) => {
            const Icon = item.icon;
            const href = item.segment ? `${base}/${item.segment}` : base;
            const active = visual === item.segment;
            return (
              <Link
                key={item.segment}
                href={href}
                ref={current === item.segment ? revealNavigationLink : undefined}
                aria-current={current === item.segment ? "page" : undefined}
                onClick={(event) => {
                  if (item.segment !== current && isPlainLeftClick(event)) {
                    setPending({ from: pathname, to: item.segment });
                  }
                }}
                className={cx(
                  "flex h-9 items-center gap-2.5 rounded-control px-2.5 text-[13px]",
                  "transition-colors duration-150 motion-reduce:transition-none",
                  active
                    ? "bg-primary/10 font-semibold text-primary dark:text-focus"
                    : "text-muted hover-fill hover:text-foreground",
                )}
              >
                <Icon size={15} aria-hidden="true" className="shrink-0" />
                <span className="truncate">{t(item.label)}</span>
                <PendingDestination />
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
}

/** Current app name with a menu to jump to the same section of another app. */
function AppSwitcher({ appId, appName }: { appId: string; appName: string | undefined }) {
  const { t } = useTranslation();
  const pathname = usePathname();
  const apps = useApps();
  const section = sectionOf(pathname, `/agents/${appId}`);

  return (
    <Menu.Root>
      <Menu.Trigger
        aria-label={t("appNav.switchApp")}
        className="flex h-11 w-full cursor-pointer items-center justify-between gap-2 rounded-lg border border-border bg-surface px-2 shadow-xs text-left transition-colors hover-fill data-popup-open:bg-foreground/5 motion-reduce:transition-none"
      >
        <span className="flex min-w-0 items-center gap-2">
          <AgentAvatar id={appId} small />
          <span className="truncate text-sm font-semibold">
            {appName ?? <Skeleton className="h-4 w-28" />}
          </span>
        </span>
        <ChevronsUpDown size={14} aria-hidden="true" className="shrink-0 text-muted" />
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Positioner align="start" sideOffset={4} className="z-50">
          <Menu.Popup
            className={cx(
              "max-h-(--available-height) max-w-(--available-width) overflow-y-auto w-(--anchor-width) min-w-52 border border-border bg-surface p-1 shadow-md outline-hidden",
              "popup-fade popup-list",
            )}
          >
            <Menu.Group>
              <Menu.GroupLabel className="px-2 pt-1 pb-1.5 text-[10px] font-semibold tracking-wider text-muted uppercase">
                {t("appNav.switchApp")}
              </Menu.GroupLabel>
              {(apps.data ?? []).map((other) => (
                <Menu.LinkItem
                  key={other.id}
                  closeOnClick
                  render={
                    <Link
                      href={section ? `/agents/${other.id}/${section}` : `/agents/${other.id}`}
                    />
                  }
                  className="flex cursor-pointer items-center justify-between gap-2 px-2 py-1.5 text-[13px] outline-hidden select-none popup-option"
                >
                  <span className={cx("truncate", other.id === appId && "font-medium")}>
                    {other.name}
                  </span>
                  {other.id === appId ? (
                    <Check size={14} aria-hidden="true" className="shrink-0 text-muted" />
                  ) : null}
                </Menu.LinkItem>
              ))}
            </Menu.Group>
            <Menu.Separator className="my-1 h-px bg-border" />
            <Menu.LinkItem
              closeOnClick
              render={<Link href="/agents" />}
              className="flex cursor-pointer items-center justify-between gap-2 px-2 py-1.5 text-[13px] text-muted outline-hidden select-none popup-option data-highlighted:text-foreground"
            >
              {t("appNav.allApps")}
              <ArrowRight size={13} aria-hidden="true" className="shrink-0" />
            </Menu.LinkItem>
          </Menu.Popup>
        </Menu.Positioner>
      </Menu.Portal>
    </Menu.Root>
  );
}

function AppTopBar({
  appId,
  appLabel,
  widthClass,
}: {
  appId: string;
  appLabel: ReactNode;
  widthClass: string;
}) {
  const { t } = useTranslation();
  const pathname = usePathname();
  const base = `/agents/${appId}`;
  const deploymentId = pathname.match(/^\/agents\/[^/]+\/deployments\/([^/]+)/)?.[1];
  const segment = sectionOf(pathname, base);
  const section = segment ? APP_NAV.find((item) => item.segment === segment) : undefined;

  const items: BreadcrumbItem[] = [{ label: t("nav.apps"), href: "/agents" }];
  let backHref: string | undefined;
  let backLabel: string | undefined;

  if (deploymentId) {
    backHref = `${base}/deployments`;
    backLabel = t("deployments.back");
    items.push(
      { label: appLabel, href: base },
      { label: t("appNav.deployments"), href: backHref },
      { label: <DeploymentCrumbLabel appId={appId} deploymentId={deploymentId} /> },
    );
  } else if (section) {
    items.push({ label: appLabel, href: base }, { label: t(section.label) });
  } else {
    items.push({ label: appLabel }, { label: t("appNav.overview") });
  }

  return (
    <div className="sticky top-0 z-20 shrink-0 border-b border-border bg-surface/95 backdrop-blur-sm">
      <div
        className={cx(
          "mx-auto flex min-h-14 w-full min-w-0 flex-wrap items-center justify-between gap-2 px-4 py-2 md:px-8",
          widthClass,
        )}
      >
        <Breadcrumbs
          ariaLabel={t("nav.breadcrumb")}
          backHref={backHref}
          backLabel={backLabel}
          items={items}
        />
        <div className="flex items-center gap-2">
          <Link
            href={ROUTES.evaluationOf("agent", appId)}
            className="inline-flex h-8 items-center gap-1.5 rounded-control border border-border px-3 text-sm font-medium hover-fill"
          >
            <FlaskConical size={14} aria-hidden="true" />
            {t("evaluation.testThis")}
          </Link>
          <ReadinessBadge appId={appId} />
        </div>
      </div>
    </div>
  );
}

function DeploymentCrumbLabel({ appId, deploymentId }: { appId: string; deploymentId: string }) {
  const { t } = useTranslation();
  const deployments = useQuery(listAppDeploymentsOptions({ path: { app_id: appId } }));
  if (deploymentId === "console") return t("deployments.kinds.console");
  const match = deployments.data?.find((d) => d.id === deploymentId);
  if (match?.kind === "console") return t("deployments.kinds.console");
  return match ? match.name : <Skeleton className="h-4 w-24" />;
}

/** Renders `children` with the loaded app, or a skeleton while it loads. */
export function WithApp({
  appId,
  children,
}: {
  appId: string;
  children: (app: AppResponse) => ReactNode;
}) {
  const { t } = useTranslation();
  const app = useApp(appId);
  if (!app.data) {
    return app.isError ? null : (
      <div
        role="status"
        aria-label={t("common.loading")}
        className="skeleton-reveal flex flex-col gap-6"
      >
        <div className="flex flex-col gap-1.5">
          <Skeleton className="h-7 w-40" />
          <Skeleton className="h-4 w-72 max-w-full" />
        </div>
        <ListCardSkeleton rows={3} dot={false} />
      </div>
    );
  }
  return <>{children(app.data)}</>;
}
