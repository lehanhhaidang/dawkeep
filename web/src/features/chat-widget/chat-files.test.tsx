// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { afterEach, expect, it, vi } from "vitest";

import { getChatFile } from "@/shared/api";
import { createI18n } from "@/shared/i18n";
import { saveBlob } from "@/shared/save-blob";

import { AnswerFiles } from "./chat-files";
import { chatReducer, initialChatState } from "./chat-reducer";

vi.mock("@/shared/api", async (original) => ({
  ...(await original<typeof import("@/shared/api")>()),
  getChatFile: vi.fn<() => Promise<never>>(),
}));
vi.mock("@/shared/save-blob", () => ({ saveBlob: vi.fn<() => void>() }));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const file = { id: "f1", name: "Report.docx", size_bytes: 2048 };

function show() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <I18nextProvider i18n={createI18n("en")}>
        <AnswerFiles files={[file]} auth={{ token: () => "t", renew: async () => "t" }} />
      </I18nextProvider>
    </QueryClientProvider>,
  );
  return screen.getByRole("button", { name: "Download Report.docx" });
}

it("downloads a file under its name", async () => {
  const data = new Blob(["x"]);
  vi.mocked(getChatFile).mockResolvedValue({ data } as never);

  fireEvent.click(show());

  await waitFor(() => expect(saveBlob).toHaveBeenCalledWith(data, "Report.docx"));
  expect(vi.mocked(getChatFile).mock.calls[0]?.[0]).toMatchObject({ path: { file_id: "f1" } });
  expect(screen.getByText("2 kB")).toBeTruthy();
});

it("says when a file could not be downloaded", async () => {
  vi.mocked(getChatFile).mockRejectedValue(new Error("gone"));

  fireEvent.click(show());

  expect((await screen.findByRole("alert")).textContent).toContain("could not be downloaded");
});

it("keeps the files of an answer, live and when the conversation is opened again", () => {
  const meta = { run_id: "r1", conversation_id: "c1", created_at: "2026-12-30T00:00:00Z" };
  let state = chatReducer(initialChatState, { type: "asked", id: "q", query: "Make it" });
  state = chatReducer(state, { type: "event", event: { type: "run_started", ...meta } });
  state = chatReducer(state, { type: "event", event: { type: "files", files: [file], ...meta } });
  expect(state.messages.at(-1)?.files).toEqual([file]);

  const stored = {
    run_id: "r1",
    query: "Make it",
    answer: "Here",
    status: "succeeded" as const,
    error_code: null,
    files: [file],
    created_at: meta.created_at,
  };
  state = chatReducer(initialChatState, {
    type: "loaded",
    conversationId: "c1",
    messages: [stored],
  });
  expect(state.messages.at(-1)?.files).toEqual([file]);
});
