import { Building2, ChevronRight, Languages, Moon, Sun } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useCurrentAdmin } from "@/features/session";
import { useLanguagePreference } from "@/shared/i18n";
import { useThemePreference } from "@/shared/theme";
import type { NAV_GROUPS } from "./navigation";

export function CatalogHeader({
  label,
}: {
  label: (typeof NAV_GROUPS)[number]["items"][number]["label"];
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
      <Building2 size={16} className="shrink-0 text-muted" />
      <span className="truncate text-muted">{admin.workspace_name}</span>
      <ChevronRight size={14} className="shrink-0 text-muted" />
      <span className="shrink-0">{t(label)}</span>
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
