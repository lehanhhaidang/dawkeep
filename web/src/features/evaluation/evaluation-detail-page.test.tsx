// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type {
  ApproachResponse,
  EvaluationAnswerResponse,
  EvaluationDetailResponse,
  EvaluationRowResponse,
  VerdictCountResponse,
} from "@/shared/api";
import { createI18n } from "@/shared/i18n";
import { TooltipProvider } from "@/shared/ui";

import { EvaluationDetailPage } from "./evaluation-detail-page";

const approach = (model: string): ApproachResponse => ({
  kind: "agent",
  id: "app",
  name: "Support",
  version: null,
  model: { provider: "openai", model },
});
const FLOW: ApproachResponse = {
  kind: "workflow",
  id: "wf",
  name: "Refund flow",
  version: 3,
  model: null,
};

const variant = (model: string, mean: number) => ({
  approach: approach(model),
  prompt: `Prompt of ${model}` as string | null,
  means: [{ metric: "faithfulness" as const, mean, scored: 2, spread: null as number | null }],
  checks: [] as VerdictCountResponse[],
  verdicts: [
    { criterion: 0, passed: model === "large" ? 2 : 1, judged: 2, steady: null },
    { criterion: null, passed: 0, judged: 0, steady: null },
  ],
  answered: 2,
  failed: 0,
  input_tokens: 100,
  output_tokens: 20,
  mean_latency_ms: 1500,
});

const CHANCE = { clear: false, low: null, high: null };

const DETAIL: EvaluationDetailResponse = {
  id: "ev",
  question_set_id: null,
  outcomes: [],
  question_set_name: "Refunds",
  status: "completed",
  error_code: null,
  metrics: ["faithfulness"],
  criteria: ["Is polite."],
  criteria_comparison: [
    { variant: 1, criterion: 0, compared: 2, better: 1, worse: 0, same: 1, certainty: CHANCE },
    {
      variant: 1,
      criterion: null,
      compared: 0,
      better: 0,
      worse: 0,
      same: 0,
      certainty: CHANCE,
    },
  ],
  failed_criteria: 1,
  checks: [],
  checks_comparison: [],
  repeats: 1,
  approaches: [approach("small"), approach("large")],
  answers: 4,
  done: 4,
  failed: 0,
  created_at: "2027-01-06T00:00:00Z",
  finished_at: "2027-01-06T00:05:00Z",
  use_tools: true,
  judge: { provider: "openai", model: "strong" },
  embedding: null,
  judge_requests: 8,
  judge_input_tokens: 1000,
  judge_output_tokens: 234,
  variants: [variant("small", 0.5), variant("large", 0.75)],
  comparison: [
    {
      variant: 1,
      metric: "faithfulness",
      compared: 2,
      difference: 0.25,
      better: 1,
      worse: 0,
      same: 1,
      certainty: { clear: true, low: 0.1, high: 0.4 },
    },
  ],
};

const answer = (change: Partial<EvaluationAnswerResponse>): EvaluationAnswerResponse => ({
  variant: 0,
  repeat: 1,
  answer: "Within 30 days.",
  contexts: [],
  documents: [],
  checks: [],
  error_code: null,
  input_tokens: 300,
  output_tokens: 20,
  workflow_run_id: null,
  latency_ms: 1000,
  problems: [],
  scores: { faithfulness: 1 },
  verdicts: [],
  status: "done",
  tools: [],
  ...change,
});

const ROWS: EvaluationRowResponse[] = [
  {
    position: 1,
    question: "How long do refunds take?",
    expected_answer: "30 days",
    criterion: "Names the number of days.",
    must_contain: [],
    expected_documents: [],
    expected_label: null,
    answers: [
      answer({
        scores: {},
        problems: [{ metric: "faithfulness", problem: "missing_contexts" }],
        verdicts: [
          { criterion: 0, passed: false, reason: "It is curt.", problem: null },
          { criterion: null, passed: null, reason: "", problem: "judge_failed" },
        ],
      }),
      answer({ variant: 1, answer: "", scores: {}, status: "failed", error_code: "rate_limited" }),
    ],
  },
];

