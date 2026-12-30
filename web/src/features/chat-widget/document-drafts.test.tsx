// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { discardChatDocument, uploadChatDocument } from "@/shared/api";
import { createI18n } from "@/shared/i18n";

import { ChatComposer } from "./chat-composer";

vi.mock("@/shared/api", async (original) => ({
  ...(await original<typeof import("@/shared/api")>()),
  uploadChatDocument: vi.fn<() => Promise<never>>(),
  discardChatDocument: vi.fn<() => Promise<never>>(),
}));

type Asked = (query: string, images: unknown[], documents: unknown[]) => void;
const limits = { max_documents: 2, max_mb: 1, extensions: ["pdf", "docx"] };

function composer() {
  const onAsk = vi.fn<Asked>();
  const { container } = render(
    <QueryClientProvider client={new QueryClient()}>
      <I18nextProvider i18n={createI18n("en")}>
        <ChatComposer
          busy={false}
          canStop={false}
          onAsk={onAsk}
          onStop={vi.fn<() => void>()}
          documents={{ auth: { token: () => "t", renew: async () => "t" }, limits }}
        />
      </I18nextProvider>
    </QueryClientProvider>,
  );
  const input = container.querySelector<HTMLInputElement>('input[type="file"]');
  if (!input) throw new Error("no file input");
  return { onAsk, input };
}

beforeEach(() => {
  vi.mocked(uploadChatDocument).mockResolvedValue({ data: { id: "d1" } } as never);
  vi.mocked(discardChatDocument).mockResolvedValue({} as never);
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

it("sends a file with the question, chosen by its name because it may have no type", async () => {
  const { onAsk, input } = composer();
  expect(input.accept).toBe(".pdf,.docx");

  fireEvent.change(input, { target: { files: [new File(["x"], "Report.DOCX")] } });
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "Sum it up" } });
  const send = screen.getByRole<HTMLButtonElement>("button", { name: "Send" });
  await waitFor(() => expect(send.disabled).toBe(false));
  fireEvent.click(send);

  expect(onAsk).toHaveBeenCalledWith("Sum it up", [], [{ id: "d1", name: "Report.DOCX" }]);
  expect(screen.queryByText("Report.DOCX")).toBeNull();
});

it("refuses other types without uploading them, and names the ones it takes", () => {
  const { input } = composer();

  fireEvent.change(input, { target: { files: [new File(["x"], "run.exe")] } });

  expect(screen.getByRole("alert").textContent).toContain("pdf, docx");
  expect(uploadChatDocument).not.toHaveBeenCalled();
});

it("says that a scan cannot be read", async () => {
  vi.mocked(uploadChatDocument).mockRejectedValue({ code: "document_has_no_text" });
  const { input } = composer();

  fireEvent.change(input, { target: { files: [new File(["x"], "scan.pdf")] } });

  expect((await screen.findByRole("alert")).textContent).toContain("no text");
  expect(screen.queryByText("scan.pdf")).toBeNull();
});
