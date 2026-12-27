// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { afterEach, expect, it } from "vitest";

import { client as api, type WorkflowResponse } from "@/shared/api";
import { createI18n } from "@/shared/i18n";
import { ToastProvider } from "@/shared/ui";

import { useWorkflow } from "./workflow-queries";
import { WorkflowName } from "./workflow-name";

const NOW = "2026-12-27T00:00:00Z";
const WORKFLOW: WorkflowResponse = {
  id: "01a2a110-daf8-72d8-a60c-925fe2a7686f",
  name: "Legal (a1b2c3d4)",
  description: "Answers with sources",
  catalog: [],
  draft: {},
  draft_updated_at: NOW,
  updated_at: NOW,
  enabled: true,
  last_run: null,
  next_run_at: null,
  published_version: null,
  triggers: [],
};

afterEach(cleanup);

function Page() {
  const { data } = useWorkflow(WORKFLOW.id);
  return data ? <WorkflowName workflow={data} /> : null;
}

/** Opens the name for editing; returns the bodies the server was asked to save. `taken` is a name it refuses. */
async function edit(taken = "") {
  const saved: { name: string; description: string }[] = [];
  api.setConfig({
    baseUrl: "http://test.local",
    fetch: (async (request: Request) => {
      if (request.method === "GET") return Response.json(WORKFLOW);
      const body = await request.json();
      saved.push(body);
      return body.name === taken
        ? Response.json({ code: "workflow_name_taken", message: "" }, { status: 409 })
        : Response.json({ ...WORKFLOW, ...body });
    }) as typeof fetch,
  });
  const queries = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: Infinity },
      mutations: { retry: false },
    },
  });
  render(
    <QueryClientProvider client={queries}>
      <I18nextProvider i18n={createI18n("en")}>
        <ToastProvider>
          <Page />
        </ToastProvider>
      </I18nextProvider>
    </QueryClientProvider>,
  );
  fireEvent.click(await screen.findByRole("button", { name: WORKFLOW.name }));
  return saved;
}

const field = () => screen.getByRole<HTMLInputElement>("textbox", { name: "Name" });
const type = (value: string) => fireEvent.change(field(), { target: { value } });

it("saves on Enter, keeps the description, and gives the focus back", async () => {
  const saved = await edit();
  type("  Legal Q&A ");
  fireEvent.submit(field().form!);

  const name = await screen.findByRole("button", { name: "Legal Q&A" });
  expect(saved).toEqual([{ name: "Legal Q&A", description: WORKFLOW.description }]);
  expect(document.activeElement).toBe(name);
});

it("saves when the field is left", async () => {
  const saved = await edit();
  type("Legal");
  fireEvent.blur(field());

  await screen.findByRole("button", { name: "Legal" });
  expect(saved).toHaveLength(1);
});

it.each([
  ["Escape", "Other", () => fireEvent.keyDown(field(), { key: "Escape" })],
  ["an empty name", "  ", () => fireEvent.blur(field())],
  ["the same name", WORKFLOW.name, () => fireEvent.blur(field())],
])("keeps the old name after %s", async (_, typed, leave) => {
  const saved = await edit();
  type(typed);
  leave();

  await screen.findByRole("button", { name: WORKFLOW.name });
  expect(saved).toEqual([]);
});

it("keeps a refused name open, and saves the next one", async () => {
  const saved = await edit("Orders");
  type("Orders");
  fireEvent.submit(field().form!);

  expect(await screen.findByText("Another workflow already uses this name.")).toBeTruthy();
  await waitFor(() => expect(field().readOnly).toBe(false));
  type("Orders 2");
  fireEvent.blur(field());
  await screen.findByRole("button", { name: "Orders 2" });
  expect(saved.map((body) => body.name)).toEqual(["Orders", "Orders 2"]);
});

it("gives up a refused name that is left unchanged", async () => {
  const saved = await edit("Orders");
  type("Orders");
  fireEvent.submit(field().form!);

  await waitFor(() => expect(field().readOnly).toBe(false));
  expect(saved).toHaveLength(1);
  fireEvent.blur(field());
  await screen.findByRole("button", { name: WORKFLOW.name });
  expect(saved).toHaveLength(1);
});
