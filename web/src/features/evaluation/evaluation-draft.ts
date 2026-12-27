import type {
  EvaluationModelBody,
  MetricName,
  MetricResponse,
  QuestionSetResponse,
  StartEvaluationBody,
  WorkflowFactsResponse,
} from "@/shared/api";

export type AgentDraft = {
  kind: "agent";
  appId: string | null;
  /** Null keeps what the agent runs with. */
  prompt: string | null;
  model: EvaluationModelBody | null;
};
export type WorkflowDraft = {
  kind: "workflow";
  workflowId: string | null;
  /** Null is the draft. */
  version: number | null;
  /** Null lets the API take the only field there is, or a chat message. */
  questionField: string | null;
};
/** `id` keeps the fields of a variant with it when another one is removed. */
export type VariantDraft = { id: number } & (AgentDraft | WorkflowDraft);

/** What the admin has filled in so far. */
export type EvaluationDraft = {
  setId: string | null;
  /** The first is the baseline. */
  variants: VariantDraft[];
  metrics: MetricName[];
  /** As typed: blank ones are left out when the evaluation starts. */
  criteria: string[];
  judge: EvaluationModelBody | null;
  embedding: EvaluationModelBody | null;
  useTools: boolean;
  /** The admin knows that writing steps of the workflows really run. */
  confirmActions: boolean;
};

export const EMPTY_AGENT: AgentDraft = { kind: "agent", appId: null, prompt: null, model: null };
export const EMPTY_WORKFLOW: WorkflowDraft = {
  kind: "workflow",
  workflowId: null,
  version: null,
  questionField: null,
};

export const EMPTY_DRAFT: EvaluationDraft = {
  setId: null,
  variants: [{ id: 0, ...EMPTY_AGENT }],
  metrics: [],
  criteria: [],
  judge: null,
  embedding: null,
  useTools: true,
  confirmActions: false,
};

/** Another variant of the same kind, asking the same agent or workflow until the admin changes it. */
export function withAnother(variants: readonly VariantDraft[]): VariantDraft[] {
  const last = variants.at(-1);
  const id = Math.max(-1, ...variants.map((variant) => variant.id)) + 1;
  if (last?.kind === "workflow") return [...variants, { ...last, id }];
  return [...variants, { ...EMPTY_AGENT, id, appId: last?.appId ?? null }];
}

/** The chosen metrics that can score `set`: a set without expected answers rules some out. */
export function usableMetrics(
  draft: EvaluationDraft,
  metrics: readonly MetricResponse[],
  set: QuestionSetResponse | undefined,
): MetricResponse[] {
  return metrics.filter(
    (metric) =>
      draft.metrics.includes(metric.name) &&
      (!metric.needs_expected_answer || (set?.with_expected_answer ?? 0) > 0),
  );
}

/** The API's limits. */
export const MAX_CRITERIA = 5;
export const MAX_CRITERION = 500;
export const MAX_VARIANTS = 4;

export function writtenCriteria(draft: EvaluationDraft): string[] {
  return draft.criteria.map((text) => text.trim().replace(/\s+/g, " ")).filter(Boolean);
}

/** Whether a chosen score, a criterion, or a question's own criterion needs the judge. */
export function needsJudge(
  draft: EvaluationDraft,
  metrics: readonly MetricResponse[],
  set: QuestionSetResponse | undefined,
): boolean {
  return (
    metrics.some((metric) => metric.needs_judge) ||
    writtenCriteria(draft).length > 0 ||
    (set?.with_criterion ?? 0) > 0
  );
}

export type EvaluationCost = { answers: number; judgeCalls: number; workflowRuns: number };

/** How many answers and, roughly, how many judge calls the evaluation takes. What a workflow run calls is not known. */
export function costOf(
  draft: EvaluationDraft,
  metrics: readonly MetricResponse[],
  set: QuestionSetResponse,
): EvaluationCost {
  const calls = (metric: MetricResponse) =>
    metric.judge_calls * (metric.needs_expected_answer ? set.with_expected_answer : set.questions);
  const criteria = writtenCriteria(draft).length * set.questions + set.with_criterion;
  const perVariant = metrics.reduce((sum, metric) => sum + calls(metric), criteria);
  const workflows = draft.variants.filter((variant) => variant.kind === "workflow").length;
  return {
    answers: set.questions * draft.variants.length,
    judgeCalls: perVariant * draft.variants.length,
    workflowRuns: set.questions * workflows,
  };
}

