"use client";

import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import type { QuestionBody } from "@/shared/api";
import { Disclosure, Field, FieldControl, formText, TextareaField } from "@/shared/ui";

import { MAX_CRITERION } from "./evaluation-draft";

/** The API's limits. */
const MAX_QUESTION = 8_000;
const MAX_ANSWER = 20_000;

/** The texts of a question, for any form that writes one; read them back with `questionOf`. */
export function QuestionFields({
  question = "",
  expectedAnswer = "",
  criterion = "",
  mustContain = [],
  documents = [],
  label = "",
  answerHint,
  note,
}: {
  question?: string;
  expectedAnswer?: string;
  criterion?: string;
  mustContain?: readonly string[];
  documents?: readonly string[];
  label?: string;
  answerHint: ReactNode;
  /** Shown under the question. */
  note?: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col gap-4">
      <TextareaField
        name="question"
        label={t("evaluation.sets.question")}
        description={note}
        defaultValue={question}
        required
        maxLength={MAX_QUESTION}
        rows={3}
      />
      <TextareaField
        name="expected_answer"
        label={t("evaluation.sets.expectedAnswer")}
        description={answerHint}
        defaultValue={expectedAnswer}
        maxLength={MAX_ANSWER}
        rows={6}
      />
      <Field
        label={t("evaluation.sets.criterion")}
        description={t("evaluation.sets.criterionHint")}
      >
        <FieldControl name="criterion" defaultValue={criterion} maxLength={MAX_CRITERION} />
      </Field>
      <Disclosure
        variant="inline"
        title={t("evaluation.sets.forChecks")}
        description={t("evaluation.sets.forChecksHint")}
        defaultOpen={mustContain.length + documents.length > 0 || label !== ""}
      >
        <TextareaField
          name="must_contain"
          label={t("evaluation.sets.mustContain")}
          description={t("evaluation.sets.onePerLine")}
          defaultValue={mustContain.join("\n")}
          rows={2}
        />
        <TextareaField
          name="expected_documents"
          label={t("evaluation.sets.documents")}
          description={t("evaluation.sets.onePerLine")}
          defaultValue={documents.join("\n")}
          rows={2}
        />
        <Field label={t("evaluation.sets.label")} description={t("evaluation.sets.labelHint")}>
          <FieldControl name="expected_label" defaultValue={label} maxLength={MAX_CRITERION} />
        </Field>
      </Disclosure>
    </div>
  );
}

export function questionOf(form: FormData): QuestionBody {
  return {
    question: formText(form, "question"),
    expected_answer: formText(form, "expected_answer") || null,
    criterion: formText(form, "criterion") || null,
    must_contain: linesOf(form, "must_contain"),
    expected_documents: linesOf(form, "expected_documents"),
    expected_label: formText(form, "expected_label") || null,
  };
}

function linesOf(form: FormData, name: string): string[] {
  return formText(form, name)
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}
