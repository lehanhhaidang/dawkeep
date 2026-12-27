import { WorkspaceLink } from "./workspace-navigation";
import Link from "next/link";
import { useTranslation } from "react-i18next";
import { NAV_GROUPS } from "./navigation";

import { Menu, X } from "lucide-react";
import { useState } from "react";
import { SignOutButton } from "@/features/session";
import { SetupAgentButton } from "@/features/setup-agent";
import { ROUTE_PATTERNS, ROUTES } from "@/shared/routes";
import { BrandMark, DialogRoot, DialogContent, DialogTrigger, DialogClose } from "@/shared/ui";
import { AccountLink } from "./account-link";
/** Keep the current page visible on phones, with named destinations a tap away. */
export function MobileNavigation({
  counts,
  pathname,
}: {
  counts: Partial<Record<string, number>>;
  pathname: string;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const workflow = ROUTE_PATTERNS.workflowDetail.test(pathname);
  return (
    <div className="flex shrink-0 items-center gap-2 border-b border-border bg-surface px-3 py-2 md:hidden">
      <DialogRoot open={open} onOpenChange={setOpen}>
        <DialogTrigger
          aria-label={t("nav.label")}
          className="grid size-10 place-items-center rounded-lg text-muted hover-fill motion-safe:active:scale-95"
        >
          <Menu size={20} />
        </DialogTrigger>
        <DialogContent title={t("nav.label")} className="p-4!">
          <DialogClose
            aria-label={t("common.close")}
            className="absolute top-3 right-3 grid size-9 place-items-center rounded-control text-muted hover-fill"
          >
            <X size={18} />
          </DialogClose>
          <nav className="flex flex-col gap-3" aria-label={t("nav.label")}>
            {NAV_GROUPS.map((group) => (
              <div key={group.label}>
                <p className="px-3 py-1 text-xs font-medium text-muted">{t(group.label)}</p>
                {group.items.map(({ href, icon: Icon, label }) => {
                  const active = pathname === href || pathname.startsWith(href + "/");
                  return (
                    <WorkspaceLink
                      key={href}
                      href={href}
                      onClick={() => setOpen(false)}
                      aria-current={active ? "page" : undefined}
                      className="flex min-h-11 items-center gap-3 rounded-lg px-3 text-sm font-medium hover-fill aria-current:bg-primary/10 aria-current:text-primary dark:aria-current:text-focus"
                    >
                      <Icon size={17} />
                      {t(label)}
                      {counts[href] ? (
                        <span className="ml-auto text-xs tabular-nums">{counts[href]}</span>
                      ) : null}
                    </WorkspaceLink>
                  );
                })}
              </div>
            ))}
          </nav>
          <div className="mt-3 border-t border-border pt-3">
            <SignOutButton />
          </div>
        </DialogContent>
      </DialogRoot>
      <Link
        href={ROUTES.agents}
        className="mr-auto flex min-w-0 items-center gap-2 text-base font-bold tracking-tight"
      >
        <BrandMark />
        <span className="truncate">{t("appName")}</span>
      </Link>
      {!workflow && <SetupAgentButton />}
      <AccountLink expanded={false} />
    </div>
  );
}
