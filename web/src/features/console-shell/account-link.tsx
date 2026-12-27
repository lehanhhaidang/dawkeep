import Link from "next/link";
import { useTranslation } from "react-i18next";
import { useCurrentAdmin } from "@/features/session";
import { ROUTES } from "@/shared/routes";
import { Tooltip } from "@/shared/ui";
/** Who is signed in, and in which workspace; opens their account settings. */
export function AccountLink({ expanded }: { expanded: boolean }) {
  const { t } = useTranslation();
  const admin = useCurrentAdmin();
  return (
    <Tooltip label={t("settings.nav.account")} side={expanded ? "top" : "right"}>
      <Link
        href={ROUTES.settingsAccount}
        aria-label={`${t("settings.nav.account")}: ${admin.name}`}
        className="flex min-w-0 items-center gap-2 rounded-control p-1 text-left transition-colors hover-fill motion-reduce:transition-none"
      >
        <span
          aria-hidden="true"
          className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary/10 text-[11px] font-semibold text-primary dark:text-focus uppercase"
        >
          {admin.name.slice(0, 1)}
        </span>
        {expanded ? (
          <span className="hidden min-w-0 flex-col md:flex">
            <span className="truncate text-xs font-medium text-foreground">{admin.name}</span>
            <span className="truncate text-[11px] text-muted">{admin.workspace_name}</span>
          </span>
        ) : null}
      </Link>
    </Tooltip>
  );
}
