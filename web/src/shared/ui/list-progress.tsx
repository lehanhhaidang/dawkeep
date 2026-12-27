"use client";
import { useTranslation } from "react-i18next";

/** Keeps the results in place while the next filter or page resolves. */
export function ListProgress({ pending }: { pending: boolean }) {
  const { t } = useTranslation();
  if (!pending) return null;
  return (
    <div
      className="pointer-events-none absolute z-10 h-0 w-16"
      role="status"
      aria-label={t("common.loading")}
    >
      <span className="list-progress" aria-hidden="true" />
    </div>
  );
}
