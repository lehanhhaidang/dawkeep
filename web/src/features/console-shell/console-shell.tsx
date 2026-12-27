"use client";

import { usePathname } from "next/navigation";
import { type ReactNode, useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { SessionGuard } from "@/features/session";
import { SetupAgentLauncher } from "@/features/setup-agent";
import { cx, PageTrailProvider } from "@/shared/ui";
import { ROUTE_PATTERNS, ROUTES } from "@/shared/routes";
import { SIDEBAR_CHANGE_EVENT, SIDEBAR_STORAGE_KEY } from "@/shared/storage";
import { CatalogHeader } from "./catalog-header";
import { WorkspaceNavigation } from "./workspace-navigation";
import { WorkspaceSidebar } from "./workspace-sidebar";
import { sectionFor, TOGGLE_SIDEBAR_KEY } from "./navigation";
declare global {
  interface Window {
    Dawkeep?: {
      init: (config: {
        appCode: string;
        siteKey?: string;
        getSession?: () => Promise<{ token: string; expiresIn: number }>;
        container?: HTMLElement;
        title?: string;
      }) => { destroy: () => void };
    };
  }
}

const APP_DETAIL_PATH = ROUTE_PATTERNS.appOrWorkflowDetail;

/**
 * Frame of every signed-in page. The workspace navigation stays expanded by default — even inside
 * an app — and collapses into a 60px icon rail only when the admin toggles it (button or `[` key),
 * remembering that choice in localStorage. The workflow editor needs the width, so it starts there with the rail and
 * leaves the remembered choice alone.
 */
export function ConsoleShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const directory = pathname.startsWith(ROUTES.settings) ? undefined : sectionFor(pathname);
  const inApp = APP_DETAIL_PATH.test(pathname);
  const inWorkflow = ROUTE_PATTERNS.workflowDetail.test(pathname);
  const [expanded, toggle] = useSidebarExpanded(inWorkflow);

  return (
    <SessionGuard>
      <WorkspaceNavigation>
        <div
          className={cx(
            "flex flex-col md:flex-row",
            // The workflow pages fill the window and scroll inside their own panels.
            inWorkflow ? "h-dvh overflow-hidden" : "min-h-screen",
          )}
        >
          <WorkspaceSidebar expanded={expanded} onToggle={toggle} />
          <main
            className={
              inApp || directory
                ? "flex min-h-0 min-w-0 flex-1 flex-col"
                : "mx-auto flex w-full max-w-6xl min-w-0 flex-1 flex-col gap-6 px-4 py-6 md:px-8 md:py-9"
            }
          >
            {directory && !inApp ? (
              <PageTrailProvider>
                <div className="flex min-w-0 flex-1 flex-col bg-surface">
                  <CatalogHeader section={directory} />
                  <div
                    key={directory.href}
                    className="motion-safe:animate-tab-in mx-auto flex w-full max-w-[1240px] min-w-0 flex-col gap-5 px-4 py-6 md:px-8 md:py-9 xl:px-12"
                  >
                    {children}
                  </div>
                </div>
              </PageTrailProvider>
            ) : (
              children
            )}
          </main>
          <SetupAgentLauncher docked={inWorkflow} />
        </div>
      </WorkspaceNavigation>
    </SessionGuard>
  );
}

function readSidebarExpanded(): boolean {
  try {
    return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) !== "false";
  } catch {
    return true;
  }
}

function subscribeSidebarExpanded(onChange: () => void): () => void {
  window.addEventListener("storage", onChange);
  window.addEventListener(SIDEBAR_CHANGE_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(SIDEBAR_CHANGE_EVENT, onChange);
  };
}

/**
 * Expanded by default; toggled via button or `[` and remembered across reloads. While `compact`, it starts collapsed
 * and a toggle lasts only until the admin leaves the compact pages.
 */
function useSidebarExpanded(compact: boolean): [boolean, () => void] {
  const remembered = useSyncExternalStore(
    subscribeSidebarExpanded,
    readSidebarExpanded,
    () => true,
  );
  const [opened, setOpened] = useState(false);
  if (!compact && opened) setOpened(false);

  const toggle = useCallback(() => {
    if (compact) {
      setOpened((value) => !value);
      return;
    }
    try {
      window.localStorage.setItem(SIDEBAR_STORAGE_KEY, String(!readSidebarExpanded()));
    } catch {
      // Storage may be unavailable in private browsing.
    }
    window.dispatchEvent(new Event(SIDEBAR_CHANGE_EVENT));
  }, [compact]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key !== TOGGLE_SIDEBAR_KEY || event.metaKey || event.ctrlKey || event.altKey) {
        return;
      }
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, textarea, select, [contenteditable='true']")) return;
      event.preventDefault();
      toggle();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [toggle]);

  return [compact ? opened : remembered, toggle];
}
