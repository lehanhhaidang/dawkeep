import { expect, it } from "vitest";

import type { MetricResponse, QuestionSetResponse, WorkflowFactsResponse } from "@/shared/api";

import {
  type AgentDraft,
  costOf,
  EMPTY_AGENT,
  EMPTY_DRAFT,
  EMPTY_WORKFLOW,
  type EvaluationDraft,
  requestOf,
  usableMetrics,
  type VariantDraft,
  withAnother,
  workflowProblem,
} from "./evaluation-draft";

const FAITHFULNESS: MetricResponse = {
  name: "faithfulness",
  group: "answer",
  needs_judge: true,
  needs_embedding: false,
  needs_contexts: true,
  needs_expected_answer: false,
  judge_calls: 2,
};
const CORRECTNESS: MetricResponse = {
  ...FAITHFULNESS,
  name: "answer_correctness",
  needs_embedding: true,
  needs_expected_answer: true,
  judge_calls: 3,
};
const METRICS = [FAITHFULNESS, CORRECTNESS];
const SET: QuestionSetResponse = {
  id: "set",
  name: "Refunds",
  questions: 10,
  with_expected_answer: 4,
  with_criterion: 0,
  status: "ready",
  generation: null,
  created_at: "2027-01-06T00:00:00Z",
};
const JUDGE = { provider: "openai", model: "strong" };
const agent = (id: number, change: Partial<AgentDraft> = {}): VariantDraft => ({
  ...EMPTY_AGENT,
  id,
  appId: "app",
  ...change,
});
const flow = (id: number, version: number | null = 3): VariantDraft => ({
  ...EMPTY_WORKFLOW,
  id,
  workflowId: "wf",
  version,
});
const FACTS: WorkflowFactsResponse = {
  takes_chat: true,
  text_fields: [],
  default_field: null,
  required_fields: [],
  writes: [],
  waits: [],
};
const READY: EvaluationDraft = {
  ...EMPTY_DRAFT,
  variants: [agent(0)],
  setId: "set",
  metrics: ["faithfulness", "answer_correctness"],
  judge: JUDGE,
  embedding: { provider: "openai", model: "embed" },
};

it("counts answers per variant, and judge calls only where a metric can score", () => {
  const draft = { ...READY, variants: [agent(0), agent(1, { model: JUDGE })] };
  expect(costOf(draft, METRICS, SET)).toEqual({
    answers: 20,
    judgeCalls: (10 * 2 + 4 * 3) * 2,
    workflowRuns: 0,
  });
});

it("drops the metrics that need an expected answer when the set has none", () => {
  const usable = usableMetrics(READY, METRICS, { ...SET, with_expected_answer: 0 });
  expect(usable).toEqual([FAITHFULNESS]);
});

it("names the first thing that is missing", () => {
  const gap = (change: Partial<EvaluationDraft>, metrics = METRICS) =>
    requestOf({ ...READY, ...change }, metrics, SET);
  expect(gap({ variants: [agent(0, { appId: null })] })).toEqual({ gap: "approach" });
  expect(gap({ setId: null })).toEqual({ gap: "questions" });
  expect(gap({ variants: [agent(0, { prompt: " " })] })).toEqual({ gap: "prompt" });
  expect(gap({ variants: [agent(0), agent(1)] })).toEqual({ gap: "sameVariants" });
  expect(gap({}, [])).toEqual({ gap: "metrics" });
  expect(gap({ judge: null })).toEqual({ gap: "judge" });
  expect(gap({ embedding: null })).toEqual({ gap: "embedding" });
});

it("sends only the models the chosen metrics use", () => {
  expect(requestOf(READY, [FAITHFULNESS], SET)).toEqual({
    body: {
      question_set_id: "set",
      variants: [{ kind: "agent", app_id: "app", prompt: null, model: null }],
      metrics: ["faithfulness"],
      criteria: [],
      judge: JUDGE,
      embedding: null,
      use_tools: true,
      confirm_actions: false,
    },
  });
});

