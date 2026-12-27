"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { useCurrentAdmin } from "@/features/session";
import { ROUTES } from "@/shared/routes";
import { PendingDestination, cx, revealNavigationLink } from "@/shared/ui";

const GROUPS = [
  {
    label: "settings.groups.account",
    items: [{ href: ROUTES.settingsAccount, label: "settings.nav.account" }],
  },
  {
    label: "settings.groups.workspace",
    items: [
      { href: ROUTES.settingsGeneral, label: "settings.nav.general" },
      { href: ROUTES.providers, label: "nav.providers" },
      { href: ROUTES.members, label: "nav.members" },
      { href: ROUTES.settingsUploads, label: "settings.nav.uploads" },
      { href: ROUTES.settingsSandbox, label: "tools.tabs.sandbox" },
      { href: ROUTES.settingsUsage, label: "settings.usage.title" },
    ],
  },
] as const;

/** Only for whoever runs the server; the API answers 404 to everyone else. */
const SYSTEM_GROUP = {
  label: "settings.groups.system",
  items: [
    { href: ROUTES.systemWorkspaces, label: "system.workspaces.title" },
    { href: ROUTES.systemProviders, label: "system.providers.title" },
    { href: ROUTES.systemLimits, label: "system.limits.title" },
    { href: ROUTES.systemSignUp, label: "system.signUp.title" },
  ],
} as const;

/** Every setting that is not about one agent, knowledge base, or workflow, behind one menu (spec P6-10). */
export function SettingsLayout({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const pathname = usePathname();
  const admin = useCurrentAdmin();
  const groups = admin.is_system_admin ? [...GROUPS, SYSTEM_GROUP] : GROUPS;

  return (
    <div className="flex min-w-0 flex-col gap-5 lg:flex-row lg:gap-8">
      <aside
        data-navigation-strip=""
        className="flex min-w-0 shrink-0 gap-3 max-lg:relative max-lg:overflow-x-scroll lg:sticky lg:top-7 lg:w-48 lg:flex-col lg:gap-5 lg:self-start"
      >
        {groups.map((group) => (
          <div key={group.label} className="flex shrink-0 flex-col gap-1">
            <p
              aria-hidden="true"
              className="px-3 pb-1 text-xs font-medium text-muted max-lg:sr-only"
            >
              {t(group.label)}
            </p>
            <nav aria-label={t(group.label)} className="flex gap-0.5 lg:flex-col">
              {group.items.map((item) => {
                const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    ref={active ? revealNavigationLink : undefined}
                    aria-current={active ? "page" : undefined}
                    className={cx(
                      "rounded-control px-3 py-2 text-[13px] transition-colors duration-150 motion-reduce:transition-none",
                      active
                        ? "bg-primary/10 font-semibold text-primary dark:text-focus"
                        : "text-muted hover-fill hover:text-foreground",
                    )}
                  >
                    {t(item.label)}
                    <PendingDestination />
                  </Link>
                );
              })}
            </nav>
          </div>
        ))}
      </aside>
      <div
        key={pathname}
        className="flex min-w-0 flex-1 flex-col gap-6 animate-tab-in motion-reduce:animate-none"
      >
        {children}
      </div>
    </div>
  );
}
