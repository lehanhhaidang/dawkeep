// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { createI18n } from "@/shared/i18n";
import { SIDEBAR_STORAGE_KEY } from "@/shared/storage";

import { ConsoleShell } from "./console-shell";

const route = vi.hoisted(() => ({ path: "/agents" }));
vi.mock("next/navigation", () => ({ usePathname: () => route.path }));
vi.mock("@/features/session", () => ({
  SessionGuard: ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={new QueryClient()}>{children}</QueryClientProvider>
  ),
  SignOutButton: () => null,
  useCurrentAdmin: () => ({ name: "An", workspace_name: "Acme" }),
}));
vi.mock("@/features/setup-agent", () => ({
  SetupAgentLauncher: () => null,
  SetupAgentButton: () => null,
}));
vi.mock("@/features/approvals", () => ({ usePendingApprovals: () => 0 }));
vi.mock("@/features/tools", () => ({ useToolsToReview: () => 0 }));

beforeEach(() => window.localStorage.clear());
afterEach(() => vi.restoreAllMocks());
afterEach(cleanup);

it("collapses the sidebar in the workflow editor without changing the saved choice", () => {
  const i18n = createI18n("en");
  const shell = () => (
    <I18nextProvider i18n={i18n}>
      <ConsoleShell>page</ConsoleShell>
    </I18nextProvider>
  );
  const isExpanded = () => screen.queryByRole("button", { name: /collapse/i }) !== null;
  route.path = "/agents";
  const view = render(shell());
  expect(isExpanded()).toBe(true);

  route.path = "/workflows/wf";
  view.rerender(shell());
  expect(isExpanded()).toBe(false);
  fireEvent.keyDown(document.body, { key: "[" });
  expect(isExpanded()).toBe(true);
  expect(window.localStorage.getItem(SIDEBAR_STORAGE_KEY)).toBeNull();

  route.path = "/agents";
  view.rerender(shell());
  expect(isExpanded()).toBe(true);
  route.path = "/workflows/wf";
  view.rerender(shell());
  expect(isExpanded()).toBe(false);
});

it("opens the mobile menu with named workspace destinations", async () => {
  route.path = "/agents";
  const i18n = createI18n("vi");
  render(
    <I18nextProvider i18n={i18n}>
      <ConsoleShell>page</ConsoleShell>
    </I18nextProvider>,
  );
  fireEvent.click(screen.getByRole("button", { name: i18n.t("nav.label") }));
  const menu = within(await screen.findByRole("dialog"));
  expect(
    menu
      .getAllByRole("link")
      .some((link) => link.getAttribute("href") === "/knowledge" && link.textContent?.trim()),
  ).toBe(true);
});

it("warms a workspace list on pointer and keyboard intent without changing pages", () => {
  route.path = "/agents";
  const warm = vi.spyOn(QueryClient.prototype, "ensureQueryData").mockResolvedValue([]);
  render(
    <I18nextProvider i18n={createI18n("en")}>
      <ConsoleShell>page</ConsoleShell>
    </I18nextProvider>,
  );
  const link = screen.getByRole("link", { name: "Knowledge" });
  expect(warm).not.toHaveBeenCalled();
  fireEvent.mouseEnter(link);
  fireEvent.focus(link);
  expect(warm).toHaveBeenCalledTimes(2);
  expect(warm.mock.calls[0]?.[0].queryKey).toMatchObject([{ _id: "listKnowledgeBases" }]);
  expect(screen.getByText("page")).toBeTruthy();
});
