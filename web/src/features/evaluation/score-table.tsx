"use client";

import { useTranslation } from "react-i18next";

import type {
  EvaluationDetailResponse,
  MetricComparisonResponse,
  VariantSummaryResponse,
} from "@/shared/api";
import { useFormat } from "@/shared/i18n";
import { cx, ListCard } from "@/shared/ui";

import { CertaintyText } from "./certainty-text";
import { scoreText } from "./evaluation-style";
import { VariantHeading } from "./variant-heading";

export const HEAD = "px-4 py-2.5 text-right align-bottom font-medium whitespace-nowrap";
export const CELL = "px-4 py-2.5 text-right align-top";
const ROW_HEAD = "px-4 py-2.5 align-top font-normal";

function tokensPerAnswer(variant: VariantSummaryResponse): number | null {
  if (variant.answered === 0) return null;
  return Math.round((variant.input_tokens + variant.output_tokens) / variant.answered);
}

/** The mean of each metric, the tokens, and the time per variant, each against the first variant. */
export function ScoreTable({ evaluation }: { evaluation: EvaluationDetailResponse }) {
  const { t, i18n } = useTranslation();
  const format = useFormat();
  const { variants, comparison, metrics } = evaluation;
  const compares = variants.length > 1;
  const usage = [
    {
      name: t("evaluation.result.tokens"),
      of: tokensPerAnswer,
      text: (value: number) => format.number(value),
    },
    {
      name: t("evaluation.result.latency"),
      of: (variant: VariantSummaryResponse) => variant.mean_latency_ms,
      text: (value: number) =>
        t("evaluation.result.seconds", { value: format.number(Math.round(value / 100) / 10) }),
    },
  ];
  return (
    <ListCard>
      <div className="overflow-x-scroll">
        <table className="w-full text-left text-sm tabular-nums">
          <thead className="border-b border-border bg-background/40 text-xs text-muted">
            <tr>
              <th className="px-4 py-2.5 align-bottom font-medium">
                {metrics.length > 0 ? t("evaluation.result.metric") : t("evaluation.result.usage")}
              </th>
              {variants.map((variant, index) => (
                <th key={index} className={HEAD}>
                  <VariantHeading approach={variant.approach} index={index} compares={compares} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {metrics.map((metric, row) => (
              <tr key={metric}>
                <th scope="row" className={ROW_HEAD}>
                  {t(`evaluation.metrics.${metric}.name`)}
                </th>
                {variants.map((variant, index) => {
                  const mean = variant.means[row];
                  const against = comparison.find(
                    (found) => found.variant === index && found.metric === metric,
                  );
                  return (
                    <td key={index} className={CELL}>
                      <span className="font-medium">
                        {mean?.mean == null ? "–" : scoreText(mean.mean, i18n.language)}
                      </span>
                      <span className="ml-2 text-xs text-muted">
                        {t("evaluation.result.scored", { count: mean?.scored ?? 0 })}
                      </span>
                      {mean?.spread != null ? (
                        <div className="text-xs text-muted">
                          {t("evaluation.result.spread", {
                            value: scoreText(mean.spread, i18n.language),
                          })}
                        </div>
                      ) : null}
                      {against ? <Against comparison={against} /> : null}
                    </td>
                  );
                })}
              </tr>
            ))}
            {usage.map(({ name, of, text }) => (
              <tr key={name} className="text-muted">
                <th scope="row" className={ROW_HEAD}>
                  {name}
                </th>
                {variants.map((variant, index) => {
                  const value = of(variant);
                  return (
                    <td key={index} className={CELL}>
                      {value == null ? "–" : text(value)}
                      {index > 0 ? <Share value={value} baseline={of(variants[0]!)} /> : null}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {compares ? (
        <p className="border-t border-border px-4 py-2.5 text-xs text-muted">
          {t("evaluation.result.baseline")}
        </p>
      ) : null}
    </ListCard>
  );
}

function Against({ comparison }: { comparison: MetricComparisonResponse }) {
  const { t, i18n } = useTranslation();
  const { difference, better, worse, same } = comparison;
  if (comparison.compared === 0) return null;
  const shown = difference == null ? 0 : Math.round(difference * 100);
  return (
    <div className="text-xs whitespace-nowrap text-muted">
      <span className={cx("font-medium", shown > 0 && "text-success", shown < 0 && "text-danger")}>
        {difference == null ? "–" : scoreText(difference, i18n.language, true)}
      </span>
      {" · "}
      {t("evaluation.result.counts", { better, worse, same })}
      {better + worse === 0 ? null : <CertaintyText certainty={comparison.certainty} />}
    </div>
  );
}

/** How much more or less than the baseline, in percent. Less is better for tokens and time. */
function Share({ value, baseline }: { value: number | null; baseline: number | null }) {
  const { i18n } = useTranslation();
  if (value == null || !baseline) return null;
  const share = Math.round((value / baseline - 1) * 100) / 100;
  const text = new Intl.NumberFormat(i18n.language, {
    style: "percent",
    signDisplay: "exceptZero",
  }).format(share);
  return (
    <div
      className={cx("text-xs font-medium", share < 0 && "text-success", share > 0 && "text-danger")}
    >
      {text}
    </div>
  );
}
