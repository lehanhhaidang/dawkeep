"use client";

import { useTranslation } from "react-i18next";

import type { CheckBody, EvaluationDetailResponse } from "@/shared/api";

import { PassedTable } from "./passed-table";

/** A check in words, with its setting. */
export function useCheckName() {
  const { t } = useTranslation();
  return (check: CheckBody) => {
    const setting =
      check.kind === "step_gives" ? `${check.step}.${check.path}` : (check.text ?? check.number);
    const name = t(`evaluation.checks.kinds.${check.kind}.name`);
    return setting == null ? name : `${name}: ${setting}`;
  };
}

export function ChecksTable({ evaluation }: { evaluation: EvaluationDetailResponse }) {
  const { t } = useTranslation();
  const nameOf = useCheckName();
  if (evaluation.checks.length === 0) return null;
  return (
    <PassedTable
      evaluation={evaluation}
      title={t("evaluation.checks.title")}
      names={evaluation.checks.map(nameOf)}
      counts={(variant) => variant.checks}
      comparison={evaluation.checks_comparison}
    />
  );
}
