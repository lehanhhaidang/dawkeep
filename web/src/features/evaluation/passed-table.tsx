"use client";

import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import type {
  EvaluationDetailResponse,
  VerdictComparisonResponse,
  VerdictCountResponse,
} from "@/shared/api";
import { cx, ListCard } from "@/shared/ui";

import { CertaintyText } from "./certainty-text";
import { VARIANT_NAMES } from "./evaluation-style";
import { CELL, HEAD } from "./score-table";
import { VariantHeading } from "./variant-heading";

/** How many answers passed each criterion or check and, against the first variant, which side did better. */
export function PassedTable({
  evaluation,
  title,
  names,
  counts,
  comparison,
}: {
  evaluation: EvaluationDetailResponse;
  title: string;
  /** What each row is about. */
  names: ReactNode[];
  /** For a variant, one entry per row. */
  counts: (variant: EvaluationDetailResponse["variants"][number]) => VerdictCountResponse[];
  comparison: VerdictComparisonResponse[];
}) {
  const { t, i18n } = useTranslation();
  const { variants, repeats } = evaluation;
  const compares = variants.length > 1;
  const percent = new Intl.NumberFormat(i18n.language, { style: "percent" });
  return (
    <ListCard>
      <div className="overflow-x-scroll">
        <table className="w-full text-left text-sm tabular-nums">
          <thead className="border-b border-border bg-background/40 text-xs text-muted">
            <tr>
              <th className="px-4 py-2.5 align-bottom font-medium">{title}</th>
              {variants.map((variant, index) => (
                <th key={index} className={HEAD}>
                  <VariantHeading approach={variant.approach} index={index} compares={compares} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {names.map((name, row) => (
              <tr key={row}>
                <th scope="row" className="min-w-56 px-4 py-2.5 align-top font-normal break-words">
                  {name}
                </th>
                {variants.map((variant, index) => {
                  const count = counts(variant)[row];
                  const against = comparison.find(
                    (found) => found.variant === index && found.criterion === count?.criterion,
                  );
                  return (
                    <td key={index} className={cx(CELL, "whitespace-nowrap")}>
                      {count?.judged
                        ? t("evaluation.result.passed", {
                            passed: count.passed,
                            judged: count.judged,
                          })
                        : "–"}
                      {count?.steady != null ? (
                        <div className="text-xs text-muted">
                          {t("evaluation.result.steady", { share: percent.format(count.steady) })}
                        </div>
                      ) : null}
                      {against && against.compared > 0 ? (
                        <div className="text-xs text-muted">
                          {t(
                            repeats > 1
                              ? "evaluation.result.counts"
                              : "evaluation.result.verdictCounts",
                            {
                              name: VARIANT_NAMES[index],
                              better: against.better,
                              worse: against.worse,
                              same: against.same,
                            },
                          )}
                          {against.better + against.worse > 0 ? (
                            <CertaintyText certainty={against.certainty} />
                          ) : null}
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
