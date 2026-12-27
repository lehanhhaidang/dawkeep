"use client";

import { useTranslation } from "react-i18next";

import type { CheckBody, EvaluationDetailResponse } from "@/shared/api";

import { PassedTable } from "./passed-table";

/** A check in words, with its setting. */
export function useCheckName() {
  const { t, i18n } = useTranslation();
  const settingOf = ({ kind, number, step, path, text }: CheckBody) => {
    if (kind === "step_gives") return `${step}.${path}`;
    if (number == null) return text;
    return new Intl.NumberFormat(
      i18n.language,
      kind === "max_seconds" ? { style: "unit", unit: "second" } : {},
    ).format(number);
  };
  return (check: CheckBody) => {
    const setting = settingOf(check);
    const name = t(`evaluation.checks.kinds.${check.kind}.name`);
    return setting ? `${name}: ${setting}` : name;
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