const state = vi.hoisted(() => ({
  detail: {} as unknown,
  sent: [] as string[],
  asked: {} as object,
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: () => undefined }) }));
vi.mock("./evaluation-queries", () => {
  const action = (name: string) => () => ({
    mutate: () => state.sent.push(name),
    isPending: false,
    error: null,
  });
  return {
    ROWS_PER_PAGE: 20,
    isActive: (status: string) => status === "pending" || status === "running",
    useEvaluation: () => ({ isError: false, data: state.detail }),
    useEvaluationRows: (_: string, asked: object) => {
      state.asked = asked;
      return { isError: false, data: ROWS };
    },
    // Old evaluations have no board; `board.test.tsx` covers it.
    useBoard: () => ({ isError: false, data: { variants: [], answers: [] } }),
    useRunAgain: action("again"),
    useCancelEvaluation: action("cancel"),
    useResumeEvaluation: action("resume"),
    useDeleteEvaluation: action("delete"),
  };
});

function show(change: Partial<EvaluationDetailResponse> = {}) {
  state.detail = { ...DETAIL, ...change };
  render(
    <I18nextProvider i18n={createI18n("en")}>
      <TooltipProvider>
        <EvaluationDetailPage evaluationId="ev" />
      </TooltipProvider>
    </I18nextProvider>,
  );
}

beforeEach(() => {
  state.sent = [];
});
afterEach(cleanup);

it("puts both variants side by side and says how the second did", () => {
  show();
  const row = within(screen.getAllByRole("table")[0]!).getByRole("row", { name: /Faithfulness/ });
  expect(row.textContent).toContain("0.50");
  expect(row.textContent).toContain("0.75");
  expect(row.textContent).toContain("+0.25");
  expect(row.textContent).toContain("1 better, 0 worse, 1 same");
});

it("explains a missing score and a missing answer", () => {
  show();
  expect(document.body.textContent).toContain("Faithfulness: no knowledge was used");
  expect(document.body.textContent).toContain("too many at once");
});

