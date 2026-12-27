// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { client, type EvaluationDetailResponse } from "@/shared/api";
import { createI18n } from "@/shared/i18n";
import { saveBlob } from "@/shared/save-blob";

import { HandoffDialog } from "./handoff-dialog";

vi.mock("@/shared/save-blob", () => ({ saveBlob: vi.fn<typeof saveBlob>() }));

const ID = "00000000-0000-4000-8000-000000000001";
const EVALUATION = {
  id: ID,
  variants: [{ approach: { name: "Support" } }, { approach: { name: "Legal flow" } }],
} as unknown as EvaluationDetailResponse;

let sent: { path: string; body: unknown }[] = [];

beforeEach(() => {
  sent = [];
  client.setConfig({
    baseUrl: "http://api.test",
    fetch: async (input: RequestInfo | URL) => {
      const request = input as Request;
      const path = new URL(request.url).pathname;
      sent.push({ path, body: await request.json() });
      return path.endsWith("/archive")
        ? new Response("zip", { headers: { "Content-Type": "application/zip" } })
        : Response.json([{ path: "README.md", content: "# Handoff" }]);
    },
  });
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

it("is read before it can be saved, and again after a change", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <I18nextProvider i18n={createI18n("en")}>
        <HandoffDialog evaluation={EVALUATION} />
      </I18nextProvider>
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByRole("button", { name: "Hand over" }));
  const problem = screen.getByLabelText("What is the product for?");
  fireEvent.change(problem, { target: { value: "Law questions" } });
  expect(screen.queryByRole("button", { name: "Download" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Preview" }));
  expect(await screen.findByText("README.md")).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: "Download" }));
  await vi.waitFor(() => expect(saveBlob).toHaveBeenCalledOnce());
  const body = { variant: 0, problem: "Law questions" };
  const path = `/console/api/evaluation/runs/${ID}/handoff`;
  expect(sent).toMatchObject([
    { path, body },
    { path: `${path}/archive`, body },
  ]);

  fireEvent.change(problem, { target: { value: "Other" } });
  expect(screen.queryByText("README.md")).toBeNull();
  expect(screen.queryByRole("button", { name: "Download" })).toBeNull();
});
