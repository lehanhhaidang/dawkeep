// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { afterEach, beforeEach, expect, it } from "vitest";

import { client, type EvaluationDetailResponse } from "@/shared/api";
import { createI18n } from "@/shared/i18n";

import { Board } from "./board";
import { ideasOf } from "./ideas";

const id = (at: number) => `00000000-0000-4000-8000-${String(at).padStart(12, "0")}`;
const RUN = id(1);
const EVALUATION = {
  id: RUN,
  status: "completed",
  repeats: 1,
} as unknown as EvaluationDetailResponse;

const step = (key: string, name: string, broken: number, good = 1) => ({
  key,
  name,
  kind: "llm",
  reached: 3,
  good,
  broken,
});
const answer = (position: number, outcome: string, at: string | null = null) => ({
  id: id(10 + position),
  position,
  question: `CV ${position}`,
  variant: 0,
  repeat: 1,
  status: "done",
  outcome,
  decided_by: outcome === "review" ? null : "person",
  step: at,
  parts: [
    { key: "read", state: at === "read" ? "wrong" : "good" },
    {
      key: "$answer",
      state: outcome === "review" ? "unsure" : outcome === "good" ? "good" : "after",
    },
  ],
});
const BOARD = {
  variants: [
    {
      approach: { kind: "workflow", id: id(2), name: "Hiring", version: 2, model: null },
      good: 1,
      wrong: 1,
      review: 1,
      steps: [step("read", "Read the CV", 1), step("$answer", "", 0)],
      signals: [
        { code: "always_the_same", step: "read", name: "Read the CV", positions: [1, 2, 3] },
      ],
      since_last: {
        evaluation_id: id(3),
        created_at: "2026-12-27T10:00:00Z",
        better: [1],
        broke: [2],
        still_wrong: [],
      },
    },
  ],
  answers: [answer(1, "good"), answer(2, "wrong", "read"), answer(3, "review")],
};
const part = (key: string, name: string, value: string) => ({
  key,
  name,
  kind: "llm",
  value,
  state: "unsure",
  problem: null,
  good_before: key === "$answer" ? "Fits well" : null,
});
const looked = (at: number) => ({
  id: id(10 + at),
  position: at,
  variant: 0,
  repeat: 1,
  question: "cv: An",
  inputs: { cv: `An ${at}` },
  expected_answer: null,
  outcome: "review",
  decided_by: null,
  step: null,
  reason: "",
  parts: [part("read", "Read the CV", "7 years"), part("$answer", "", "Fits")],
  workflow_run_id: null,
});

let sent: { path: string; body: unknown }[] = [];

beforeEach(() => {
  sent = [];
  Element.prototype.scrollIntoView = () => undefined;
  client.setConfig({
    baseUrl: "http://api.test",
    fetch: async (input: RequestInfo | URL) => {
      const request = input as Request;
      const path = new URL(request.url).pathname.split("/runs/")[1] ?? "";
      if (request.method === "PUT") sent.push({ path, body: await request.json() });
      if (path.endsWith("/board")) return Response.json(BOARD);
      return Response.json(looked(Number(path.match(/(\d\d)(\/mark)?$/)?.[1]) - 10));
    },
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <I18nextProvider i18n={createI18n("en")}>
        <Board evaluation={EVALUATION} />
      </I18nextProvider>
    </QueryClientProvider>,
  );
});
afterEach(cleanup);

const card = async (title: string) =>
  (await screen.findByRole("heading", { name: title })).closest("section") as HTMLElement;

it("says in separate cards where it breaks, what changed, and what looks strange", async () => {
  expect((await card("Outcome")).textContent).toContain("goes wrong at “Read the CV”: 1 time.");
  expect((await card("Where it breaks")).textContent).toContain("1 went wrong here");
  expect((await card("Since the last run")).textContent).toContain("1 case brokeCase 2");
  expect((await card("Strange signs")).textContent).toContain(
    "Read the CV: gives the same result for every case.",
  );
  const rows = within(await card("All cases")).getAllByRole("row");
  expect(within(rows[2]!).getByRole("img", { name: "Went wrong here" })).toBeTruthy();
});

it("shows the first answer that needs a look, and one click calls it good", async () => {
  expect(await screen.findByText("An 3")).toBeTruthy();
  expect(screen.getByText("Fits well")).toBeTruthy();
  fireEvent.click(within(await card("Needs your look")).getByRole("button", { name: "Good" }));
  await waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0]).toEqual({
    path: `${RUN}/answers/${id(13)}/mark`,
    body: { good: true, step: null },
  });
});

it("asks where a wrong one began to go wrong", async () => {
  fireEvent.click(
    await within(await card("Needs your look")).findByRole("button", { name: "Wrong" }),
  );
  const where = screen.getByRole("group", { name: "Where did it start to go wrong?" });
  expect(
    within(where)
      .getAllByRole("button")
      .map((button) => button.textContent),
  ).toEqual(["Read the CV", "Answer", "Not sure", "Cancel"]);
  fireEvent.click(within(where).getByRole("button", { name: "Read the CV" }));
  await waitFor(() => expect(sent[0]?.body).toEqual({ good: false, step: "read" }));
});

it("opens any case again from the list", async () => {
  fireEvent.click(within(await card("All cases")).getByRole("button", { name: "1. CV 1" }));
  expect(await screen.findByText("An 1")).toBeTruthy();
});

it("makes one card per idea, with its newest run", () => {
  const run = (at: number, ids: number[]) =>
    ({
      id: id(at),
      approaches: ids.map((item) => ({ kind: "agent", id: id(item), name: `Agent ${item}` })),
      outcomes: ids.map((item) => ({ good: item, wrong: 0, review: 0 })),
    }) as unknown as Parameters<typeof ideasOf>[0][number];
  const ideas = ideasOf([run(3, [1, 1]), run(2, [2, 1]), run(1, [1])]);
  expect(ideas.map((idea) => [idea.approach.name, idea.evaluation.id, idea.runs])).toEqual([
    ["Agent 1", id(3), 3],
    ["Agent 2", id(2), 1],
  ]);
});
