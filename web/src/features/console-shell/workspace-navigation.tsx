"use client";

import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { PendingDestination } from "@/shared/ui";
import { usePathname } from "next/navigation";
import { createContext, use, useState, type ComponentProps, type ReactNode } from "react";
import {
  listAppsOptions,
  listKnowledgeBasesOptions,
  listWorkflowsOptions,
  listToolPluginsOptions,
  listConnectionsOptions,
  listChannelsOptions,
  listEvaluationsOptions,
} from "@/shared/api";
import { ROUTES } from "@/shared/routes";

// These are the same read-only queries each list subscribes to on mount.
// Only cold lists may hold a transition. A stale cache is immediately usable.
function prepare(client: QueryClient, href: string) {
  switch (href) {
    case ROUTES.agents:
    case ROUTES.auditLog:
      return client.ensureQueryData(listAppsOptions());
    case ROUTES.knowledge:
      return client.ensureQueryData(listKnowledgeBasesOptions());
    case ROUTES.workflows:
      return client.ensureQueryData(listWorkflowsOptions());
    case ROUTES.tools:
      return client.ensureQueryData(listToolPluginsOptions());
    case ROUTES.connections:
      return Promise.all([
        client.ensureQueryData(listChannelsOptions()),
        client.ensureQueryData(listConnectionsOptions()),
      ]);
    case ROUTES.evaluations:
      return client.ensureQueryData(listEvaluationsOptions());
    default:
      return undefined;
  }
}

type Visit = { href: string; ready: Promise<void> };
const VisitContext = createContext<(visit: Visit | null) => void>(() => {});

/** Let Next own history and cancellation. Suspend only the destination render, never the current page. */
export function WorkspaceNavigation({ children }: { children: ReactNode }) {
  const [visit, setVisit] = useState<Visit | null>(null);
  const pathname = usePathname();
  if (visit?.href === pathname) use(visit.ready);
  function track(next: Visit | null) {
    setVisit(next);
    if (next)
      void next.ready.then(() => setVisit((current) => (current === next ? null : current)));
  }
  return (
    <VisitContext value={track}>
      <div className="route-progress" aria-hidden="true" data-loading={visit ? true : undefined} />
      {children}
    </VisitContext>
  );
}

export function WorkspaceLink({
  href,
  children,
  ...props
}: Omit<ComponentProps<typeof Link>, "href"> & { href: string }) {
  const client = useQueryClient();
  const track = use(VisitContext);
  const pathname = usePathname();
  function warm() {
    if (href !== pathname) void prepare(client, href)?.catch(() => undefined);
  }
  function navigate() {
    const request = href === pathname ? undefined : prepare(client, href);
    if (!request) {
      track(null);
      return;
    }
    // A slow/offline request eventually falls back to the page's own loading and error UI.
    const ready = new Promise<void>((resolve) => {
      const timer = setTimeout(resolve, 3000);
      const settle = () => {
        clearTimeout(timer);
        resolve();
      };
      void request.then(settle, settle);
    });
    track({ href, ready });
  }
  return (
    <Link {...props} href={href} onMouseEnter={warm} onFocus={warm} onNavigate={navigate}>
      {children}
      <PendingDestination />
    </Link>
  );
}
