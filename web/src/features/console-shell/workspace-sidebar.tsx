import { WorkspaceLink } from "./workspace-navigation";
import Link from "next/link";
import { useTranslation } from "react-i18next";
import { SetupAgentButton } from "@/features/setup-agent";
import { ROUTE_PATTERNS } from "@/shared/routes";
import { NAV_GROUPS, TOGGLE_SIDEBAR_KEY } from "./navigation";

import { PanelLeftClose, PanelLeftOpen, type LucideIcon } from "lucide-react";
import { usePathname } from "next/navigation";
import { usePendingApprovals } from "@/features/approvals";
import { SignOutButton } from "@/features/session";
import { useToolsToReview } from "@/features/tools";
import { BrandMark, cx, Tooltip, TooltipProvider } from "@/shared/ui";
import { MobileNavigation } from "./mobile-navigation";
import { AccountLink } from "./account-link";
function useNavCounts(): Partial<Record<string, number>> {
  return {
    "/tools": useToolsToReview(),
    "/approvals": usePendingApprovals(),
  };
}

export function WorkspaceSidebar({
  expanded,
  onToggle,
}: {
  expanded: boolean;
  onToggle: () => void;
}) {
  const { t } = useTranslation();
  const pathname = usePathname();
  const counts = useNavCounts();
  const toggleLabel = expanded ? t("nav.collapseSidebar") : t("nav.expandSidebar");
  const ToggleIcon = expanded ? PanelLeftClose : PanelLeftOpen;

  return (
    <TooltipProvider>
      <MobileNavigation key={pathname} counts={counts} pathname={pathname} />
      <aside
        data-expanded={expanded || undefined}
        className={cx(
          "hidden shrink-0 justify-between gap-2 overflow-hidden border-border bg-background px-2 md:flex",
          "md:sticky md:top-0 md:h-dvh md:flex-col md:items-stretch md:border-r md:border-b-0 md:py-2.5",
          "md:transition-[width] md:duration-200 md:ease-out motion-reduce:transition-none",
          expanded ? "md:w-[224px]" : "md:w-[60px]",
        )}
      >
        <div className="flex min-h-0 min-w-0 flex-col gap-4 overflow-y-auto [scrollbar-width:thin]">
          <div
            className={cx(
              "hidden h-10 items-center md:flex",
              expanded ? "justify-between gap-2 pl-1.5" : "justify-center",
            )}
          >
            {expanded ? (
              <Link href="/agents" className="flex min-w-0 items-center gap-2">
                <BrandMark />
                <span className="truncate text-lg font-bold tracking-tight whitespace-nowrap">
                  {t("appName")}
                </span>
              </Link>
            ) : null}
            <Tooltip label={toggleLabel} shortcut={TOGGLE_SIDEBAR_KEY} side="right">
              <button
                type="button"
                onClick={onToggle}
                aria-label={toggleLabel}
                aria-expanded={expanded}
                className="flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-control text-muted transition-colors hover-fill hover:text-foreground motion-reduce:transition-none"
              >
                <ToggleIcon size={16} aria-hidden="true" />
              </button>
            </Tooltip>
          </div>
          <nav
            aria-label={t("nav.label")}
            className="flex items-center gap-0.5 md:flex-col md:items-stretch"
          >
            {NAV_GROUPS.map((group, index) => (
              <div
                key={group.label}
                role="group"
                aria-label={t(group.label)}
                className={cx(
                  "flex items-center gap-0.5 md:flex-col md:items-stretch",
                  index > 0 && "md:mt-4",
                  index > 0 && !expanded && "md:border-t md:border-border md:pt-2",
                )}
              >
                {expanded ? (
                  <p
                    aria-hidden="true"
                    className="hidden px-2.5 pb-1.5 text-xs font-medium text-muted md:block"
                  >
                    {t(group.label)}
                  </p>
                ) : null}
                {group.items.map((item) => (
                  <SidebarLink
                    key={item.href}
                    href={item.href}
                    icon={item.icon}
                    label={t(item.label)}
                    count={counts[item.href]}
                    active={pathname === item.href || pathname.startsWith(`${item.href}/`)}
                    expanded={expanded}
                  />
                ))}
              </div>
            ))}
          </nav>
        </div>
        <div
          className={cx(
            "flex items-center gap-1 md:border-t md:border-border md:pt-2.5",
            expanded ? "md:justify-between md:px-1" : "md:flex-col",
          )}
        >
          <AccountLink expanded={expanded} />
          {!ROUTE_PATTERNS.workflowDetail.test(pathname) && <SetupAgentButton />}
          <Tooltip label={t("nav.signOut")} side={expanded ? "top" : "right"}>
            <SignOutButton compact />
          </Tooltip>
        </div>
      </aside>
    </TooltipProvider>
  );
}

function SidebarLink({
  href,
  icon: Icon,
  label,
  count,
  active,
  expanded,
}: {
  href: string;
  icon: LucideIcon;
  label: string;
  count: number | undefined;
  active: boolean;
  expanded: boolean;
}) {
  const { t } = useTranslation();
  return (
    <Tooltip label={count ? `${label} (${count})` : label} side="right" disabled={expanded}>
      <WorkspaceLink
        href={href}
        aria-label={expanded ? undefined : label}
        aria-current={active ? "page" : undefined}
        className={cx(
          "relative flex h-9 shrink-0 items-center gap-2.5 rounded-control text-sm whitespace-nowrap",
          "transition-colors duration-150 motion-reduce:transition-none has-[[data-route-pending]]:bg-primary/10 has-[[data-route-pending]]:text-focus",
          expanded
            ? "w-9 justify-center md:w-auto md:justify-start md:px-2.5"
            : "w-9 justify-center",
          active
            ? "bg-primary/10 font-semibold text-primary dark:text-focus"
            : "text-muted hover-fill hover:text-foreground",
        )}
      >
        <Icon size={16} aria-hidden="true" className="shrink-0" />
        {expanded ? (
          <span className="hidden min-w-0 flex-1 truncate md:inline">{label}</span>
        ) : null}
        {count ? (
          expanded ? (
            <span
              aria-label={t("nav.waiting", { count })}
              className="hidden min-w-5 rounded-full bg-foreground/8 px-1.5 text-center text-[11px] leading-5 font-medium text-foreground md:inline"
            >
              {count}
            </span>
          ) : (
            <span
              aria-label={t("nav.waiting", { count })}
              className="absolute top-1.5 right-1.5 size-1.5 rounded-full bg-primary"
            />
          )
        ) : null}
      </WorkspaceLink>
    </Tooltip>
  );
}
