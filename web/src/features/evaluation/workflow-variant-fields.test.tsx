// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { afterEach, expect, it, vi } from "vitest";

import { client as api, type WorkflowFactsResponse } from "@/shared/api";
import { createI18n } from "@/shared/i18n";

import { EMPTY_WORKFLOW, type WorkflowDraft } from "./evaluation-draft";
import { WorkflowVariantFields } from "./workflow-variant-fields";

const ID = "01a2a110-daf8-72d8-a60c-925fe2a7686f";
const FACTS: WorkflowFactsResponse = {
  takes_chat: false,
  text_fields: ["ask", "note"],
  default_field: null,
  required_fields: [],
  writes: [],
  waits: [],
  steps: [],
  fields: [],
};

afterEach(cleanup);

/** Shows the fields of a chosen workflow; returns the addresses that were read. */
function show(facts: Partial<WorkflowFactsResponse>, change: Partial<WorkflowDraft> = {}) {
  const read: string[] = [];
  api.setConfig({
    baseUrl: "http://test.local",
    fetch: (async (request: Request) => {
      const { pathname, search } = new URL(request.url);
      read.push(pathname + search);
      return Response.json(pathname.includes("/evaluation/") ? { ...FACTS, ...facts } : []);
    }) as typeof fetch,
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <I18nextProvider i18n={createI18n("en")}>
        <WorkflowVariantFields
          value={{ ...EMPTY_WORKFLOW, workflowId: ID, version: 2, ...change }}
          columns={[]}
          onChange={vi.fn<() => void>()}
        />
      </I18nextProvider>
    </QueryClientProvider>,
  );
  return read;
}

it("asks which field takes the question when there are several", async () => {
  const read = show({});
  expect(
    await screen.findByRole("combobox", { name: "Field that takes the question" }),
  ).toBeTruthy();
  expect(read).toContain(`/console/api/evaluation/workflows/${ID}?version=2`);
  expect(screen.queryByRole("alert")).toBeNull();
});

it("checks the draft without a version", async () => {
  const read = show({ takes_chat: true }, { version: null });
  await vi.waitFor(() => expect(read).toContain(`/console/api/evaluation/workflows/${ID}`));
  expect(screen.queryByRole("combobox", { name: "Field that takes the question" })).toBeNull();
});

it("names the steps that wait for a person", async () => {
  show({ takes_chat: true, waits: ["Ask the boss"] });
  expect((await screen.findByRole("alert")).textContent).toContain("Ask the boss");
});