it("counts one judge call per criterion and answer", () => {
  const draft = {
    ...READY,
    variants: [agent(0), agent(1, { model: JUDGE })],
    criteria: ["Polite.", " "],
  };
  const set = { ...SET, with_criterion: 3 };
  expect(costOf(draft, [], set)).toEqual({
    answers: 20,
    judgeCalls: (10 + 3) * 2,
    workflowRuns: 0,
  });
});

it("needs no score with a criterion, but a judge", () => {
  const draft = { ...READY, metrics: [], criteria: ["  Is   polite. ", ""] };
  expect(requestOf(draft, [], SET)).toMatchObject({
    body: { metrics: [], criteria: ["Is polite."], judge: JUDGE, embedding: null },
  });
  expect(requestOf({ ...draft, judge: null }, [], SET)).toEqual({ gap: "judge" });
  expect(requestOf({ ...draft, criteria: ["Polite.", "polite. "] }, [], SET)).toEqual({
    gap: "sameCriteria",
  });
  // Criteria of the questions count too.
  const own = requestOf({ ...draft, criteria: [] }, [], { ...SET, with_criterion: 1 });
  expect(own).toMatchObject({ body: { metrics: [], criteria: [] } });
});

it("sends an agent and a workflow together once the workflow was checked", () => {
  const draft = { ...READY, variants: [agent(0), flow(1)] };
  expect(costOf(draft, [], SET).workflowRuns).toBe(10);
  expect(requestOf(draft, METRICS, SET)).toEqual({ gap: "checking" });
  expect(requestOf(draft, METRICS, SET, new Map([[1, FACTS]]))).toMatchObject({
    body: {
      variants: [
        { kind: "agent", app_id: "app" },
        { kind: "workflow", workflow_id: "wf", version: 3, question_field: null },
      ],
    },
  });
});

it("asks for a confirmation while a workflow has steps that write", () => {
  const draft = { ...READY, variants: [flow(0)] };
  const facts = new Map([[0, { ...FACTS, writes: ["Send mail"] }]]);
  expect(requestOf(draft, METRICS, SET, facts)).toEqual({ gap: "confirm" });
  expect(requestOf({ ...draft, confirmActions: true }, METRICS, SET, facts)).toMatchObject({
    body: { confirm_actions: true },
  });
});

it("asks for the field before anything else about a workflow", () => {
  const facts = new Map([[0, { ...FACTS, takes_chat: false, text_fields: ["a", "b"] }]]);
  expect(requestOf({ ...READY, variants: [flow(0)] }, METRICS, SET, facts)).toEqual({
    gap: "questionField",
  });
});

it("tells versions of one workflow apart", () => {
  const facts = new Map([
    [0, FACTS],
    [1, FACTS],
  ]);
  const gap = (second: VariantDraft) =>
    requestOf({ ...READY, variants: [flow(0), second] }, METRICS, SET, facts);
  expect(gap(flow(1))).toEqual({ gap: "sameVariants" });
  expect(gap(flow(1, null))).toHaveProperty("body");
});

it.each([
  [{}, null, null],
  [{ waits: ["Ask"] }, null, "waits"],
  [{ takes_chat: false }, null, "noQuestion"],
  [{ takes_chat: false, text_fields: ["a", "b"] }, null, "questionField"],
  [{ takes_chat: false, text_fields: ["a", "b"] }, "b", null],
  [{ takes_chat: false, text_fields: ["a"], default_field: "a" }, null, null],
  [
    { takes_chat: false, text_fields: ["a"], default_field: "a", required_fields: ["a", "n"] },
    null,
    "otherInputs",
  ],
])("knows why a workflow cannot be asked: %o", (facts, field, problem) => {
  expect(workflowProblem({ ...FACTS, ...facts }, field)).toBe(problem);
});

it("adds a variant like the last one, under an id of its own", () => {
  expect(withAnother([agent(0, { prompt: "Mine" })])[1]).toEqual(agent(1));
  expect(withAnother([agent(4), flow(2)])[2]).toEqual(flow(5));
});
