import type { CheckBody, CheckKind } from "@/shared/api";

export const MAX_CHECKS = 10;

export const CHECK_KINDS: readonly CheckKind[] = [
  "must_contain",
  "found_documents",
  "step_gives",
  "contains",
  "not_contains",
  "equals_expected",
  "json",
  "max_seconds",
  "max_tokens",
];

/** A check as typed. Only the setting its kind uses is sent. */
export type CheckDraft = {
  id: number;
  kind: CheckKind;
  text: string;
  number: string;
  schema: string;
  step: string | null;
  path: string | null;
};

export const EMPTY_CHECK: Omit<CheckDraft, "id"> = {
  kind: "must_contain",
  text: "",
  number: "",
  schema: "",
  step: null,
  path: null,
};

function objectOf(text: string): Record<string, unknown> | null {
  try {
    const value: unknown = JSON.parse(text);
    return typeof value === "object" && value !== null && !Array.isArray(value)
      ? (value as Record<string, unknown>)
      : null;
  } catch {
    return null;
  }
}

/** What to send for a check; null while its setting is missing or wrong. */
export function checkBody(check: CheckDraft): CheckBody | null {
  const { kind } = check;
  switch (kind) {
    case "contains":
    case "not_contains":
      return check.text.trim() ? { kind, text: check.text.trim() } : null;
    case "max_seconds":
    case "max_tokens":
      return Number(check.number) > 0 ? { kind, number: Number(check.number) } : null;
    case "json": {
      if (!check.schema.trim()) return { kind };
      const schema = objectOf(check.schema);
      return schema ? { kind, json_schema: schema } : null;
    }
    case "step_gives":
      return check.step && check.path ? { kind, step: check.step, path: check.path } : null;
    default:
      return { kind };
  }
}
