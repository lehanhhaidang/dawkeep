"use client";

import { TriangleAlert } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { StartEvaluationBody } from "@/shared/api";

import { useSetupWarnings } from "./evaluation-queries";
import { VARIANT_NAMES } from "./evaluation-style";

/** What is probably wrong with the setup. It never blocks: a difference may be what is tested. */
export function SetupWarnings({ body }: { body: StartEvaluationBody | null }) {
  const { t } = useTranslation();
  const warnings = useSetupWarnings(body);
  if (!body || !warnings.data || warnings.data.length === 0) return null;
  const compares = body.variants.length > 1;
  return (
    <ul className="flex flex-col gap-2 rounded-lg border border-warning/50 bg-warning/5 p-3 text-sm">
      {warnings.data.map((warning) => (
        <li key={`${warning.code} ${warning.variant}`} className="flex items-start gap-2">
          <TriangleAlert size={16} aria-hidden="true" className="mt-0.5 shrink-0 text-warning" />
          <span className="min-w-0 break-words">
            {compares && warning.variant !== null ? `${VARIANT_NAMES[warning.variant]}: ` : null}
            {t(`evaluation.warnings.${warning.code}`, { names: warning.names.join(", ") })}
          </span>
        </li>
      ))}
    </ul>
  );
}
