"use client";

import { ChevronDown, type LucideIcon } from "lucide-react";
import { type ReactNode, useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { cx } from "@/shared/ui";

export type CheckTile = {
  key: string;
  icon: LucideIcon;
  title: string;
  hint: string;
  /** How many are set up; 0 shows the tile as off. */
  count: number;
  settings: ReactNode;
};

/** Tiles of one size side by side. The settings of the open one use the full width below them. */
export function CheckTiles({ tiles }: { tiles: readonly CheckTile[] }) {
  const { t } = useTranslation();
  const id = useId();
  const [open, setOpen] = useState<string | null>(null);
  const shown = tiles.find((tile) => tile.key === open);
  return (
    <div className="flex flex-col gap-3">
      <div className="grid gap-3 lg:grid-cols-3">
        {tiles.map(({ key, icon: Icon, title, hint, count }) => (
          <button
            key={key}
            type="button"
            aria-expanded={open === key}
            aria-controls={open === key ? id : undefined}
            onClick={() => setOpen(open === key ? null : key)}
            className={cx(
              "flex cursor-pointer items-start gap-3 rounded-panel border bg-surface p-4 text-left shadow-xs transition-colors hover-fill",
              "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
              open === key ? "border-primary" : "border-border",
            )}
          >
            <Icon
              size={18}
              aria-hidden="true"
              className={cx("mt-0.5 shrink-0", count > 0 ? "text-primary" : "text-muted")}
            />
            <span className="flex min-w-0 flex-1 flex-col gap-1">
              <span className="text-sm font-semibold">{title}</span>
              <span className="text-xs text-muted">{hint}</span>
              <span
                className={cx(
                  "mt-1 text-xs font-medium",
                  count > 0 ? "text-primary" : "text-muted",
                )}
              >
                {count > 0 ? t("evaluation.new.chosen", { count }) : t("evaluation.new.off")}
              </span>
            </span>
            <ChevronDown
              size={16}
              aria-hidden="true"
              className={cx(
                "mt-0.5 shrink-0 text-muted transition-transform motion-reduce:transition-none",
                open === key && "rotate-180",
              )}
            />
          </button>
        ))}
      </div>
      {shown ? (
        <section
          id={id}
          aria-label={shown.title}
          className="flex min-w-0 flex-col gap-6 rounded-panel border border-border bg-surface p-4 shadow-xs sm:p-5"
        >
          {shown.settings}
        </section>
      ) : null}
    </div>
  );
}
