// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { afterEach, expect, it, vi } from "vitest";
import { createI18n } from "@/shared/i18n";
import { ToastProvider } from "@/shared/ui";
import { ApprovalsPage } from "./approvals-page";

const state = vi.hoisted(() => ({
  ids: ["one", "two"],
  mutate: vi.fn<(request: unknown, options: unknown) => void>(),
}));
vi.mock("@/features/workflows", () => ({ WorkflowRequests: () => null }));
vi.mock("@/features/members", () => ({ useMembers: () => ({ data: [] }) }));
vi.mock("@/features/tool-arguments", () => ({
  ArgumentList: ({ values }: { values: { id: string } }) => <p>{values.id}</p>,
  ExpiresIn: () => null,
}));
vi.mock("./approval-queries", () => ({
  useApprovals: () => ({
    data: {
      approvals: state.ids.map((id) => ({
        id,
        app_id: "agent",
        app_name: "Support",
        status: "pending",
        tool: "send_" + id,
        arguments: { id },
        recent: [],
        created_at: "2026-01-01T00:00:00Z",
      })),
    },
  }),
  useDecideApproval: () => ({ mutate: state.mutate, reset: vi.fn<() => void>() }),
}));
afterEach(() => {
  cleanup();
  state.ids = ["one", "two"];
  state.mutate.mockReset();
});

function page() {
  return (
    <I18nextProvider i18n={createI18n("en")}>
      <ToastProvider>
        <ApprovalsPage />
      </ToastProvider>
    </I18nextProvider>
  );
}

it("keeps the selected request through reordering and posts its ID", () => {
  const view = render(page());
  fireEvent.click(screen.getByRole("button", { name: /send_two/ }));
  state.ids.reverse();
  view.rerender(page());
  const details = within(screen.getByRole("article"));
  expect(details.getByText("two")).toBeTruthy();
  fireEvent.click(details.getByRole("button", { name: "Approve" }));
  expect(state.mutate).toHaveBeenCalledWith(
    { path: { request_id: "two" }, body: { decision: "approve" } },
    expect.anything(),
  );
});

it("discards a rejection form when its request leaves the queue", () => {
  const view = render(page());
  fireEvent.click(screen.getByRole("button", { name: "Reject" }));
  expect(screen.getByRole("dialog")).toBeTruthy();
  state.ids = ["two"];
  view.rerender(page());
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(within(screen.getByRole("article")).getByText("two")).toBeTruthy();
  expect(state.mutate).not.toHaveBeenCalled();
});
