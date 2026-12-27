"use client";

import { useTranslation } from "react-i18next";

import type { CertaintyResponse } from "@/shared/api";

/** Whether a difference is clear or could be chance. Nothing until every answer was made. */
export function CertaintyText({ certainty }: { certainty: CertaintyResponse | null }) {
  const { t } = useTranslation();
  if (!certainty) return null;
  return (
    <div className={certainty.clear ? "font-medium text-foreground" : undefined}>
      {t(certainty.clear ? "evaluation.result.clear" : "evaluation.result.chance")}
    </div>
  );
}