it("stops a running evaluation, and offers no delete until it ended", () => {
  show({ status: "running", done: 1 });
  expect(screen.queryByRole("button", { name: "Delete" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Stop" }));
  expect(state.sent).toEqual(["cancel"]);
});

it("continues an ended evaluation only when answers are missing", () => {
  show();
  expect(screen.queryByRole("button", { name: "Continue" })).toBeNull();
  cleanup();

  show({ status: "failed", done: 3, failed: 1, error_code: "judge_not_configured" });
  expect(screen.getByRole("alert").textContent).toContain("credentials");
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(state.sent).toEqual(["resume"]);
});

it("says how many answers met each criterion, and why one did not", () => {
  show();
  const row = screen.getByRole("row", { name: /Is polite/ });
  expect(row.textContent).toContain("1 of 2 passed");
  expect(row.textContent).toContain("2 of 2 passed");
  expect(row.textContent).toContain("1 only B passed, 0 only A passed, 1 same");

  // What could not be judged is not a fail and does not count.
  expect(document.body.textContent).toContain("0 of 1 criteria met");
  const verdicts = screen
    .getAllByRole("listitem", { hidden: true })
    .map((item) => item.textContent);
  expect(verdicts).toContain("FailIs polite.It is curt.");
  expect(verdicts).toContain("Not judgedNames the number of days.the judge failed");
});

it("shows only the questions that failed a criterion", () => {
  show();
  fireEvent.click(screen.getByRole("switch", { name: /failed a criterion or check \(1\)/ }));
  expect(state.asked).toEqual({ page: 0, failedCriteria: true, active: false });
});

it("compares a workflow with an agent, and leads to the run behind an answer", () => {
  const flow = { ...variant("large", 0.75), approach: FLOW, prompt: null, output_tokens: 140 };
  ROWS[0]!.answers[1] = answer({ variant: 1, workflow_run_id: "run" });
  show({ approaches: [approach("small"), FLOW], variants: [variant("small", 0.5), flow] });

  const table = within(screen.getAllByRole("table")[0]!);
  expect(table.getByRole("columnheader", { name: /B · Refund flow/ }).textContent).toContain(
    "Version 3",
  );
  // 120 tokens for two answers against 240: twice as many.
  expect(table.getByRole("row", { name: /Tokens per answer/ }).textContent).toContain("60120+100%");
  expect(
    screen.getByRole("link", { name: "Open the run", hidden: true }).getAttribute("href"),
  ).toBe("/workflows/wf/runs?run=run");
});

it("shows every variant against the first", () => {
  const third = { ...DETAIL.comparison[0]!, variant: 2, difference: -0.1, better: 0, worse: 2 };
  show({
    approaches: [approach("small"), approach("large"), FLOW],
    variants: [variant("small", 0.5), variant("large", 0.75), variant("tiny", 0.4)],
    comparison: [...DETAIL.comparison, third],
  });
  const cells = within(
    within(screen.getAllByRole("table")[0]!).getByRole("row", { name: /Faithfulness/ }),
  ).getAllByRole("cell");
  expect(cells.map((cell) => /[+-]0\.\d\d/.exec(cell.textContent)?.[0])).toEqual([
    undefined,
    "+0.25",
    "-0.10",
  ]);
});

it("shows checks, how steady they are, and whether a difference is clear", () => {
  const count = (passed: number, steady: number) => [{ criterion: 0, passed, judged: 6, steady }];
  ROWS[0]!.answers = [
    answer({ checks: [{ check: 0, passed: false, detail: "8%" }] }),
    answer({ repeat: 2, checks: [{ check: 0, passed: true, detail: "" }] }),
    answer({ variant: 1, contexts: ["Text"], documents: ["Law.pdf"] }),
    answer({ variant: 1, repeat: 2 }),
  ];
  show({
    repeats: 2,
    answers: 8,
    checks: [{ kind: "must_contain" }],
    variants: [
      { ...variant("small", 0.5), checks: count(3, 0.5) },
      { ...variant("large", 0.75), checks: count(6, 1) },
    ],
    checks_comparison: [
      {
        variant: 1,
        criterion: 0,
        compared: 3,
        better: 2,
        worse: 0,
        same: 1,
        certainty: CHANCE,
      },
    ],
  });

  const row = screen.getByRole("row", { name: /Contains the question's texts/ });
  expect(row.textContent).toContain("3 of 6 passed50% of questions steady");
  expect(row.textContent).toContain("2 better, 0 worse, 1 sameCould be chance");
  expect(screen.getByRole("row", { name: /Faithfulness/ }).textContent).toContain("Clear");
  expect(document.body.textContent).toContain("Missing: 8%");
  expect(document.body.textContent).toContain("A 2 · Support");
  expect(document.body.textContent).toContain("Law.pdf");
});

it("counts repeats of a variant together in the line of a question", () => {
  const check = (passed: boolean) => [{ check: 0, passed, detail: "" }];
  ROWS[0]!.answers = [
    answer({ checks: check(true) }),
    answer({ repeat: 2, checks: check(false) }),
    answer({ variant: 1, checks: check(true) }),
    answer({ variant: 1, repeat: 2, status: "failed" }),
  ];
  show({
    repeats: 2,
    answers: 4,
    checks: [{ kind: "max_seconds", number: 20 }],
    variants: [variant("small", 0.5), variant("large", 0.75)],
  });
  expect(document.body.textContent).toMatch(
    /A: [^|]*1 of 2 checks passed \| B: [^|]*1 of 1 checks/,
  );
});
