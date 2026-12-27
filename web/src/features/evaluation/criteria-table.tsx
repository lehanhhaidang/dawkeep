"use client";

import { useTranslation } from "react-i18next";

import type { EvaluationDetailResponse } from "@/shared/api";
import { cx, ListCard } from "@/shared/ui";

import { VARIANT_NAMES } from "./evaluation-style";
import { CELL, HEAD } from "./score-table";
import { VariantHeading } from "./variant-heading";

/** How many answers met each criterion and, against the first variant, where only one of the two did. */
export function CriteriaTable({ evaluation }: { evaluation: EvaluationDetailResponse }) {
  const { t } = useTranslation();
  const { criteria, criteria_comparison: comparison, variants } = evaluation;
  const counted = variants[0]?.verdicts ?? [];
  if (counted.length === 0) return null;
  const compares = variants.length > 1;
  return (
    <ListCard>
      <div className="overflow-x-scroll">
        <table className="w-full text-left text-sm tabular-nums">
          <thead className="border-b border-border bg-background/40 text-xs text-muted">
            <tr>
              <th className="px-4 py-2.5 font-medium">{t("evaluation.new.criteria")}</th>
              {variants.map((variant, index) => (
                <th key={index} className={HEAD}>
                  <VariantHeading approach={variant.approach} index={index} compares={compares} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {counted.map(({ criterion }, row) => (
              <tr key={row}>
                <th scope="row" className="min-w-56 px-4 py-2.5 font-normal break-words">
                  {criterion === null
                    ? t("evaluation.result.ofQuestions")
                    : (criteria[criterion] ?? "–")}
                </th>
                {variants.map((variant, index) => {
                  const against = comparison.find(
                    (found) => found.variant === index && found.criterion === criterion,
                  );
                  return (
                    <td key={index} className={cx(CELL, "whitespace-nowrap")}>
                      {variant.verdicts[row]?.judged
                        ? t("evaluation.result.passed", {
                            passed: variant.verdicts[row].passed,
                            judged: variant.verdicts[row].judged,
                          })
                        : "–"}
                      {against ? (
                        <div className="text-xs text-muted">
                          {t("evaluation.result.verdictCounts", {
                            name: VARIANT_NAMES[index],
                            better: against.better,
                            worse: against.worse,
                            same: against.same,
                          })}
                        </div>
                      ) : null}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </ListCard>
  );
}
