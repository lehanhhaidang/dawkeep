"use client";

import Link from "next/link";
import { useTranslation } from "react-i18next";

import type { SignalCode, SinceLastResponse, VariantBoardResponse } from "@/shared/api";
import { useFormat } from "@/shared/i18n";
import { ROUTES } from "@/shared/routes";
import { cx, Panel } from "@/shared/ui";

import { OutcomeBar } from "./outcome-bar";
import { useStepName } from "./step-name";

/** Signs that something is broken, before those that are only worth a look. */
const BROKEN: readonly SignalCode[] = [
  "failed",
  "tools_left_out",
  "tool_refused",
  "nothing_found",
  "empty",
];

export type OpenCase = (position: number) => void;

export function OutcomeCard({ board }: { board: VariantBoardResponse }) {
  const { t } = useTranslation();
  const worst = board.steps.reduce<VariantBoardResponse["steps"][number] | null>(
    (found, step) => (step.broken > (found?.broken ?? 0) ? step : found),
    null,
  );
  const nameOf = useStepName();
  return (
    <Panel title={t("evaluation.board.outcome")}>
      <OutcomeBar counts={board} large />
      <p className="text-sm">
        {worst
          ? t("evaluation.board.worst", { step: nameOf(worst), count: worst.broken })
          : board.review > 0
            ? t("evaluation.board.lookFirst", { count: board.review })
            : t("evaluation.board.allGood")}
      </p>
    </Panel>
  );
}

export function StepsCard({ board }: { board: VariantBoardResponse }) {
  const { t } = useTranslation();
  const nameOf = useStepName();
  const most = Math.max(1, ...board.steps.map((step) => step.reached));
  return (
    <Panel title={t("evaluation.board.steps")} description={t("evaluation.board.stepsHint")}>
      <ol className="flex flex-col gap-3 text-sm">
        {board.steps.map((step) => (
          <li key={step.key} className="flex flex-col gap-1.5">
            <span className="flex items-baseline justify-between gap-3">
              <span className="min-w-0 font-medium break-words">{nameOf(step)}</span>
              <span className="shrink-0 text-xs text-muted tabular-nums">
                {step.broken > 0 ? (
                  <span className="font-medium text-danger">
                    {t("evaluation.board.broken", { count: step.broken })}
                  </span>
                ) : (
                  t("evaluation.board.reached", { count: step.reached })
                )}
              </span>
            </span>
            <span
              aria-hidden="true"
              className="flex h-1.5 overflow-hidden rounded-full bg-foreground/8"
            >
              <span className="bg-success" style={{ width: `${(step.good / most) * 100}%` }} />
              <span className="bg-danger" style={{ width: `${(step.broken / most) * 100}%` }} />
            </span>
          </li>
        ))}
      </ol>
    </Panel>
  );
}

export function SinceLastCard({
  since,
  onOpen,
}: {
  since: SinceLastResponse | null;
  onOpen: OpenCase;
}) {
  const { t } = useTranslation();
  const format = useFormat();
  if (!since) {
    return (
      <Panel title={t("evaluation.board.since")}>
        <p className="text-sm text-muted">{t("evaluation.board.firstRun")}</p>
      </Panel>
    );
  }
  const groups = [
    { key: "better", cases: since.better, tone: "text-success" },
    { key: "broke", cases: since.broke, tone: "text-danger" },
    { key: "stillWrong", cases: since.still_wrong, tone: "text-muted" },
  ] as const;
  const changed = groups.filter(({ cases }) => cases.length > 0);
  return (
    <Panel
      title={t("evaluation.board.since")}
      description={
        <Link href={ROUTES.evaluation(since.evaluation_id)} className="hover:underline">
          {format.dateTime(since.created_at)}
        </Link>
      }
    >
      <ul className="flex flex-col gap-3 text-sm">
        {changed.map(({ key, cases, tone }) => (
          <li key={key} className="flex flex-col gap-1">
            <span className={cx("font-medium", tone)}>
              {t(`evaluation.board.${key}`, { count: cases.length })}
            </span>
            <CaseLinks cases={cases} onOpen={onOpen} />
          </li>
        ))}
      </ul>
      {changed.length === 0 ? (
        <p className="text-sm text-muted">{t("evaluation.board.noChange")}</p>
      ) : null}
    </Panel>
  );
}

export function SignalsCard({ board, onOpen }: { board: VariantBoardResponse; onOpen: OpenCase }) {
  const { t } = useTranslation();
  const nameOf = useStepName();
  const rank = (code: SignalCode) => (BROKEN.includes(code) ? BROKEN.indexOf(code) : BROKEN.length);
  const signals = [...board.signals].sort((a, b) => rank(a.code) - rank(b.code));
  return (
    <Panel title={t("evaluation.board.signals")} description={t("evaluation.board.signalsHint")}>
      {signals.length === 0 ? (
        <p className="text-sm text-muted">{t("evaluation.board.noSignals")}</p>
      ) : (
        <ul className="flex flex-col gap-3 text-sm">
          {signals.map((signal) => (
            <li key={`${signal.code} ${signal.step}`} className="flex flex-col gap-1">
              <span>
                <span className="font-medium">
                  {nameOf({ key: signal.step, name: signal.name })}:
                </span>{" "}
                {t(`evaluation.signals.${signal.code}`)}
              </span>
              <CaseLinks cases={signal.positions} onOpen={onOpen} />
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

const SHOWN_CASES = 12;

function CaseLinks({ cases, onOpen }: { cases: readonly number[]; onOpen: OpenCase }) {
  const { t } = useTranslation();
  if (cases.length === 0) return null;
  return (
    <span className="flex flex-wrap items-center gap-1.5">
      {cases.slice(0, SHOWN_CASES).map((position) => (
        <button
          key={position}
          type="button"
          onClick={() => onOpen(position)}
          className="cursor-pointer rounded-control border border-border px-2 py-0.5 text-xs tabular-nums hover-fill"
        >
          {t("evaluation.board.case", { number: position })}
        </button>
      ))}
      {cases.length > SHOWN_CASES ? (
        <span className="text-xs text-muted">+{cases.length - SHOWN_CASES}</span>
      ) : null}
    </span>
  );
}
