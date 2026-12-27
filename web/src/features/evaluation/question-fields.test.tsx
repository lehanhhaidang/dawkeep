// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { afterEach, expect, it } from "vitest";

import { createI18n } from "@/shared/i18n";

import { QuestionFields, questionOf } from "./question-fields";

afterEach(cleanup);

function formWith(fields: Partial<Parameters<typeof QuestionFields>[0]>) {
  render(
    <I18nextProvider i18n={createI18n("en")}>
      <form aria-label="question">
        <QuestionFields question="Fine?" answerHint="" {...fields} />
      </form>
    </I18nextProvider>,
  );
  return new FormData(screen.getByRole<HTMLFormElement>("form"));
}

it("reads texts back line by line", () => {
  const form = formWith({ mustContain: ["Article 301", "8%"], documents: ["Law"], label: "law" });
  expect(questionOf(form)).toEqual({
    question: "Fine?",
    inputs: {},
    expected_answer: null,
    criterion: null,
    must_contain: ["Article 301", "8%"],
    expected_documents: ["Law"],
    expected_label: "law",
  });
});

it("sends empty lists while the part for checks is closed", () => {
  expect(questionOf(formWith({}))).toMatchObject({
    must_contain: [],
    expected_documents: [],
    expected_label: null,
  });
});

it("gives a workflow one text per field, and leaves empty ones out", () => {
  const form = formWith({ question: "", columns: ["cv", "notes"], inputs: { cv: "An" } });
  expect(questionOf(form)).toMatchObject({ question: "", inputs: { cv: "An" } });
});
