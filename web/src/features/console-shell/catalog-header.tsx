import { Building2, ChevronRight, Languages, Moon, Sun } from "lucide-react";
import Link from "next/link";
import { useTranslation } from "react-i18next";
import { useCurrentAdmin } from "@/features/session";
import { useLanguagePreference } from "@/shared/i18n";
import { useThemePreference } from "@/shared/theme";
import { PageTrailSlot } from "@/shared/ui";
import type { NAV_GROUPS } from "./navigation";

export function CatalogHeader({
  section,
}: {
  section: (typeof NAV_GROUPS)[number]["items"][number];
}) {
  const { t } = useTranslation();
  const admin = useCurrentAdmin();
  const { language, setLanguage } = useLanguagePreference();
  const { resolvedTheme, setPreference } = useThemePreference();
  const dark = resolvedTheme === "dark";
  const Icon = dark ? Sun : Moon;
  const action =
    "flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-control px-2 text-muted transition-colors hover-fill hover:text-foreground motion-reduce:transition-none";
  return (
    <div className="flex min-w-0 items-center gap-2 border-b border-border px-4 py-2 text-[13px] font-medium md:gap-3 md:px-7 md:py-3">
      <nav
        aria-label={t("nav.breadcrumb")}
        className="group/trail flex min-w-0 items-center gap-2 md:gap-3"
      >
        <Building2 size={16} aria-hidden="true" className="shrink-0 text-muted" />
        {/* On a phone the page's own place needs the room. */}
        <span className="truncate text-muted max-md:group-has-data-crumb/trail:hidden">
          {admin.workspace_name}
        </span>
        <ChevronRight
          size={14}
          aria-hidden="true"
          className="shrink-0 text-muted max-md:group-has-data-crumb/trail:hidden"
        />
        <Link
          href={section.href}
          className="shrink-0 group-has-data-crumb/trail:text-muted hover:text-foreground"
        >
          {t(section.label)}
        </Link>
        <PageTrailSlot />
      </nav>
      <button
        type="button"
        className={action + " ml-auto"}
        aria-label={t("nav.language")}
        onClick={() => setLanguage(language === "vi" ? "en" : "vi")}
      >
        <Languages size={17} />
        {language.toUpperCase()}
      </button>
      <button
        type="button"
        className={action}
        data-toggle-action=""
        aria-pressed={dark}
        aria-label={t("theme.darkMode")}
        onClick={() => setPreference(dark ? "light" : "dark")}
      >
        <Icon size={17} />
      </button>
    </div>
  );
}
