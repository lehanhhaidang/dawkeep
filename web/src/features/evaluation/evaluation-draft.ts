import type {
  EvaluationModelBody,
  MetricName,
  MetricResponse,
  QuestionSetResponse,
  StartEvaluationBody,
  WorkflowFactsResponse,
} from "@/shared/api";

import { checkBody, type CheckDraft } from "./check-draft";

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
export type KnowledgeDraft = {
  kind: "knowledge";
  baseIds: string[];
  method: "hybrid" | "vector" | "full_text";
  /** As typed. */
  topK: string;
  threshold: string;
};
/** `id` keeps the fields of a variant with it when another one is removed. */
export type VariantDraft = { id: number } & (AgentDraft | WorkflowDraft | KnowledgeDraft);

/** What the admin has filled in so far. */
export type EvaluationDraft = {
  setId: string | null;
  /** The first is the baseline. */
  variants: VariantDraft[];
  metrics: MetricName[];
  /** As typed: blank ones are left out when the evaluation starts. */
  criteria: string[];
  checks: CheckDraft[];
  repeats: number;
  judge: EvaluationModelBody | null;
  embedding: EvaluationModelBody | null;
  useTools: boolean;
  /** The admin knows that writing steps of the workflows really run. */
  confirmActions: boolean;
  /** The judge compares an answer that needs a look with one marked good before. */
  sameMeaning: boolean;
  /** Only this many cases from the start of the set; null for all. */
  first: number | null;
};

export const EMPTY_AGENT: AgentDraft = { kind: "agent", appId: null, prompt: null, model: null };
export const EMPTY_WORKFLOW: WorkflowDraft = {
  kind: "workflow",
  workflowId: null,
  version: null,
  questionField: null,
};

export const EMPTY_KNOWLEDGE: KnowledgeDraft = {
  kind: "knowledge",
  baseIds: [],
  method: "hybrid",
  topK: "5",
  threshold: "",
};

export const EMPTY_DRAFT: EvaluationDraft = {
  setId: null,
  variants: [{ id: 0, ...EMPTY_AGENT }],
  metrics: [],
  criteria: [],
  checks: [],
  repeats: 1,
  judge: null,
  embedding: null,
  useTools: true,
  confirmActions: false,
  sameMeaning: false,
  first: null,
};

/** What the address of the page asks for: a page elsewhere can open the form with its agent or workflow. */
export function draftFrom(wanted: {
  compare: boolean;
  agent: string | null;
  workflow: string | null;
}): EvaluationDraft {
  const first: VariantDraft = wanted.workflow
    ? { id: 0, ...EMPTY_WORKFLOW, workflowId: wanted.workflow }
    : { id: 0, ...EMPTY_AGENT, appId: wanted.agent };
  return { ...EMPTY_DRAFT, variants: wanted.compare ? withAnother([first]) : [first] };
}

/** Another variant of the same kind, asking the same agent or workflow until the admin changes it. */
export function withAnother(variants: readonly VariantDraft[]): VariantDraft[] {
  const last = variants.at(-1);
  const id = Math.max(-1, ...variants.map((variant) => variant.id)) + 1;
  if (last && last.kind !== "agent") return [...variants, { ...last, id }];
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
export const REPEATS = [1, 3, 5, 10] as const;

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
    draft.sameMeaning ||
    metrics.some((metric) => metric.needs_judge) ||
    writtenCriteria(draft).length > 0 ||
    (set?.with_criterion ?? 0) > 0
  );
}

export type EvaluationCost = {
  answers: number;
  judgeCalls: number;
  workflowRuns: number;
  /** Of the answers, how many only search. */
  searches: number;
};

/** How many answers and, roughly, how many judge calls the evaluation takes. What a workflow run calls is not known. */
export function costOf(
  draft: EvaluationDraft,
  metrics: readonly MetricResponse[],
  set: QuestionSetResponse,
): EvaluationCost {
  const cases = Math.min(draft.first ?? set.questions, set.questions);
  const calls = (metric: MetricResponse) =>
    metric.judge_calls *
    (metric.needs_expected_answer ? Math.min(set.with_expected_answer, cases) : cases);
  const sum = (some: readonly MetricResponse[]) =>
    some.reduce((total, metric) => total + calls(metric), 0);
  const criteria = writtenCriteria(draft).length * cases + Math.min(set.with_criterion, cases);
  const written = sum(metrics) + criteria;
  // A search has no answer to judge, only passages.
  const searched = sum(metrics.filter((metric) => metric.group === "retrieval"));
  const count = (kind: VariantDraft["kind"]) =>
    draft.variants.filter((variant) => variant.kind === kind).length;
  const searches = count("knowledge");
  return {
    answers: cases * draft.variants.length * draft.repeats,
    judgeCalls:
      (written * (draft.variants.length - searches) + searched * searches) * draft.repeats,
    workflowRuns: cases * count("workflow") * draft.repeats,
    searches: cases * searches * draft.repeats,
  };
}