/** Why a workflow cannot be asked as it is chosen now. */
export type WorkflowProblem = "waits" | "noQuestion" | "otherInputs" | "questionField";

export function workflowProblem(
  facts: WorkflowFactsResponse,
  questionField: string | null,
): WorkflowProblem | null {
  if (facts.waits.length > 0) return "waits";
  if (facts.takes_chat && questionField === null) return null;
  if (facts.text_fields.length === 0) return "noQuestion";
  const field = questionField ?? facts.default_field;
  if (!field || !facts.text_fields.includes(field)) return "questionField";
  return facts.required_fields.some((name) => name !== field) ? "otherInputs" : null;
}

type VariantBody = StartEvaluationBody["variants"][number];

function bodyOf(variant: VariantDraft): VariantBody | null {
  if (variant.kind === "agent") {
    const { appId, prompt, model } = variant;
    return appId ? { kind: "agent", app_id: appId, prompt, model } : null;
  }
  const { workflowId, version, questionField } = variant;
  return workflowId
    ? { kind: "workflow", workflow_id: workflowId, version, question_field: questionField }
    : null;
}

export type DraftGap =
  | "approach"
  | "questions"
  | "prompt"
  | "sameVariants"
  | "checking"
  | "workflow"
  | "questionField"
  | "confirm"
  | "metrics"
  | "sameCriteria"
  | "judge"
  | "embedding";

/** What is missing in the variants. `facts` holds what the API found about each workflow variant, by its id. */
function variantGap(
  draft: EvaluationDraft,
  facts: ReadonlyMap<number, WorkflowFactsResponse>,
): DraftGap | null {
  const bodies = draft.variants.map(bodyOf);
  if (bodies.includes(null)) return "approach";
  if (draft.variants.some((v) => v.kind === "agent" && v.prompt?.trim() === "")) return "prompt";
  if (new Set(bodies.map((body) => JSON.stringify(body))).size < bodies.length) {
    return "sameVariants";
  }
  const workflows = draft.variants.filter((variant) => variant.kind === "workflow");
  if (workflows.some((variant) => !facts.has(variant.id))) return "checking";
  const problems = workflows.map((v) => workflowProblem(facts.get(v.id)!, v.questionField));
  if (problems.some((problem) => problem !== null && problem !== "questionField")) {
    return "workflow";
  }
  if (problems.includes("questionField")) return "questionField";
  const writes = workflows.some((variant) => facts.get(variant.id)!.writes.length > 0);
  return writes && !draft.confirmActions ? "confirm" : null;
}

/** The first thing still missing, or the request to send. */
export function requestOf(
  draft: EvaluationDraft,
  metrics: readonly MetricResponse[],
  set: QuestionSetResponse | undefined,
  facts: ReadonlyMap<number, WorkflowFactsResponse> = new Map(),
): { gap: DraftGap } | { body: StartEvaluationBody } {
  const gap = variantGap(draft, facts);
  if (gap === "approach") return { gap };
  if (!draft.setId) return { gap: "questions" };
  if (gap) return { gap };
  const criteria = writtenCriteria(draft);
  const judged = needsJudge(draft, metrics, set);
  if (metrics.length === 0 && !judged) return { gap: "metrics" };
  if (new Set(criteria.map((text) => text.toLowerCase())).size < criteria.length) {
    return { gap: "sameCriteria" };
  }
  const needsEmbedding = metrics.some((metric) => metric.needs_embedding);
  if (judged && !draft.judge) return { gap: "judge" };
  if (needsEmbedding && !draft.embedding) return { gap: "embedding" };
  return {
    body: {
      question_set_id: draft.setId,
      variants: draft.variants.map(bodyOf).filter((body) => body !== null),
      metrics: metrics.map((metric) => metric.name),
      criteria,
      judge: judged ? draft.judge : null,
      embedding: needsEmbedding ? draft.embedding : null,
      use_tools: draft.useTools,
      confirm_actions: draft.confirmActions,
    },
  };
}
