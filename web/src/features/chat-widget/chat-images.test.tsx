// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { discardChatImage, getChatImage, uploadChatImage } from "@/shared/api";
import { createI18n } from "@/shared/i18n";

import { ChatComposer } from "./chat-composer";
import { chatReducer, initialChatState } from "./chat-reducer";
import { type AnswerRequest, type DecideRequest, MessageList } from "./message-list";

vi.mock("@/shared/api", async (original) => ({
  ...(await original<typeof import("@/shared/api")>()),
  uploadChatImage: vi.fn<() => Promise<never>>(),
  discardChatImage: vi.fn<() => Promise<never>>(),
  getChatImage: vi.fn<() => Promise<never>>(),
}));

const auth = { token: () => "t", renew: async () => "t" };
const limits = { max_images: 2, max_mb: 1 };
type Asked = (query: string, images: { id: string; name: string }[]) => void;

function show(children: ReactNode) {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <I18nextProvider i18n={createI18n("en")}>{children}</I18nextProvider>
    </QueryClientProvider>,
  );
}

function composer(onAsk = vi.fn<Asked>()) {
  const { container } = show(
    <ChatComposer
      busy={false}
      canStop={false}
      onAsk={onAsk}
      onStop={vi.fn<() => void>()}
      images={{ auth, limits }}
    />,
  );
  const input = container.querySelector<HTMLInputElement>('input[type="file"]');
  if (!input) throw new Error("no file input");
  const choose = (...files: File[]) => fireEvent.change(input, { target: { files } });
  const write = (text: string) =>
    fireEvent.change(screen.getByRole("textbox"), { target: { value: text } });
  return { onAsk, choose, write };
}

const png = (name: string, bytes = 4) =>
  new File([new Uint8Array(bytes)], name, { type: "image/png" });
const send = () => screen.getByRole<HTMLButtonElement>("button", { name: "Send" });

beforeEach(() => {
  let made = 0;
  URL.createObjectURL = vi.fn<() => string>(() => "blob:x");
  URL.revokeObjectURL = vi.fn<() => void>();
  vi.mocked(uploadChatImage).mockImplementation((async () => ({
    data: { id: `id-${++made}` },
  })) as never);
  vi.mocked(discardChatImage).mockResolvedValue({} as never);
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("images in the composer", () => {
  it("offers no images when the agent does not take them", () => {
    show(
      <ChatComposer
        busy={false}
        canStop={false}
        onAsk={vi.fn<Asked>()}
        onStop={vi.fn<() => void>()}
      />,
    );
    expect(screen.queryByRole("button", { name: "Add images" })).toBeNull();
  });

  it("waits for the upload, then sends the ids and starts clean", async () => {
    const { onAsk, choose, write } = composer();
    write("What is this?");
    choose(png("cat.png"));
    expect(send().disabled).toBe(true);
    await waitFor(() => expect(send().disabled).toBe(false));

    fireEvent.click(send());

    expect(onAsk).toHaveBeenCalledWith("What is this?", [{ id: "id-1", name: "cat.png" }], []);
    // Without this the generated validator refuses every file before it is sent.
    expect(vi.mocked(uploadChatImage).mock.calls[0]?.[0]).toHaveProperty(
      "requestValidator",
      undefined,
    );
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("checks type, size, and number before uploading", () => {
    const { choose } = composer();
    choose(new File(["x"], "a.svg", { type: "image/svg+xml" }));
    expect(screen.getByRole("alert").textContent).toContain("Only JPEG");
    choose(png("big.png", 1024 * 1024 + 1));
    expect(screen.getByRole("alert").textContent).toContain("1 MB");
    expect(uploadChatImage).not.toHaveBeenCalled();

    choose(png("1.png"), png("2.png"), png("3.png"));
    expect(screen.getByRole("alert").textContent).toContain("at most 2 images");
    expect(uploadChatImage).toHaveBeenCalledTimes(2);
  });

  it("takes a pasted image", async () => {
    composer();
    fireEvent.paste(screen.getByRole("textbox"), { clipboardData: { files: [png("shot.png")] } });
    expect(await screen.findByRole("img", { name: "shot.png" })).toBeTruthy();
  });

  it("removes an image here and on the server, also while it uploads", async () => {
    const { choose } = composer();
    choose(png("cat.png"));
    fireEvent.click(screen.getByRole("button", { name: "Remove cat.png" }));
    expect(screen.queryByRole("img")).toBeNull();
    await waitFor(() =>
      expect(discardChatImage).toHaveBeenCalledWith(
        expect.objectContaining({ path: { image_id: "id-1" } }),
      ),
    );
  });

  it("says why the server refused an image", async () => {
    vi.mocked(uploadChatImage).mockResolvedValue({
      error: { code: "image_storage_full" },
    } as never);
    composer().choose(png("cat.png"));
    expect((await screen.findByRole("alert")).textContent).toContain("cannot be stored");
    expect(screen.queryByRole("img")).toBeNull();
  });
});

it("gives the images back when the message was refused", () => {
  const images = [{ id: "id-1", name: "cat.png" }];
  const asked = chatReducer(initialChatState, { type: "asked", id: "1", query: "Hi", images });
  const refused = chatReducer(asked, {
    type: "refused",
    code: "rate_limited",
    retryAfterSeconds: 5,
  });
  expect(refused.refusal).toMatchObject({ query: "Hi", images });
  expect(refused.messages).toEqual([]);
});

it("shows the images of a question, or that one is gone", async () => {
  vi.mocked(getChatImage).mockImplementation((async ({ path }: { path: { image_id: string } }) =>
    path.image_id === "ok" ? { data: new Blob(["x"]) } : { error: { code: "x" } }) as never);
  show(
    <MessageList
      auth={auth}
      messages={[
        {
          id: "q",
          role: "user",
          text: "Look",
          status: "done",
          images: [
            { id: "ok", name: "cat.png" },
            { id: "gone", name: "dog.png" },
          ],
        },
      ]}
      onDecide={vi.fn<DecideRequest>()}
      onAnswer={vi.fn<AnswerRequest>()}
    />,
  );
  expect(await screen.findByRole("img", { name: "cat.png" })).toBeTruthy();
  expect(await screen.findByText("dog.png can no longer be shown")).toBeTruthy();
});