/** Why a workflow cannot be asked as it is chosen now. */
export type WorkflowProblem = "waits" | "noQuestion" | "otherInputs" | "questionField";

/** `columns` are the inputs of the chosen cases; each fills the field with its name. */
export function workflowProblem(
  facts: WorkflowFactsResponse,
  questionField: string | null,
  columns: readonly string[],
): WorkflowProblem | null {
  if (facts.waits.length > 0) return "waits";
  const missing = missingFields(facts, columns);
  const filled = missing.length === 0 && facts.fields.some((name) => columns.includes(name));
  if (questionField === null && (facts.takes_chat || filled)) return null;
  if (facts.fields.length === 0 && facts.text_fields.length === 0) return "noQuestion";
  const only = columns.length > 0 && missing.length === 1 ? missing[0] : undefined;
  const field = questionField ?? only ?? facts.default_field;
  if (!field || !facts.text_fields.includes(field)) {
    return missing.length > 0 || facts.text_fields.length === 0 ? "otherInputs" : "questionField";
  }
  return missing.some((name) => name !== field) ? "otherInputs" : null;
}

/** Required fields that no column of the cases fills. */
export function missingFields(facts: WorkflowFactsResponse, columns: readonly string[]): string[] {
  return facts.required_fields.filter((name) => !columns.includes(name));
}

type VariantBody = StartEvaluationBody["variants"][number];

function bodyOf(variant: VariantDraft): VariantBody | null {
  if (variant.kind === "agent") {
    const { appId, prompt, model } = variant;
    return appId ? { kind: "agent", app_id: appId, prompt, model } : null;
  }
  if (variant.kind === "knowledge") {
    const topK = Number(variant.topK);
    const threshold = variant.threshold.trim() === "" ? null : Number(variant.threshold);
    if (variant.baseIds.length === 0 || !Number.isInteger(topK) || topK < 1 || topK > 20) {
      return null;
    }
    if (threshold !== null && !(threshold >= 0 && threshold <= 1)) return null;
    return {
      kind: "knowledge",
      knowledge_base_ids: variant.baseIds,
      method: variant.method,
      top_k: topK,
      score_threshold: threshold,
    };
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
  | "checks"
  | "sameChecks"
  | "sameCriteria"
  | "judge"
  | "embedding";

/** What is missing in the variants. `facts` holds what the API found about each workflow variant, by its id. */
/** What the form learned about the chosen workflows and cases; undefined while it is still loading. */
export type Known = {
  facts: ReadonlyMap<number, WorkflowFactsResponse>;
  columns: readonly string[] | undefined;
};
const NOTHING: Known = { facts: new Map(), columns: [] };

function variantGap(draft: EvaluationDraft, { facts, columns }: Known): DraftGap | null {
  const bodies = draft.variants.map(bodyOf);
  if (bodies.includes(null)) return "approach";
  if (draft.variants.some((v) => v.kind === "agent" && v.prompt?.trim() === "")) return "prompt";
  if (new Set(bodies.map((body) => JSON.stringify(body))).size < bodies.length) {
    return "sameVariants";
  }
  const workflows = draft.variants.filter((variant) => variant.kind === "workflow");
  if (workflows.length > 0 && !columns) return "checking";
  if (workflows.some((variant) => !facts.has(variant.id))) return "checking";
  const problems = workflows.map((v) =>
    workflowProblem(facts.get(v.id)!, v.questionField, columns ?? []),
  );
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
  known: Known = NOTHING,
): { gap: DraftGap } | { body: StartEvaluationBody } {
  const gap = variantGap(draft, known);
  if (gap === "approach") return { gap };
  if (!draft.setId) return { gap: "questions" };
  if (gap) return { gap };
  const criteria = writtenCriteria(draft);
  const judged = needsJudge(draft, metrics, set);
  const checks = draft.checks.map(checkBody);
  if (checks.includes(null)) return { gap: "checks" };
  if (new Set(checks.map((check) => JSON.stringify(check))).size < checks.length) {
    return { gap: "sameChecks" };
  }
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
      checks: checks.filter((check) => check !== null),
      repeats: draft.repeats,
      judge: judged ? draft.judge : null,
      embedding: needsEmbedding ? draft.embedding : null,
      use_tools: draft.useTools,
      confirm_actions: draft.confirmActions,
      same_meaning: draft.sameMeaning,
      first: draft.first,
    },
  };
}
