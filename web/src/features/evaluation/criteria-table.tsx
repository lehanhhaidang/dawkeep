"use client";

import { useTranslation } from "react-i18next";

import type { EvaluationDetailResponse } from "@/shared/api";

import { PassedTable } from "./passed-table";

export function CriteriaTable({ evaluation }: { evaluation: EvaluationDetailResponse }) {
  const { t } = useTranslation();
  const counted = evaluation.variants[0]?.verdicts ?? [];
  if (counted.length === 0) return null;
  return (
    <PassedTable
      evaluation={evaluation}
      title={t("evaluation.new.criteria")}
      names={counted.map(({ criterion }) =>
        criterion === null
          ? t("evaluation.result.ofQuestions")
          : (evaluation.criteria[criterion] ?? "–"),
      )}
      counts={(variant) => variant.verdicts}
      comparison={evaluation.criteria_comparison}
    />
  );
}
