import type { ApproachResponse, EvaluationResponse, OutcomeCountsResponse } from "@/shared/api";

export type Idea = {
  approach: ApproachResponse;
  /** Its newest evaluation. */
  evaluation: EvaluationResponse;
  counts: OutcomeCountsResponse;
  runs: number;
};

/** Every agent, workflow, or search that was tested, with its newest run; `evaluations` come newest first. */
export function ideasOf(evaluations: readonly EvaluationResponse[]): Idea[] {
  const found = new Map<string, Idea>();
  for (const evaluation of evaluations) {
    const counted = new Set<string>();
    for (const [index, approach] of evaluation.approaches.entries()) {
      const key = approach.id ?? approach.name;
      const known = found.get(key);
      if (!known) {
        const counts = evaluation.outcomes[index] ?? { good: 0, wrong: 0, review: 0 };
        found.set(key, { approach, evaluation, counts, runs: 1 });
      } else if (!counted.has(key)) {
        known.runs += 1;
      }
      counted.add(key);
    }
  }
  return [...found.values()];
}
