import { useTranslation } from "react-i18next";
import { BrandMark } from "@/shared/ui";
import type { ReactNode } from "react";

/** Centered card for the pages shown before sign-in. */
export function AuthCard({
  title,
  description,
  children,
}: {
  title: ReactNode;
  description?: ReactNode;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <main className="flex min-h-dvh items-center justify-center px-4 py-8">
      <div className="flex w-full max-w-[420px] flex-col gap-6 rounded-2xl border border-border bg-surface p-6 shadow-sm motion-safe:animate-tab-in sm:p-8">
        <div className="flex items-center gap-2 text-lg font-bold tracking-tight">
          <BrandMark />
          {t("appName")}
        </div>
        <div className="flex flex-col gap-1.5">
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          {description ? <p className="text-sm leading-relaxed text-muted">{description}</p> : null}
        </div>
        {children}
      </div>
    </main>
  );
}
